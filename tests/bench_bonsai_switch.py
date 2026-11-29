"""E101. Run matched, growing long chats on the Windows win-27b service."""
import argparse
import base64
from contextlib import closing
import hashlib
import http.client
import io
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import time
import zipfile

ORDER=(0,4,8,8,4,0)
FILL='ABCD'
RETURNS='ABABCDCDACBDABABCDCD'
ROOT=Path(__file__).resolve().parents[1]


def shared_text():
    return ('These are synthetic shared audit notes. Keep the private ledger of each conversation separate. '
            'When asked for its code, answer with that one capital letter and nothing else.\n'+
            '\n'.join(f'Common entry {i:03}: the reviewer verifies the ledger date, quantity, and label before filing.' for i in range(116)))


def private_text(session):
    return (f'Private ledger {session}. Its code is {session}.\n'+
            '\n'.join(f'{session} ticket {i:03}: inspect the private inventory and reconcile the signed receipt.' for i in range(68))+
            f'\nAnswer only with the code {session}.')


def next_question(session,turn):
    return f'Check {turn}. Answer only with the code of this private ledger.'


def encoded(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':')).encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def p95(values):
    return sorted(values)[math.ceil(.95*len(values))-1]


def pick_default(cells):
    cutoff=min(c['p95_ms'] for c in cells)*1.10
    near=[c for c in cells if c['p95_ms']<=cutoff]
    best=min(c['mean_old'] for c in near)
    return min(c['slots'] for c in near if c['mean_old']<=best+max(16,.01*best))


def stream_reply(conn,payload):
    wire=encoded(payload)
    start=time.perf_counter_ns()
    conn.request('POST','/v1/chat/completions',wire,{'Content-Type':'application/json'})
    answer=[]
    first=None
    usage=None
    reason=None
    done=False
    with closing(conn.getresponse()) as response:
        if response.status!=200:
            raise RuntimeError(f'SSE HTTP {response.status}: {response.read(600)!r}')
        for line in response:
            if not line.startswith(b'data:'): continue
            received=time.perf_counter_ns()
            data=line[5:].strip()
            if data==b'[DONE]':
                done=True
                break
            event=json.loads(data)
            if event.get('error'): raise ValueError(event['error'])
            if event.get('usage'): usage=event['usage']
            for choice in event.get('choices',[]):
                delta=choice.get('delta',{}).get('content')
                if delta:
                    if first is None: first=received
                    answer.append(delta)
                reason=choice.get('finish_reason') or reason
        response.read()
    if first is None or not done or not usage or reason!='stop':
        raise ValueError(f'incomplete SSE reply: first={bool(first)}, done={done}, usage={usage}, finish={reason}')
    return ''.join(answer),(first-start)/1e6,usage


def http_json(port,path,body=None):
    with closing(http.client.HTTPConnection('127.0.0.1',port,timeout=90)) as conn:
        conn.request('GET' if body is None else 'POST',path,None if body is None else encoded(body),{'Content-Type':'application/json'})
        with closing(conn.getresponse()) as r:
            if r.status!=200: raise RuntimeError(f'{path}: HTTP {r.status}: {r.read(600)!r}')
            return json.load(r)


def emit(kind,**fields):
    print(json.dumps(dict(kind=kind,**fields),separators=(',',':'),ensure_ascii=True),flush=True)


def measured_reply(conn,port,messages):
    payload=dict(model='bonsai2-27b',messages=messages,temperature=0,max_tokens=12,
                 stream=True,stream_options={'include_usage':True})
    before=http_json(port,'/v1/load')['counters']
    answer,ms,usage=stream_reply(conn,payload)
    prompt=usage['prompt_tokens']
    cached=usage['prompt_tokens_details']['cached_tokens']
    for _ in range(30):
        load=http_json(port,'/v1/load')
        after=load['counters']
        computed=after['computed_prefill_tokens']-before['computed_prefill_tokens']
        reused=after['reused_prompt_tokens']-before['reused_prompt_tokens']
        if computed==prompt-cached and reused==cached: break
        time.sleep(.05)
    else:
        raise ValueError(f'prefill counters disagree: {computed}, {reused}, {usage}')
    return dict(request_sha256=sha(encoded(payload)),answer=answer,ttft_ms=round(ms,3),
                prompt=prompt,cached=cached,computed=computed,output=usage['completion_tokens'],
                occupancy=load['occupancy'])


def run_trial(root,port,slots):
    import psutil
    from check_bonsai_residency import deployment,device_used_mib,require_idle,request,sample
    image,weight,options=deployment(root,port,0,slots)
    require_idle(image,port)
    emit('start',slots=slots,before_gpu_mib=device_used_mib())
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as log:
        proc=subprocess.Popen([str(image),str(weight),*options,'--device-profile-path',str(Path(tmp)/'profile.json')],
                              cwd=image.parent,stdout=log,stderr=log,stdin=subprocess.DEVNULL)
        try:
            for _ in range(360):
                if proc.poll() is not None: raise RuntimeError('engine exited during load')
                try:
                    if any(m['id']=='bonsai2-27b' for m in request(port,'models')['data']): break
                except OSError: pass
                time.sleep(.5)
            else: raise TimeoutError('engine startup')
            cap=http_json(port,'/v1/load')['capacity']
            if (cap['host_kv_bytes'],cap['host_state_slots'],cap['max_context'],cap['max_concurrency'])!=(0,slots,16384,1):
                raise ValueError(f'unexpected capacity: {cap}')
            process=psutil.Process(proc.pid)
            emit('ready',capacity=cap,memory=sample(process,weight,image))
            history={s:[dict(role='system',content=shared_text())] for s in FILL}
            visits={s:[] for s in FILL}
            with closing(http.client.HTTPConnection('127.0.0.1',port,timeout=120)) as conn:
                for s in FILL+RETURNS:
                    turn=len(visits[s])
                    history[s].append(dict(role='user',content=next_question(s,turn) if turn else private_text(s)))
                    messages=history[s].copy()
                    row=measured_reply(conn,port,messages)
                    emit('switch' if turn else 'first',session=s,turn=turn,**row)
                    if row['answer'].strip()!=s: raise ValueError(f"unexpected reply: {row['answer']!r} for {s}")
                    history[s].append(dict(role='assistant',content=row['answer']))
                    visits[s].append((messages,row))
                peak=process.memory_info().peak_wset
                emit('switched_memory',peak_ws=peak,memory=sample(process,weight,image))
                for s in FILL:
                    for turn,(messages,expected) in enumerate(visits[s]):
                        row=measured_reply(conn,port,messages)
                        if any(row[k]!=expected[k] for k in ('request_sha256','prompt','answer')):
                            raise ValueError('contiguous reference diverged')
                        emit('reference',session=s,turn=turn,**row)
        finally:
            if proc.poll() is None: proc.terminate()
            try: proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=15)
    require_idle(image,port)
    emit('finish',exited=True,after_gpu_mib=device_used_mib())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profiles',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--install',required=True)
    args=parser.parse_args()
    profile=json.loads(args.profiles.read_text())['profiles']['win-27b']
    host=profile['ssh_host']
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*',host) or profile['model']!='bonsai2-27b':
        raise ValueError('expected the win-27b SSH profile')
    port=int(profile['port'])
    args.out.mkdir(parents=True,exist_ok=False)
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as bundle:
        hashes=[]
        for filename in ('bench_bonsai_switch.py','check_bonsai_residency.py'):
            data=(ROOT/'tests'/filename).read_bytes()
            bundle.writestr(filename,data)
            hashes.append(f'{sha(data)}  tests/{filename}')
        (args.out/'source-hashes.txt').write_text('\n'.join(hashes)+'\n')
    bootstrap="""import base64,json,sys,tempfile
from pathlib import Path
spec=json.loads(sys.stdin.readline())
with tempfile.TemporaryDirectory() as folder:
    path=Path(folder)/'bench.zip'
    path.write_bytes(base64.b64decode(spec['bundle']))
    sys.path.insert(0,str(path))
    from bench_bonsai_switch import run_trial
    run_trial(Path(spec['root']).expanduser(),spec['port'],spec['slots'])
"""
    command='python -u -c "import base64;exec(base64.b64decode(\''+base64.b64encode(bootstrap.encode()).decode()+'\'))"'
    for i,slots in enumerate(ORDER,1):
        path=args.out/f'{i:02}-{slots}.jsonl'
        spec=dict(root=args.install,port=port,slots=slots,bundle=base64.b64encode(buf.getvalue()).decode())
        print(f'trial {i}/{len(ORDER)}: {slots} slots',flush=True)
        with path.open('xb') as output:
            subprocess.run(['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
                            '-o','ConnectTimeout=10','-o','ServerAliveInterval=10',host,command],
                           input=encoded(spec)+b'\n',stdout=output,check=True)
        if json.loads(path.read_bytes().splitlines()[-1])['kind']!='finish':
            raise RuntimeError('missing unload confirmation')


if __name__=='__main__':
    main()
