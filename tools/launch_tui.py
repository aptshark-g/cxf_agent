#!/usr/bin/env python3
"""Interactive launcher. Each window talks to a separate, resident C agentctl."""
import argparse
from collections import deque
from contextlib import ExitStack
import fcntl
import http.client
import json
import os
from pathlib import Path
import re
import queue
import selectors
import shlex
import signal
import subprocess
import sys
import tempfile
import threading
from time import monotonic

from file_ownership import Owner
from native_launcher import ROOT, native_binary
from launcher_context import WindowContext
from local_llama_server import local_server
from run_inference_gateway import MODEL, ROUTE, gateway_bridge
from ssh_service import ssh_service

LOCAL_SYSTEM = '你是一个对话助手。请用用户的语言直接回答问题。只有确实需要外部信息或文件时才使用工具。'
# Concrete call syntax for xLAM deployments that expose both of these tools.
XLAM_EDIT_TEST_SYSTEM = (
    '你是工具助手。按最后一条用户消息完成任务。改文件使用 fs_write_apply，'
    '例 [{"name":"fs_write_apply","arguments":{"args":"note.txt\\nGREEN"}}]。'
    '如果本轮只要求修改，收到 wrote 后答已修改。用户要求跑测试时，'
    '发 [{"name":"test_run","arguments":{"args":""}}]，args 为空字符串，无文件名。'
    '沿用先前的写入回执。收到 #test 后按退出状态作答。')
MAX_WINDOWS = 8
MAX_HISTORY = 128 * 1024
MAX_HISTORY_ENTRIES = 32
ERRORS = (ValueError, RuntimeError, OSError, subprocess.SubprocessError, http.client.HTTPException)


def ask(label, default=''):
    value = input(label + (f' [{default}]' if default else '') + ' > ').strip()
    return value or default


def path_input(label, default):
    return str(Path(ask(label, str(default))).expanduser().resolve())


def configure(profiles, old=None):
    print('1 本地 GGUF（Native）   2 已有本地服务   3 持钥网关   4 SSH 已有推理服务   5 本机 llama-server（GGUF）')
    choice = ask('选择后端')
    kind = {'1':'native', '2':'service', '3':'gateway', '4':'service', '5':'llama-server'}.get(choice)
    if not kind:
        raise ValueError('请选择 1 至 5')
    name = old or ask('窗口名称', {'native':'local','service':'service','gateway':'cloud','llama-server':'local-server'}[kind])
    if not re.fullmatch(r'[\w.-]{1,40}', name) or (not old and name in profiles):
        raise ValueError('窗口名称重复或无效')
    if not old and len(profiles) >= MAX_WINDOWS:
        raise ValueError('已达到 8 个配置上限，可用 /edit 名称 修改已有项')
    p = dict(kind=kind)
    before = profiles.get(name, {}) if old else {}
    if kind in ('native', 'llama-server'):
        dirs = os.getenv('CXF_MODEL_DIRS', str(ROOT/'local-model/models')).split(os.pathsep)
        models = sorted({f.resolve() for d in dirs if d for f in Path(d).expanduser().glob('*.gguf') if f.is_file()})
        for i, f in enumerate(models, 1):
            print(f'{i}  {f}')
        value = ask('GGUF 编号或路径（可把文件拖入终端）',
                    before.get('gguf' if kind == 'llama-server' else 'model') or os.getenv('CXF_LLAMA_MODEL') or ('1' if models else ''))
        if not value:
            raise ValueError('需要选择 GGUF 文件')
        if value.isdecimal() and 1 <= int(value) <= len(models):
            model = models[int(value)-1]
        else:
            # Finder can paste a shell-quoted path. Prefer a literal existing path.
            model = Path(value).expanduser()
            if not model.is_file():
                parts = shlex.split(value)
                if len(parts) == 1:
                    model = Path(parts[0]).expanduser()
        p['model'] = str(model.resolve())
        runtime = model.parent.parent/'runtime/llama-b10938'
        p['runtime'] = path_input('llama.cpp 运行库目录', before.get('runtime') or os.getenv('CXF_LLAMA_RUNTIME') or runtime)
        if kind == 'llama-server':
            p['gguf'] = p.pop('model')
            p['model'] = ask('本机服务模型 ID', before.get('model', name) if before.get('kind') == kind else name)
        else:
            p['sdk'] = path_input('b10938 源码目录', before.get('sdk') or os.getenv('CXF_LLAMA_SDK') or ROOT/'build/llama.cpp-b10938')
    elif kind == 'service':
        if choice == '4':
            p['ssh_host'] = ask('接收本窗口消息的 SSH 主机别名', before.get('ssh_host',''))
        label = '远端回环服务端口' if choice == '4' else '本机 OpenAI-compatible 服务端口'
        p['port'] = int(ask(label, str(before.get('port',8000))))
        p['model'] = ask('服务模型 ID', before.get('model','local-model'))
    else:
        print('网关窗口授权发送该窗口的任务文本。1 已有本机 bridge   2 本机持钥网关   3 本机模拟')
        mode = ask('网关方式', {'bridge':'1','key':'2','demo':'3'}.get(before.get('mode'),'1'))
        p['mode'] = {'1':'bridge','2':'key','3':'demo'}.get(mode)
        if p['mode'] == 'bridge':
            p['port'] = int(ask('本机 mTLS bridge 端口', str(before.get('port',17446))))
        elif p['mode'] == 'key':
            p['key_file'] = path_input('已有私有 key 文件路径', before.get('key_file',''))
        elif p['mode'] != 'demo':
            raise ValueError('网关方式无效')
    if 'port' in p and not 1 <= p['port'] <= 65535:
        raise ValueError('端口须为 1–65535')
    return name, p


def health(port, model, gateway, *, require_model=False):
    """Read-only probes; never send a completion, follow a redirect or contact the provider."""
    for route in (('/v1/models',) if require_model else ('/health', '/v1/models')):
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=4)
        try:
            conn.request('GET', route, headers={'Connection':'close'})
            response = conn.getresponse()
            status = response.status
            body = response.read(65537)
        except OSError as exc:
            raise RuntimeError(f'本机端口 {port} 无法访问（{exc}）。请启动服务或检查端口') from None
        finally:
            conn.close()
        if status == 200:
            try:
                data = json.loads(body)
            except (ValueError, UnicodeError):
                data = {}
            if gateway:
                if data != {'gateway':'ready','model':MODEL}:
                    raise ValueError('此端口未返回 cxf 持钥网关的健康回执')
                return
            if route == '/health':
                if isinstance(data, dict) and 'status' in data:
                    if data['status'] in ('ok', 'ready', 'healthy'):
                        return
                    raise ValueError(f'服务 /health 未就绪，状态 {str(data["status"])[:80]}')
                continue
            if isinstance(data, dict) and isinstance(data.get('data'), list):
                if any(isinstance(m,dict) and m.get('id') == model for m in data['data']):
                    return
            raise ValueError(f'服务已响应，模型列表未找到 {model}')
        if gateway or status not in (404, 405, 501):
            break
    raise ValueError(f'本机端口 {port} 的 {route} 返回 HTTP {status}，请检查后端和模型状态')


def backend_env():
    return {k:v for k,v in os.environ.items() if not k.startswith(('CXF_', 'DEEPSEEK_', 'OPENAI_', 'ANTHROPIC_'))}


def approve_recovered_summary(model,messages):
    from inference_gateway import json_bytes
    # Same cloud grant and C request validator as Worker.approve_summary, without a model connection.
    env=dict(backend_env(),CXF_LLM_MODEL=model,CXF_LLM_URL='http://127.0.0.1:1'+ROUTE)
    subprocess.run(['make','-s','build/agentctl'],cwd=ROOT,check=True,timeout=60)
    with tempfile.TemporaryDirectory(prefix='cxf-receipt-policy-') as wd:
        result=subprocess.run([ROOT/'build/agentctl','--check-summary-messages','--model-scope','cloud',
                               '--cloud-egress','workspace'],cwd=wd,env=env,input=json_bytes(messages),
                              capture_output=True,timeout=10,check=True)
    return json.loads(result.stdout)=={'allowed':True}


class Worker:
    def __init__(self, profile, root, local_args=(), *, ssh_workspace=False, node_grant=None):
        self.profile = profile
        self.stack = ExitStack()
        self.port = None
        self.tunnel = None
        self.server = None
        self.last_prefill = None
        self.review_window = None
        self.nodes = None
        self.io_lock = threading.RLock()
        self.final_thread = None
        self.final_stop = threading.Event()
        self.final_queue = queue.Queue()
        self.gateway = profile['kind'] == 'gateway'
        self.model = MODEL if self.gateway else profile['model']
        # No credentials inherited by a new backend. Only the owned gateway reads its key file.
        env = backend_env()
        try:
            owner = self.stack.enter_context(Owner("window"))
            wd = self.stack.enter_context(owner.temporary_directory(prefix='cxf-window-'))
            if profile['kind'] == 'native':
                binary = native_binary(profile['sdk'], profile['runtime'], self.model, owner=owner)
                args = ['--llama-model', self.model, '--llama-backend', profile['runtime']]
                if 'CXF_LLAMA_LOAD_MODE' in os.environ:
                    args.extend(['--llama-load-mode', os.environ['CXF_LLAMA_LOAD_MODE']])
                env.update(CXF_MODEL_DIRS=str(Path(self.model).parent), CXF_LLAMA_RUNTIME=profile['runtime'],
                           CXF_LLM_SYSTEM=os.getenv('CXF_LLM_SYSTEM') or
                           LOCAL_SYSTEM)
            else:
                binary = ROOT/'build/agentctl'
                subprocess.run(['make','-s','build/agentctl'], cwd=ROOT, check=True)
                if profile['kind'] == 'llama-server':
                    self.server, self.port = self.stack.enter_context(local_server(profile, env, wd))
                    for field in ('gguf', 'runtime'):
                        owner.record('ref', Path(profile[field]).resolve(strict=True))
                    env['CXF_LLM_SYSTEM'] = os.getenv('CXF_LLM_SYSTEM') or LOCAL_SYSTEM
                elif self.gateway and profile['mode'] != 'bridge':
                    key = Path(profile['key_file']) if profile['mode'] == 'key' else None
                    _, self.port = self.stack.enter_context(gateway_bridge(key is None, key, env))
                elif profile['kind'] == 'service' and 'ssh_host' in profile:
                    self.ssh_env = env.copy()
                    self.ssh_lifetime = self.stack.enter_context(ExitStack())
                    self.tunnel, self.port = self.ssh_lifetime.enter_context(
                        ssh_service(profile['ssh_host'], profile['port'], env))
                else:
                    self.port = profile['port']
                self.check()
                env.update(CXF_LLM_URL=f'http://127.0.0.1:{self.port}{ROUTE}', CXF_LLM_MODEL=self.model)
                if self.gateway or self.tunnel is not None:
                    args = ['--model-scope','cloud','--cloud-egress',
                            'workspace' if self.tunnel is not None and ssh_workspace else 'task']
                else:
                    args = ['--model-scope','local']
            if not self.gateway and (self.tunnel is None or ssh_workspace):
                args.extend(local_args)
                if ssh_workspace and os.getenv('CXF_LLM_SYSTEM'):
                    env['CXF_LLM_SYSTEM'] = os.environ['CXF_LLM_SYSTEM']
                if local_args and not os.getenv('CXF_LLM_SYSTEM'):
                    env.pop('CXF_LLM_SYSTEM',None)  # Use agentctl's mounted tool instructions by default.
                    if (profile['kind']=='llama-server' and Path(profile['gguf']).name.casefold().startswith('xlam-2-')
                            and '--write' in local_args and '--test-command' in local_args):
                        env['CXF_LLM_SYSTEM']=XLAM_EDIT_TEST_SYSTEM
            entry_args = ['--agent-history','--root',str(root)]
            if node_grant:
                from node_window import ANALYSIS_SYSTEM, NodeWindow
                from inference_gateway import json_bytes
                name, spec, analyst = node_grant
                analysis_lifetime = self.stack.enter_context(ExitStack())
                analysis_worker = None
                def analyze(content):
                    nonlocal analysis_worker
                    if analysis_worker is None:
                        analysis_worker = Worker(analyst, wd)
                        analysis_lifetime.callback(analysis_worker.close)
                    return analysis_worker.chat(json_bytes([
                        {'role':'system','content':ANALYSIS_SYSTEM},
                        {'role':'user','content':content}]))
                self.nodes = NodeWindow(spec, profile, analyze, analyst, primary_ready=self.primary_ready,
                                        approve=self.approve_summary,window=name,
                                        checkpoint_socket=(self.checkpoint_socket if
                                            spec.get('windows_checkpoint_reuse') is True else None))
                self.stack.callback(self.nodes.close)
                entry_args = ['--node-worker-socket',self.nodes.socket]
                args = ['--model-scope','cloud','--cloud-egress','workspace','--rounds','8']
            env.update(owner.child_env())
            self.ready, write_fd = os.pipe()
            self.stack.callback(os.close, self.ready)
            try:
                self.process = subprocess.Popen([str(binary),'--repl',*entry_args,
                    '--repl-notify-fd',str(write_fd),*args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, cwd=wd, env=env, pass_fds=(write_fd, owner.fd))
            finally:
                os.close(write_fd)
            self.stack.callback(self.stop)
            for stream in (self.process.stdout, self.process.stderr):
                os.set_blocking(stream.fileno(), False)
            self.receive(120)
        except BaseException:
            self.stack.close()
            raise

    def checkpoint_socket(self):
        master=self.tunnel
        if master is None or master.poll() is not None:
            raise ConnectionError('窗口 SSH 主连接已关闭')
        return master.cxf_control_socket

    def check(self):
        if self.port is not None:
            self.check_tunnel()
            health(self.port, self.model, self.gateway, require_model=self.tunnel is not None or self.server is not None)

    def check_tunnel(self):
        if self.server is not None and self.server.poll() is not None:
            raise RuntimeError('llama-server 已退出，请重新选择此窗口')
        if self.tunnel is not None and self.tunnel.poll() is not None:
            raise RuntimeError('SSH 转发已断开，请重新选择此窗口')

    def alive(self):
        return all(proc is None or proc.poll() is None for proc in (self.process, self.tunnel, self.server))

    def receive(self, timeout, *, chat=False):
        outputs = {self.process.stdout.fileno():bytearray(), self.process.stderr.fileno():bytearray()}

        def drain(fd):
            try:
                chunk = os.read(fd, 65536)
            except BlockingIOError:
                return False
            if chunk:
                outputs[fd].extend(chunk)
                del outputs[fd][:-MAX_HISTORY]
            return bool(chunk)

        deadline = monotonic() + timeout
        with selectors.DefaultSelector() as watch:
            for fd in (*outputs, self.ready):
                watch.register(fd, selectors.EVENT_READ)
            while True:
                events = watch.select(max(0, deadline-monotonic()))
                if not events:
                    raise TimeoutError('等待后端超时')
                for key, _ in events:
                    if key.fd in outputs:
                        if not drain(key.fd):
                            watch.unregister(key.fd)
                        continue
                    ready = os.read(self.ready, 1)
                    for fd in outputs:
                        while drain(fd):
                            pass
                    answer, diagnostics = (display(v) for v in outputs.values())
                    if ready != b'R':
                        raise RuntimeError('后端已退出。'+diagnostics[-1200:])
                    if chat:
                        return json.loads(outputs[self.process.stdout.fileno()])
                    status = [line for line in diagnostics.splitlines()
                              if line.startswith(('agentctl:', '[task]', '[llm]', '[policy]', '[context]'))]
                    return '\n'.join(s for s in (answer,*status) if s)

    def send(self, line):
        with self.io_lock:
            self.check_tunnel()
            self.process.stdin.write((line+'\n').encode())
            self.process.stdin.flush()
            return self.receive(300)

    def chat(self, payload):
        with self.io_lock:
            self.check_tunnel()
            self.process.stdin.write(b'/chat-json '+payload+b'\n')
            self.process.stdin.flush()
            result = self.receive(300, chat=True)
        if 'error' in result:
            raise ValueError(f"{result['error']}（rc {result.get('code', '—')}，HTTP {result.get('status', 0)}）")
        self.last_prefill = result.get('prefill')
        return result['reply']

    def primary_ready(self):
        # Called by the node socket thread while the C dispatch holds io_lock.
        try:
            self.check()
            return True
        except ERRORS:
            return False

    def approve_summary(self,messages):
        from inference_gateway import json_bytes
        with self.io_lock:
            self.process.stdin.write(b'/check-chat-json '+json_bytes(messages)+b'\n')
            self.process.stdin.flush()
            return self.receive(10,chat=True)=={'allowed':True}

    def resume_final(self, op):
        def ready():
            if self.tunnel.poll() is not None:
                self.ssh_lifetime.close()
                try:
                    self.tunnel, _ = self.ssh_lifetime.enter_context(ssh_service(
                        self.profile['ssh_host'], self.profile['port'], self.ssh_env, local_port=self.port))
                except ERRORS:
                    return False
            return self.primary_ready() and not self.final_stop.is_set()

        with self.io_lock:
            return self.nodes.resume_final(op,ready,self.chat)

    def watch_final(self, op, notify):
        self.final_queue.put((op,notify))
        if self.final_thread is not None:
            return

        def watch():
            while not self.final_stop.is_set():
                item = self.final_queue.get()
                if item is None:
                    return
                analysis_op, report = item
                reported_unavailable = False
                while not self.final_stop.is_set():
                    try:
                        row = self.resume_final(analysis_op)
                        if row['status']!='waiting' and row.get('peer_lookup')!='unavailable':
                            report(row)
                            break
                        if row.get('peer_lookup')=='unavailable' and not reported_unavailable:
                            report(row)
                            reported_unavailable=True
                    except Exception as exc:
                        print(f'汇总暂停：{exc}。请按原 ID 查账：{analysis_op}',flush=True)
                        break
                    self.final_stop.wait(5 if reported_unavailable else 1)

        self.final_thread = threading.Thread(target=watch,daemon=True)
        self.final_thread.start()

    def stop(self):
        proc = self.process
        proc.stdin.close()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        finally:
            proc.stdout.close()
            proc.stderr.close()

    def close(self):
        self.final_stop.set()
        if self.final_thread is not None:
            self.final_queue.put(None)
            self.final_thread.join()
        self.stack.close()


def display(data):
    return ''.join(c for c in data.decode('utf-8','replace') if c.isprintable() or c in '\n\t').rstrip()


class Launcher:
    def __init__(self, folder, local_args=(), *, ssh_workspace=None, node_tools=None):
        self.local_args = local_args
        self.folder = folder
        self.file = folder/'windows.json'
        self.profiles = {}
        self.default = ''
        self.current = ''
        self.workers = {}
        self.history = {}
        self.history_lock = threading.Lock()
        self.recovery_stop = threading.Event()
        self.recovery_thread = None
        self.contexts = {}
        self.root = Path(os.getenv('CXF_ROOT', ROOT)).resolve()
        if self.file.exists():
            self.profiles, self.default = self.load()
        self.node_grant = None
        if node_tools:
            if ssh_workspace or local_args:
                raise ValueError('节点工具窗口须使用独立授权')
            name, spec = node_tools
            profile = self.profiles.get(name,{})
            if profile.get('kind')!='service' or not profile.get('ssh_host'):
                raise ValueError('节点工具需要已保存的 SSH 模型窗口')
            config = json.loads(Path(spec).read_text())
            analyst = self.profiles.get(config['analyzer'],{})
            if analyst.get('kind')!='native':
                raise ValueError('分析窗口须为本机 Native 模型')
            self.node_grant = (name,dict(profile),config,dict(analyst))
        self.ssh_grant = None
        if ssh_workspace:
            name, directory = ssh_workspace
            profile = self.profiles.get(name, {})
            if profile.get('kind') != 'service' or not profile.get('ssh_host'):
                raise ValueError('SSH 工作区需要一个已保存的 SSH 服务窗口')
            directory = Path(directory).expanduser().resolve(strict=True)
            if not directory.is_dir():
                raise ValueError('SSH 工作区必须是目录')
            if '--write' in local_args:
                writable = Path(local_args[local_args.index('--write')+1]).resolve(strict=True)
                if not writable.is_relative_to(directory):
                    raise ValueError('SSH 窗口的写目录必须位于获准工作区内')
            self.ssh_grant = (name, dict(profile), directory)

    def load(self):
        data = json.loads(self.file.read_text())
        profiles, default = data['profiles'], data['default']
        if not isinstance(profiles,dict) or default not in profiles or len(profiles)>MAX_WINDOWS:
            raise ValueError('窗口配置损坏')
        return profiles, default

    def save(self, name, profile, select):
        # Merge other launchers' independently saved choices under a short file lock.
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        with (self.folder/'lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            profiles, default = self.load() if self.file.exists() else ({}, '')
            if len(profiles) >= MAX_WINDOWS and name not in profiles:
                raise ValueError('已达到 8 个窗口上限')
            if profiles.get(name) not in (self.profiles.get(name), profile):
                raise ValueError('另一启动器已修改同名窗口，请重开以读取最新配置')
            next_default = name if select or not default else default
            if profiles.get(name) == profile and next_default == default:
                self.profiles, self.default = profiles, default
                return
            profiles[name] = profile
            default = next_default
            with tempfile.NamedTemporaryFile(mode='w', dir=self.folder, delete=False) as tmp:
                json.dump(dict(default=default, profiles=profiles),tmp,ensure_ascii=False,indent=2)
                tmp.write('\n')
            os.replace(tmp.name,self.file)
            self.profiles, self.default = profiles, default

    def open(self, name, profile, select):
        existing = self.workers.get(name)
        previous = existing.profile if existing else self.profiles.get(name)
        changed = previous != profile
        node_window = self.node_grant and self.node_grant[:2] == (name, profile)
        if existing and not changed and existing.alive():
            existing.check()
            worker = existing
        elif select and node_window and (Path(self.node_grant[2]['state'])/'node-receipts.sqlite3').is_file():
            worker = None  # The saved ledger can be opened before connecting the backend.
        else:
            print(f'正在准备 {name} …',flush=True)
            if node_window:
                worker = Worker(profile,self.root,node_grant=(name,*self.node_grant[2:]))
            elif self.ssh_grant and self.ssh_grant[:2] == (name, profile):
                worker = Worker(profile,self.ssh_grant[2],self.local_args,ssh_workspace=True)
            else:
                worker = Worker(profile,self.root,() if self.ssh_grant else self.local_args)
        try:
            self.save(name,profile,select and not self.node_grant)
        except BaseException:
            if worker and worker != existing:
                worker.close()
            raise
        if existing and existing != worker:
            existing.close()
        if worker:
            self.workers[name] = worker
        else:
            self.workers.pop(name,None)
        if changed:
            if self.node_grant and self.node_grant[0]==name:
                self.stop_recovery()
            self.history.pop(name,None)
        if changed or name not in self.contexts:
            self.contexts[name] = WindowContext(self.folder,name,profile)
        if select:
            self.current = name
            self.show(name)
            if worker is None:
                print('已打开本机回执窗口 · /receipts 汇总操作ID 查账 · 推理后端按需连接')
                self.restore_summaries(name,profile,self.node_grant[2])
            elif getattr(worker,'nodes',None):
                print('Windows 文件 → Mac 分析 · /receipts [任务或操作 ID] 查账 · /resume-final 分析ID 恢复最终答复')
            if worker and worker.gateway:
                print('mTLS 网关已连接。上游状态随实际请求确认。')
        else:
            print(f'{name} 已预加载，当前窗口 {self.current or "未选择"}')

    def restore_summaries(self,name,profile,cfg):
        from node_window import local_window_finals, reconcile_window_summary
        for row in local_window_finals(cfg,profile,name,MAX_HISTORY_ENTRIES):
            self.show_final(name,row,only_if_new=True)
        if self.recovery_thread and self.recovery_thread.is_alive():
            return
        pending=local_window_finals(cfg,profile,name,MAX_HISTORY_ENTRIES,status='unknown')
        pending_ops=[]
        for row in pending:
            if row.get('peer_lookup')=='unknown':
                print(f"[{name} 汇总回执] {row['op']} unknown · Windows 已回过未知，可用 /receipts {row['op']} 手动查账",flush=True)
            else:
                pending_ops.append(row['op'])
                print(f"[{name} 汇总回执] {row['op']} unknown · 等待自动查账",flush=True)
        if not pending_ops:
            return

        def watch():
            remaining=pending_ops
            delay=1
            while remaining and not self.recovery_stop.wait(delay):
                retry=[]
                for op in remaining:
                    if self.recovery_stop.is_set():
                        return
                    try:
                        row=reconcile_window_summary(cfg,profile,name,op,
                            lambda messages: approve_recovered_summary(profile['model'],messages))
                        if self.recovery_stop.is_set():
                            return
                        if row['status']=='confirmed':
                            self.show_final(name,row,only_if_new=True)
                        elif row.get('peer_lookup')=='unavailable':
                            retry.append(op)
                        elif self.current==name:
                            print(f"[{name} 汇总回执] {op} unknown · 本轮查账未取得确认",flush=True)
                    except ERRORS as exc:
                        if not self.recovery_stop.is_set() and self.current==name:
                            print(f"[{name} 汇总回执] {op} unknown · {exc}",flush=True)
                remaining=retry
                delay=min(delay*2,30)
        self.recovery_stop.clear()
        self.recovery_thread=threading.Thread(target=watch,daemon=True)
        self.recovery_thread.start()

    def stop_recovery(self):
        self.recovery_stop.set()
        if self.recovery_thread:
            self.recovery_thread.join()
            self.recovery_thread=None

    def current_worker(self):
        if not self.current:
            raise ValueError('请选择后端窗口')
        if self.current not in self.workers:
            self.open(self.current,self.profiles[self.current],False)
        return self.workers[self.current]

    def receipts(self,arg):
        worker=self.workers.get(self.current)
        if worker is None and self.node_grant and self.node_grant[:2]==(self.current,self.profiles.get(self.current)):
            from node_window import local_summary, reconcile_window_summary
            row=local_summary(self.node_grant[2],self.node_grant[1],arg)
            if row and row['status']=='confirmed':
                return [row]
            if row and self.node_grant[2].get('windows_summary'):
                name,profile,cfg=self.node_grant[:3]
                result=reconcile_window_summary(cfg,profile,name,arg,
                    lambda messages: approve_recovered_summary(profile['model'],messages),allow_legacy=True)
                if result is not None:
                    return [result]
            try:
                worker=self.current_worker()
            except ERRORS:
                if row and row['status']=='unknown':
                    return [dict(row,peer_lookup='unavailable')]
                raise
        if not worker or not worker.nodes:
            raise ValueError('请先进入获得节点工具授权的窗口')
        return worker.nodes.history(arg or None)

    def show(self, name):
        if name not in self.profiles:
            raise ValueError('窗口不存在，输入 /windows 查看')
        worker = self.workers.get(name)
        profile = worker.profile if worker else self.profiles[name]
        label = ('模拟网关' if profile.get('mode') == 'demo' else MODEL) if profile['kind'] == 'gateway' else Path(profile['model']).name
        print(f'── {name} · {profile["kind"]} · {label} ──')
        if name in self.contexts and self.contexts[name].active:
            print(f'连续对话 · {len(self.contexts[name].messages)} 条上下文消息')
        with self.history_lock:
            blocks = list(self.history.get(name,()))
        for block in blocks:
            print(block)

    def remember(self,name,text,*,once=False):
        with self.history_lock:
            items = self.history.setdefault(name,deque(maxlen=MAX_HISTORY_ENTRIES))
            entry = text.encode()[-MAX_HISTORY:].decode('utf-8',errors='ignore')
            if once and entry in items:
                return False
            items.append(entry)
            while len(items)>1 and sum(len(i.encode()) for i in items)>MAX_HISTORY:
                items.popleft()
            return True

    def show_final(self,name,row,*,only_if_new=False):
        if row['status']=='confirmed':
            output = f"[{name} 最终答复] {display(row['answer'].encode())}\n[汇总回执] {row['op']} confirmed"
        else:
            output = f"[{name} 汇总回执] {row['op']} {row['status']}"
        added = self.remember(name,output,once=True)
        if self.current==name and (added or not only_if_new):
            print(output,flush=True)

    def list(self):
        for name, profile in self.profiles.items():
            worker = self.workers.get(name)
            state = '已加载' if worker and worker.alive() else '未加载'
            print(f'{"*" if self.current == name else " "} {name} · {profile["kind"]} · {state}')

    @staticmethod
    def help():
        print('空行按回车打开上下文编辑器，方向键选择，回车确定。\n'
              'cxf 后端窗口   /new 新建并进入   /preload [名称] 预加载   /use 名称 切换   /windows 列表\n'
              '/history [名称] 回看   /edit 名称 重新配置   /close [名称] 卸载   /quit 退出\n'
              '同窗 Agent 续用工具回执。/chat 连续对话   /agent 工具任务   /prompt 提示词\n'
              '/ctx 预览   /ctx edit 消息菜单   /ctx json 原始 JSON   /send 发送草稿   /reset 恢复初始\n'
              '/review 本机窗口 [题目] 双机流式审查   /review-replay 原ID [token上限] 回放   /review-id 原ID 查账\n'
              '/review-view 原ID [版本] 查看本机收到的正文和实际送入的提示词\n'
              '/snapshot [名称] 列出或保存快照   /restore 名称 恢复快照')

    def run(self):
        try:
            self.run_window()
        finally:
            self.stop_recovery()

    def run_window(self):
        print('直接输入可提交 Agent 任务。空行按回车可写消息、改提示词或恢复快照。\n'
              '/windows 查看窗口   /help 全部命令   /quit 退出')
        try:
            if self.node_grant:
                name,profile,cfg,_ = self.node_grant
                self.open(name,profile,True)
            elif self.default:
                self.open(self.default,self.profiles[self.default],True)
            else:
                name, p = configure(self.profiles)
                self.open(name,p,True)
        except ERRORS as exc:
            print(f'启动未就绪：{exc}。用 /new 新建或 /edit 名称 修复。')
        while True:
            label = self.current or '选择后端'
            if self.current and self.contexts[self.current].active:
                label += '·chat'
            typed = input(f'{label}> ')
            line = typed.strip()
            if typed == '' and self.current and sys.stdin.isatty() and sys.stdout.isatty():
                line = '/ctx edit'
            if not line:
                continue
            cmd, _, arg = line.partition(' ')
            arg = arg.strip()
            try:
                if cmd == '/quit':
                    return
                if cmd == '/help':
                    self.help()
                    if self.current in self.workers:
                        print(self.workers[self.current].send('/help'))
                elif cmd == '/windows':
                    self.list()
                elif cmd=='/review-view':
                    from inspect_lan_review import window_view
                    op,_,version=arg.partition(' ')
                    view=window_view(self.folder/'reviews'/self.current,op,int(version) if version else None)
                    print(json.dumps(view,ensure_ascii=False,indent=2))
                elif cmd in ('/review','/review-replay','/review-id'):
                    from window_review import ReviewWindow
                    worker=self.current_worker()
                    if not worker:
                        raise ValueError('请先进入 Windows 模型窗口')
                    session=worker.review_window
                    if cmd=='/review':
                        name,_,prompt=arg.partition(' ')
                        analyst=self.profiles.get(name,{})
                        if session and session.profile!=analyst:
                            raise ValueError('切换审查模型前请关闭并重开当前窗口')
                        if not session:
                            session=ReviewWindow(worker.stack,self.folder/'reviews'/self.current,
                                                 worker.profile,analyst)
                            worker.review_window=session
                        params=dict(prompt=prompt)
                    elif not session:
                        raise ValueError('请先在当前窗口建立审查会话')
                    elif cmd=='/review-id':
                        print(json.dumps(session.lookup(arg),ensure_ascii=False))
                        continue
                    else:
                        original,_,limit=arg.partition(' ')
                        params=dict(parent=original,budget=int(limit) if limit else 32)
                    row=session.ask(**params,token=lambda piece: print(piece,end='',flush=True))
                    print(f"\n[审查] {row['op']} · {row['versions']} 版 · 首 token {row['first_ms']:.0f} ms · 完成 {row['task_ms']:.0f} ms")
                    self.remember(self.current,line+'\n'+row['answer']+'\n'+row['op'])
                elif cmd == '/receipts':
                    rows = self.receipts(arg)
                    print(json.dumps(rows,ensure_ascii=False,indent=2))
                    if (len(rows)==1 and rows[0]['op']==arg and rows[0]['action']=='summary'
                            and rows[0]['status']=='confirmed'):
                        self.show_final(self.current,rows[0],only_if_new=True)
                elif cmd == '/resume-final':
                    worker = self.current_worker()
                    if not worker or not worker.nodes:
                        raise ValueError('请进入原节点工具窗口')
                    self.show_final(self.current,worker.resume_final(arg))
                elif cmd == '/history':
                    self.show(arg or self.current)
                elif cmd == '/new' or (cmd == '/preload' and not arg):
                    name, p = configure(self.profiles)
                    self.open(name,p,cmd == '/new' or not self.current)
                elif cmd in ('/use','/preload','/edit'):
                    if arg not in self.profiles:
                        raise ValueError('窗口不存在，输入 /windows 查看')
                    p = configure(self.profiles,arg)[1] if cmd=='/edit' else self.profiles[arg]
                    self.open(arg,p,cmd != '/preload')
                elif cmd == '/close':
                    name = arg or self.current
                    recovering=self.node_grant and name==self.node_grant[0] and self.recovery_thread
                    if name not in self.workers and name!=self.current and not recovering:
                        raise ValueError('该窗口未加载')
                    if recovering:
                        self.stop_recovery()
                    worker = self.workers.pop(name,None)
                    if worker:
                        worker.close()
                    if self.current == name:
                        self.current = ''
                elif not self.current:
                    print('选择 /new 或 /use 名称')
                else:
                    context = self.contexts[self.current]
                    if cmd == '/context' and context.active:
                        cmd = '/ctx'
                    if cmd == '/ctx' and arg in ('edit','json'):
                        try:
                            from context_editor import open_editor
                        except ImportError as exc:
                            if exc.name not in ('curses','_curses'):
                                raise
                            raise ValueError('当前 Python 缺少 curses；可用 /ctx external 打开外部编辑器') from None
                        result = open_editor(context,f'{self.current} · {self.profiles[self.current]["kind"]}',raw=arg=='json')
                        if result is None:
                            continue
                        action,messages = result
                        if action == 'reset':
                            cmd,arg = '/reset',''
                        else:
                            context.replace(messages)
                            if action == 'save':
                                print('已保存到当前对话草稿')
                                continue
                            cmd,arg,line = '/send','',messages[-1]['content']
                    if cmd in ('/chat','/agent','/reset'):
                        if arg:
                            raise ValueError(f'{cmd} 不接受参数')
                        if cmd == '/reset':
                            self.current_worker().send('/reset')
                            self.contexts[self.current] = WindowContext(self.folder,self.current,self.profiles[self.current])
                            self.history.pop(self.current,None)
                            print('已恢复当前窗口的初始 Agent 模式')
                        else:
                            context.active = cmd == '/chat'
                            print('连续对话已开启，/ctx 可查看完整消息' if context.active else '已切回当前窗口的 Agent 工具会话')
                        continue
                    if cmd in ('/ctx','/prompt','/snapshot','/restore'):
                        context.command(cmd,arg)
                        continue
                    if cmd == '/send' and (arg or not context.active):
                        raise ValueError('在对话模式输入 /send 发送已编辑的草稿')
                    if cmd in ('/chat-json','/check-chat-json'):
                        raise ValueError('用 /ctx set 编辑，然后 /send')
                    if arg and cmd in ('/runtime', '/model'):
                        raise ValueError('用 /new、/edit 或 /use 管理窗口后端')
                    chat = context.active and (cmd == '/send' or not cmd.startswith('/'))
                    if not chat and (len(line.encode())>2048 or '\x00' in line):
                        raise ValueError('输入最多 2048 字节，不能含 NUL')
                    w = self.current_worker()
                    deferred = []
                    try:
                        if chat:
                            reply = context.submit(w,None if cmd == '/send' else typed)
                            output = display(reply.encode())
                        else:
                            if w.nodes and not cmd.startswith('/'):
                                w.nodes.last_task = None
                            output = w.send(line)
                            if w.nodes and not cmd.startswith('/'):
                                task = w.nodes.last_task
                                rows = w.nodes.book.history(task) if task else []
                                deferred = [r['op'] for r in rows if r.get('final_dispatch')=='not_sent']
                                states = ' · '.join(r['node']+'/'+r['action']+' '+r['status'] for r in rows)
                                output += '\n[节点回执] '+(task+'  '+states if task else '本轮未收到节点操作')
                                for op in deferred:
                                    output += '\n[待汇总] 分析 '+op
                    except (OSError, RuntimeError) as exc:
                        self.workers.pop(self.current).close()
                        self.current = ''
                        raise RuntimeError(f'{exc}。任务状态需核实，未重发') from None
                    print(output)
                    if chat and w.last_prefill is not None:
                        counts = w.last_prefill
                        print(f'[Native KV] 保留 {counts["retained"]} token，本轮预填充 {counts["evaluated"]} token')
                    if chat or not cmd.startswith('/'):
                        self.remember(self.current,'› '+line+'\n'+output)
                    for op in deferred:
                        if w.nodes.peer:
                            # Finish an online turn before the next command (including /quit).
                            # Once claimed, resume_final can only read the original receipt.
                            row = w.resume_final(op)
                            if row['status']!='waiting' and row.get('peer_lookup')!='unavailable':
                                self.show_final(self.current,row)
                                continue
                        w.watch_final(op,lambda row,name=self.current: self.show_final(name,row))
            except ERRORS as exc:
                print(f'未完成：{exc}')


def main():
    os.umask(0o077)
    folder = Path(os.getenv('CXF_LAUNCH_STATE', ROOT/'.cxf-launcher'))
    parser = argparse.ArgumentParser(description='本机窗口的工作区授权')
    parser.add_argument('--write', metavar='DIR', help='允许本机窗口编辑指定目录')
    parser.add_argument('--test-command', metavar='COMMAND', help='本机窗口可执行的固定测试命令')
    parser.add_argument('--ssh-workspace', nargs=2, metavar=('WINDOW','DIR'),
                        help='允许指定 SSH 推理窗口接收该目录的授权工具回执，仅本次启动有效')
    parser.add_argument('--node-tools',nargs=2,metavar=('WINDOW','CONFIG'),
                        help='指定一个 SSH 窗口使用 Windows 文件与 Mac 分析工具')
    opts = parser.parse_args()
    local_args = []
    if opts.write:
        local_args.extend(['--write', str(Path(opts.write).resolve())])
    if opts.test_command:
        local_args.extend(['--test-command', opts.test_command])
    try:
        app = Launcher(folder,local_args,ssh_workspace=opts.ssh_workspace,node_tools=opts.node_tools)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    def interrupt(*_):
        raise KeyboardInterrupt
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig,interrupt)
    try:
        app.run()
    except (EOFError,KeyboardInterrupt):
        pass
    finally:
        for worker in app.workers.values():
            worker.close()


if __name__ == '__main__':
    try:
        main()
    except (KeyError, TypeError) + ERRORS as error:
        sys.exit(f'cxf 启动失败：{error}')
