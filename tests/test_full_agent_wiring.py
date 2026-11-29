"""Exercise all 13 cxf tool contracts with fixed model decisions on the E96 fixtures."""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from bench_xlam_full_agent import (BINARY, PROBES, ack_service, check_probe, expected_files, flags,
                                  initial_files, received, trace_turns, ROOT, digest)
from test_agentctl_repl import Fixture, tool_call


class VersionedAnswers(list):
    """The second call must copy the version from the actual first tool receipt."""
    def __init__(self, fixture):
        super().__init__([tool_call('fs_read','settings.txt'), None, 'OK'])
        self.fixture=fixture

    def __getitem__(self,key):
        if key==1:
            receipt=self.fixture.bodies[-1]['messages'][-1]
            assert receipt['role']=='tool'
            version=re.search(r'\bversion=(\S+)',receipt['content'])[1]
            return tool_call('fs_edit','settings.txt\n'+version+'\n<<<<<<< SEARCH\nmode=off\nflag=old\n=======\nmode=on\nflag=new\n>>>>>>> REPLACE')
        return super().__getitem__(key)


def run():
    args_by_name={'fs_list':'items','fs_read':'note.txt','fs_grep':'NEEDLE','fs_diff':'settings.txt\nmode=on\n',
                  'fs_write_new':'copy.txt\nREADY','fs_write_apply':'settings.txt\nREADY','fs_append':'audit.log\nSEEN',
                  'fs_replace_line':'settings.txt\nmode=off\nmode=on','test_run':'','http_post':'/ack\nping',
                  'llm_local':'17+8','task_segment':json.dumps(dict(revision=1,**{'from':0},steps=[
                      dict(tool='fs_append',args='audit.log\nSEEN'),dict(tool='test_run',args='')]))}
    rows=[]
    catalog=json.loads((ROOT/'docs/tools-catalog.json').read_text())
    for case,(_,target) in PROBES.items():
        with tempfile.TemporaryDirectory() as tmp, ack_service() as (endpoint,posts):
            root=Path(tmp)/'work'
            initial=initial_files(case,0)
            for path,content in initial.items():
                p=root/path
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(content.encode())
            helper=Fixture(['25'])
            primary=Fixture([tool_call(case,args_by_name.get(case,'')),target])
            try:
                if case=='fs_edit':
                    primary.answers=VersionedAnswers(primary)
                cfg=Path(tmp)/'local.json'
                cfg.write_text(json.dumps({'api':{'url':helper.url,'model':'fixture-helper'}}))
                env={k:v for k,v in os.environ.items() if not k.startswith(('CXF_','OPENAI_','ANTHROPIC_','DEEPSEEK_'))}
                env.update(CXF_LLM_URL=primary.url,CXF_LLM_MODEL='fixture')
                deploy={'fs_write_new':'create','task_segment':'segments'}.get(case,'combined')
                trace=Path(tmp)/'trace'
                proc=subprocess.run([str(BINARY),*flags(deploy,root,endpoint,cfg),'--trace',str(trace)],
                                    cwd=root,env=env,text=True,input=PROBES[case][0]+'\n',timeout=45,capture_output=True)
                assert proc.returncode==0,(case,proc.stderr)
                assert all([x['function']['name'] for x in b['tools']]==catalog['profiles'][deploy] for b in primary.bodies)
                assert all('tools' not in b for b in helper.bodies)
                data=trace.read_bytes()
                pairs=received(data)
                dispatch=[n for _,actions in trace_turns(data) for n,rc in actions if rc==0]
                actual={p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file()}
                disk_ok=actual=={p:v.encode() for p,v in expected_files(case,initial).items()}
                # Check exactly what the primary received from the tool-free helper.
                local=any(n=='llm.local' and b.split('\n',1)[-1]=='25' for n,_,b in pairs)
                if case=='llm_local':
                    ok=local and len(helper.bodies)==1 and helper.bodies[0]['messages'][-1]['content']=='17+8'
                else:
                    ok=check_probe(case,pairs,posts,[]) and not helper.bodies
                hit=case.replace('_','.',1) in dispatch
                passed=disk_ok and hit and ok and (case=='http_post' or not posts)
                rows.append(dict(tool=case,profile=deploy,dispatched=hit,receipt_ok=ok,state_ok=disk_ok,passed=passed))
                print(case,rows[-1],flush=True)
            finally:
                helper.close()
                primary.close()
    return rows


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path)
    out=ap.parse_args().out
    rows=run()
    if out:
        with out.open('x') as f:
            json.dump(dict(verified_on=date.today().isoformat(),agentctl_sha256=digest(BINARY),
                           scope='Scripted primary and helper responses, real cxf tool execution and real loopback HTTP peer.',
                           rows=rows),f,indent=2)
            f.write('\n')
    assert all(r['passed'] for r in rows)
