#!/usr/bin/env python3
"""Rebuild the E68 secure-yyjson/poll control without editing default source.

Do not use build_json_default's legacy-JSON before-agentctl for E68 wait tests.
"""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--base',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
    base=a.base.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    info=json.loads((base/'build.json').read_text());assert not info['sanitized']
    assert all(sha(ROOT/p)==h for p,h in info['sources'].items())
    contract=json.loads((ROOT/'docs/evidence/json-latency-20261113.json').read_text())
    old=contract['change']['before'];new=contract['change']['after'];source=(ROOT/'tests/agent_basic.c').read_text()
    assert source.count(new)==1
    poll=source.replace(new,old)
    assert hashlib.sha256(poll.encode()).hexdigest()==contract['baseline_source_sha256']['tests/agent_basic.c']
    p=out/'agent_basic_poll.c';p.write_text(poll)
    first=info['commands'][0];flags=first[1:first.index('-c')];obj=str(out/'basic.o')
    compile=['cc',*flags,'-c',str(p),'-o',obj];subprocess.run(compile,check=True)
    old_object=next(c[-1] for c in info['commands'] if '-c' in c and Path(c[c.index('-c')+1]).as_posix()==str(ROOT/'tests/agent_basic.c'))
    link=next(c[:] for c in info['commands'] if c[-1]==str(base/'current-agentctl'))
    link[link.index(old_object)]=obj;link[-1]=str(out/'agentctl-poll');subprocess.run(link,check=True)
    (out/'build.json').write_text(json.dumps(dict(commands=[compile,link],baseline_basic_sha256=sha(p),base_build_sha256=sha(base/'build.json'),binary_sha256=sha(out/'agentctl-poll')),indent=2)+'\n')
    print('Built secure yyjson/poll control; default source untouched')
if __name__=='__main__':main()
