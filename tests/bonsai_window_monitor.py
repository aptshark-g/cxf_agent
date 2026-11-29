"""Windows half of the real win-27b acceptance. The controller owns this process over SSH."""
import ctypes
from contextlib import contextmanager, nullcontext
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time

import psutil

from check_bonsai_residency import deployment, request, require_idle, sample


@contextmanager
def gpu_counter():
    nvml = ctypes.WinDLL('nvml.dll')
    def check(code):
        if code:
            raise RuntimeError('NVML error %d' % code)
    check(nvml.nvmlInit_v2())
    try:
        handle = ctypes.c_void_p()
        check(nvml.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(handle)))
        class Memory(ctypes.Structure):
            _fields_ = [(k, ctypes.c_ulonglong) for k in ('total','free','used')]
        def used():
            info = Memory()
            check(nvml.nvmlDeviceGetMemoryInfo(handle, ctypes.byref(info)))
            return info.used
        yield used
    finally:
        nvml.nvmlShutdown()


@contextmanager
def observed_api(port, wire):
    """Keep full public tool calls and receipts from the synthetic fixture; omit headers/reasoning."""
    class Handler(BaseHTTPRequestHandler):
        def relay(self):
            if self.path not in ('/v1/models','/health','/v1/chat/completions'):
                self.send_error(404)
                return
            n = int(self.headers.get('Content-Length',0))
            if n < 0 or n > 65536:
                self.send_error(413)
                return
            body = self.rfile.read(n) if n else None
            conn = http.client.HTTPConnection('127.0.0.1',port,timeout=90)
            try:
                conn.request(self.command,self.path,body,{'Content-Type':'application/json'})
                response = conn.getresponse()
                data = response.read()
                if body:
                    req = json.loads(body)
                    try:
                        parsed = json.loads(data)
                    except ValueError:
                        parsed = {}
                    msg = (parsed.get('choices') or [{}])[0].get('message') or {}
                    wire.append(dict(model=req.get('model'),messages=req.get('messages',[]),
                                     tools=[t['function']['name'] for t in req.get('tools',[])],
                                     status=response.status,reply=msg.get('content'),calls=msg.get('tool_calls'),
                                     error=parsed.get('error')))
                self.send_response(response.status)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            finally:
                conn.close()
        do_GET = do_POST = relay
        def log_message(self,*args):
            pass
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def emit(data):
    print(json.dumps(data,ensure_ascii=True),flush=True)


def monitor(root,port,host_kv_mib=1024,split_gpu=False,host_state_slots=None,inspect_weights=False):
    from bonsai_gpu_probe import gpu_probes, system_qpc_ns
    image,weight,options=deployment(Path(root).expanduser(),port,host_kv_mib,host_state_slots)
    if inspect_weights and (not split_gpu or host_state_slots!=0 or host_kv_mib!=0):
        raise ValueError('weight inspection requires a dedicated zero-slot, zero-host-KV run')
    require_idle(image,port)
    wire, rows = [], []
    commands=queue.Queue()
    def read_commands():
        for line in sys.stdin:
            commands.put(line.strip())
        commands.put('stop')
    with gpu_counter() as gpu, tempfile.TemporaryDirectory() as scratch, tempfile.TemporaryFile() as log:
        before=gpu()
        with (gpu_probes(scratch,gpu,before) if split_gpu else nullcontext({})) as samplers:
            armed=gpu() if split_gpu else before
            if split_gpu and armed>before+16*2**20:
                raise RuntimeError("unexpected GPU allocation by sampling processes")
            now=system_qpc_ns() if split_gpu else time.perf_counter_ns
            start=time.monotonic()
            start_ns=now()
            proc=subprocess.Popen([str(image),str(weight),*options,'--device-profile-path',str(Path(scratch)/'profile.json')],
                                  cwd=image.parent,stdin=subprocess.DEVNULL,stdout=log,stderr=log)
            stop=threading.Event()
            phase='load'
            errors=[]
            def collect():
                try:
                    p=psutil.Process(proc.pid)
                    while not stop.is_set():
                        tag=phase
                        t=time.monotonic()
                        mem=p.memory_info()
                        rows.append([round((t-start)*1000),tag,mem.rss,mem.private,None if split_gpu else gpu(),mem.peak_wset])
                        stop.wait(.05)
                except Exception as exc:
                    errors.append(str(exc))
            sampler=threading.Thread(target=collect,daemon=True)
            sampler.start()
            try:
                while time.monotonic()-start < 120:
                    if proc.poll() is not None:
                        log.seek(0)
                        raise RuntimeError('NInfer exited during load: '+log.read()[-1500:].decode(errors='replace'))
                    try:
                        if any(m['id']=='bonsai2-27b' for m in request(port,'models')['data']): break
                    except OSError:
                        pass
                    time.sleep(.08)
                else:
                    raise TimeoutError('NInfer readiness')
                ready_ns=now()
                phase='ready'
                p=psutil.Process(proc.pid)
                ready=sample(p,weight,image)
                with observed_api(port,wire) as observed_port:
                    threading.Thread(target=read_commands,daemon=True).start()
                    emit(dict(ready=True,observer_port=observed_port))
                    while True:
                        cmd=commands.get(timeout=240)
                        if cmd=='stop': break
                        if cmd not in ('ready','turn1','switch','turn2','after'): raise ValueError('invalid phase')
                        phase=cmd
                        emit(dict(phase=phase))
                after=sample(p,weight,image)
                peak_ws=p.memory_info().peak_wset
                actual=p.cmdline()
                if actual[actual.index('--host-kv-mib')+1]!=str(host_kv_mib):
                    raise RuntimeError('unexpected engine host KV argument')
                if host_state_slots is not None and actual[actual.index('--host-state-slots')+1]!=str(host_state_slots):
                    raise RuntimeError('unexpected engine host state count')
                if inspect_weights:
                    from bonsai_weight_residency import audit_owned_weights
                    if len(wire)!=5 or phase!='after':
                        raise RuntimeError('post-test inspection requires a complete E98 fixture')
                    inspection=audit_owned_weights(proc,weight)
            finally:
                stop.set()
                sampler.join()
                if proc.poll() is None: proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
            if errors: raise RuntimeError(errors)
        extra={}
        if split_gpu:
            import re
            log.seek(0)
            diagnostics=[s[:500] for s in log.read().decode(errors='replace').splitlines()
                         if re.search(r'context cache \||host.{0,24}kv|pinned|offload|weight.{0,20}(?:MiB|GiB)',s,re.I)][:100]
            gpu_load={}
            for kind, series in samplers.items():
                prior=[i for i,r in enumerate(series) if r[1]<=start_ns]
                later=[i for i,r in enumerate(series) if r[1]>=ready_ns]
                if not prior or not later: raise RuntimeError('GPU probe did not bracket loading')
                gpu_load[kind]=[[(a-start_ns)//1000,(b-start_ns)//1000,v]
                                for a,b,v in series[prior[-1]:later[0]+1]]
            if abs(gpu_load['nvml'][0][2]-armed)>16*2**20:
                raise RuntimeError('prelaunch NVML observation does not agree with the independent armed baseline')
            extra=dict(host_kv_mib=host_kv_mib,armed_gpu_bytes=armed,gpu_clock='Windows QueryPerformanceCounter, system epoch',
                       load_us=(ready_ns-start_ns)//1000,gpu_load=gpu_load,
                       process_peak_ws_bytes=peak_ws,options=options,engine_memory_log=diagnostics)
            if host_state_slots is not None:
                extra['host_state_slots']=host_state_slots
            if inspect_weights:
                extra['weight_audit']=inspection
        after_unload=gpu()
        if split_gpu:
            deadline=time.monotonic()+5
            while abs(after_unload-before)>2**20 and time.monotonic()<deadline:
                time.sleep(.1)
                after_unload=gpu()
        emit(dict(before_gpu_bytes=before,after_unload_gpu_bytes=after_unload,owned_process_exited=proc.poll() is not None,
                  weight_file_bytes=weight.stat().st_size,ready_counters=ready,after_counters=after,
                  columns=['elapsed_ms','phase','working_set_bytes','private_commit_bytes','device_used_bytes','lifetime_peak_ws_bytes'],
                  rows=rows,wire=wire,**extra))
