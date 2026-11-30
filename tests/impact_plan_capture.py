"""Capture two synthetic change-impact plans through the key-holding mTLS gateway."""
import argparse
import json
from pathlib import Path
import tempfile
from time import monotonic_ns

from bench_gateway_lengths import ROOT, controller
from test_inference_gateway import MODEL, certificates
from inference_gateway import json_bytes, strict_json

# The oracle follows the specification independently of the candidate patch.
CASES = {
    'shipping': ('checkout','checkout_boundary',50,'-gt','-ge'),
    'allocation': ('inventory','inventory_boundary',12,'-ge','-gt'),
}
SUITES = {case[1]:case[0] for case in CASES.values()}
DESCRIPTIONS = {
    'shipping':'The checkout fee waiver applies from a basket total of 50 inclusive.',
    'allocation':'Inventory reservations may consume all available stock, including the last unit.',
}


def change(case):
    module,_,limit,old,new=CASES[case]
    def implementation(op):
        return f'if [ "$1" {op} {limit} ]; then echo ACCEPT; else echo REJECT; fi'
    before,after=implementation(old),implementation(new)
    return module,before,after


def validate(plan):
    if not isinstance(plan,dict) or set(plan)!={'affected_module','suite','reason'}:
        raise ValueError('invalid plan shape')
    suite=plan['suite']
    if not isinstance(suite,str) or suite not in SUITES or SUITES[suite]!=plan['affected_module']:
        raise ValueError('unregistered suite or mismatched module')
    if not isinstance(plan['reason'],str) or not 0<len(plan['reason'])<=512:
        raise ValueError('missing impact rationale')
    return suite


def capture(args):
    args.out.mkdir(parents=True,mode=0o700,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        cert=Path(tmp)
        pin=certificates(cert)
        options=argparse.Namespace(key_file=args.key_file,mock_port=None,out=args.out,binary='',model='',backend='')
        with controller(options,cert,pin) as (bridge,_):
            for case in CASES:
                module,before,after=change(case)
                brief=(DESCRIPTIONS[case]+f'\nPatch to {module}/policy.sh:\n- {before}\n+ {after}\n'
                       'Identify the affected module and select the single relevant deployed test suite. '
                       'Describe the boundary affected; do not predict test results. Deployed suites: '
                       +json.dumps(SUITES)+'. Return JSON with exactly affected_module, suite, reason.')
                request=json_bytes(dict(model=MODEL,messages=[dict(role='user',content=brief)],
                       temperature=0,max_tokens=220,response_format={'type':'json_object'}))
                (args.out/(case+'.started')).touch(exist_ok=False)
                start=monotonic_ns()
                reply=strict_json(bridge(request))
                elapsed=monotonic_ns()-start
                choice,=reply['choices']
                if choice['finish_reason']!='stop':
                    raise ValueError('incomplete plan')
                plan=strict_json(choice['message']['content'].encode())
                validate(plan)
                usage=reply['usage']
                entry=dict(source="live-provider",plan=plan,model=reply['model'],planning_ns=elapsed,
                           usage={k:usage[k] for k in ('prompt_tokens','completion_tokens','total_tokens')})
                with (args.out/(case+'.json')).open('x') as f:
                    json.dump(entry,f)
                print(case,plan['suite'],entry['usage'],round(elapsed/1e6),'ms',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--key-file',type=Path)
    capture(parser.parse_args())
