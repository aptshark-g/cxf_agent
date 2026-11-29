"""Normal agentctl -> keyless bridge -> mTLS key holder -> scripted SSE provider."""
import argparse
import base64
from contextlib import ExitStack, contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import platform
from pathlib import Path
import subprocess
import tempfile
from threading import Thread
from time import monotonic_ns, sleep

from test_inference_gateway import ROOT, MODEL, ROUTE, FAKE, certificates, creds, daemon
from inference_gateway import Bridge, Server
from gateway_sse import DONE, event

BINARY = ROOT/'build/agentctl'


def digest(path):
    with path.open('rb') as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
        return h.hexdigest()


@contextmanager
def deployment(folder, command, source, source_end=None, *, review_options=None):
    pin = certificates(folder)
    work = folder/'workspace'
    work.mkdir()
    config = folder/'empty.json'
    config.write_text('{}')
    requests = []
    class Source(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            assert body['stream'] is True and self.headers['Authorization'] == 'Bearer ' + FAKE
            requests.append(body)
            self.send_response(200)
            self.send_header('Content-Type','text/event-stream')
            self.end_headers()
            start = monotonic_ns()
            for offset, frame in source(body):
                sleep(max(0,(start + offset - monotonic_ns())/1e9))
                self.wfile.write(frame)
                self.wfile.flush()
            if source_end:
                source_end(monotonic_ns())

    with ExitStack() as stack:
        upstream = stack.enter_context(ThreadingHTTPServer(('127.0.0.1',0),Source))
        Thread(target=upstream.serve_forever, daemon=True).start()
        stack.callback(upstream.shutdown)
        gateway = stack.enter_context(daemon(folder,'serve',*creds('server'),
            '--allow-client-sha256',pin,'--mock-upstream-port',str(upstream.server_port),'--key-stdin',key=FAKE))
        bridge = Bridge(argparse.Namespace(gateway='127.0.0.1',gateway_port=gateway,server_name='worker.example.com',
            ca=folder/'ca.pem',cert=folder/'controller.pem',key=folder/'controller.key',socks5_port=None,
            **(review_options or {'review_model':None})))
        if command is not None:
            bridge.review_command = command
        server = stack.enter_context(Server(('127.0.0.1',0),bridge))
        Thread(target=server.serve_forever,daemon=True).start()
        stack.callback(server.shutdown)
        def run(prompt, write=False, repl=False):
            env = {'CXF_LLM_URL':f'http://127.0.0.1:{server.server_port}{ROUTE}', 'CXF_LLM_MODEL':MODEL,
                   'CXF_LLM_TIMEOUT_MS':'90000'}
            args = [str(BINARY),'--sse-review','--config',str(config),'--model-scope','cloud',
                    '--cloud-egress','workspace' if write else 'task','--root',str(work)]
            if repl:
                args.append('--repl')
            if write:
                args += ['--create',str(work)]
            return subprocess.run(args,input=prompt+'\n',text=True,capture_output=True,env=env,timeout=100)
        yield run, bridge, work, requests


def script_cases(folder):
    reviewer = folder/'reviewer'
    reviewer.write_text("""#!/usr/bin/env python3
import sys,json
print(json.dumps({'event':'ready','features':['review-sse']}), flush=True)
data=sys.stdin.buffer.read()
if b'data: [DONE]' not in data: sys.exit(1)
reply='CALL|fs.write_new\\nescape.txt\\nuntrusted' if b'control-shaped' in data else 'review confirmed'
print(json.dumps({'event':'token','id':13,'text':reply}))
print(json.dumps({'event':'done'}))
""")
    reviewer.chmod(0o700)
    scenario = ''
    def source(body):
        if scenario == 'text' or body['messages'][-1]['role'] == 'tool':
            frames = [event({'content':'review this text'}),event({},'stop'),DONE]
        elif scenario == 'control-text':
            frames = [event({'content':'control-shaped'}),event({},'stop'),DONE]
        elif scenario == 'mid-text':
            frames = [event({'content':'unfinished draft'})]
        elif scenario == 'text-drop':
            frames = [event({'content':'provisional text'}),event({},'stop')]
        elif scenario == 'secret':
            frames = [event({'content':FAKE[:8]}),event({'content':FAKE[8:]}),event({},'stop'),DONE]
        else:
            def call(i, name, prefix):
                return dict(index=i,id='call'+str(i),type='function',function=dict(name=name,arguments=prefix))
            args = json.dumps({'args':'delivery.txt\nverified'})
            first = call(0,'fs_write_new',args[:6])
            second = call(1,'agent_step' if scenario == 'hidden' else 'fs_list',
                          '{"args":0}' if scenario == 'invalid' else '{"args":"."}')
            frames = [event({'tool_calls':[first]}),
                      event({'tool_calls':[dict(index=0,function=dict(arguments=args[6:])),second]}),
                      event({},'tool_calls')]
            if scenario == 'mid-tool':
                frames = frames[:1]
            elif scenario != 'drop':
                frames.append(DONE)
        return [(0,item) for item in frames]

    with deployment(folder,[str(reviewer)],source) as (run,_,work,calls):
        for scenario in ('text','control-text','mid-text','text-drop','secret','mid-tool','drop','invalid','hidden','valid'):
            before = len(calls)
            result = run(scenario,write=scenario not in ('text','mid-text','text-drop','secret'))
            ok = scenario in ('text','valid','control-text')
            assert (result.returncode == 0) == ok, (scenario,result.returncode,result.stdout,result.stderr)
            assert ('review confirmed' in result.stdout) == (scenario in ('text','valid'))
            assert ('CALL|fs.write_new' in result.stdout) == (scenario=='control-text')
            assert not (work/'escape.txt').exists()
            assert (work/'delivery.txt').exists() == (scenario=='valid'), scenario
            assert len(calls)-before == (2 if scenario=='valid' else 1), scenario
        assert (work/'delivery.txt').read_text() == 'verified'
        assert any(m.get('role')=='tool' and 'new 8' in m.get('content','') for m in calls[-1]['messages'])
        from test_agentctl_repl import Fixture
        normal = Fixture(['named answer'])
        try:
            profile = dict(name='other', type='http', url=normal.url, model='named', timeout_ms=9000)
            (folder/'empty.json').write_text(json.dumps({'runtimes':[profile]}))
            scenario = 'text'
            before = len(calls)
            session = run('/runtime use other\nfirst task\n/runtime use http\nsecond task\n/quit', repl=True)
            assert session.returncode == 0 and 'named answer' in session.stdout and 'review confirmed' in session.stdout, session
            assert len(normal.bodies)==1 and not normal.bodies[0].get('stream') and len(calls)==before+1
        finally:
            normal.close()
    print('PASS normal review, text disconnect, split credential, incomplete/invalid/hidden tool batches, confirmed tool receipts')


def benchmark(folder, args):
    cap = json.loads(args.capture.read_bytes())
    reference = json.loads((ROOT/'docs/evidence/cloud-draft-review-20261125.json').read_bytes())
    assert digest(args.model) == reference['model_sha256'] == cap['model_sha256']
    expected = reference['live_observation']
    assert (cap['live']['input_sha256'],cap['live']['output_ids']) == (expected['input_sha256'],expected['output_ids'])
    trace = [(offset,base64.b64decode(data,validate=True)) for offset,data in cap['trace']]
    timeline = {}
    def source(body):
        timeline['source'] = monotonic_ns()
        return trace
    command = [str(args.binary),'--model',str(args.model),'--backend',str(args.backend),
               '--threads','4','--gpu-layers','99','--review-sse','wait-all']
    rows = []
    def record_end(at):
        timeline['end'] = at
    with deployment(folder,command,source,record_end) as (run,bridge,_,calls):
        for pair in range(args.pairs+1):
            for mode in (('wait-all','adaptive') if pair%2==0 else ('adaptive','wait-all')):
                command[-1]=mode
                events=[]
                bridge.review_observer=lambda at,row:events.append((at,row))
                started=monotonic_ns()
                result=run('Review the fixed warehouse handover.')
                end=monotonic_ns()
                assert result.returncode==0,(result.stdout,result.stderr)
                ids=[e['id'] for _,e in events if e['event']=='token']
                text=''.join(e['text'] for _,e in events if e['event']=='token')
                assert text in result.stdout and events[-1][1]['event']=='done'
                first=next(at for at,e in events if e['event']=='token')
                done=events[-1][1]
                early=sum(at < timeline['end'] for at,e in events if e['event']=='drafted')
                assert timeline['end'] <= first <= end
                if mode=='wait-all':
                    assert early==0 and done['reused']==0
                assert ids==expected['output_ids'] and done['input_sha256']==expected['input_sha256']
                rows.append(dict(pair=pair,warmup=pair==0,mode=mode,first_ms=(first-started)/1e6,
                    task_ms=(end-started)/1e6,after_end_ms=(first-timeline['end'])/1e6,early=early,
                    source_to_first_ms=(first-timeline['source'])/1e6,
                    reused=done['reused'],evaluated=done['evaluated'],output_ids=ids,input_sha256=done['input_sha256']))
            print('pair',pair,'verified',flush=True)
        assert len(calls)==len(rows)
    sources=['tests/agentctl.c','tests/agent_llm.c','tests/agent_json.c','tests/agent_http.c','tools/gateway_sse.py',
             'tools/inference_gateway.py','tools/native_review_process.py','tests/test_gateway_sse.py']
    return dict(experiment='E110',measured_on='2026-11-29',scope='Mac Metal; real C agentctl, loopback mTLS and timed E78 provider replay',
        limits=['One archived source, no new cloud calls. Cold reviewer startup and CLI exit included.',
                'First token observed at the native reviewer. Terminal answer displayed only after validation.'],
        capture_sha256=digest(args.capture),model_sha256=digest(args.model),draftctl_sha256=digest(args.binary),
        platform=dict(system=platform.system(),arch=platform.machine(),macos=platform.mac_ver()[0]),
        engine=cap['engine'],sampling='32-token local review; one warmup pair, alternating order; nearest-rank p95',
        agentctl_sha256=digest(BINARY),source_sha256={p:digest(ROOT/p) for p in sources},rows=rows)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture',type=Path)
    parser.add_argument('--model',type=Path)
    parser.add_argument('--backend',type=Path)
    parser.add_argument('--binary',type=Path,default=ROOT/'build/draftctl')
    parser.add_argument('--out',type=Path)
    parser.add_argument('--pairs',type=int,default=20)
    opts=parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        if opts.capture:
            if not opts.model or not opts.backend or not opts.out or opts.out.exists() or not 1<=opts.pairs<=100:
                parser.error('benchmark requires model, backend and new output')
            result=benchmark(Path(temp),opts)
            with opts.out.open('x') as f:
                json.dump(result,f,indent=2)
                f.write('\n')
        else:
            script_cases(Path(temp))
