"""Read-only reconciliation of a stopped E118 block, including the unconfirmed live request."""
import argparse
import hashlib
import json
from pathlib import Path
from bench_bonsai_lengths import PUBLIC, ROOT, remote_python


def audit(directory):
    session,=[p for p in directory.iterdir() if p.is_dir()]
    ident=(session/'deployment.txt').read_text()
    profile=json.loads((ROOT/'.cxf-launcher/windows.json').read_bytes())['profiles']['win-27b']
    script="""from pathlib import Path
from hashlib import sha256
import json,sqlite3
base=Path.home()/'.cxf'/DEPLOYMENT
db=sqlite3.connect((base/'source.sqlite3').as_uri()+'?mode=ro',uri=True)
output={}
for op,receipt in db.execute('SELECT op,receipt FROM ops'):
    frames=[json.loads(x) for x in (base/(op+'.jsonl')).read_bytes().splitlines()]
    seq=[[f['version'],f['text'],f['offset_ns']] for f in frames]
    output[op]=[json.loads(receipt) if receipt else None,seq]
print(json.dumps(output))
""".replace('DEPLOYMENT',repr(ident))
    source=json.loads(remote_python(profile['ssh_host'],script))
    local={p.stem:p for p in session.glob('*.jsonl')}
    assert set(local)==set(source)
    pairs=[json.loads(line) for line in (directory/'pairs.jsonl').read_bytes().splitlines()]
    rows=[]
    completed=set()
    for p in pairs:
        live,replay=p['live'],p['replay']
        assert replay['parent']==live['op']
        assert source[live['op']][1]==source[replay['op']][1]
        for r in (live,replay):
            op=r['op']
            completed.add(op)
            receipt,frames=source[op]
            assert receipt['status']=='confirmed' and receipt['sha256']==r['body_sha256']
            assert receipt['completion_tokens']==r['source_tokens'] and receipt['end_ns']/1e6==r['source_end_ms']
            journal=[json.loads(line) for line in local[op].read_bytes().splitlines()]
            assert [(e['version'],e['text']) for e in journal if e['event']=='received']==[(v,t) for v,t,_ in frames]
            assert journal[-1]['event']=='confirmed' and journal[-1]['ids']==r['ids']
            timeline=hashlib.sha256(json.dumps(frames,separators=(',',':')).encode()).hexdigest()
            rows.append(dict(pair=p['rep'],kind='timing',warmup=p['rep']==0,timeline_sha256=timeline,
                             **{k:r[k] for k in PUBLIC}))
    pending,=set(source)-completed
    receipt,frames=source[pending]
    events=[json.loads(line) for line in local[pending].read_bytes().splitlines()]
    got=[(r['version'],r['text']) for r in events if r['event']=='received']
    assert [(v,t) for v,t,_ in frames[:len(got)]]==got
    assert events[0]['request']['action']=='generate' and events[-1]['event']=='unknown'
    assert not any(e['event'] in ('commit_input','confirmed') for e in events)
    assert receipt['status']=='confirmed' and receipt['version']==len(frames) and len(got)<len(frames)
    return dict(rows=rows,failure=dict(operation_sha256=hashlib.sha256(pending.encode()).hexdigest(),
        attempted_pair=pairs[-1]['rep']+1,source_status='confirmed',mac_status='unknown',
        source_versions=len(frames),mac_received_versions=len(got),source_tokens=receipt['completion_tokens'],
        mac_final_commits=0,replays=0,body_sha256=receipt['sha256'],
        cause='Mac timed out waiting for body data; underlying cause unverified. Original operation queried, never resubmitted.'))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('directory',type=Path);ap.add_argument('output',type=Path)
    args=ap.parse_args()
    result=audit(args.directory)
    with args.output.open('x') as f:
        f.write(json.dumps(result,indent=2)+'\n')
    print(len(result['rows']),'confirmed rows;',result['failure']['mac_received_versions'],'of',
          result['failure']['source_versions'],'frames on Mac in the interrupted operation')
