"""Temporary two-host reverse mTLS checkpoint fixture; SSH is used for provisioning."""
import base64
from contextlib import contextmanager,ExitStack
import json
from hashlib import sha256
from pathlib import Path
import select
import socket
import subprocess
import tempfile
import time

import node_windows_receipt_live as remote
from test_linux_worker import certificates

RUNNER="""import json,sys,threading,os
from pathlib import Path
p=Path(__file__).resolve().parent
os.chdir(p)
sys.path.insert(0,str(p))
import resident_checkpoint as resident
from worker import emit
cfg=json.loads((p/'resident.json').read_bytes())
stop=threading.Event()
def logged(req):
    emit('request',op=req['op'],action=req['action'])
def after(req,result):
    if cfg['lost'] and req['action']=='sync':
        assert result['status']=='synced'
        emit('checkpoint_committed_without_ack',op=req['op'])
        raise ConnectionError('injected lost ack')
threads=[threading.Thread(target=resident.dial,args=(p,cfg,route,stop,logged,after),daemon=True) for route in cfg['routes']]
if cfg.get('body_routes'):
    from body_witness import stream_body
    threads.extend(threading.Thread(target=stream_body,args=(cfg,route,stop),daemon=True) for route in cfg['body_routes'])
for t in threads:t.start()
print('ready',flush=True)
sys.stdin.buffer.readline()
stop.set()
"""

def free_port(host):
    with socket.socket() as sock:
        sock.bind((host,0))
        return sock.getsockname()[1]


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:proc.wait(4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


@contextmanager
def fixture(out,host,pin,*,lost=False,body=False):
    tls=out/'resident-tls'
    tls.mkdir(mode=0o700)
    fp=certificates(tls)
    setup="from pathlib import Path\np=Path.home()/'.cxf'/'summary-"+pin+"'\n"
    local=remote.native(host,"import os\nprint(os.environ['SSH_CONNECTION'].split()[0])").decode().strip()
    dp,tp=free_port(local),free_port('127.0.0.1')
    while dp==tp: tp=free_port('127.0.0.1')
    with ExitStack() as stack:
        tmp=stack.enter_context(tempfile.TemporaryDirectory(dir='/tmp',prefix='cxf-rpc-'))
        control=tmp+'/sock'
        master=subprocess.Popen(['ssh','-nNTM','-S',control,'-o','ControlPersist=no','-o','BatchMode=yes',
             '-o','StrictHostKeyChecking=yes',host],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        stack.callback(stop,master)
        deadline=time.monotonic()+10
        while not Path(control).is_socket():
            if master.poll() is not None or time.monotonic()>deadline:raise ConnectionError('reverse tunnel unavailable')
            time.sleep(.05)
        reply=subprocess.check_output(['ssh','-F','/dev/null','-S',control,'-O','forward',
             '-R',f'127.0.0.1:0:127.0.0.1:{tp}',host],timeout=6)
        remote_port=int(reply.strip())
        cfg=dict(ca='ca.pem',cert='server.pem',key='server.key',client_sha256=fp,
                 routes=[[local,dp],['127.0.0.1',remote_port]],lost=lost)
        if body:
            bp,bf=free_port(local),free_port('127.0.0.1')
            while len({bp,bf,dp,tp})<4:
                bp,bf=free_port(local),free_port('127.0.0.1')
            remote_body=int(subprocess.check_output(['ssh','-F','/dev/null','-S',control,'-O','forward',
                '-R',f'127.0.0.1:0:127.0.0.1:{bf}',host],timeout=6).strip())
            cfg['body_routes']=[[local,bp],['127.0.0.1',remote_body]]
        files={name:(tls/name).read_bytes() for name in ('ca.pem','server.pem','server.key')}
        files.update({'resident_checkpoint.py':(remote.ROOT/'tools/resident_checkpoint.py').read_bytes(),
                      'resident.json':json.dumps(cfg).encode(),'resident_runner.py':RUNNER.encode()})
        if body:
            files['body_witness.py']=Path(__file__).with_name('resident_body_witness.py').read_bytes()
        remote.native(host,setup+"import base64\n"+''.join(
             f"(p/{name!r}).write_bytes(base64.b64decode('{base64.b64encode(data).decode()}'))\n" for name,data in files.items()))
        # Only retire this fixture's copy of the temporary TLS private key.
        key_hash=sha256(files['server.key']).hexdigest()
        stack.callback(remote.native,host,setup+"from hashlib import sha256\nk=p/'server.key'\n"+
                       f"if k.is_file() and sha256(k.read_bytes()).hexdigest()=={key_hash!r}: k.unlink()\n")
        hashes=remote.native(host,setup+"from hashlib import sha256\nimport json\n"+
            "print(json.dumps({n:sha256((p/n).read_bytes()).hexdigest() for n in ('resident_checkpoint.py','resident_runner.py','worker.py','windows_summary.py')}))")
        (out/'deployed-hashes.json').write_text(json.dumps(json.loads(hashes)))
        entry=f'.cxf/summary-{pin}/resident_runner.py'
        proc=subprocess.Popen(remote.ssh(host)+['python','-IBu',entry],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=stack.enter_context((out/'resident.log').open('wb')))
        def shutdown():
            try:proc.communicate(b'stop\n',timeout=6)
            except (OSError,subprocess.TimeoutExpired):stop(proc)
        stack.callback(shutdown)
        if not select.select([proc.stdout],[],[],10)[0] or proc.stdout.readline().strip()!=b'ready':
            raise ConnectionError('Windows resident not ready')
        common=dict(ca=str(tls/'ca.pem'),cert=str(tls/'controller.pem'),key=str(tls/'controller.key'),
                    server_name='worker.example.com')
        routes={'direct':dict(common,bind=local,port=dp),'tunnel':dict(common,bind='127.0.0.1',port=tp)}
        if body:
            routes.update(direct_body=dict(common,bind=local,port=bp),tunnel_body=dict(common,bind='127.0.0.1',port=bf))
        yield routes
