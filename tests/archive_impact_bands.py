"""Archive E123 source timing, Mac canonical token positions and reviewed output identities."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import subprocess

from bench_impact_bands import ROOT, BASE, FOOTER, MODES, WORDS, digest, materials, question, save
from archive_impact_pairs import hash_text
from impact_band_report import aggregate
from impact_pair_report import common, divide, totals


def answers(run):
    result = set()
    for path in run.glob('w[12]-p[012]-*.json'):
        source = json.loads(path.read_bytes())
        result.add(''.join(part for _,part in source['frames']))
    for path in run.glob('*.wave.json'):
        for review in json.loads(path.read_bytes())['rows'].values():
            result.add(review['answer'])
    return {hash_text(s):s for s in sorted(result)}


def archive(args):
    prefix, focused, base = materials()
    prev = ROOT/'docs/evidence/impact-pairs-20261129.json'
    ref = json.loads(prev.read_bytes())
    assert digest(BASE)==ref['e121_sha256'] and digest(args.model)==ref['mac_model_sha256']
    tokenizer = args.backend/'llama-tokenize'
    assert digest(tokenizer)==ref['tokenizer_sha256']
    @lru_cache(None)
    def ids(text, special=False):
        cmd = [str(tokenizer),'-m',str(args.model),'--stdin','--ids','--no-bos','--no-escape']
        if not special:
            cmd.append('--no-parse-special')
        return json.loads(subprocess.run(cmd,input=text.encode(),capture_output=True,check=True).stdout)
    user = ids('<|im_start|>user\n',True)
    assistant = ids('<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n',True)
    initial = 'Test execution log:\n'+prefix
    known = json.loads((ROOT/'docs/evidence/impact-long-20261129.json').read_bytes())
    log = ''.join(s for _,s in known['cases']['allocation']['frames'][1:-1])
    assert initial.count(log)==1
    intro = initial.partition(log)[0]
    grades = json.loads(args.grades.read_bytes())
    assert all(grades[h]['answer']==s and type(grades[h]['correct']) is bool for h,s in answers(args.run).items())
    waves, pieces, samples = [], {}, {}
    for path in sorted(args.run.glob('w[12]-p[012]-*.json')):
        width, index, rep = path.stem.split('-')
        src = json.loads(path.read_bytes())
        frames = [s for _,s in src['frames']]
        text = ''.join(frames)
        shape = hash_text(json.dumps(frames,ensure_ascii=False,separators=(',',':')))
        pieces[shape] = frames
        full = user+ids(initial+text+FOOTER)+assistant
        bounds = [common(user+ids(s),full) for s in (intro,intro+log,initial,initial+text)]
        samples[path.stem] = dict(sample_id=path.stem,width=int(width[1:]),prompt_index=int(index[1:]),rep=int(rep),
            source_sha256=hash_text(text),frame_shape=shape,arrivals_ns=[t for t,_ in src['frames']],
            done_ns=src['done_ns'],windows_tokens=src['windows_tokens'],cuts=bounds,
            input_sha256=hash_text(json.dumps(full,separators=(',',':'))),prompt_tokens=len(full))
    for p in sorted(args.run.glob('*.wave.json')):
        mode = p.name.split('-w')[0]
        w = json.loads(p.read_bytes())
        waves.append(dict(mode=mode,samples=list(w['rows']),span_ns=w['span_ns']))
        for ident,x in w['rows'].items():
            r = samples[ident]
            assert mode not in r
            assert r['input_sha256']==x['input_sha256'] and r['prompt_tokens']==x['prompt_tokens']
            x['answer_sha256'] = hash_text(x.pop('answer'))
            x['early'] = totals(x,r['cuts'])
            x['reused_parts'] = divide(0,x['reused'],r['cuts'])
            if mode=='known':
                assert all(d['end']<=r['cuts'][2] for d in x['drafts'])
            if mode=='wait-all':
                assert x['reused']==0 and not x['drafts']
            r[mode] = x
    rows = list(samples.values())
    assert len(rows)==6*args.count and all(all(m in r for m in MODES) for r in rows)
    assert all((args.run/(r['sample_id']+'.started')).exists() for r in rows)
    assert len(list(args.run.glob('*.started')))==len(rows)
    files = ['tests/bench_impact_bands.py','tests/archive_impact_bands.py','tools/impact_band_report.py',
             'tests/bench_impact_pairs.py','tests/bench_impact_windows.py','tools/impact_pair_report.py',
             'tools/bonsai_stream.py','tools/gateway_sse.py','tools/draft_review_sse.c','tools/draftctl.c']
    data = dict(experiment='E123',capture_date='2026-11-29',measured_on='2026-11-30',model=base['model'],reviewer=args.model.name,
                scope='Three matched downstream replay arms for one confirmed inventory failure on Mac Metal after live Windows capture.',
                concurrency=[1,2],mac_threads=4,mac_gpu_layers=99,windows_temperature=0,
                windows_generation_limit=1200,mac_generation_limit=96,provider_cache='existing Windows service',
                e122_sha256=digest(prev),mac_binary_sha256=base['mac_binary_sha256'],mac_model_sha256=digest(args.model),
                sources={name:digest(ROOT/name) for name in files},tokenizer_sha256=digest(tokenizer),
                runtime_sha256=digest(args.backend/'libllama.dylib'),host_receipt_sha256=base['cases']['allocation']['receipt_sha256'],
                requests=[question(focused,n) for n in WORDS],threshold_bytes=256,shared_kv=2080,
                grades=grades,frame_text=pieces,rows=rows,waves=waves,windows_calls=len(rows),tool_runs=0,cloud_calls=0)
    aggregate(data)
    save(args.out,data)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ('run','out','model','backend','grades'):
        cli.add_argument('--'+name,type=Path,required=True)
    cli.add_argument('--count',type=int,default=20)
    archive(cli.parse_args())
