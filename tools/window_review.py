"""One explicit cross-node review session owned by the selected TUI window."""
from contextlib import ExitStack
import json
import fcntl
import os
import subprocess
import tempfile
from pathlib import Path
import secrets
import time

from bonsai_stream import WAREHOUSE
from lan_review_session import deployment, ROOT
from lan_review_sink import review
from native_review_process import native
from native_launcher import signature
from resident_checkpoint import Controller
from windows_summary import digest, hex_id, wire


def review_binary(analyst):
    sdk=Path(analyst['sdk']).resolve()
    runtime=Path(analyst['runtime']).resolve()
    inputs=[ROOT/'Makefile', ROOT/'tests/agent_yyjson.c',
            *ROOT.glob('include/cxf/*.h'), *ROOT.glob('src/*.h'), *ROOT.glob('tools/draft*.c'),
            *ROOT.glob('tools/draft*.h'), *ROOT.glob('third_party/yyjson/*.[ch]'),
            *sdk.glob('include/*.h'), *sdk.glob('ggml/include/*.h'), *sdk.glob('vendor/hash/**/*.[ch]')]
    key=signature(sdk,runtime,inputs)
    dest=ROOT/'build'/'review-native'/key
    dest.mkdir(parents=True,exist_ok=True)
    binary=dest/'draftctl'
    with (dest/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if not binary.exists():
            with tempfile.TemporaryDirectory(dir=dest) as scratch:
                output=Path(scratch)/'draftctl'
                subprocess.run(['make','-s','draftctl',f'LLAMA_SDK={sdk}',f'LLAMA_RUNTIME={runtime}',
                                f'DRAFTCTL_OUT={output}'],cwd=ROOT,check=True)
                os.replace(output,binary)
    return binary


class ReviewWindow:
    def __init__(self, owner, directory, profile, analyst):
        if (profile.get('kind')!='service' or profile.get('model')!='bonsai2-27b' or not profile.get('ssh_host')
                or analyst.get('kind')!='native'):
            raise ValueError('请在 Windows Bonsai 服务窗口选择本机 Native 审查窗口')
        self.profile = dict(analyst)
        self.root = directory / secrets.token_hex(16)
        self.root.mkdir(mode=0o700, parents=True)
        self.stack = ExitStack()
        try:
            self.binary=review_binary(analyst)
            cmd = [str(self.binary),'--model',analyst['model'],'--backend',analyst['runtime'],
                   '--gpu-layers','0','--threads','2','--output-limit','256']
            self.proc,self.observe = self.stack.enter_context(native(cmd))
            hello = self.observe(time.monotonic()+60)[1]
            if not hello or hello.get('event')!='ready':
                raise ValueError('本机 draftctl 或审查模型未就绪')
            self.routes,_ = self.stack.enter_context(deployment(self.root, profile['ssh_host'], service=profile))
            self.ctrl = Controller(self.routes[0])
            self.stack.callback(self.ctrl.close)
            self.body = Controller(self.routes[1])
            self.body.sock.settimeout(90)
            self.stack.callback(self.body.close)
        except BaseException:
            self.stack.close()
            raise
        owner.callback(self.stack.close)
        self.failed = False

    def ask(self, *, prompt=None, parent=None, budget=32, token=None):
        if self.failed:
            raise ValueError('该流已经中断，请按原 ID 查账')
        if not 1<=budget<=256:
            raise ValueError('审查 token 上限须为 1–256')
        op = secrets.token_hex(32)
        if parent is None:
            prompt = prompt or WAREHOUSE
            if len(prompt.encode())>4096:
                raise ValueError('题目超过 4096 字节')
            request = dict(action='generate',op=op,prompt=prompt)
            mode = 'stable'
        else:
            if not hex_id(parent,64) or not (self.root/(parent+'.result.json')).is_file():
                raise ValueError('原审查尚未确认或不属于当前会话')
            original=json.loads((self.root/(parent+'.result.json')).read_bytes())
            if original['mode']!='stable':
                raise ValueError('回放需要原始实时生成 ID')
            request = dict(action='replay',op=op,parent=parent)
            mode = 'wait-all'
        try:
            row=review(self.ctrl,self.body,self.proc,self.observe,self.root,op,mode,request=request,budget=budget,token=token)
            receipt=self.lookup(op)
            if (receipt.get('status')!='confirmed' or receipt.get('version')!=row['versions'] or
                    receipt.get('sha256')!=row['body_sha256'] or digest(wire(row['ids']))!=row['output_sha256']):
                raise ValueError('源端与审查回执不一致')
            if parent and row['body_sha256']!=original['body_sha256']:
                raise ValueError('回放与原正文不一致')
            row.update(op=op,parent=parent,source_end_ms=receipt['end_ns']/1e6,budget=budget)
            if 'completion_tokens' in receipt:
                row['source_tokens'] = receipt['completion_tokens']
            path=self.root/(op+'.result.json')
            temp=path.with_suffix('.tmp')
            temp.write_bytes(wire(row))
            temp.replace(path)
            return row
        except Exception as exc:
            self.failed=True
            try:
                status=self.lookup(op)['status']
            except Exception:
                status='unknown'
            raise RuntimeError(f'审查 {op} 中断，源端 {status}，本机记录 {self.root.name}；未重发。{exc}') from exc

    def lookup(self,op):
        if not hex_id(op,64):
            raise ValueError('无效的原操作 ID')
        if self.ctrl.sock is None:
            self.ctrl=Controller(self.routes[0])
            self.stack.callback(self.ctrl.close)
        request=dict(action='id',op=op)
        try:
            return self.ctrl.exchange(request)
        except ConnectionError:
            self.ctrl=Controller(self.routes[0])
            self.stack.callback(self.ctrl.close)
            return self.ctrl.exchange(request)
