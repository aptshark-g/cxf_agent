"""One untimed local explanation from confirmed failed assertions and their policy diff."""
import argparse
import json
from pathlib import Path
import subprocess

from bench_impact_long import audit, save
from impact_plan_capture import ROOT, change
from impact_failure_excerpt import with_excerpt
from native_launcher import digest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('capture','model','backend','out'):
        p.add_argument('--'+key,required=True,type=Path)
    p.add_argument('--binary',type=Path,default=ROOT/'build/draftctl-impact-long')
    args=p.parse_args()
    archive=json.loads(args.capture.read_bytes())
    if digest(args.model)!=archive['model_sha256'] or digest(args.binary)!=archive['binary_sha256']:
        raise ValueError('model or reviewer differs from the measured run')
    found=[]
    for case,cap in archive['cases'].items():
        if audit(case,cap['planner'],cap['frames'])==0:
            continue
        parts=[part for _,part in cap['frames']]
        verified=list(with_excerpt(parts))[-1]
        failures=[line for line in verified.splitlines() if line.startswith('not ok ')]
        module,before,after=change(case)
        prompt=(f'Explain this failed assertion in one sentence. Name the module and input, expected and '
                f'actual result, and what changed at equality.\nFile: {module}/policy.sh\n'
                f'Before: {before}\nAfter: {after}\nConfirmed failure:\n'+'\n'.join(failures))
        commands=[dict(op='begin'),dict(op='commit',revision=1,text=prompt,max_tokens=96)]
        result=subprocess.run([str(args.binary),'--model',str(args.model),'--backend',str(args.backend),
            '--threads','4','--gpu-layers','99','--output-limit','96'],
            input=''.join(json.dumps(c)+'\n' for c in commands),text=True,capture_output=True,check=True,timeout=90)
        events=[json.loads(line) for line in result.stdout.splitlines()]
        tokens=[e for e in events if e['event']=='token']
        assert events[-1]['event']=='done' and tokens
        found.append(dict(case=case,prompt=prompt,input_sha256=events[-1]['input_sha256'],
            output_ids=[e['id'] for e in tokens],answer=''.join(e['text'] for e in tokens).strip()))
    save(args.out,dict(scope='Untimed, separate local inference on confirmed failures only. Output cap 96.',
        model_sha256=archive['model_sha256'],binary_sha256=archive['binary_sha256'],records=found,
        source_sha256=digest(Path(__file__))))
    for record in found:
        print(record['case'],record['answer'])


if __name__=='__main__':
    main()
