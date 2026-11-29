"""Print the actual transport and model views for one private E107 operation."""
import argparse
import json
from pathlib import Path

from windows_summary import hex_id


def inspect(root, op, version=None):
    if not hex_id(op,64):
        raise ValueError('invalid operation ID')
    paired_views=root/'windows-views.json'
    source=json.loads(paired_views.read_bytes()).get(op) if paired_views.exists() else None
    events=[json.loads(line) for line in (root/(op+'.jsonl')).read_bytes().splitlines()]
    mac=[e for e in events if e['event']=='received']
    if version is None:
        version=max(len(source or []),len(mac))
    if not 0<=version<=max(len(source or []),len(mac)):
        raise ValueError('version outside witnessed record')
    cfg=events[0]
    def joined(rows, at):
        return ''.join(e['text'] for e in rows if e['version']<=at)
    inputs=[]
    for e in events:
        if e['event']=='draft_input' and e['version']<=version:
            inputs.append(dict(version=e['version'],action='draft',text=cfg['prefix']+joined(mac,e['version'])))
        elif e['event']=='commit_input' and e['body_version']<=version:
            inputs.append(dict(version=e['version'],action='commit',
                               text=cfg['prefix']+joined(mac,e['body_version'])+cfg['suffix']))
    return dict(op=op,body_version=version,policy=cfg['policy'],windows_emitted=joined(source,version) if source is not None else None,
                mac_received=joined(mac,version),mac_model_inputs=inputs,
                result=next((e for e in events if e['event']=='confirmed'),None) if inputs and inputs[-1]['action']=='commit' else None)


def window_view(window_dir, op, version=None):
    if not hex_id(op,64):
        raise ValueError('无效的审查 ID')
    runs=list(window_dir.glob('*/'+op+'.jsonl'))
    if len(runs)!=1:
        raise ValueError('此窗口没有唯一的审查记录')
    return inspect(runs[0].parent,op,version)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('op',help='original operation ID in operation-order.json')
    parser.add_argument('--version',type=int)
    args=parser.parse_args()
    print(json.dumps(inspect(args.directory,args.op,args.version),ensure_ascii=False,indent=2))
