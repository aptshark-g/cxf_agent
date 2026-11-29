"""Run the literal user task in a configured TUI and verify the model calls and real deliveries."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]
QUESTION='去 Windows 找一份文件，交给 Mac 分析'


def json_arrays(transcript):
    return [json.loads(x) for x in re.findall(r'(?:^|> )(\[\n.*?\n\])', transcript, re.S|re.M)]


def exercise(config, window, out):
    os.umask(0o077)
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    trace=out/'tool.trace'
    cmd=[str(ROOT/'cxf.sh'),'launch','--node-tools',window,str(config)]
    run=subprocess.run(cmd,input=f'/tools\n/trace {trace}\n{QUESTION}\n/receipts\n/quit\n',cwd=ROOT,
                       capture_output=True,text=True,timeout=360)
    (out/'window.log').write_text(run.stdout+run.stderr)
    if run.returncode or not trace.is_file():
        raise RuntimeError('window unavailable; see private window.log')
    text=trace.read_text()
    calls=re.findall(r'^CALL (\S+) (.+)$',text,re.M)
    if len(calls)!=3 or [c[0] for c in calls]!=['fs.list','fs.read','llm.local']:
        raise RuntimeError('unexpected model-selected actions; inspect receipts before another task')
    receipts,=json_arrays(run.stdout)
    paired='windows_summary' in json.loads(config.read_text())
    if len(receipts)!=(4 if paired else 3) or any(r['status']!='confirmed' for r in receipts):
        raise RuntimeError('outcome unconfirmed; query original task')
    listing,read,analysis=receipts[:3]
    name=read['path']
    assert name in listing['files'] and all(n not in text.split('CALL fs.list')[0] for n in listing['files'])
    assert calls==[('fs.list','windows'),('fs.read','windows/'+name),('llm.local','mac/'+name)]
    assert listing['task']==read['task']==analysis['task'] and analysis['parent_op']==read['op']
    assert listing['node']==read['node']=='windows' and analysis['node']=='mac'
    original=Path(json.loads(config.read_text())['state'])/'deliveries'/analysis['op']/name
    assert hashlib.sha256(original.read_bytes()).hexdigest()==read['sha256']==analysis['sha256']
    assert original.stat().st_size==read['bytes']==analysis['bytes'] and analysis['analysis'].strip()
    if paired:
        final=receipts[3]
        assert final['action']=='summary' and final['parent_op']==analysis['op'] and final['task']==analysis['task']
        assert final['answer_sha256']==hashlib.sha256(final['answer'].encode()).hexdigest()
        assert f"[{window} 最终答复] {final['answer']}" in run.stdout and 'llm calls 3' in run.stdout
    else:
        assert 'llm calls 4' in run.stdout
    assert 'failed 0' in run.stdout
    reopened=subprocess.run(cmd,input='/receipts '+read['task']+'\n/quit\n',capture_output=True,text=True,
                            timeout=90,cwd=ROOT,check=True)
    report,=json_arrays(reopened.stdout)
    assert report==receipts
    summary={'question':QUESTION,'calls':calls,'task':read['task'],'filename':name,'bytes':read['bytes'],
             'sha256':read['sha256'],'analysis':analysis['analysis'],'two_endpoints_confirmed':True,
             'restart_lookup_matched':True}
    (out/'verification.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config',type=Path,required=True)
    p.add_argument('--window',default='win-27b')
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    exercise(args.config.resolve(),args.window,args.out.resolve())
