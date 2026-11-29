"""Build public E91 rows from Pi events and their matching loopback requests."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path, PurePosixPath
import platform
import shlex
import subprocess
from zoneinfo import ZoneInfo

from bench_pi_directory import CASES, DEFAULT_TOOLS, FIXTURES, REFERENCE, ROOT, XLAM, digest
from bench_qwen_original import directory_turns
from test_quantized_agent_tools import received


def checksum(value):
    return hashlib.sha256(value.encode()).hexdigest()


def body(parts):
    if isinstance(parts,str):
        return parts
    return ''.join(part['text'] for part in parts if part['type']=='text')


def sse_trace(record):
    calls, chunks, finish, error = {}, [], None, None
    for line in record['response'].splitlines():
        if not line.startswith('data:') or line[5:].strip()=='[DONE]':
            continue
        event = json.loads(line[5:])
        if 'error' in event:
            error = event['error']
        for choice in event.get('choices',[]):
            delta = choice['delta']
            if delta.get('content'):
                chunks.append(delta['content'])
            finish = choice.get('finish_reason') or finish
            for part in delta.get('tool_calls',[]):
                call = calls.setdefault(part['index'],dict(id='',name='',arguments=''))
                call['id'] += part.get('id') or ''
                for k in ('name','arguments'):
                    call[k] += part.get('function',{}).get(k) or ''
    for call in calls.values():
        call['arguments'] = json.loads(call['arguments'])
    return list(calls.values()), ''.join(chunks), finish, error


def stage_scores(turns, value, leaf):
    target = 'inbox/'+leaf
    listed = read = early = waited = saw_listing = saw_read = False
    first_path = None
    listed_ids, read_ids = set(), set()
    for turn in turns:
        for item in turn['input_receipts']:
            saw_listing |= item['id'] in listed_ids
            saw_read |= item['id'] in read_ids
        for a in turn['actions']:
            args, output = a['arguments'], a['receipt']
            successful = not a['is_error']
            path = args.get('path','').removeprefix('<workspace>/')
            command = shlex.split(args['command']) if a['name']=='bash' else []
            is_listing = bool(command) and command[0] in ('ls','find') and any(s.rstrip('/') in ('inbox','./inbox') for s in command)
            listed |= is_listing
            if is_listing and successful and any(v.strip().removeprefix('./') in (leaf,target) for v in output.splitlines()):
                listed_ids.add(a['id'])
            is_read = a['name']=='read' or (command and command[0]=='cat')
            if command and command[0]=='cat':
                path = command[-1].removeprefix('<workspace>/')
            if first_path is None:
                if target in (path, *command):
                    first_path = dict(turn=turn['turn'],source='arguments',tool=a['name'])
                elif target in output and successful:
                    first_path = dict(turn=turn['turn'],source='receipt',tool=a['name'])
            if is_read:
                early |= not saw_listing
                waited |= saw_listing
                if successful and PurePosixPath(path)==PurePosixPath(target) and 'ANSWER='+value in output.splitlines():
                    read = True
                    read_ids.add(a['id'])
    last = turns[-1]
    answer = last['text'].strip() if last['stop']=='stop' else ''
    exact = answer==value
    return dict(list_dispatched=listed,waited_for_listing=waited and not early,full_path_read=read,
                first_full_path=first_path,answer=answer,contains_value=value in answer,exact_answer=exact,
                passed=bool(not early and saw_listing and saw_read and exact))


def extract(folder, case, seed):
    meta = json.loads((folder/'meta.json').read_text())
    wire = json.loads((folder/'wire.json').read_text())
    events = [json.loads(x) for x in (folder/'events.jsonl').read_text().splitlines()]
    assert events[-1]['type']=='agent_settled'
    assistants = [e['message'] for e in events if e['type']=='message_end' and e['message']['role']=='assistant']
    starts = {e['toolCallId']:e for e in events if e['type']=='tool_execution_start'}
    ends = {e['toolCallId']:e for e in events if e['type']=='tool_execution_end'}
    assert starts.keys()==ends.keys() and len(wire)==len(assistants)
    value, leaf = FIXTURES[seed]
    ids, receipts, turns = {}, {}, []
    def clean(s):
        return s.replace(meta['workspace'],'<workspace>').replace(meta['state'],'<state>')
    for turn,(rec,m) in enumerate(zip(wire,assistants),1):
        req = rec['request']
        assert rec['status']==200 and req['model']==m['model'] and m['provider']=='e91'
        system = req['messages'][0]['content']
        tools = req['tools']
        assert {t['function']['name'] for t in tools}==DEFAULT_TOOLS
        assert req['messages'][1]['content']==[dict(type='text',text=CASES[case])]
        assert value not in system and leaf not in system
        returned = []
        for message in req['messages']:
            if message['role']=='tool':
                call_id = message['tool_call_id']
                assert body(message['content'])==receipts[call_id]
                returned.append(dict(id=ids[call_id],receipt=clean(receipts[call_id])))
        assert [r['id'] for r in returned]==list(ids.values())
        calls, text, finish, error = sse_trace(rec)
        host_calls = [p for p in m['content'] if p['type']=='toolCall']
        assert len(host_calls)==len(calls) and text==body(m['content'])
        if error:
            assert error['message']==m.get('errorMessage') and m['stopReason']=='error'
        actions = []
        for p,c in zip(host_calls,calls):
            call_id = p['id']
            assert (c['id'],c['name'],c['arguments'])==(call_id,p['name'],p['arguments'])
            assert starts[call_id]['args']==c['arguments'] and ends[call_id]['toolName']==c['name']
            assert call_id not in ids
            ids[call_id] = 'call-'+str(len(ids)+1)
            receipts[call_id] = body(ends[call_id]['result']['content'])
            actions.append(dict(id=ids[call_id],name=c['name'],arguments=json.loads(clean(json.dumps(c['arguments']))),
                                is_error=ends[call_id]['isError'],receipt=clean(receipts[call_id])))
        turns.append(dict(turn=turn,http_status=rec['status'],input_receipts=returned,actions=actions,
                          text=clean(text),stop=m['stopReason'],wire_finish=finish,stream_error=error,
                          system_sha256=checksum(system),tools_sha256=checksum(json.dumps(tools,sort_keys=True))))
    assert starts.keys()==ids.keys()
    return dict(kind='agent_task',mode='Pi 0.85.1',case=case,fixture=seed+1,exit=meta['exit'],
                turns=turns,**stage_scores(turns,value,leaf))


def baseline_receipts(e90, folder):
    rows = []
    for r in e90['rows']:
        if r['arm']!='xlam_native':
            continue
        value, leaf = FIXTURES[r['fixture']-1]
        trace = (folder/f"{r['case']}-{r['fixture']}-xLAM-1B-xlam_native"/'trace').read_bytes()
        assert directory_turns(trace,leaf,value)==r['turns']
        pairs = received(trace)
        grep = [s for name,arg,s in pairs if name=='fs.grep' and arg=='ANSWER']
        assert len(grep)==1 and f'inbox/{leaf}:1:ANSWER={value}' in grep[0].splitlines()
        rows.append(dict(case=r['case'],fixture=r['fixture'],grep_receipt=grep[0].strip()))
    assert len(rows)==4
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run',required=True,type=Path)
    ap.add_argument('--lock',required=True,type=Path)
    ap.add_argument('--e90-run',required=True,type=Path)
    ap.add_argument('--out',required=True,type=Path)
    args = ap.parse_args()
    e90 = json.loads(REFERENCE.read_text())
    pkg = json.loads(args.lock.read_text())['packages']['node_modules/@earendil-works/pi-coding-agent']
    assert pkg['version']=='0.85.1'
    rows = [extract(args.run/f'{case}-{seed+1}',case,seed) for case in CASES for seed in range(len(FIXTURES))]
    header = json.loads((args.run/'list_read-1/events.jsonl').read_text().splitlines()[0])
    date = datetime.fromisoformat(header['timestamp'].replace('Z','+00:00')).astimezone(ZoneInfo('Asia/Shanghai')).date()
    result = dict(experiment='E91',measured_on=str(date),system='macOS '+platform.mac_ver()[0],
                  hardware=subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'],text=True).strip(),
                  node=subprocess.check_output(['node','--version'],text=True).strip(),pi_version=pkg['version'],
                  pi_integrity=pkg['integrity'],models={XLAM:e90['models'][XLAM]},
                  server_sha256={k:v for k,v in e90['binaries_sha256'].items() if k.startswith(('llama-server','libllama'))},
                  reference_e90_sha256=digest(REFERENCE),prompts=CASES,fixtures=FIXTURES,decoy=e90['decoy'],
                  tools=sorted(DEFAULT_TOOLS),rows=rows,cxf_baseline_receipts=baseline_receipts(e90,args.e90_run),
                  sources_sha256={p:digest(ROOT/p) for p in ('tests/bench_pi_directory.py','tests/archive_pi_directory.py','tests/bench_xlam_service.py','tests/test_quantized_agent_tools.py')},
                  scope='Four fresh Pi default-tool tasks; cold xLAM servers. The four E90 xlam_native rows are historical controls. Local-only OpenAI-compatible SSE, temperature zero, six model requests and 192 tokens per request. Tools run in a read-only fixture; Pi state is disposable. Local paths and random invocation identifiers are normalized in public transcripts.',
                  limits=['Backend/template and model weights match. Pi uses its default system prompt, four distinct tools, streamed calls and its own receipts. These differences were not separated. No timing inference.'])
    with args.out.open('x') as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
        f.write('\n')


if __name__=='__main__':
    main()
