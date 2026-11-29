"""Shared KV cancellation and over-budget peer reconstruction, through regular agentctl."""
import argparse
from pathlib import Path
import tempfile

from bench_gateway_tail_reclaim import references, phase
from test_gateway_concurrent import cases
from test_gateway_sse import ROOT


def pressure(root, args):
    refs=references(root/'serial',args)
    rows,_=phase(root/'shared',args,args.binary,'tail',1,refs,faults=True)
    held=next(r for r in rows if r['role']=='alpha')
    print('PASS trimmed prefix, canonical output, disconnect after reclaim and fresh pair;',
          'retained',held['reused'],'evaluated',held['evaluated'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--binary',type=Path,default=ROOT/'build/draftctl-shared')
    p.add_argument('--model',type=Path)
    p.add_argument('--backend',type=Path)
    args=p.parse_args()
    if bool(args.model)!=bool(args.backend):
        p.error('model and backend must be supplied together')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        faults=root/'faults'
        faults.mkdir()
        cases(faults,args,'shared')
        if args.model:
            pressure(root,args)
