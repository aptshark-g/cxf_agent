"""E114. Closed-loop regular CLI replay on Mac; no provider transport."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
import shlex
import platform
import ssl
import subprocess
import tempfile
from threading import Thread, local
from time import sleep

from bench_gateway_lengths import BINARY, ROOT, digest, fingerprint, prompt, shared_ns
from test_inference_gateway import certificates
from inference_gateway import Bridge, Handler, Server, MODEL, ROUTE


class RecordedGateway:
    def __init__(self, captures, refs):
        self.frames = {}
        self.keys = {}
        for ref in refs:
            p = captures/f"b{ref['block']:02d}-n{ref['requested_lines']:02d}"/'capture.json'
            assert digest(p) == ref['capture_sha256']
            cap = json.loads(p.read_bytes())
            key = cap['request_sha256']
            assert key not in self.frames
            self.frames[key] = [(ns,base64.b64decode(frame,validate=True)) for ns,frame in cap['frames']]
            self.keys[ref['capture_sha256']] = key

    def stream(self, body):
        frames = self.frames[fingerprint(body)]
        start = shared_ns()
        for offset,frame in frames:
            sleep(max(0, (start+offset-shared_ns())/1e9))
            yield frame


@contextmanager
def serving(server):
    with server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def phase(args, tmp, port, replay, refs, slots, budget=None):
    captured = {}
    current = local()
    class ObservedHandler(Handler):
        def send_stream(self, body):
            current.events = []
            try:
                super().send_stream(body)
            finally:
                captured[fingerprint(body)] = current.events

    binary = args.binary
    if budget:
        # exec preserves PID; stderr stays private and contains the actual scheduler sizes at teardown.
        log = tmp/'reviewer.log'
        binary = tmp/'logged-reviewer'
        binary.write_text('#!/bin/sh\nexec '+shlex.quote(str(args.binary.resolve()))+' "$@" 2>'+shlex.quote(str(log))+'\n')
        binary.chmod(0o700)
    config = argparse.Namespace(gateway='127.0.0.1', gateway_port=port, server_name='worker.example.com',
            ca=tmp/'ca.pem', cert=tmp/'controller.pem', key=tmp/'controller.key', socks5_port=None,
            review_model=args.model, review_backend=args.backend, review_binary=binary, review_kv_budget=budget or 'per-slot',
            review_policy='adaptive', review_resident=True, review_slots=slots)
    bridge = Bridge(config, clock=shared_ns)
    bridge.review_observer = lambda _, row: current.events.append(row)
    process = bridge.reviewer.process if slots==2 else bridge.reviewer.pair[0]
    def trial(ref):
        key = replay.keys[ref['capture_sha256']]
        env = dict(CXF_LLM_URL=f'http://127.0.0.1:{bridge_port}{ROUTE}', CXF_LLM_MODEL=MODEL,
                   CXF_LLM_TIMEOUT_MS='90000')
        cmd = [str(BINARY),'--sse-review','--config',str(tmp/'empty.json'),'--root',str(tmp/'work'),
               '--model-scope','cloud','--cloud-egress','task']
        task = prompt(ref['requested_lines'],ref['block'])
        start = shared_ns()
        cli = subprocess.run(cmd,input=task+'\n',capture_output=True,text=True,env=env,timeout=100)
        end = shared_ns()
        events = captured.pop(key, [])
        assert cli.returncode==0 and events and events[-1]['event']=='done', (ref['block'],slots,cli.stderr[-200:])
        tokens = [e for e in events if e['event']=='token']
        answer = ''.join(e['text'] for e in tokens)
        ids = [e['id'] for e in tokens]
        assert events[-1]['input_sha256']==ref['input_sha256'] and ids==ref['output_ids']
        assert fingerprint(answer.encode())==ref['answer_sha256'] and answer in cli.stdout
        return dict(mode=budget or ('dual' if slots==2 else 'serial'),block=ref['block'], provider_tokens=ref['provider_tokens'],
                    capture_sha256=ref['capture_sha256'],output_ids=ids,answer_sha256=ref['answer_sha256'],
                    input_sha256=events[-1]['input_sha256'],start_ns=start,end_ns=end,task_ms=(end-start)/1e6)

    with serving(Server(('127.0.0.1',0),bridge,handler=ObservedHandler)) as bridge_port, ThreadPoolExecutor(slots) as jobs:
        list(jobs.map(trial,refs[:2]))  # extra, unmeasured priming of both slots
        rows = list(jobs.map(trial,refs))
        peak = int(subprocess.check_output([str(tmp/'footprint'), str(process.pid)]))
        assert peak>0 and bridge.reviewer.loads==1 and process.poll() is None
    origin = min(r['start_ns'] for r in rows)
    for row in rows:
        row['start_ns'] -= origin
        row['end_ns'] -= origin
    span = max(r['end_ns'] for r in rows)/1e9
    stats = dict(mode=rows[0]['mode'],provider_tokens=rows[0]['provider_tokens'],tasks=len(rows),seconds=span,
                 tasks_s=len(rows)/span,peak_footprint_bytes=peak,model_loads=1)
    if budget:
        from review_buffer_profile import buffer_profile
        stats['buffers'] = buffer_profile(log.read_text())
    print(stats,flush=True)
    return rows,stats


def run(args, tmp):
    source = ROOT/'docs/evidence/gateway-live-lengths-20261129.json'
    original = json.loads(source.read_bytes())
    assert digest(args.model)==original['model_sha256'] and digest(BINARY)==original['agentctl_sha256']
    refs = [r for r in original['rows'] if r['mode']=='adaptive']
    replay = RecordedGateway(args.captures,refs)
    pin = certificates(tmp)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(tmp/'server.pem',tmp/'server.key')
    tls.load_verify_locations(cafile=tmp/'ca.pem')
    tls.verify_mode = ssl.CERT_REQUIRED
    (tmp/'work').mkdir()
    (tmp/'empty.json').write_text('{}')
    subprocess.run(['cc',str(ROOT/'tests/mac_review_footprint.c'),'-o',str(tmp/'footprint')],check=True)
    compare = getattr(args, 'compare_kv', False)
    rows,phases = [],[]
    with serving(Server(('127.0.0.1',0),replay,tls,[pin])) as port:
        for i,length in enumerate((126,432,954)):
            group = sorted((r for r in refs if r['provider_tokens']==length),key=lambda r:r['block'])
            assert len(group)==20
            arms = [(2,'per-slot'),(2,'shared')] if compare else [(1,None),(2,None)]
            for slots,budget in (arms if i%2==0 else reversed(arms)):
                result,stats = phase(args,tmp,port,replay,group,slots,budget)
                rows.extend(result)
                phases.append(stats)
    files = ('tests/agentctl.c','tests/bench_gateway_concurrent.py','tests/mac_review_footprint.c','src/llama.c',
             'tools/draftctl.c','tools/draft_review_sse.c','tools/draft_review_sse.h','tools/gateway_review_slots.py',
             'tools/gateway_sse.py','tools/native_review_process.py','tools/inference_gateway.py','tools/run_inference_gateway.py')
    data = dict(experiment='E114', measured_on='2026-11-29', macos=platform.mac_ver()[0], cloud_requests=0,
                scope='Regular CLI, offline E111 gateway frames, Mac Metal. Extra warmups excluded.',
                limits=['Reviewer lifetime physical footprint only. Closed-loop workload, no admission queue.'],
                model_sha256=digest(args.model),agentctl_sha256=digest(BINARY),native_sha256=digest(args.binary),
                e111_sha256=digest(source),source_sha256={k:digest(ROOT/k) for k in files},rows=rows,phases=phases)
    if compare:
        from review_buffer_profile import historical_profiles
        previous = ROOT/'docs/evidence/gateway-concurrent-review-20261129.json'
        assert digest(args.e114_binary)==json.loads(previous.read_bytes())['native_sha256']
        data.update(experiment='E115',e114_sha256=digest(previous),e114_binary_sha256=digest(args.e114_binary),
                    historical_buffers=historical_profiles(args.e114_binary,args))
        parser_path='tests/review_buffer_profile.py'
        data['source_sha256'][parser_path]=digest(ROOT/parser_path)
    with args.out.open('x') as output:
        json.dump(data,output,indent=2)
        output.write('\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--captures',type=Path,default=ROOT/'build/e111-flash-lengths')
    parser.add_argument('--compare-kv',action='store_true',help='E115: compare two full slot budgets with one shared budget')
    parser.add_argument('--e114-binary',type=Path,default=ROOT/'build/draftctl-dual')
    parser.add_argument('--model',type=Path,required=True)
    parser.add_argument('--backend',type=Path,required=True)
    parser.add_argument('--binary',type=Path)
    args=parser.parse_args()
    if not args.binary:
        args.binary=ROOT/'build'/('draftctl-shared' if args.compare_kv else 'draftctl-dual')
    if args.out.exists():
        parser.error('output already exists')
    with tempfile.TemporaryDirectory() as tmp:
        run(args,Path(tmp))
