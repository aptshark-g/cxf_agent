"""Reconstruct the native token domains offline and join the manually reviewed answers."""
from functools import lru_cache
from hashlib import sha256
import argparse
import json
from pathlib import Path
import subprocess

from bench_impact_pairs import BASE, FOOTER, ROOT, digest, materials, save
from impact_pair_report import common, divide, summarize, totals


def hash_text(text):
    return sha256(text.encode()).hexdigest()


def archive(args):
    prefix,focused,base=materials()
    model=args.model
    assert digest(model)==base['mac_model_sha256']
    tokenizer=args.backend/'llama-tokenize'
    @lru_cache(None)
    def ids(text,special=False):
        cmd=[str(tokenizer),'-m',str(model),'--stdin','--ids','--no-bos','--no-escape']
        if not special:
            cmd.append('--no-parse-special')
        proc=subprocess.run(cmd,input=text.encode(),capture_output=True,check=True)
        return json.loads(proc.stdout)
    user=ids('<|im_start|>user\n',True)
    assistant=ids('<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n',True)
    initial='Test execution log:\n'+prefix
    # Exact stdout area between the tool header and the terminal receipt.
    body=''.join(text for _,text in json.loads((ROOT/'docs/evidence/impact-long-20261129.json').read_bytes())
                 ['cases']['allocation']['frames'][1:-1])
    assert initial.count(body)==1
    intro,_,_=initial.partition(body)
    grades=json.loads(args.grades.read_bytes())
    rows=[]
    for width in (1,2):
        for i in range(20):
            key=f'w{width}-{i:02}'
            def read(kind):
                return json.loads((args.run/f'{key}.{kind}.json').read_bytes())
            source=read('source')
            answer=''.join(part for _,part in source['frames'])
            boundaries=[intro,intro+body,initial,initial+answer]
            full=user+ids(initial+answer+FOOTER)+assistant
            cuts=[common(user+ids(part),full) for part in boundaries]
            signature=hash_text(json.dumps(full,separators=(',',':')))
            r=dict(pair_id=key,width=width,windows_sha=hash_text(answer),cuts=cuts,**source)
            assert grades[r['windows_sha']]['answer']==answer
            for mode in ('adaptive','wait-all'):
                x=read(mode)
                assert x['input_sha256']==signature and x['prompt_tokens']==len(full)
                x['answer_sha']=hash_text(x.pop('answer'))
                assert type(grades[x['answer_sha']]['correct'])==bool
                x['early']=totals(x,cuts)
                x['reuse_parts']=divide(0,x['reused'],cuts)
                r[mode.replace('-','_')]=x
            rows.append(r)
    phases=json.loads((args.run/'phases.json').read_bytes())
    data=dict(experiment='E122',measured_on='2026-11-29',scope='Paired downstream LAN+Mac timing on the single frozen E121 failure.',
        limits=['Same confirmed inventory failure repeated. Windows live was always captured before its paired local replay.',
                'Known material includes prompt and receipt; log counts only literal test stdout. Boundary-spanning tokens belong to the following section.'],
        grades=grades,rows=rows,phases=phases,cloud_calls=0,tool_runs=0,windows_calls=40,
        e121_sha256=digest(BASE),focused_prompt_sha256=hash_text(focused),mac_model_sha256=digest(model),
        mac_binary_sha256=base['mac_binary_sha256'],tokenizer_sha256=digest(tokenizer),
        source_hashes={s:digest(ROOT/s) for s in ('tests/bench_impact_pairs.py','tests/bench_impact_windows.py','tools/bonsai_stream.py',
                      'tools/gateway_review_slots.py','tools/native_review_process.py','tests/archive_impact_pairs.py','tools/impact_pair_report.py')})
    summarize(data)
    save(args.out,data)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('run','grades','model','backend','out'):
        p.add_argument('--'+name,type=Path,required=True)
    archive(p.parse_args())
