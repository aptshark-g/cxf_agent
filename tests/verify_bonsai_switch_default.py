"""On Windows, start the installed Bonsai launcher, verify its policy, then unload it."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

import psutil
from check_bonsai_residency import deployment, require_idle, request


def file_hash(path):
    digest=hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda:source.read(8*1024*1024),b''):
            digest.update(chunk)
    return digest.hexdigest()


def verify(root,port,slots):
    engine,model,_=deployment(root,port)
    launcher=root/'start-16k.ps1'
    require_idle(engine,port)
    identity=dict(engine=file_hash(engine),model=file_hash(model),after_sha256=file_hash(launcher))
    with tempfile.TemporaryFile() as log:
        shell=subprocess.Popen(['powershell','-NoProfile','-NonInteractive','-File',str(launcher),'-Port',str(port)],
                               cwd=root,stdin=subprocess.DEVNULL,stdout=log,stderr=log)
        owner=psutil.Process(shell.pid)
        try:
            for _ in range(400):
                if shell.poll() is not None:
                    log.seek(0)
                    raise RuntimeError('launcher exited: '+log.read()[-400:].decode(errors='replace'))
                children=[p for p in owner.children(recursive=True) if p.name().casefold()==engine.name.casefold()]
                if children:
                    if len(children)!=1: raise RuntimeError('unexpected engine count')
                    try:
                        if any(m['id']=='bonsai2-27b' for m in request(port,'models')['data']): break
                    except OSError: pass
                time.sleep(.5)
            else: raise TimeoutError('normal launcher readiness')
            cap=request(port,'load')['capacity']
            if (cap['host_kv_bytes'],cap['host_state_slots'],cap['device_state_slots'])!=(0,slots,2):
                raise ValueError('normal startup defaults mismatch')
            result=request(port,'chat/completions',dict(model='bonsai2-27b',temperature=0,max_tokens=8,
                           messages=[dict(role='user',content='Answer with just the number: 17 plus 25.')]))
            answer=result['choices'][0]['message']['content'].strip()
            if answer!='42': raise ValueError('verification reply')
        finally:
            if shell.poll() is None:
                for process in owner.children(recursive=True):
                    if process.name().casefold()==engine.name.casefold():
                        process.terminate()
                try: shell.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    shell.terminate()
                    shell.wait(timeout=12)
    require_idle(engine,port)
    return dict(**identity,running=0,capacity=cap,reply=answer,normal_launcher_verified=True,unloaded=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install',type=Path,required=True)
    parser.add_argument('--port',type=int,default=8091)
    parser.add_argument('--slots',type=int,choices=(0,4,8),required=True)
    args=parser.parse_args()
    print(json.dumps(verify(args.install.resolve(),args.port,args.slots)))
