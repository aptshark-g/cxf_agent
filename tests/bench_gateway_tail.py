"""E112 offline E111 replay. No provider transport, credentials or live fallbacks."""
import argparse
import base64
from contextlib import contextmanager, closing, nullcontext
import json
import os
from pathlib import Path
import platform
import ssl
import subprocess
import sys
import tempfile
from threading import Thread
from time import monotonic, monotonic_ns, sleep

from bench_gateway_lengths import shared_ns, digest, prompt, save, fingerprint, BINARY, ROOT
from test_inference_gateway import certificates
from inference_gateway import Bridge, Server, PrivateHTTPS, ROUTE, MODEL, strict_json
from gateway_sse import review_turn
from native_review_process import native


class Replay:
    def __init__(self, folder):
        self.folder=folder

    def stream(self, body):
        task=json.loads((self.folder/'active.json').read_bytes())
        source=json.loads(Path(task['capture']).read_bytes())
        if fingerprint(body)!=source['request_sha256']:
            raise ValueError('request mismatch')
        frames=[(t,base64.b64decode(b,validate=True)) for t,b in source['frames']]
        start=shared_ns()
        jitter=0
        for t,frame in frames:
            sleep(max(0,(start+t-shared_ns())/1e9))
            old=monotonic_ns()
            at=shared_ns()
            jitter=max(jitter,abs(at-start-t))
            yield frame
        save(self.folder/(task['trial']+'.source'),dict(end=at,old=old,jitter_ms=jitter/1e6))


def gateway(folder,cert,pin):
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert/'server.pem',cert/'server.key')
    tls.load_verify_locations(cafile=cert/'ca.pem')
    tls.verify_mode=ssl.CERT_REQUIRED
    with Server(('127.0.0.1',0),Replay(folder),tls,[pin]) as s:
        print(s.server_port,flush=True)
        s.serve_forever()


class ReviewBridge(Bridge):
    resident=None
    trace=False

    def stream(self,body):
        if not self.trace and not self.resident:
            yield from super().stream(body)
            return
        conn=PrivateHTTPS(self.address,self.port,self.name,self.context,None)
        with closing(conn), (nullcontext(self.resident) if self.resident else native(self.review_command,shared_ns)) as (proc,rx):
            deadline=monotonic()+90
            if not self.resident:
                ready(rx)
            def terminal():
                self.terminal_ns=shared_ns()
            yield from review_turn(conn,ROUTE,body,strict_json,proc,rx,deadline,self.review_observer,
                                   resident=bool(self.resident),on_terminal=terminal if self.trace else None)


def ready(receive):
    _,row=receive(monotonic()+90)
    if not row or row.get('event')!='ready':
        raise ValueError('reviewer startup failed')


@contextmanager
def resident(bridge):
    at=shared_ns()
    with native(bridge.review_command+['--review-resident'],shared_ns) as pair:
        ready(pair[1])
        load_ms=(shared_ns()-at)/1e6
        bridge.resident=pair
        try:
            yield load_ms
        finally:
            bridge.resident=None


def decomposition(end,bridge_end,first,p):
    # These endpoints share the host's CLOCK_MONOTONIC, including the C process.
    submit,sync=p['decode_ns'],p['sync_ns']
    parts=dict(gateway_bridge=bridge_end-end,native_input=p['terminal_ns']-bridge_end,
               owner_wait=p['final_ns']-p['terminal_ns'],suffix_decode=submit,explicit_sync=sync,
               prompt_other=p['select_ns']-p['final_ns']-submit-sync,
               first_select=p['logits_ns']+p['scan_ns'],
               first_other=p['emit_ns']-p['select_ns']-p['logits_ns']-p['scan_ns'],
               output=first-p['emit_ns'])
    if min(parts.values())<0 or sum(parts.values())!=first-end:
        raise ValueError('invalid first-token timing partition')
    return {k:v/1e6 for k,v in parts.items()}


def trial(args,bridge,port,ref,mode,trace):
    folder=args.out
    tag=f"{mode}-{int(trace)}-{ref['block']:02d}-{ref['requested_lines']}"
    capture=args.captures/f"b{ref['block']:02d}-n{ref['requested_lines']:02d}"/'capture.json'
    assert digest(capture)==ref['capture_sha256']
    (folder/'active.json').write_text(json.dumps(dict(capture=str(capture.resolve()),trial=tag)))
    events=[]
    bridge.review_observer=lambda t,e: events.append((t,e))
    env={'CXF_LLM_URL':f'http://127.0.0.1:{port}{ROUTE}','CXF_LLM_MODEL':MODEL,'CXF_LLM_TIMEOUT_MS':'90000'}
    cmd=[str(BINARY),'--sse-review','--config',str(folder/'empty.json'),'--root',str(folder/'workspace'),
         '--model-scope','cloud','--cloud-egress','task']
    start=shared_ns()
    res=subprocess.run(cmd,input=prompt(ref['requested_lines'],ref['block'])+'\n',text=True,env=env,
                       capture_output=True,timeout=100)
    end=shared_ns()
    if res.returncode or not events or events[-1][1]['event']!='done':
        raise ValueError(f'{tag}: unconfirmed review (CLI exit {res.returncode})')
    source=json.loads((folder/(tag+'.source')).read_bytes())
    tokens=[(t,e) for t,e in events if e['event']=='token']
    first=tokens[0][0]
    done=events[-1][1]
    answer=''.join(e['text'] for _,e in tokens)
    assert done['input_sha256']==ref['input_sha256'] and fingerprint(answer.encode())==ref['answer_sha256']
    assert [e['id'] for _,e in tokens]==ref['output_ids'] and answer in res.stdout
    assert start<source['end']<=first<=end
    offset=shared_ns()-monotonic_ns()
    row=dict(block=ref['block'],warmup=ref['warmup'],mode=mode,trace=trace,provider_tokens=ref['provider_tokens'],
             task_ms=(end-start)/1e6,first_ms=(first-start)/1e6,after_end_ms=(first-source['end'])/1e6,
             legacy_bias_ms=(source['end']-source['old']-offset)/1e6,
             early=sum(t<source['end'] for t,e in events if e['event']=='drafted'),
             reused=done['reused'],evaluated=done['evaluated'],output_ids=ref['output_ids'],
             input_sha256=done['input_sha256'],answer_sha256=ref['answer_sha256'],capture_sha256=ref['capture_sha256'],
             jitter_ms=source['jitter_ms'])
    if trace:
        profiles=[e for _,e in events if e['event']=='first_profile']
        assert len(profiles)==1 and profiles[0]['eval_tokens']==done['evaluated']
        p=profiles[0]
        row.update(parts_ms=decomposition(source['end'],bridge.terminal_ns,first,p), decode_calls=p['decode_calls'],
                   logits_ms=p['logits_ns']/1e6,scan_ms=p['scan_ns']/1e6)
    save(folder/(tag+'.json'),row)
    return row


def run(a,cert):
    ref=json.loads((ROOT/'docs/evidence/gateway-live-lengths-20261129.json').read_bytes())
    assert digest(a.model)==ref['model_sha256'] and digest(a.original)==ref['draftctl_sha256']
    refs=[r for r in ref['rows'] if r['mode']=='adaptive']
    if a.smoke:
        refs=[r for r in refs if r['block']==0]
    pin=certificates(cert)
    with subprocess.Popen([sys.executable,'-B',__file__,'--gateway',str(cert),pin,'--out',str(a.out)],
                          stdout=subprocess.PIPE,text=True,env={}) as gw:
        try:
            port=int(gw.stdout.readline())
            bridge=ReviewBridge(argparse.Namespace(gateway='127.0.0.1',gateway_port=port,server_name='worker.example.com',
                ca=cert/'ca.pem',cert=cert/'controller.pem',key=cert/'controller.key',socks5_port=None,review_model=None))
            bridge.review_clock=shared_ns
            with Server(('127.0.0.1',0),bridge) as srv:
                Thread(target=srv.serve_forever,daemon=True).start()
                try:
                    return phases(a,refs,bridge,srv.server_port)
                finally:
                    srv.shutdown()
        finally:
            gw.terminate()


def phases(a,refs,bridge,port):
    rows,starts=[],[]
    low=[r for r in refs if r['block']<=10]
    high=[r for r in refs if r['block']>10]
    long=[r for r in refs if r['provider_tokens']==954]
    for mode,trace,group in [('restart',False,low),('resident',False,low+high),('restart',False,high),
                             ('original',False,long),('restart',True,long),('resident',True,long)]:
        if not group: continue
        bridge.trace=trace
        binary=a.original if mode=='original' else a.binary
        bridge.review_command=[str(binary.resolve()),'--model',str(a.model),'--backend',str(a.backend),
                               '--gpu-layers','99','--threads','4','--review-sse','adaptive']
        if trace: bridge.review_command.append('--trace-review-first')
        with (resident(bridge) if mode=='resident' else nullcontext()) as loaded:
            if loaded is not None: starts.append(dict(trace=trace,ms=loaded))
            for r in group:
                rows.append(trial(a,bridge,port,r,mode,trace))
        print(mode,'trace',trace,'completed',len(group),flush=True)
    return rows,starts


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--gateway',nargs=2,help=argparse.SUPPRESS)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--captures',type=Path,default=ROOT/'build/e111-flash-lengths')
    ap.add_argument('--model',type=Path)
    ap.add_argument('--backend',type=Path)
    ap.add_argument('--binary',type=Path,default=ROOT/'build/draftctl-e112')
    ap.add_argument('--original',type=Path,default=ROOT/'build/draftctl')
    ap.add_argument('--smoke',action='store_true')
    args=ap.parse_args()
    if args.gateway:
        gateway(args.out,Path(args.gateway[0]),args.gateway[1])
    else:
        os.umask(0o077)
        args.out.mkdir()
        (args.out/'workspace').mkdir()
        (args.out/'empty.json').write_text('{}')
        with tempfile.TemporaryDirectory() as tmp:
            rows,starts=run(args,Path(tmp))
        paths=['tools/draftctl.c','tools/draft_review_sse.c','src/llama.c','tests/bench_gateway_tail.py',
               'tools/gateway_sse.py','tools/inference_gateway.py','tools/native_review_process.py']
        save(args.out/'result.json',dict(experiment='E112',measured_on='2026-11-29',rows=rows,resident_startups=starts,
             clock='host CLOCK_MONOTONIC',python=platform.python_version(),macos=platform.mac_ver()[0],
             model_sha256=digest(args.model),agentctl_sha256=digest(BINARY),native_sha256=digest(args.binary),
             original_sha256=digest(args.original),source_sha256={f:digest(ROOT/f) for f in paths}))
