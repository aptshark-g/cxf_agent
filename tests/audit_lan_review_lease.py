"""Read back the original lease and body operation without starting either worker."""
import argparse
import json
from pathlib import Path
import re

from bench_lan_review import remote
from windows_summary import digest, hex_id


def audit(out,bench,host):
    journal,=out.glob('*.jsonl')
    op=journal.stem
    pin=json.loads((bench/'00-reuse/fault-config.json').read_bytes())['windows_summary']
    source=(out/'deployment.txt').read_text()
    if not hex_id(op,64) or not hex_id(pin,32) or not re.fullmatch(r'review-[a-f0-9]{32}',source):
        raise ValueError('invalid deployment or operation')
    prefix=f"op={op!r}\npin={pin!r}\nsource={source!r}\n"
    result=json.loads(remote.native(host,prefix+'''from pathlib import Path
import sqlite3,json,sys
root=Path.home()/'.cxf'
p=root/('summary-'+pin)
sys.path.insert(0,str(p))
from windows_summary import serve_one
row=serve_one(p,dict(action='id',op=op,deployment=pin))
events=[json.loads(line) for line in (p/'witness.jsonl').read_bytes().splitlines()]
actions=[e['action'] for e in events if e.get('op')==op and e['event']=='request']
def query(path,sql):
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as db:
        return db.execute(sql,(op,)).fetchone()
epoch,admitted=query(p/'standby.sqlite3','SELECT epoch,admitted FROM checkpoints WHERE op=?')
receipt=json.loads(query(root/source/'source.sqlite3','SELECT receipt FROM ops WHERE op=?')[0])
print(json.dumps(dict(lease_seconds=json.loads((p/'deployment.json').read_bytes())['lease_seconds'],
  epoch=epoch,admissions=admitted,actions=actions,summary_receipt=row['status'],
  source_receipt=receipt['status'],version=receipt['version'],sha256=receipt['sha256'])))
'''))
    events=[json.loads(x) for x in journal.read_bytes().splitlines()]
    body=''.join(e['text'] for e in events if e['event']=='received')
    assert result['source_receipt']=='confirmed' and result['sha256']==digest(body.encode())
    assert (result['epoch'],result['admissions'],result['lease_seconds'])==(1,0,12)
    actions=result['actions']
    assert actions[0]=='sync' and set(actions[1:-1])=={'heartbeat'} and actions[-1]=='id'
    assert result['summary_receipt']=='not_found' and result['version']==126
    assert sum(e['event']=='commit_input' for e in events)==1 and events[-1]['event']=='confirmed'
    return dict(**result,mac_commits=1,mac_output_tokens=len(events[-1]['ids']),
                measured_worker_sha256=json.loads((out/'deployed-hashes.json').read_bytes()),
                method='Original-ID read-only reconciliation after the initial verifier expected unknown for a summary never dispatched. No body or inference replay.')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('bench',type=Path)
    ap.add_argument('--host',default='win-lan')
    args=ap.parse_args()
    data=audit(args.out,args.bench,args.host)
    with (args.out/'production-audit.json').open('x') as f:
        json.dump(data,f,indent=2)
        f.write('\n')
    print('Reconciled',data['actions'].count('heartbeat'),'heartbeat requests, one Mac commit.')
