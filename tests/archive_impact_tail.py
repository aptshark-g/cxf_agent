"""Join the original E123 rows and matched replay waves without rerunning inference."""
import argparse
import json
from pathlib import Path
from bench_impact_tail import BASE, ROOT, MODES, digest, save
from impact_tail_report import profile, summaries


def archive(args):
    base = json.loads(BASE.read_bytes())
    orig = {r['sample_id']:r for r in base['rows'] if r['width']==2 and r['windows_tokens']==147}
    rows, waves, provenance = {}, [], {}
    for ident,r in orig.items():
        old={}
        for mode in MODES:
            x=r[mode]
            old[mode]={k:x[k] for k in ('seen_done_ns','first_ms','task_ms','reused','ids','input_sha256')}
            old[mode].update(extra_evaluations=sum(d['evaluated'] for d in x['drafts'])-x['reused'],
                correct=base['grades'][r['source_sha256']]['correct'] and base['grades'][x['answer_sha256']]['correct'])
        rows[ident]=dict(sample_id=ident,e123=old)
    for w in base['waves']:
        if w['samples'][0] in rows and w['mode'] in MODES:
            waves.append(dict(run='e123',**w))
    for run in ('stock_1','probe','stock_2'):
        folder=getattr(args,run)
        prov=json.loads((folder/'provenance.json').read_bytes())
        assert prov['e123_sha256']==digest(BASE) and prov['runner_sha256']==digest(ROOT/'tests/bench_impact_tail.py')
        provenance[run]=prov
        for mode in MODES:
            for index in range(10):
                w=json.loads((folder/f'{mode}-{index:02}.json').read_bytes())
                members=list(w['rows'])
                assert len(members)==2 and any(p['run']=='e123' and p['mode']==mode and p['samples']==members for p in waves)
                waves.append(dict(run=run,mode=mode,samples=members,span_ns=w['span_ns']))
                for ident,peer in (members,members[::-1]):
                    x=w['rows'][ident]
                    final=x['work'][-1]
                    assert x['input_sha256']==orig[ident]['input_sha256']
                    x['correct']=base['grades'][orig[ident]['source_sha256']]['correct'] and base['grades'][x['answer_sha256']]['correct']
                    x['reused']=final['reused']
                    x['extra_evaluations']=sum(d['evaluated'] for d in x['work'])-final['prompt_tokens']
                    if run=='probe':
                        x['profile']=profile(x,w['rows'][peer])
                    rows[ident].setdefault(run,{})[mode]=x
    data=dict(experiment='E124',measured_on='2026-11-30',scope='Original 20 E123 dual-session 147-token traces. Offline replay on the same Mac Metal reviewer.',
        e123_sha256=digest(BASE),mac_model_sha256=base['mac_model_sha256'],runtime_sha256=base['runtime_sha256'],
        threshold_bytes=256,shared_kv=2080,threads=4,provenance=provenance,
        probe_sources={p:digest(ROOT/p) for p in ('tools/draftctl.c','src/llama.c','tools/draft_review_sse.c','tools/impact_tail_report.py','tests/archive_impact_tail.py')},
        rows=list(rows.values()),waves=waves)
    summaries(data)
    save(args.out,data)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ('stock_1','probe','stock_2','out'):
        cli.add_argument('--'+name.replace('_','-'),required=True,type=Path)
    archive(cli.parse_args())
