#!/usr/bin/env python3
"""Linux address-change and TLS reuse acceptance with a real fs.read executor."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import platform
import shutil
import socket
import sqlite3
import ssl
import statistics
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from test_linux_worker import certificates, client, read_ready, rpc

ROOT = Path(__file__).resolve().parents[1]
OLD, NEW = "127.0.0.2", "127.0.0.3"
FIXTURE_NAME = "worker.example.com"
JOB = bytes.fromhex("02" * 16)
PAYLOAD = b"note.txt"

# Fault injection is confined to this disposable launcher. It captures the exact
# already committed frame immediately before sending it, then exits the worker.
LAUNCHER = """
import os
from pathlib import Path
import sys
import linux_worker as rpc

mode, witness, *args = sys.argv[1:]
if mode == "drop":
    send = rpc.write_frame
    def drop_receipt(sock, data, deadline):
        if rpc.RECEIPT.unpack_from(data)[4] == 2:
            Path(witness).write_bytes(data)
            os._exit(81)
        send(sock, data, deadline)
    rpc.write_frame = drop_receipt
elif mode == "legacy":
    context = rpc.tls_context
    def legacy(*args, **kwargs):
        result = context(*args, **kwargs)
        result.set_alpn_protocols([])
        return result
    rpc.tls_context = legacy
sys.argv = [sys.argv[0], *args]
sys.exit(rpc.main())
"""


@contextmanager
def worker(base, fingerprint, address, port, mode="plain", ledger="ledger", executor=None):
    command = [sys.executable, "-c", LAUNCHER, mode, str(base / "lost"), "serve",
               "--listen", address, "--port", str(port), "--epoch", "7",
               "--root", str(base / "shared"), "--ledger-dir", str(base / ledger),
               "--executor", str(executor or base / "read"),
               "--client-sha256", fingerprint, "--ca", str(base / "ca.pem"),
               "--cert", str(base / "server.pem"), "--key", str(base / "server.key")]
    env = dict(os.environ, PYTHONPATH=str(ROOT / "tools"))
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=env, text=True) as proc:
        try:
            read_ready(proc, "worker ready")
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)


def port_for(address):
    with socket.socket() as sock:
        sock.bind((address, 0))
        return sock.getsockname()[1]


class ObservedPeer(rpc.Peer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.frames = []

    def exchange(self, identity, payload, command, deadline):
        self.frames.append((command, identity, self.channel.getpeername()[0]))
        return super().exchange(identity, payload, command, deadline)


def accept(base, fingerprint):
    cases = {}
    bind_port = port_for(OLD)
    settings = client(base, bind_port)
    settings.host = FIXTURE_NAME
    context = rpc.tls_context(settings, False)
    actual_getaddrinfo = socket.getaddrinfo
    answers = [OLD]
    lookups = []

    def lookup(host, *args):
        assert host == FIXTURE_NAME
        address = answers[0]
        lookups.append(address)
        return actual_getaddrinfo(address, *args)

    with patch.object(socket, "getaddrinfo", lookup), ObservedPeer(settings, context) as peer:
        with worker(base, fingerprint, OLD, bind_port, "drop") as original, ThreadPoolExecutor(1) as tasks:
            assert peer.request(JOB, 1, 1, PAYLOAD)[0] == rpc.OK
            assert peer.channel.selected_alpn_protocol() == rpc.ALPN
            assert peer.channel.getpeername()[0] == OLD and peer.handshakes == 1
            start = time.monotonic_ns()
            interrupted = tasks.submit(peer.request, JOB, 1, 2, PAYLOAD)
            assert original.wait(timeout=6) == 81
            with sqlite3.connect(base / "ledger/receipts.sqlite3") as db:
                stored = db.execute("SELECT status, receipt FROM operations WHERE op=2").fetchone()
            offset = rpc.RECEIPT.size
            assert stored == (rpc.OK, (base / "lost").read_bytes()[offset:])
            (base / "shared/note.txt").write_bytes(b"changed while worker switched address\n")
            # Force at least one reconnect to see the stale DNS result.
            limit = time.monotonic() + 3
            while lookups.count(OLD) < 2 and time.monotonic() < limit:
                time.sleep(0.01)
            assert lookups.count(OLD) >= 2
            with worker(base, fingerprint, NEW, bind_port):
                answers[:] = [NEW]
                assert interrupted.result(timeout=8) == stored
                cases["lost_receipt_after_address_change"] = {
                    "passed": True, "recovery_ns": time.monotonic_ns() - start,
                    "wire_commands": [x[0].decode() for x in peer.frames if x[1][-1] == 2],
                    "worker_addresses": [x[2] for x in peer.frames if x[1][-1] == 2],
                    "dns_answers": lookups[:],
                }
                assert cases["lost_receipt_after_address_change"]["wire_commands"] == ["CXR1", "CXQ1"]
                assert cases["lost_receipt_after_address_change"]["worker_addresses"] == [OLD, NEW]
                assert (base / "executed").read_bytes().splitlines() == [PAYLOAD, PAYLOAD]

                # Before a write, an unavailable address may be retried as execution.
                answers[:] = [OLD]
                initial_lookups = len(lookups)
                with ObservedPeer(settings, context) as fresh:
                    future = tasks.submit(fresh.request, JOB, 1, 3, PAYLOAD)
                    limit = time.monotonic() + 3
                    while len(lookups) == initial_lookups and time.monotonic() < limit:
                        time.sleep(0.01)
                    assert len(lookups) > initial_lookups and lookups[initial_lookups] == OLD
                    answers[:] = [NEW]
                    assert b"changed while worker switched" in future.result(timeout=8)[1]
                    assert fresh.frames == [(b"CXR1", (7, JOB, 1, 3), NEW)]
                cases["address_change_before_write"] = {"passed": True, "wire_commands": ["CXR1"]}

                assert peer.request(JOB, 1, 4, b"pending.txt") == (rpc.UNKNOWN, b"")
                before = (base / "executed").read_bytes()
                assert peer.request(JOB, 1, 4, b"pending.txt", receipt_only=True) == (rpc.UNKNOWN, b"")
                assert peer.request(JOB, 1, 5, PAYLOAD, receipt_only=True) == (rpc.UNKNOWN, b"")
                assert (base / "executed").read_bytes() == before
                assert [x[0] for x in peer.frames if x[1][-1] == 4] == [b"CXR1", b"CXQ1"]
                cases["pending_and_missing_queries_no_replay"] = {"passed": True}

                # Cap reuse at the negotiated frame budget; later work reconnects.
                handshake_before = peer.handshakes
                for _ in range(rpc.MAX_REQUESTS):
                    assert peer.request(JOB, 1, 2, PAYLOAD, receipt_only=True) == stored
                assert peer.handshakes == handshake_before + 1
                assert (base / "executed").read_bytes() == before
                cases["connection_frame_cap_reconnects"] = {"passed": True}

    with worker(base, fingerprint, NEW, bind_port, "legacy"):
        settings.host = NEW
        with ObservedPeer(settings, context) as peer:
            for _ in range(2):
                assert peer.request(JOB, 1, 2, PAYLOAD, receipt_only=True) == stored
            assert peer.handshakes == 2
        cases["single_frame_legacy_fallback"] = {"passed": True}

    # Exercise the real OS resolver and reject a certificate with the wrong SAN.
    port = port_for("127.0.0.1")
    with worker(base, fingerprint, "127.0.0.1", port):
        settings.port = port
        settings.host = "localhost"
        with ObservedPeer(settings, context) as peer:
            assert peer.request(JOB, 1, 2, PAYLOAD, receipt_only=True) == stored
        settings.server_name = "wrong.example.com"
        with ObservedPeer(settings, context) as peer:
            assert peer.request(JOB, 1, 6, PAYLOAD) == (rpc.UNKNOWN, b"")
            assert not peer.frames
        cases["dns_hostname_and_san_check"] = {"passed": True}
    return cases


def benchmark(base, fingerprint, read):
    """Matched serial blocks; both modes use the same real fresh-operation workload."""
    port = port_for("127.0.0.1")
    settings = client(base, port)
    context = rpc.tls_context(settings, False)
    rows = []
    with worker(base, fingerprint, "127.0.0.1", port, ledger="bench-ledger", executor=read):
        for block in range(11):
            modes = ("fresh", "reuse") if block % 2 == 0 else ("reuse", "fresh")
            for order, mode in enumerate(modes, 1):
                with rpc.Peer(settings, context, reuse=mode == "reuse") as peer:
                    for index in range(40):
                        job = bytes.fromhex("03" * 16) if mode == "fresh" else bytes.fromhex("04" * 16)
                        operation = 1 + block * 40 + index
                        opened = peer.handshakes
                        start = time.perf_counter_ns()
                        status, receipt = peer.request(job, 1, operation, PAYLOAD)
                        elapsed = time.perf_counter_ns() - start
                        rows.append({"block": block, "order": order, "mode": mode, "case": index + 1,
                                     "warmup": block == 0, "elapsed_ns": elapsed,
                                     "handshakes": peer.handshakes - opened, "status": chr(status),
                                     "receipt_sha256": sha256(receipt).hexdigest()})
    summary = {}
    for mode in ("fresh", "reuse"):
        samples = [row for row in rows if row["mode"] == mode and not row["warmup"]]
        latency = sorted(row["elapsed_ns"] for row in samples if row["status"] == "O")
        summary[mode] = {"samples": len(samples), "completed": len(latency),
                         "p50_ns": statistics.median(latency) if latency else None,
                         "p95_ns": latency[math.ceil(len(latency) * 0.95) - 1] if latency else None,
                         "handshakes": sum(row["handshakes"] for row in samples)}
    with sqlite3.connect(base / "bench-ledger/receipts.sqlite3") as db:
        count = db.execute("SELECT count(*) FROM operations WHERE status=?", (rpc.OK,)).fetchone()[0]
    return {
        "rows": rows, "summary": summary, "successful_ledger_rows": count,
        "platform": {"os": platform.freedesktop_os_release()["PRETTY_NAME"], "arch": platform.machine(),
                     "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
                     "tls": ssl.OPENSSL_VERSION},
        "source_sha256": {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in (
            "tools/linux_worker.py", "tests/test_linux_worker_reconnect.py", "tests/agent_worker_read.c",
            "tests/agent_basic.c", "tests/agent_policy.c")},
        "executor_sha256": sha256(read.read_bytes()).hexdigest(),
    }


def run_linux(args):
    with tempfile.TemporaryDirectory(prefix="cxfr-", dir="/tmp") as temp:
        base = Path(temp)
        for name in ("ledger", "bench-ledger", "shared"):
            (base / name).mkdir(mode=0o700)
        (base / "shared/note.txt").write_bytes(b"Linux worker TLS reuse fixture\n")
        (base / "shared/pending.txt").write_bytes(b"pending after real read\n")
        fingerprint = certificates(base)
        read = args.executor.resolve()
        observed = base / "read"
        observed.write_text(f"#!{sys.executable}\n" + f"""
from pathlib import Path
import subprocess
import sys
base = Path(__file__).parent
args = sys.stdin.buffer.read()
with (base / "executed").open("ab") as log:
    log.write(args + b"\\n")
status = subprocess.run([{str(read)!r}, sys.argv[1]], input=args).returncode
sys.exit(2 if args == b"pending.txt" else status)
""")
        observed.chmod(0o700)
        cases = accept(base, fingerprint)
        if args.out:
            args.out.write_text(json.dumps(cases, indent=2) + "\n")
        for name in cases:
            print("PASS", name, flush=True)
        if args.bench_out:
            result = benchmark(base, fingerprint, read)
            args.bench_out.write_text(json.dumps(result, indent=2) + "\n")
            print(json.dumps(result["summary"]), flush=True)
            assert result["successful_ledger_rows"] == len(result["rows"]) == 880
            assert len({row["receipt_sha256"] for row in result["rows"]}) == 1
            assert [result["summary"][key]["handshakes"] for key in ("fresh", "reuse")] == [400, 10]


def run_docker(args):
    paths = [
        "tools/linux_worker.py", "tests/test_linux_worker_reconnect.py", "tests/test_linux_worker.py",
        "tests/test_agentctl_repl.py", "tests/test_segment_cli.py", "tests/test_tool_names_cli.py",
        "tests/agent_worker_read.c", "tests/agent_basic.c", "tests/agent_basic.h", "tests/agent_caps.h",
        "tests/agent_policy.c", "tests/agent_policy.h", "tests/agent_sandbox.h", "include/cxf/base.h",
    ]
    with tempfile.TemporaryDirectory(prefix="cxfr-docker-", dir="/tmp") as temp:
        base = Path(temp).resolve()
        for item in paths:
            dest = base / item
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(ROOT / item, dest)
        command = ['cc -std=c11 -O2 -Iinclude -ffunction-sections -fdata-sections -Wl,--gc-sections '
                   'tests/agent_worker_read.c tests/agent_basic.c tests/agent_policy.c -o /fixture/executor',
                   'PYTHONDONTWRITEBYTECODE=1 python3 tests/test_linux_worker_reconnect.py --executor /fixture/executor --out /fixture/acceptance.json']
        if args.bench_out:
            command[1] += " --bench-out /fixture/benchmark.json"
        result = subprocess.run(["docker", "run", "--rm", "--network", "none", "--user",
                                 f"{os.getuid()}:{os.getgid()}", "-v", f"{base}:/fixture",
                                 "-w", "/fixture", args.docker_image, "sh", "-ec", "\n".join(command)])
        for source, dest in (("acceptance.json", args.out), ("benchmark.json", args.bench_out)):
            if dest and (base / source).exists():
                shutil.copy2(base / source, dest)
        result.check_returncode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docker-image")
    parser.add_argument("--executor", type=Path, default=ROOT / "build/cxf-worker-read")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--bench-out", type=Path)
    args = parser.parse_args()
    if args.docker_image:
        run_docker(args)
    elif sys.platform == "linux" and os.getuid() != 0:
        run_linux(args)
    else:
        parser.error("run as a Linux ordinary user or supply --docker-image")


if __name__ == "__main__":
    main()
