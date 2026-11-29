"""Verify private per-operation views and export only the E107 measurement fields."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from inspect_lan_review import inspect
from windows_summary import digest, wire


def archive(directory):
    data=json.loads((directory/'verified.json').read_bytes())
    order=json.loads((directory/'operation-order.json').read_bytes())
    assert len(order)==len(set(order))==len(data['rows'])==42
    for op,row in zip(order,data['rows']):
        view=inspect(directory,op)
        assert view['policy']==row['mode']
        assert view['result']['ids']==row['ids']
        assert digest(wire(row['ids']))==row['output_sha256']
        assert view['result']['input_sha256']==row['input_sha256']
        assert view['windows_emitted']==view['mac_received']
        assert digest(view['mac_received'].encode())==row['body_sha256']
        inputs=view['mac_model_inputs']
        assert [i['version'] for i in inputs[:-1]]==row['draft_versions']
        assert inputs[-1]['action']=='commit' and inputs[-1]['version']==row['versions']+1
    data.update(scope='Windows replays the sanitized E78 output on one direct TLS socket. Mac Apple M5 reviews with native llama.cpp b10938 CPU and renews leases on a second socket.',
                limits=['One 557-character warehouse handover. No live upstream generation, model loading, TLS setup or post-task lookup in task latency.',
                        'One ready CPU reviewer, no concurrent sessions or saturated network. 20 measured pairs after one warmup pair.',
                        'Whole task ends at native done. A confirmed source receipt does not prove Mac committed a model answer.'])
    return data


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    data=archive(args.directory)
    with args.output.open('x') as target:
        json.dump(data,target,ensure_ascii=False,indent=2)
        target.write('\n')
