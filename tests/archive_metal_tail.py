"""Join native slot receipts, emitted token IDs, Metal command batches and observed waits."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from bench_impact_tail import BASE, ROOT, MODES, digest, save
from metal_tail_report import split_sync

PARENT=ROOT/'docs/evidence/impact-tail-20261130.json'


def index_scopes(directory):
    scopes=defaultdict(list)
    for path in directory.iterdir():
        pid=int(path.name.split('-')[0])
        for line in path.read_bytes().splitlines():
            ev=json.loads(line)
            if 'scope_id' in ev:
                scopes[pid,ev['scope_id']].append(ev)
    return scopes


def timeline(evts,ids,prompt):
    def of(kind): return [e for e in evts if e['kind']==kind]
    tokens=of('metal_token')
    assert [e['id'] for e in tokens]==ids and [e['ordinal'] for e in tokens]==list(range(1,len(ids)+1))
    batches=of('metal_batch')
    assert len(batches)==len(ids)-1 and tokens[-1]['sync_begin']==tokens[-1]['sync_end']==0
    commands=defaultdict(list)
    waits=defaultdict(list)
    for c in of('metal_command'):
        assert c['valid'] and c['status']==4 and c['notify_registered']
        commands[c['batch']].append(c)
    for w in of('metal_wait'):
        assert w['api_phase']==2
        waits[w['cb']].append(w)
    result=[]
    for i,(t,next_t,batch) in enumerate(zip(tokens,tokens[1:],batches)):
        origin=round(t['emitted']*1e9)
        def ns(v): return round(v*1e9)-origin
        assert t['emitted']<=batch['begin']<=t['sync_begin']<=t['sync_end']<=next_t['emitted']
        assert batch['tokens']==1 and batch['position']==prompt+i
        cs,ws=[],[]
        for c in commands.pop(batch['batch']):
            times=[ns(c[f]) for f in ('commit','commit_end','gpu_start','gpu_end')]
            note=[ns(c[f]) if c[f] else None for f in ('notify_begin','notify_end')]
            cs.append([c['cb'],c['queue'],*times,*note])
            for w in waits.pop(c['cb'],[]):
                ws.append([w['cb'],w['entry_status'],ns(w['begin']),ns(w['end'])])
        rec=dict(ordinal=i+1,emitted_id=t['id'],next_id=next_t['id'],position=batch['position'],
                 batch_start_ns=ns(batch['begin']),interval_ns=ns(next_t['emitted']),
                 sync=[ns(t['sync_begin']),ns(t['sync_end'])],commands=cs,waits=sorted(ws,key=lambda w:w[2]))
        split_sync(rec)
        result.append(rec)
    assert not commands and not waits
    return result


def archive(args):
    parent=json.loads(PARENT.read_bytes())
    source=json.loads(BASE.read_bytes())
    assert digest(BASE)==parent['e123_sha256']
    originals={r['sample_id']:r for r in source['rows']}
    scopes=index_scopes(args.metal)
    rows={r['sample_id']:dict(sample_id=r['sample_id'],expected_ids=r['e123']['known']['ids']) for r in parent['rows']}
    waves,provenance=[],{}
    for label in ('probe','stock'):
        folder=getattr(args,label)
        meta=json.loads((folder/'provenance.json').read_bytes())
        assert meta['e123_sha256']==digest(BASE) and meta['runner_sha256']==digest(ROOT/'tests/bench_impact_tail.py')
        if label=='stock':
            assert meta['binary_sha256']==source['mac_binary_sha256']
        provenance[label]=meta
        for mode in MODES:
            for i in range(10):
                w=json.loads((folder/f'{mode}-{i:02}.json').read_bytes())
                members=list(w['rows'])
                assert any(p['run']=='e123' and p['mode']==mode and p['samples']==members for p in parent['waves'])
                waves.append(dict(samples=members,mode=mode,run=label,span_ns=w['span_ns']))
                for ident,r in w['rows'].items():
                    expected=originals[ident]
                    assert r['input_sha256']==expected['input_sha256']
                    x={k:r[k] for k in ('task_ms','first_ms','seen_done_ns','replay_jitter_ns','token_ns','ids','answer_sha256','input_sha256')}
                    x['correct']=source['grades'][expected['source_sha256']]['correct'] and source['grades'][x['answer_sha256']]['correct']
                    if label=='probe':
                        final=r['work'][-1]
                        x['native_tail_sync_ns']=final['tail_sync_ns']
                        x['timeline']=timeline(scopes.pop((final['metal_process'],final['metal_scope'])),r['ids'],final['prompt_tokens'])
                    rows[ident].setdefault(label,{})[mode]=x
    # Each of the ten probe processes warms two slots before its measured waves.
    assert len(scopes)==20 and all(scope in (1,2) for pid,scope in scopes)
    payload=dict(experiment='E125',measured_on='2026-11-30',scope='E124 offline 147-token paired dual sessions, Metal command-buffer timelines',
        parent_sha256=digest(PARENT),mac_model_sha256=parent['mac_model_sha256'],runtime_sha256=parent['runtime_sha256'],
        threshold_bytes=256,shared_kv=2080,threads=4,provenance=provenance,
        sources={path:digest(ROOT/path) for path in ('tools/draftctl.c','tests/agent_metal_probe.mm','tests/agent_metal_probe.h',
            'src/llama.c','tools/metal_tail_report.py','tests/archive_metal_tail.py')},
        command_columns=['id','queue','commit','commit_return','gpu_start','gpu_end','notify_begin','notify_end'],
        wait_columns=['command_id','entry_status','wait_begin','wait_return'],clock='integer ns relative to preceding native token emission',
        rows=list(rows.values()),waves=waves)
    save(args.out,payload)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ('stock','probe','metal','out'):
        cli.add_argument('--'+name,required=True,type=Path)
    archive(cli.parse_args())
