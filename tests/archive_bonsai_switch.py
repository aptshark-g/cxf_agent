"""Validate and aggregate the E101 switch trials without running a model."""
import argparse
import json
from pathlib import Path
from statistics import mean
from bench_bonsai_switch import FILL, RETURNS, ORDER, ROOT, p95, pick_default


def match(trial):
    def select(kind):
        return [r for r in trial if r['kind']==kind]
    def one(kind):
        value,=select(kind)
        return value
    slots=one('start')['slots']
    ready=one('ready')
    cap=ready['capacity']
    if (cap['host_state_slots'],cap['host_kv_bytes'],cap['device_state_slots'],cap['max_concurrency'],
        cap['max_context'],cap['kv_capacity_tokens'])!=(slots,0,2,1,16384,16384):
        raise ValueError('unexpected service capacity')
    if trial[-1]!=one('finish') or not trial[-1]['exited']:
        raise ValueError('missing shutdown')
    first=select('first')
    switched=select('switch')
    reference=select('reference')
    visits=first+switched
    if ''.join(r['session'] for r in visits)!=FILL+RETURNS:
        raise ValueError('wrong switch order')
    sequence=['start','ready']+['first']*len(FILL)+['switch']*len(RETURNS)+['switched_memory']+['reference']*len(visits)+['finish']
    if [r['kind'] for r in trial]!=sequence:
        raise ValueError('unexpected measurement phase order')
    for s in FILL:
        if [r['turn'] for r in visits if r['session']==s]!=list(range(1+RETURNS.count(s))):
            raise ValueError('session history out of order')
    keys=[(r['session'],r['turn']) for r in reference]
    expected=sorted((s,t) for s in FILL for t in range(1+RETURNS.count(s)))
    if keys!=expected or sorted((r['session'],r['turn']) for r in visits)!=expected:
        raise ValueError('missing or duplicate session turn')
    for r in visits+reference:
        if (r['answer'].strip()!=r['session'] or r['prompt']!=r['cached']+r['computed']
            or min(r['computed'],r['cached'])<0 or r['ttft_ms']<=0 or r['output']<1):
            raise ValueError('bad reply or prefill accounting')
    refs=dict(zip(keys,reference))
    pairs=[]
    previous_visit={}
    for idx,r in enumerate(visits):
        key=(r['session'],r['turn'])
        ref=refs[key]
        if any(r[k]!=ref[k] for k in ('request_sha256','answer','prompt','output')):
            raise ValueError('unmatched request or completion')
        if r['turn']:
            other_sessions=len({visit['session'] for visit in visits[previous_visit[key[0]]+1:idx]})
            pairs.append(dict(step=idx+1,session=key[0],turn=key[1],other_sessions=other_sessions,request_sha256=r['request_sha256'],
                              prompt_tokens=r['prompt'],cached_tokens=r['cached'],computed_tokens=r['computed'],
                              contiguous_tokens=ref['computed'],extra_tokens=r['computed']-ref['computed'],
                              ttft_ms=r['ttft_ms'],contiguous_ms=ref['ttft_ms'],
                              host_slots_used=r['occupancy']['host_state_slots']))
        previous_visit[key[0]]=idx
    mem=one('switched_memory')
    if mem['peak_ws']<mem['memory']['working_set_bytes'] or mem['memory']['engine_processes']!=1:
        raise ValueError('invalid measured working set')
    return dict(kind='switching',slots=slots,p95_ms=p95([r['ttft_ms'] for r in pairs]),
                mean_computed_tokens=mean(r['computed_tokens'] for r in pairs),
                mean_extra_tokens=mean(r['extra_tokens'] for r in pairs),
                peak_ws_bytes=mem['peak_ws'],ws_bytes=mem['memory']['working_set_bytes'],
                shared_bytes=mem['memory']['shared_gpu_bytes'],dedicated_bytes=mem['memory']['dedicated_gpu_bytes']),pairs


def aggregate(trials):
    rows=[]
    pairs=[]
    signatures=None
    for run,trial in enumerate(trials,1):
        row,samples=match(trial)
        current=[(r['request_sha256'],r['answer'],r['prompt'],r['output']) for r in trial if r['kind'] in ('first','switch')]
        if signatures is not None and signatures!=current:
            raise ValueError('requests or answers differ across processes')
        signatures=current
        rows.append(dict(run=run,**row))
        pairs.extend(dict(run=run,slots=row['slots'],**s) for s in samples)
    if tuple(r['slots'] for r in rows)!=ORDER:
        raise ValueError('incomplete or unordered sweep')
    cells=[]
    for slots in sorted(set(ORDER)):
        group=[r for r in pairs if r['slots']==slots]
        runs=[r for r in rows if r['slots']==slots]
        cells.append(dict(slots=slots,n=len(group),p95_ms=p95([r['ttft_ms'] for r in group]),
                          mean_old=mean(r['extra_tokens'] for r in group),
                          mean_computed=mean(r['computed_tokens'] for r in group),
                          zero_cache_returns=sum(r['cached_tokens']==0 for r in group),
                          max_host_slots_used=max(r['host_slots_used'] for r in group),
                          mean_contiguous=mean(r['contiguous_tokens'] for r in group),
                          **{k:mean(r[k] for r in runs) for k in ('peak_ws_bytes','ws_bytes','shared_bytes','dedicated_bytes')}))
    return rows,pairs,cells,pick_default(cells)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path)
    ap.add_argument('--identity',type=Path,help='engine/model hashes and verification of the deployed default')
    ap.add_argument('--out',type=Path,help='write a new archived evidence file after deployment verification')
    args=ap.parse_args()
    trials=[[json.loads(line) for line in (args.folder/f'{i:02}-{slots}.jsonl').read_bytes().splitlines()]
            for i,slots in enumerate(ORDER,1)]
    rows,_,cells,choice=aggregate(trials)
    print(json.dumps(cells,indent=2),f'selected slots = {choice}')
    if args.out is None: return
    if not args.identity: ap.error('--out requires --identity')
    identity=json.loads(args.identity.read_text(encoding='utf-8-sig'))
    prior=json.loads((ROOT/'docs/evidence/bonsai-host-states-20261126.json').read_text())
    if any(identity[k].lower()!=prior[k+'_sha256'] for k in ('model','engine')) or identity['running']!=0:
        raise ValueError('unexpected binaries or service still running')
    deployed=identity['capacity']
    if (choice,0)!=(deployed['host_state_slots'],deployed['host_kv_bytes']) or not (identity['unloaded'] and identity['normal_launcher_verified'] and identity['reply']=='42'):
        raise ValueError('normal deployment did not verify the chosen setting')
    hashes={}
    for line in (args.folder/'source-hashes.txt').read_text().splitlines():
        digest,name=line.split()
        hashes[name]=digest
    if set(hashes)!={'tests/bench_bonsai_switch.py','tests/check_bonsai_residency.py'}:
        raise ValueError('missing source identification')
    data=dict(experiment='E101',measured_on='2026-11-26',scope='Four growing shared-prefix conversations on the Windows loopback Bonsai endpoint; 20 measured returns per fresh process.',hardware=prior['hardware'],
              model=prior['model'],model_sha256=identity['model'].lower(),engine_sha256=identity['engine'].lower(),
              measured_sources_sha256=hashes,order=ORDER,returns=RETURNS,rows=rows,cells=cells,
              selected_slots=choice,trials=trials,engine_count_after_sweep=identity['running'],
              deployment={k:identity[k] for k in ('capacity','reply','after_sha256','normal_launcher_verified','unloaded')},
              preflight='Excluded a readiness-only start at 0 slots: the earlier harness treated HTTP 503 model_loading as terminal and cleaned up without sending inference. The measured runner waits for readiness.',
              limits=['Two fresh processes per setting. The pooled p95 is an observed order statistic.',
                      'Windows loopback to first nonempty SSE content; four synthetic histories, one active request, existing device checkpoints and prefix policy.',
                      'Extra tokens are measured prefill minus contiguous continuation for the exact same request. WDDM shared memory can overlap the working set.'])
    if 'before_sha256' in identity:
        data['deployment']['before_sha256']=identity['before_sha256']
    with args.out.open('x',encoding='utf-8') as out:
        out.write(json.dumps(data,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    main()
