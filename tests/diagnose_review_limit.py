"""Extend E107's exact final model input and compare its greedy token prefix."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from lan_review_sink import PREFIX, SUFFIX, write_input
from native_review_process import native
from window_review import review_binary


def main(state,out):
    previous=json.loads((ROOT/'docs/evidence/lan-review-20261129.json').read_bytes())['rows'][0]
    fixture=json.loads((ROOT/'tests/fixtures/warehouse-body-replay.json').read_bytes())
    view=PREFIX+''.join(text for _,text in fixture['frames'])+SUFFIX
    analyst=json.loads((state/'windows.json').read_bytes())['profiles']['tool-1.7b']
    cmd=[str(review_binary(analyst)),'--model',analyst['model'],'--backend',analyst['runtime'],
         '--gpu-layers','0','--threads','2','--output-limit','256']
    with native(cmd) as (proc,observe):
        deadline=time.monotonic()+90
        assert observe(deadline)[1]['event']=='ready'
        write_input(proc,dict(op='begin',prefill='stable'))
        assert observe(deadline)[1]['event']=='begun'
        write_input(proc,dict(op='commit',text=view,revision=1,max_tokens=256))
        ids,pieces=[],[]
        while True:
            _,event=observe(deadline)
            if event['event']=='done':break
            assert event['event']=='token'
            ids.append(event['id'])
            pieces.append(event['text'])
    assert previous['input_sha256']==event['input_sha256'] and previous['ids']==ids[:32]
    data=dict(previous_ids=previous['ids'],ids=ids,pieces=pieces,text=''.join(pieces),prefix_text=''.join(pieces[:32]),
              input_sha256=event['input_sha256'],limit=256,finished_before_limit=len(ids)<256)
    with out.open('x') as f:json.dump(data,f,ensure_ascii=False,indent=2)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('--state',type=Path,default=ROOT/'.cxf-launcher')
    args=ap.parse_args()
    main(args.state,args.out)
