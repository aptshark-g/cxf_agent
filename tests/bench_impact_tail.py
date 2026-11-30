"""E124. Replay the 10 original E123 dual-session waves with the stock or diagnostic binary."""
import argparse
from contextlib import closing
import json
from pathlib import Path
from time import monotonic_ns

from bench_impact_bands import ReplayInput, ROOT, digest, materials, playback, pool, save, wave
from archive_impact_pairs import hash_text

BASE = ROOT/'docs/evidence/impact-bands-20261130.json'
MODES = ('known','stream')


def run_review(engine, mode, prefix, source):
    clock, events = {}, []
    start = monotonic_ns()
    ReplayInput(engine,mode,prefix).review_local(playback(source,start,clock),lambda t,e:events.append((t,e)))
    end = monotonic_ns()
    tokens = [(t,ev) for t,ev in events if ev['event']=='token']
    done = events[-1][1]
    assert done['event']=='done'
    work = [dict(observed_ns=t-start,**ev) for t,ev in events if ev['event'] in ('drafted','done')]
    return start,end,dict(first_ms=(tokens[0][0]-start)/1e6,task_ms=(end-start)/1e6,seen_done_ns=clock['done'],
        replay_jitter_ns=clock['jitter'],token_ns=[t-start for t,_ in tokens],ids=[ev['id'] for _,ev in tokens],
        answer_sha256=hash_text(''.join(ev['text'] for _,ev in tokens).strip()),input_sha256=done['input_sha256'],work=work)


def benchmark(args):
    source = json.loads(BASE.read_bytes())
    prefix,_,_ = materials()
    expected = {r['sample_id']:r for r in source['rows'] if r['width']==2 and r['windows_tokens']==147}
    phases = [w['samples'] for w in source['waves'] if w['mode']=='known' and w['samples'][0] in expected]
    phases.sort()
    assert len(phases)==10 and len(expected)==20
    assert digest(args.model)==source['mac_model_sha256'] and digest(args.backend/'libllama.dylib')==source['runtime_sha256']
    if args.pass_name=='stock':
        assert digest(args.binary)==source['mac_binary_sha256']
    def trace(ident):
        r = expected[ident]
        texts = source['frame_text'][r['frame_shape']]
        assert len(texts)==len(r['arrivals_ns']) and hash_text(''.join(texts))==r['source_sha256']
        return dict(frames=list(zip(r['arrivals_ns'],texts)),done_ns=r['done_ns'])
    args.out.mkdir(parents=True,mode=0o700,exist_ok=False)
    for block in range(5):
        modes = MODES if (block+int(args.pass_name=='probe'))%2==0 else MODES[::-1]
        for mode in modes:
            with closing(pool(args,'adaptive','--review-host-question')) as engine:
                wave(2,lambda ident:run_review(engine,mode,prefix,trace(ident)),phases[0])
                for i in (2*block,2*block+1):
                    jobs=wave(2,lambda ident:run_review(engine,mode,prefix,trace(ident)),phases[i])
                    results={}
                    for ident,(start,end,r) in zip(phases[i],jobs):
                        assert ('lock_requested_ns' in r['work'][-1])==(args.pass_name=='probe')
                        results[ident]=r
                    save(args.out/f'{mode}-{i:02}.json',dict(span_ns=max(e for _,e,_ in jobs)-min(s for s,_,_ in jobs),rows=results))
            print(args.pass_name,block,mode,flush=True)
    save(args.out/'provenance.json',dict(e123_sha256=digest(BASE),binary_sha256=digest(args.binary),
         runner_sha256=digest(Path(__file__)),pass_name=args.pass_name))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pass_name',choices=('stock','probe'))
    for name in ('binary','model','backend','out'):
        parser.add_argument('--'+name,type=Path,required=True)
    benchmark(parser.parse_args())
