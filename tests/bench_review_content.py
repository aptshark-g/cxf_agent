"""E109: review two hash-pinned warehouse handovers with two models and two prompts."""
import argparse
import http.client
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from lan_review_sink import PREFIX, SUFFIX, write_input
from launch_tui import backend_env, health
from native_launcher import digest as file_digest
from native_review_process import native
from ssh_service import ssh_service
from window_review import review_binary
from windows_summary import digest, wire

NOTE = '列出数量、单位和对应原文，再核算。'
LIMIT = 512
HASHES = {'E107':'b23ed10de986cf83d1310bb44e62e1e7105d1481f8b4ffd23fe8e6ff86a21fda',
          'E108':'3513f4d7083aea6b0cc143f371bdc3f128ceb9c9bbc879768e1ea127bdb328de'}


def load(rel):
    return json.loads((ROOT/rel).read_bytes())


def materials():
    e107 = load('docs/evidence/lan-review-20261129.json')
    e108 = load('docs/evidence/bonsai-live-review-20261129.json')
    fixture = load('tests/fixtures/warehouse-body-replay.json')
    texts = {'E107': ''.join(t for _, t in fixture['frames']), 'E108': ''.join(e108['example']['frames'])}
    for case, archive in [('E107', e107), ('E108', e108)]:
        if {r['body_sha256'] for r in archive['rows']} != {HASHES[case]} or digest(texts[case].encode()) != HASHES[case]:
            raise ValueError(case+' body differs from archived input')
    assert (PREFIX, SUFFIX) == (e108['example']['prefix'], e108['example']['suffix'])
    return texts


def prompt(text, arm):
    if arm not in ('original', 'quantity'):
        raise ValueError('unknown prompt arm')
    prefix = PREFIX if arm == 'original' else PREFIX.replace('<DRAFT>', NOTE+'\n<DRAFT>')
    return prefix + text + SUFFIX


def local_review(proc, observe, text):
    deadline = time.monotonic()+120
    write_input(proc,dict(op='begin',prefill='stable'))
    if observe(deadline)[1] != {'event':'begun'}:
        raise ValueError('no fresh reviewer session')
    write_input(proc,dict(op='commit',revision=1,text=text,max_tokens=LIMIT))
    ids,pieces=[],[]
    while True:
        _,e = observe(deadline)
        if e and e['event']=='done': break
        if not e or e['event']!='token': raise ValueError('invalid native review')
        ids.append(e['id'])
        pieces.append(e['text'])
    assert digest(wire(ids)) == e['output_sha256']
    return dict(answer=''.join(pieces),ids=ids,tokens=len(ids),input_tokens_sha256=e['input_sha256'],
                finish='stop' if len(ids)<LIMIT else 'budget_reached')


def windows_review(port, model, text, limit=LIMIT):
    req=dict(model=model,temperature=0,stream=False,max_tokens=limit,messages=[dict(role='user',content=text)])
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=120)
    try:
        conn.request('POST','/v1/chat/completions',wire(req),{'Content-Type':'application/json'})
        resp=conn.getresponse()
        raw=resp.read(65537)
        if resp.status!=200 or len(raw)>65536: raise ValueError('incomplete Bonsai response')
        value=json.loads(raw)
        choice,=value['choices']
        message=choice['message']
        if (value['model']!=model or message.get('role')!='assistant' or message.get('tool_calls') or
                not isinstance(message.get('content'),str) or choice['finish_reason'] not in ('stop','length')):
            raise ValueError('unexpected Bonsai response')
        return dict(answer=message['content'],tokens=value['usage']['completion_tokens'],finish=choice['finish_reason'])
    finally:
        conn.close()


def main(out,state):
    texts=materials()
    profiles=json.loads((state/'windows.json').read_bytes())['profiles']
    mac=profiles['tool-1.7b']; win=profiles['win-27b']
    assert win['model']=='bonsai2-27b' and Path(mac['model']).name=='qwen3-1.7b-tool-q3_k_m.gguf'
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    binary=review_binary(mac)
    cmd=[str(binary),'--model',mac['model'],'--backend',mac['runtime'],'--threads','2','--gpu-layers','0','--output-limit',str(LIMIT)]
    with ssh_service(win['ssh_host'],win['port'],backend_env()) as (_,port), native(cmd) as (proc,observe):
        health(port,win['model'],False,require_model=True)
        assert observe(time.monotonic()+60)[1]['event']=='ready'
        rows=[]
        for arm in ('original','quantity'):
            for case,body in texts.items():
                text=prompt(body,arm)
                for model in ('Mac-1.7B','Windows-27B'):
                    reply=(local_review(proc,observe,text) if model=='Mac-1.7B' else windows_review(port,win['model'],text))
                    row=dict(kind='review',case=case,arm=arm,model=model,body_sha256=HASHES[case],
                             prompt_sha256=digest(text.encode()),**reply)
                    rows.append(row)
                    with (out/'replies.jsonl').open('ab') as f: f.write(wire(row)+b'\n')
                    print(case,arm,model,reply['tokens'],reply['finish'],flush=True)
    data=dict(experiment='E109',measured_on='2026-11-29',rows=rows,bodies=texts,original_prefix=PREFIX,
              suffix=SUFFIX,added_sentence=NOTE,output_limit=LIMIT,windows_model=win['model'],mac_model=Path(mac['model']).name,
              mac_model_sha256=file_digest(Path(mac['model'])),mac_binary_sha256=file_digest(binary),
              runner_sha256=file_digest(Path(__file__)),scope='Two fixed handovers, two deployed models, two instructions; quality only.')
    (out/'responses.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--state',type=Path,default=ROOT/'.cxf-launcher')
    args=parser.parse_args()
    main(args.out,args.state)
