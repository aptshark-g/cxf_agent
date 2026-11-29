"""Replay the Mac two-instruction workflow on a configured local xLAM window."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

from test_quantized_agent_tools import received
from test_launch_native import terminal


def run(profiles, out, window):
    profile=json.loads(profiles.read_text())['profiles'][window]
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        target=root/'answer.txt'
        target.write_text('RED')
        command='test "$(cat answer.txt)" = BLUE && printf TESTED_BLUE'
        state=root/'state'
        state.mkdir()
        (state/'windows.json').write_text(json.dumps({'profiles':{'work':profile},'default':'work'}))
        with terminal(dict(os.environ,CXF_ROOT=str(root),CXF_LAUNCH_STATE=str(state)),
                      args=('--write',str(root),'--test-command',command)) as (until,line):
            until('work> ')
            replies=[]
            traces=[]
            dispatched=[]
            for i,prompt in enumerate(('把 answer.txt 的内容改为 BLUE，只写四个字节。','给刚才改的文件跑测试')):
                trace=out.resolve()/f'turn-{i+1}.trace'
                line('/trace '+str(trace))
                until('work> ')
                line(prompt)
                replies.append(until('work> ').strip())
                line('/trace off')
                until('work> ')
                raw=trace.read_bytes()
                traces.append(received(raw))
                timing=[json.loads(row[9:]) for row in raw.splitlines() if row.startswith(b'[timing] ')]
                dispatched.append([row['name'] for row in timing if row['kind']=='tool'])
            print(json.dumps(dict(model=Path(profile['gguf']).name,file=target.read_text(),replies=replies,
                                  receipts=traces,dispatched=dispatched),ensure_ascii=False,indent=2))
            return (target.read_bytes()==b'BLUE' and dispatched==[['impl/fs.write_apply.fs'],['impl/test.run.process']]
                    and any('wrote 4' in b for _,_,b in traces[0]) and
                    any(n=='test.run' and 'exit=0' in b and 'TESTED_BLUE' in b for n,_,b in traces[1]) and
                    not any(n.startswith('fs.write') for n,_,_ in traces[1]))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profiles',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--window',default='xlam-1b')
    a=p.parse_args()
    sys.exit(0 if run(a.profiles,a.out,a.window) else 1)
