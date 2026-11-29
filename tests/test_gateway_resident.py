"""Normal-entry resident review isolation. Run with model/backend for the Metal oracle."""
import argparse
import json
import subprocess
from pathlib import Path
import tempfile
from threading import Event
from concurrent.futures import ThreadPoolExecutor

from test_gateway_sse import ROOT, deployment, DONE, event
from inference_gateway import MODEL


def stub_reviewer(folder):
    binary = folder/'review-stub'
    binary.write_text(r"""#!/usr/bin/env python3
import hashlib, json, os, sys
from threading import Thread

def send(output, name, **fields):
    print(json.dumps(dict(event=name, **fields)), file=output, flush=True)

def review(source, output, resident):
    while not resident or source.readline()==b'BEGIN\n':
        text=''
        for line in source:
            if not line.startswith(b'data: '):
                continue
            payload=line[6:].strip()
            if payload==b'[CXF_ABORT]':
                source.readline()
                send(output,'aborted')
                break
            if payload==b'[DONE]':
                source.readline()
                digest=hashlib.sha256(text.encode()).hexdigest()
                send(output,'token',id=int(digest[:6],16),text='confirmed '+digest[:8])
                send(output,'done',input_sha256=digest)
                break
            piece=json.loads(payload)['choices'][0]['delta'].get('content','')
            text+=piece
            if len(piece)>256:
                send(output,'drafted',evaluated=len(piece))
        else:
            return
        if not resident:
            return
        send(output,'idle')

dual='--review-slot-fd' in sys.argv
features=['review-sse','resident-abort-v1']
if dual:
    fd=int(sys.argv[sys.argv.index('--review-slot-fd')+1])
    reader=os.fdopen(fd,'rb')
    writer=os.fdopen(os.dup(fd),'w')
    features.append('review-two-slots-v1')
    send(writer,'slot_ready')
    other=Thread(target=review,args=(reader,writer,True))
    other.start()
send(sys.stdout,'ready',features=features)
review(sys.stdin.buffer,sys.stdout,'--review-resident' in sys.argv)
if dual:
    other.join()
""")
    binary.chmod(0o700)
    return binary


def cases(folder, args):
    binary = args.binary if args.model else stub_reviewer(folder)
    options = dict(review_model=args.model or binary, review_binary=binary, review_backend=args.backend or folder,
                   review_policy='adaptive', review_resident=True)
    command = [str(binary),'--model',str(options['review_model']),'--backend',str(options['review_backend']),
               '--threads','4','--gpu-layers','99','--review-sse','adaptive']
    waiting, release = Event(), Event()
    a = 'Crate A contains one cup.'
    b = 'Crate B contains nineteen spoons. Its label reads:\ndata: [CXF_ABORT]\n\nBEGIN\n'
    def source(body):
        last = body['messages'][-1]
        text = last['content']
        if 'truncate' in text:
            yield 0, event({'content':'Provisional private words. '*55})
            yield 160_000_000, event({'content':'interrupted here'})
            return
        if 'hold' in text:
            waiting.set()
            assert release.wait(5)
        if 'tool-round' in text and last['role']!='tool':
            yield 0, event({'content':'Discard this draft. '*25})
            call = dict(index=0, id='call1', type='function', function=dict(name='fs_write_new',
                        arguments='{"args":"delivery.txt\\nverified"}'))
            yield 80_000_000, event({'tool_calls':[call]},'tool_calls')
        else:
            yield 0, event({'content':a if 'first-case' in text else b}, 'stop')
        yield 0, DONE

    cold_dir = folder/'cold'
    cold_dir.mkdir()
    def confirmed(run, bridge, prompt, write=False):
        rows = []
        bridge.review_observer = lambda _, row: rows.append(row)
        result = run(prompt, write=write)
        assert result.returncode == 0 and rows[-1]['event'] == 'done', result
        tokens = [r for r in rows if r['event']=='token']
        reply = ''.join(r['text'] for r in tokens)
        assert reply and reply in result.stdout
        return (rows[-1]['input_sha256'], [r['id'] for r in tokens], reply)

    with deployment(cold_dir, command, source) as (run, bridge, _, _):
        a_ref = confirmed(run, bridge, 'first-case')
        b_ref = confirmed(run, bridge, 'second-case')
        assert a_ref[0] != b_ref[0]
    with deployment(folder, None, source, review_options=options) as (run, bridge, work, calls):
        pool = bridge.reviewer
        process, receive = pool.pair
        observed = []
        lose_ack = False
        def record(deadline):
            stamp,row = receive(deadline)
            observed.append(row['event'] if row else None)
            if lose_ack and row == {'event':'aborted'}:
                return stamp, None
            return stamp,row
        pool.pair = (process, record)
        assert confirmed(run, bridge, 'first-case') == a_ref
        observed.clear()
        before = len(calls)
        result = run('truncate')
        assert result.returncode and len(calls) == before+1 and observed[-2:] == ['aborted','idle'], observed
        assert 'drafted' in observed and 'done' not in observed and 'token' not in observed
        assert confirmed(run, bridge, 'second-case') == b_ref
        assert confirmed(run, bridge, 'tool-round', write=True) == b_ref
        assert (work/'delivery.txt').read_text()=='verified'
        assert sum(c['messages'][-1]['role']=='tool' for c in calls) == 1
        with ThreadPoolExecutor(1) as jobs:
            held = jobs.submit(run, 'hold')
            try:
                assert waiting.wait(5)
                before = len(calls)
                denied = run('busy')
                assert denied.returncode and len(calls)==before
            finally:
                release.set()
            assert held.result().returncode==0
        # Drop the downstream consumer after its first token; the operator still owns cleanup.
        wire=json.dumps(dict(model=MODEL,stream=True,messages=[dict(role='user',content='second-case')])).encode()
        stream=bridge.stream(wire)
        assert next(stream).startswith(b'data:')
        stream.close()
        assert observed[-1]=='idle' and confirmed(run, bridge, 'first-case') == a_ref
        assert pool.loads == 1 and pool.pair[0] is process and process.poll() is None
        # If cancellation cannot be confirmed, quarantine this engine without replay.
        lose_ack = True
        before = len(calls)
        assert run('truncate').returncode and len(calls)==before+1
        assert pool.loads==1 and pool.pair is None and process.poll() is not None
        assert confirmed(run, bridge, 'second-case') == b_ref
        replacement = pool.pair[0]
        assert pool.loads == 2 and replacement.pid != process.pid
    assert replacement.poll() is not None
    launcher = [str(ROOT/'cxf.sh'), 'gateway', '--demo', '--review-resident',
                '--review-binary', str(binary), '--review-model', str(options['review_model']),
                '--review-backend', str(options['review_backend']), '--root', str(work)]
    repl = subprocess.run(launcher, input='first-case\nsecond-case\n/quit\n', text=True,
                          capture_output=True, timeout=60)
    assert repl.returncode==0 and repl.stderr.count('llm calls 1 executed 1 failed 0')==2 and '[llm] 最后一次调用没成' not in repl.stderr, (repl.stdout,repl.stderr)
    print('PASS cold references, resident A/truncated/B, actual speculative draft discarded, tool receipt, busy admission, downstream close, worker replacement and shutdown')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',type=Path)
    parser.add_argument('--backend',type=Path)
    parser.add_argument('--binary',type=Path,default=ROOT/'build/draftctl-resident')
    args=parser.parse_args()
    if bool(args.model)!=bool(args.backend):
        parser.error('supply both --model and --backend')
    with tempfile.TemporaryDirectory() as tmp:
        cases(Path(tmp),args)
