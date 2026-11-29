"""Windows-only. Sample the existing 16K Bonsai deployment, owning only the process started here."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

import psutil


def device_used_mib():
    output = subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'])
    return int(output.splitlines()[0])


def request(port, path, payload=None):
    data = json.dumps(payload).encode() if payload else None
    req = urllib.request.Request(f'http://127.0.0.1:{port}/v1/{path}', data=data,
                                 headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req, timeout=60 if payload else 3) as response:
        return json.load(response)


def sample(process, weight, image):
    pid = process.pid
    script = f"""
    $gpu=@(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUProcessMemory |
        Where-Object {{ $_.Name -like 'pid_{pid}_*' }} | Select-Object DedicatedUsage,SharedUsage)
    $ws=(Get-CimInstance Win32_PerfFormattedData_PerfProc_Process |
        Where-Object {{ $_.IDProcess -eq {pid} }}).WorkingSetPrivate
    @{{ gpu=$gpu; ws=$ws }} | ConvertTo-Json -Depth 4 -Compress
    """
    counters=json.loads(subprocess.check_output(['powershell','-NoProfile','-NonInteractive','-Command',script],timeout=60))
    if not counters['gpu'] or counters['ws'] is None:
        raise RuntimeError('Missing WDDM or working set counters')
    mem=process.memory_info()
    mappings=process.memory_maps(grouped=False)
    views=[m for m in mappings if Path(m.path).name.lower()==weight.name.lower()]
    copies=sum(1 for p in psutil.process_iter(['name']) if (p.info['name'] or '').lower()==image.name.lower())
    return dict(engine_processes=copies,working_set_bytes=mem.rss,private_working_set_bytes=int(counters['ws']),
                private_commit_bytes=mem.private,weight_file_views=len(views),device_used_mib=device_used_mib(),
                dedicated_gpu_bytes=sum(int(r['DedicatedUsage']) for r in counters['gpu']),
                shared_gpu_bytes=sum(int(r['SharedUsage']) for r in counters['gpu']))


def deployment(root, port, host_kv_mib=1024, host_state_slots=None):
    if type(host_kv_mib) is not int or host_kv_mib < 0:
        raise ValueError("host KV budget must be a nonnegative integer")
    image=root/'engine'/'ninfer-serve-86.exe'
    weight=root/'models'/'Ternary-Bonsai-2-27B-ninfer-v3-mtponly.ninfer'
    options=['--host','127.0.0.1','--port',str(port),'--model-id','bonsai2-27b',
             '--max-context','16384','--kv-capacity','16384','--kv-dtype','k8v4',
             '--host-kv-mib',str(host_kv_mib),'--prefill-chunk','512','--max-concurrency','1',
             '--max-shared-prefixes','0','--spec','mtp','--draft-tokens','1',
             '--mtp-attention-window','8','--default-max-tokens','512','--default-reasoning-effort','none']
    if host_state_slots is not None:
        if type(host_state_slots) is not int or host_state_slots < 0:
            raise ValueError("host state slots must be a nonnegative integer")
        options.extend(['--host-state-slots',str(host_state_slots)])
    return image, weight, options


def require_idle(image, port):
    if any((p.info['name'] or '').lower()==image.name.lower() for p in psutil.process_iter(['name'])):
        raise RuntimeError('Bonsai already running; refusing to load a second copy')
    if any(c.status=='LISTEN' and c.laddr.port==port for c in psutil.net_connections(kind='tcp')):
        raise RuntimeError('Probe port already occupied')


def run(root, port):
    image, weight, options = deployment(root,port)
    require_idle(image,port)
    report=dict(weight_file_bytes=weight.stat().st_size,before_gpu_mib=device_used_mib(),
                context=16384,host_kv_budget_mib=1024,concurrency=1)
    with tempfile.TemporaryDirectory() as scratch, tempfile.TemporaryFile() as log:
        proc=subprocess.Popen([str(image),str(weight),*options,'--device-profile-path',str(Path(scratch)/'profile.json')],
                              cwd=image.parent,stdin=subprocess.DEVNULL,stdout=log,stderr=log)
        try:
            for _ in range(240):
                if proc.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(log.read()[-2500:].decode(errors='replace'))
                try:
                    if 'bonsai2-27b' in [m['id'] for m in request(port,'models')['data']]: break
                except (OSError,urllib.error.URLError):
                    pass
                time.sleep(0.5)
            else:
                raise TimeoutError('Bonsai readiness')
            process=psutil.Process(proc.pid)
            report['ready']=sample(process,weight,image)
            payload=dict(model='bonsai2-27b',temperature=0,max_tokens=64,
                         messages=[dict(role='user',content='Reply with just the number: 17 plus 25.')])
            reply=request(port,'chat/completions',payload)
            report['reply']=reply['choices'][0]['message']['content'].strip()
            report['after_reply']=sample(process,weight,image)
        finally:
            if proc.poll() is None: proc.terminate()
            proc.wait(timeout=15)
    report['after_unload_gpu_mib']=device_used_mib()
    report['owned_process_exited']=True
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install',type=Path,required=True)
    parser.add_argument('--port',type=int,default=8091)
    args=parser.parse_args()
    print(json.dumps(run(args.install,args.port),indent=2))
