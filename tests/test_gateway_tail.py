"""E112 clock and first-token checks; optional real native session isolation."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import unittest
import tempfile
from threading import Thread
from bench_gateway_tail import decomposition, shared_ns
from gateway_sse import DONE,event


class ClockTests(unittest.TestCase):
    def test_shared_clock_in_an_independent_interpreter(self):
        before=shared_ns()
        stamp=int(subprocess.check_output([sys.executable,'-c',
            'import time;print(time.clock_gettime_ns(time.CLOCK_MONOTONIC))']))
        self.assertLessEqual(before,stamp)
        self.assertLessEqual(stamp,shared_ns())

    def test_nonoverlapping_intervals(self):
        p=dict(terminal_ns=20,final_ns=25,select_ns=100,emit_ns=120,
               decode_ns=12,sync_ns=52,logits_ns=2,scan_ns=6)
        result=decomposition(10,15,125,p)
        self.assertAlmostEqual(sum(result.values()),115/1e6)
        self.assertEqual(result['prompt_other'],11/1e6)
        self.assertEqual(result['first_other'],12/1e6)
        with self.assertRaises(ValueError):
            decomposition(17,15,125,p)
        with self.assertRaises(ValueError):
            decomposition(10,15,125,dict(p,sync_ns=70))


def native_cases(args):
    base=[str(args.binary.resolve()),'--model',str(args.model),'--backend',str(args.backend),
          '--gpu-layers','99','--threads','4','--review-sse','adaptive']
    def invoke(wire,resident):
        p=subprocess.run(base+(['--review-resident'] if resident else []),input=wire,capture_output=True,timeout=90)
        rows=[json.loads(s) for s in p.stdout.splitlines()]
        return p.returncode,rows
    def stream(content): return event({'content':content})+event({},'stop')+DONE
    a,b=stream('Crate A contains one cup.'),stream('Crate B contains eighteen cups.')
    expectations=[]
    for content in (a,b):
        code,rows=invoke(content,False)
        assert code==0
        done=next(r for r in rows if r['event']=='done')
        expectations.append((done['input_sha256'],done['output_sha256']))
    code,rows=invoke(b'BEGIN\n'+a+b'BEGIN\n'+b+b'BEGIN\n'+a,True)
    assert code==0 and [(r['input_sha256'],r['output_sha256']) for r in rows if r['event']=='done']==expectations+expectations[:1]
    assert sum(r['event']=='idle' for r in rows)==3
    code,rows=invoke(b'BEGIN\n'+a+b'BEGIN\n'+event({'content':'partial'}),True)
    assert code and sum(r['event']=='done' for r in rows)==sum(r['event']=='idle' for r in rows)==1
    print('PASS native reviewer: fresh sessions, A/B/A, prior commit preserved and truncated task rejected')


def two_process_fixture(args):
    from bench_gateway_lengths import bench
    # Exercise the corrected E111 clock at the actual gateway/monitor boundaries.
    class Source(BaseHTTPRequestHandler):
        def log_message(self,*_): pass

        def do_POST(self):
            self.rfile.read(int(self.headers['Content-Length']))
            self.send_response(200)
            self.send_header('Content-Type','text/event-stream')
            self.end_headers()
            usage=b'data: {"choices":[],"model":"fixture","usage":{"completion_tokens":2}}\n\n'
            self.wfile.write(event({'content':'Two cups.'},'stop')+usage+DONE)

    with tempfile.TemporaryDirectory() as name, ThreadingHTTPServer(('127.0.0.1',0),Source) as server:
        folder=Path(name)
        key=folder/'key'
        key.touch(mode=0o600)
        key.write_text('offline-fixture-credential')
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            opts=argparse.Namespace(out=folder/'runs',binary=args.binary.resolve(),model=args.model,backend=args.backend,
                                    mock_port=server.server_port,key_file=key, pairs=0, date='synthetic',resume=False)
            bench(opts)
            result=json.loads((opts.out/'result.json').read_bytes())
            assert result['clock']=='CLOCK_MONOTONIC' and result['upstream']=='mock' and not result['failures']
            assert len(result['rows'])==6 and all(0<=r['after_end_ms']<=r['first_ms']<=r['task_ms'] for r in result['rows'])
        finally:
            server.shutdown()
    print('PASS repaired live/replay runner with a loopback fixture and two separate process clocks')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('binary','model','backend'): p.add_argument('--'+name,type=Path)
    args=p.parse_args()
    if args.binary:
        native_cases(args)
        two_process_fixture(args)
    else: unittest.main(argv=[sys.argv[0]])
