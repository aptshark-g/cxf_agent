"""E111: live agentctl review, then replay the very same gateway frames to wait-all."""
import argparse
import base64
from contextlib import contextmanager
import getpass
import hashlib
import json
import os
from pathlib import Path
import platform
import select
import ssl
import subprocess
import sys
import tempfile
from threading import Thread
from time import clock_gettime_ns, CLOCK_MONOTONIC, sleep

from test_gateway_sse import BINARY, ROOT, digest
from test_inference_gateway import MODEL, ROUTE, certificates
from inference_gateway import Bridge, Server, Upstream, credential, strict_json
from gateway_sse import DONE

COUNTS = (7, 24, 53)
BANDS = ('1–199', '200–549', '550+')
POLICIES = ('adaptive', 'wait-all')


def shared_ns():
    return clock_gettime_ns(CLOCK_MONOTONIC)


def band(tokens):
    if type(tokens) is not int or tokens <= 0:
        raise ValueError('provider completion token count required')
    return BANDS[0 if tokens < 200 else 1 if tokens < 550 else 2]


def save(path, data):
    with path.open('x', encoding='utf-8') as f:
        json.dump(data, f, separators=(',', ':'))
        f.write('\n')


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


class MeasuredUpstream(Upstream):
    """Measure the production gateway's sanitized egress, before its mTLS write."""
    def __init__(self, key, folder, mock_port):
        super().__init__(key, 1400, mock_port)
        self.folder = folder
        self.tokens = None
        self.actual_model = None

    def decode_frame(self, payload):
        frame = strict_json(payload)
        if isinstance(frame, dict) and 'choices' in frame:
            usage = frame.get('usage')
            if usage:
                tokens = usage['completion_tokens']
                band(tokens)
                if self.tokens not in (None, tokens):
                    raise ValueError('conflicting usage')
                self.tokens = tokens
            model = frame.get('model')
            if model and self.actual_model not in (None, model):
                raise ValueError('model changed in stream')
            if model:
                self.actual_model = model
        return frame

    def stream(self, body):
        action = json.loads((self.folder/'active.json').read_bytes())
        pair = self.folder/action['pair']
        mode = action['mode']
        # Each arm gets one request, even after a failure or lost acknowledgement.
        save(pair/(mode+'.started'), {'request_sha256':fingerprint(body)})
        elapsed = []
        start = shared_ns()
        capture = pair/'capture.json'
        if mode == 'adaptive':
            self.tokens = self.actual_model = None
            frames = []
            try:
                for frame in super().stream(body):
                    now = shared_ns()
                    frames.append((now-start, base64.b64encode(frame).decode('ascii')))
                    elapsed.append(now)
                    yield frame
            except (ValueError, OSError, EOFError) as error:
                save(pair/'gateway-error.json',dict(error_type=type(error).__name__,frames=len(frames),
                                                    duration_ms=(shared_ns()-start)/1e6))
                raise
            if not frames or not base64.b64decode(frames[-1][1]).endswith(DONE):
                raise ValueError('incomplete capture')
            band(self.tokens)
            save(capture, dict(frames=frames, completion_tokens=self.tokens, model=self.actual_model,
                               request_sha256=fingerprint(body)))
            jitter = 0
        elif mode == 'wait-all':
            cap = json.loads(capture.read_bytes())
            if cap['request_sha256'] != fingerprint(body):
                raise ValueError('replay request differs')
            jitter = 0
            for offset, wire in cap['frames']:
                frame = base64.b64decode(wire, validate=True)
                sleep(max(0, (start+offset-shared_ns())/1e9))
                now = shared_ns()
                elapsed.append(now)
                jitter = max(jitter, abs(now-start-offset))
                yield frame
        else:
            raise ValueError('unknown policy')
        save(pair/(mode+'.source.json'), dict(end_ns=elapsed[-1], frames=len(elapsed), jitter_ms=jitter/1e6))


def serve(args):
    folder = args.out
    cert = args.certs
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(cert/'server.pem', cert/'server.key')
    tls.load_verify_locations(cafile=cert/'ca.pem')
    tls.verify_mode = ssl.CERT_REQUIRED
    if args.key_file:
        key = credential(argparse.Namespace(key_stdin=False, key_file=args.key_file))
    else:
        key = getpass.getpass('Gateway credential (hidden): ')
    with Server(('127.0.0.1',0), MeasuredUpstream(key,folder,args.mock_port),tls,[args.pin]) as server:
        print(server.server_port, flush=True)
        server.serve_forever()


@contextmanager
def controller(args, cert, pin):
    command = [sys.executable, '-B', __file__, '--serve', '--certs', str(cert), '--pin', pin,
               '--out', str(args.out)]
    if args.key_file:
        command.extend(['--key-file', str(args.key_file)])
    if args.mock_port:
        command.extend(['--mock-port', str(args.mock_port)])
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as gateway:
        try:
            if not select.select([gateway.stdout], [], [], 180)[0]:
                raise TimeoutError('gateway startup deadline')
            port = int(gateway.stdout.readline().strip())
            bridge = Bridge(argparse.Namespace(gateway='127.0.0.1',gateway_port=port,
                server_name='worker.example.com',ca=cert/'ca.pem',cert=cert/'controller.pem',
                key=cert/'controller.key',socks5_port=None,review_model=None))
            bridge.review_clock=shared_ns
            bridge.review_command=[str(args.binary), '--model',str(args.model),'--backend',str(args.backend),
                                   '--gpu-layers','99','--threads','4','--review-sse','adaptive']
            with Server(('127.0.0.1',0),bridge) as server:
                Thread(target=server.serve_forever,daemon=True).start()
                try:
                    yield bridge, server.server_port
                finally:
                    server.shutdown()
        finally:
            gateway.terminate()


def prompt(lines, block):
    return (f'Create a synthetic warehouse handover for batch {block}. No tools. Output exactly {lines} lines. '
            'Each line must follow this literal pattern: "Bay N: two crates held twelve cups each; dispatch recorded twenty-four cups." '
            f'Replace N with successive integers from 1 to {lines}. No introduction, blank lines, summary, abbreviations or omissions.')


def run_arm(args, bridge, port, pair, mode, task):
    active = args.out/'active.json'
    active.write_text(json.dumps(dict(pair=pair.name,mode=mode)))
    bridge.review_command[-1]=mode
    events=[]
    bridge.review_observer=lambda t,e:events.append((t,e))
    command=[str(BINARY),'--sse-review','--config',str(args.out/'empty.json'),'--root',str(args.out/'empty'),
             '--model-scope','cloud','--cloud-egress','task']
    env={'CXF_LLM_URL':f'http://127.0.0.1:{port}{ROUTE}','CXF_LLM_MODEL':MODEL,'CXF_LLM_TIMEOUT_MS':'90000'}
    start=shared_ns()
    proc=subprocess.run(command,input=task+'\n',text=True,env=env,capture_output=True,timeout=100)
    end=shared_ns()
    if proc.returncode or not events or events[-1][1].get('event') != 'done':
        raise RuntimeError(f'{pair.name}/{mode} incomplete (CLI exit {proc.returncode}); original request will not be repeated')
    source_path=pair/(mode+'.source.json')
    for _ in range(100):
        if source_path.exists():
            break
        sleep(.01)
    source=json.loads(source_path.read_bytes())
    tokens=[(t,e) for t,e in events if e['event']=='token']
    first=tokens[0][0]
    answer=''.join(e['text'] for _,e in tokens)
    done=events[-1][1]
    if not answer or answer not in proc.stdout or not start < source['end_ns'] <= first <= end:
        raise ValueError('unconfirmed CLI answer or invalid timing')
    row=dict(mode=mode,first_ms=(first-start)/1e6,after_end_ms=(first-source['end_ns'])/1e6,
             task_ms=(end-start)/1e6,early=sum(t<source['end_ns'] for t,e in events if e['event']=='drafted'),
             reused=done['reused'], evaluated=done['evaluated'], input_sha256=done['input_sha256'],
             output_ids=[e['id'] for _,e in tokens],answer_sha256=fingerprint(answer.encode()),
             frames=source['frames'],max_replay_jitter_ms=source['jitter_ms'])
    save(pair/(mode+'.json'),row)
    return row


def verify(live, replay):
    if any(live[k]!=replay[k] for k in ('input_sha256','output_ids','answer_sha256','frames')):
        raise ValueError('final prompt, review tokens, text or frame count differ')
    if replay['early'] or replay['reused'] or live['reused']+live['evaluated'] != replay['evaluated']:
        raise ValueError('prefill accounting mismatch')


def measured_arm(args, bridge, port, pair, mode, task):
    result=pair/(mode+'.json')
    if result.exists():
        return json.loads(result.read_bytes())
    # Absence of a result after dispatch cannot authorize another inference.
    if (pair/(mode+'.started')).exists() or (pair/(mode+'.failure')).exists():
        return None
    try:
        return run_arm(args,bridge,port,pair,mode,task)
    except (RuntimeError,ValueError,TimeoutError,subprocess.TimeoutExpired) as exc:
        save(pair/(mode+'.failure'),dict(status='unknown',error_type=type(exc).__name__))
        return None


def bench(args):
    if not args.resume:
        args.out.mkdir(mode=0o700)
        (args.out/'empty').mkdir()
        (args.out/'empty.json').write_text('{}')
        (args.out/'clock').write_text('CLOCK_MONOTONIC')
    if (args.out/'result.json').exists() or not (args.out/'empty.json').is_file():
        raise ValueError('expected an unfinished benchmark directory')
    if not (args.out/'clock').is_file() or (args.out/'clock').read_text()!='CLOCK_MONOTONIC':
        raise ValueError('incompatible historical clock domain')
    rows,failures=[],[]
    consecutive=0
    with tempfile.TemporaryDirectory() as name:
        cert=Path(name)
        with controller(args,cert,certificates(cert)) as (bridge,port):
            for block in range(args.pairs+1):
                for lines in COUNTS[block%3:]+COUNTS[:block%3]:
                    pair=args.out/f'b{block:02d}-n{lines:02d}'
                    pair.mkdir(exist_ok=args.resume)
                    task=prompt(lines,block)
                    live=measured_arm(args,bridge,port,pair,'adaptive',task)
                    replay=None
                    if (pair/'capture.json').exists():
                        replay=measured_arm(args,bridge,port,pair,'wait-all',task)
                    if live is None or replay is None:
                        failures.append(dict(block=block,requested_lines=lines,
                            live_confirmed=live is not None,capture_confirmed=(pair/'capture.json').exists(),
                            replay_confirmed=replay is not None, status='unknown'))
                        print(pair.name,'incomplete, retained; no retry',flush=True)
                        consecutive+=1
                        if consecutive>=3:
                            raise RuntimeError('three consecutive incomplete pairs; stopped')
                        continue
                    consecutive=0
                    verify(live,replay)
                    cap=json.loads((pair/'capture.json').read_bytes())
                    for arm in (live,replay):
                        rows.append(dict(block=block,warmup=block==0,requested_lines=lines,
                                         band=band(cap['completion_tokens']),provider_tokens=cap['completion_tokens'],
                                         capture_sha256=digest(pair/'capture.json'), **arm))
                    print(pair.name,cap['completion_tokens'],'tokens, verified',flush=True)
    files=['tests/bench_gateway_lengths.py','tools/gateway_sse.py','tools/inference_gateway.py',
           'tools/draftctl.c','tests/agent_llm.c','tests/agentctl.c','tools/native_review_process.py']
    save(args.out/'result.json',dict(experiment='E111',measured_on=args.date,
         upstream='mock' if args.mock_port else 'DeepSeek Flash HTTPS',requested_model=MODEL,
         provider_model=cap['model'],macos=platform.mac_ver()[0],arch=platform.machine(),model_sha256=digest(args.model),
         agentctl_sha256=digest(BINARY),draftctl_sha256=digest(args.binary),source_sha256={f:digest(ROOT/f) for f in files},
         clock='CLOCK_MONOTONIC',failures=failures,rows=rows))


if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--model',type=Path)
    parser.add_argument('--backend',type=Path)
    parser.add_argument('--binary',type=Path,default=ROOT/'build/draftctl')
    parser.add_argument('--key-file',type=Path)
    parser.add_argument('--resume',action='store_true',help='reuse sealed local results, skip any previously started unconfirmed arm')
    parser.add_argument('--pairs',type=int,default=20)
    parser.add_argument('--date',default='2026-11-29')
    parser.add_argument('--serve',action='store_true',help=argparse.SUPPRESS)
    parser.add_argument('--certs',type=Path,help=argparse.SUPPRESS)
    parser.add_argument('--pin',help=argparse.SUPPRESS)
    parser.add_argument('--mock-port',type=int,help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.serve:
        serve(args)
    elif args.model and args.backend and 1<=args.pairs<=30:
        bench(args)
    else:
        parser.error('model, backend and 1–30 pairs required')
