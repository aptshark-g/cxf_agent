#!/usr/bin/env python3
"""Real first-run and remembered Native acceptance through cxf.command in a PTY."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import pty
import re
import select
import subprocess
import struct
import tempfile
import termios
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def terminal(env, *, raw_keys=False, timeout=120, args=()):
    master,slave = pty.openpty()
    try:
        fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack('HHHH',24,90,0,0))
        env = dict(env,TERM='xterm-256color')
        process = subprocess.Popen([str(ROOT/'cxf.command'), *args], stdin=slave, stdout=slave, stderr=slave, env=env)
    finally:
        os.close(slave)
    pending = bytearray()

    def until(text):
        limit = monotonic()+timeout
        markers = [s.encode() for s in text] if isinstance(text,tuple) else [text.encode()]
        while not any(m in pending for m in markers):
            remaining = max(0,limit-monotonic())
            if not select.select([master],[],[],remaining)[0]:
                raise RuntimeError(f'timed out waiting for {text!r}: {bytes(pending[-500:])!r}')
            pending.extend(os.read(master,32768))
        marker=min((m for m in markers if m in pending),key=pending.index)
        before,_,after = bytes(pending).partition(marker)
        pending[:] = after
        return (before + (marker if isinstance(text,tuple) else b'')).decode(errors='replace')

    def line(value):
        os.write(master,(value+'\n').encode())

    try:
        if raw_keys:
            yield until,line,lambda keys: os.write(master,keys.encode())
        else:
            yield until,line
        line('/quit')
        assert process.wait(timeout=15) == 0
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=4)
        os.close(master)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for field in ('sdk','runtime','model'):
        ap.add_argument('--'+field,required=True,type=Path)
    args=ap.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        env=dict(os.environ,CXF_LAUNCH_STATE=temp,CXF_LLAMA_MODEL=str(args.model.resolve()),
                 CXF_LLAMA_RUNTIME=str(args.runtime.resolve()),CXF_LLAMA_SDK=str(args.sdk.resolve()),
                 CXF_LLAMA_LOAD_MODE='mmap')
        with terminal(env,raw_keys=True) as (until,line,keys):
            until('选择后端 > ');line('1')
            for prompt in ('窗口名称','GGUF 编号或路径','运行库目录','源码目录'):
                until(prompt);line('')
            until('local> ');line('/native')
            assert 'weight load mmap' in until('local> ')
            line('6加7等于几？')
            out=until('local> ')
            assert '13' in out and 'failed 0' in out and 'kernel_' not in out, out[-400:]
            line('/preload')
            until('选择后端 > ');line('3')
            until('窗口名称');line('cloud')
            until('网关方式');line('3')
            assert '已预加载' in until('local> ')
            line('/use cloud');until('cloud> ')
            line('网关测试');assert '模拟回复' in until('cloud> ')
            line('/use local')
            restored=until('local> ')
            assert '13' in restored and '模拟回复' not in restored
            line('法国的首都是哪里？');out=until('local> ')
            assert '巴黎' in out and '#2 ticks' in out and 'kernel_' not in out
            prompt = '请列出 10 个 0 到 100 之间的整数，只写数字，用逗号分隔。'
            line(prompt)
            out = until('local> ')
            lists = re.findall(r'^\s*([0-9]+(?:\s*[,，]\s*[0-9]+){9})\s*$', out, re.MULTILINE)
            assert len(lists) == 1 and 'failed 0' in out, out
            assert all(0 <= int(n) <= 100 for n in re.split('[,，]', lists[0])), lists
            line('/context')
            snapshot = until('local> ').replace('\r\n', '\n')
            kept = re.search(r'^-- prompt \(\d+ B kept, 0 B lost\) --\n(.*?)\n-- act', snapshot, re.M | re.S)
            assert kept and kept[1].rstrip('\n') == prompt, snapshot
            line('/prompt 你是助手。请按照对话记录回答。')
            until('local·chat> ')
            line('/ctx set [{"role":"system","content":"直接回答问题。"},{"role":"user","content":"我的名字是小明。"},{"role":"assistant","content":"你好，小明。"},{"role":"user","content":"我叫什么名字？"}]')
            until('local·chat> ')
            line('/snapshot start');until('local·chat> ')
            line('/send');answer=until('local·chat> ')
            assert '小明' in answer and '未完成' not in answer,answer
            line('/ctx');history=until('local·chat> ')
            assert history.count('"role": "assistant"') == 2,history
            line('请再说一次我的名字。')
            answer=until('local·chat> ')
            assert '小明' in answer and '未完成' not in answer,answer
            line('/reset');until('local> ')
            line('');until('上下文编辑器')
            keys('\r');until('回车换行')
            keys('6加7等于几？\t\r')
            until('上下文编辑器')
            keys('\r');until('确认发送到')
            keys('\r')
            response = until('local·chat> ')
            assert '13' in response and '未完成' not in response,response
            baseline = [{'role':'system','content':'直接回答。'},{'role':'user','content':'6加7等于几？'}]
            line('/ctx set '+json.dumps(baseline,ensure_ascii=False));until('local·chat> ')
            line('/send');answer=until('local·chat> ')
            assert '13' in answer and '[Native KV]' in answer,answer
            line('/ctx json');until('原始 JSON')
            reformatted = json.dumps([dict(reversed(list(m.items()))) for m in baseline],indent=2)
            keys('\x01\x1b[200~'+reformatted+'\x1b[201~\t\r');until('全部消息相同')
            keys('\r');until('确认发送到');keys('\r')
            answer=until('local·chat> ')
            counts = re.search(r'保留 (\d+) token，本轮预填充 (\d+) token',answer)
            assert counts and int(counts[1]) > 0 and int(counts[2]) > 0 and '13' in answer,answer
        with terminal(env) as (until,line):
            out=until('local> ')
            assert '缓存命中' in out and '选择后端 >' not in out and '正在构建' not in out
            line('6加7等于几？');assert '13' in until('local> ')
            line('/restore start');until('local·chat> ')
            line('/send');assert '小明' in until('local·chat> ')
    print('PASS: native Agent first answer, edited role history, built-in editor send, follow-up, snapshot after restart and cache hit')


if __name__=='__main__':
    main()
