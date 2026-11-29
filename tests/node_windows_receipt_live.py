"""Windows-native test deployment and independent journal inspection over the management channel."""
import base64
import json
from pathlib import Path
import secrets
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from windows_summary import ssh,wire


def native(host,source):
    r=subprocess.run(ssh(host)+['python','-I','-'],input=source.encode(),capture_output=True,timeout=20,check=True)
    return r.stdout


def install(host,profile,case):
    pin=secrets.token_hex(16)
    base=f"from pathlib import Path\np=Path.home()/'.cxf'/'summary-{pin}'\n"
    deployment=dict(id=pin,model=profile['model'],port=profile['port'])
    if case in ('standby-confirmed','standby-unknown','lease-fault','reuse-ack-lost','bench-on'):
        deployment['standby']=True
    if case in ('lease-fault','reuse-ack-lost','bench-on'):
        deployment['lease_seconds']=12
    files={'windows_summary.py':(ROOT/'tools/windows_summary.py').read_bytes(),
           'worker.py':Path(__file__).with_name('windows_summary_witness.py').read_bytes(),
           'deployment.json':wire(deployment),
           'case':case.encode()}
    native(host,base+"import base64\np.mkdir(parents=True,exist_ok=False)\n"+
           ''.join(f"(p/{k!r}).write_bytes(base64.b64decode('{base64.b64encode(v).decode()}'))\n" for k,v in files.items())+
           "import runpy\nrunpy.run_path(str(p/'windows_summary.py'))['provision'](p)\n")
    return pin


def journal(host,pin):
    source=f"""from pathlib import Path
p=Path.home()/'.cxf'/'summary-{pin}'/'witness.jsonl'
if p.exists():
 import sys
 sys.stdout.buffer.write(p.read_bytes())
"""
    return [json.loads(line) for line in native(host,source).splitlines(keepends=True) if line.endswith(b'\n')]
