"""E113: regular agentctl and bridge against the immutable E111 gateway frames."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from threading import Thread

from bench_gateway_tail import BINARY, ROOT, Bridge, Server, certificates, digest, save, shared_ns, trial

SOURCES = ('tools/draftctl.c', 'tools/draft_review_sse.c', 'tools/draft_review_sse.h', 'src/llama.c',
           'tools/gateway_sse.py', 'tools/inference_gateway.py', 'tools/native_review_process.py',
           'tools/run_inference_gateway.py', 'tests/agentctl.c', 'tests/bench_gateway_tail.py',
           'tests/bench_gateway_resident.py')


def run(args, cert, port):
    source = ROOT/'docs/evidence/gateway-live-lengths-20261129.json'
    evidence = json.loads(source.read_bytes())
    assert digest(args.model) == evidence['model_sha256'] and digest(BINARY) == evidence['agentctl_sha256']
    refs = [r for r in evidence['rows'] if r['mode'] == 'adaptive']
    assert len(refs) == 60
    low = [r for r in refs if r['block'] <= 10]
    high = [r for r in refs if r['block'] > 10]
    config = argparse.Namespace(gateway='127.0.0.1', gateway_port=port, server_name='worker.example.com',
        ca=cert/'ca.pem', cert=cert/'controller.pem', key=cert/'controller.key', socks5_port=None,
        review_model=args.model, review_backend=args.backend, review_binary=args.binary, review_policy='adaptive')
    rows = []
    for mode, group in [('restart', low), ('resident', refs), ('restart', high)]:
        config.review_resident = mode == 'resident'
        start = shared_ns()
        bridge = Bridge(config, clock=shared_ns)
        if config.review_resident:
            preload_ms = (shared_ns()-start)/1e6
            process = bridge.reviewer.pair[0]
        with Server(('127.0.0.1', 0), bridge) as srv:
            Thread(target=srv.serve_forever, daemon=True).start()
            try:
                for ref in group:
                    row = trial(args, bridge, srv.server_port, ref, mode, False)
                    del row['legacy_bias_ms']
                    rows.append(row)
                    if config.review_resident:
                        assert bridge.reviewer.loads == 1 and bridge.reviewer.pair[0] is process and process.poll() is None
            finally:
                srv.shutdown()
        print(mode, len(group), flush=True)
    data = dict(experiment='E113', measured_on='2026-11-29', rows=rows, cloud_requests=0,
                resident_loads=1, resident_tasks=len(refs), preload_ms=preload_ms, macos=platform.mac_ver()[0],
                model_sha256=digest(args.model), agentctl_sha256=digest(BINARY), native_sha256=digest(args.binary),
                source_sha256={p:digest(ROOT/p) for p in SOURCES}, e111_sha256=digest(source))
    save(args.out/'result.json', data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--captures', type=Path, default=ROOT/'build/e111-flash-lengths')
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--backend', type=Path, required=True)
    parser.add_argument('--binary', type=Path, default=ROOT/'build/draftctl-resident')
    args = parser.parse_args()
    os.umask(0o077)
    args.out.mkdir()
    (args.out/'workspace').mkdir()
    (args.out/'empty.json').write_text('{}')
    with tempfile.TemporaryDirectory() as tmp:
        cert = Path(tmp)
        pin = certificates(cert)
        cmd = [sys.executable, '-B', str(ROOT/'tests/bench_gateway_tail.py'), '--gateway', tmp, pin,
               '--out', str(args.out)]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, env={}) as gateway:
            try:
                run(args, cert, int(gateway.stdout.readline()))
            finally:
                gateway.terminate()
