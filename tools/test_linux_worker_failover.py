#!/usr/bin/env python3
"""Reproduce a confirmed read and a receipt-only move between two worker addresses."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from unittest.mock import patch

import linux_worker as rpc

PAYLOAD = b"note.txt"
TEST_BODY = b"cxf read-only failover fixture\n"
DROP_EXIT = 73


def write_json(path, data, mode="w"):
    with path.open(mode) as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def append(path, data):
    with path.open("a") as stream:
        stream.write(json.dumps(data) + "\n")


def job_id(value):
    if len(value) != 32 or any(ch not in "0123456789abcdef" for ch in value) or not int(value, 16):
        raise argparse.ArgumentTypeError("expected a nonzero lowercase 32-digit hexadecimal job ID")
    return value


def port(value):
    number = int(value)
    if not 0 < number <= 65535:
        raise argparse.ArgumentTypeError("expected a TCP port from 1 to 65535")
    return number


class RunExecutor:
    """Witness invocations of the real reader, including its process duration."""

    def __init__(self, state, operations):
        self.state = state
        self.operations = operations

    def __getattr__(self, name):
        return getattr(subprocess, name)

    def run(self, *args, **kwargs):
        begin = time.monotonic_ns()
        try:
            return subprocess.run(*args, **kwargs)
        finally:
            job, task, op = self.operations.identity
            append(self.state / "executions.jsonl", dict(
                job=job.hex(), task=task, op=op, elapsed_ns=time.monotonic_ns()-begin))


def worker_child(args):
    state = args.workdir
    config = json.loads((state / "fixture.json").read_text())
    settings = argparse.Namespace(**config[args.side])
    for name in ("root", "ledger_dir", "executor", "ca", "cert", "key"):
        setattr(settings, name, Path(getattr(settings, name)))
    settings.client_sha256 = bytes.fromhex(settings.client_sha256)
    operations = threading.local()
    execute, send = rpc.execute, rpc.write_frame

    def execute_witness(cfg, ledger, identity, payload):
        operations.identity = identity[1:]
        return execute(cfg, ledger, identity, payload)

    def drop_reply(channel, frame, deadline):
        magic, epoch, job, task, op, status, size = rpc.RECEIPT.unpack_from(frame)
        if args.side == "old" and (magic, epoch, job.hex(), task, op, status) == (
                b"CXS1", 1, config["job"], 1, 2, rpc.OK):
            assert size and len(frame) == rpc.RECEIPT.size + size
            (state / "dropped-receipt.bin").write_bytes(frame[rpc.RECEIPT.size:])
            append(state / "server-events.jsonl", dict(event="receipt_dropped", at_ns=time.monotonic_ns()))
            os._exit(DROP_EXIT)
        send(channel, frame, deadline)

    with patch.object(rpc, "execute", execute_witness), patch.object(rpc, "write_frame", drop_reply), \
         patch.object(rpc, "subprocess", RunExecutor(state, operations)):
        rpc.serve(settings)


def launch_worker(state, side, processes, deadline):
    log_path = state / (side + ".log")
    with log_path.open("w") as log:
        child = subprocess.Popen([sys.executable, __file__, "_worker", str(state), side],
                                 stdout=log, stderr=subprocess.STDOUT)
    processes.append(child)
    while time.monotonic() < deadline:
        if "worker ready" in log_path.read_text():
            append(state / "server-events.jsonl", dict(event=side + "_ready", at_ns=time.monotonic_ns()))
            return child
        if child.poll() is not None:
            break
        time.sleep(0.015)
    raise RuntimeError(side + " worker failed to start, see " + str(log_path))


def linux_fixture(args):
    if sys.platform != "linux" or os.getuid() == 0:
        raise ValueError("run the disposable fixture under an unprivileged Linux user")
    if (args.old_bind, args.old_port) == (args.new_bind, args.new_port):
        raise ValueError("the fixture requires two listeners")
    state = args.workdir.resolve()
    state.mkdir(mode=0o700)
    (state / "shared").mkdir(mode=0o700)
    (state / "ledger").mkdir(mode=0o700)
    (state / "shared/note.txt").write_bytes(TEST_BODY)
    pin = sha256(rpc.ssl.PEM_cert_to_DER_cert(args.client_cert.read_text())).hexdigest()
    common = dict(root=str(state / "shared"), ledger_dir=str(state / "ledger"), epoch=1,
                  executor=str(args.executor.resolve(strict=True)), ca=str(args.ca.resolve(strict=True)),
                  cert=str(args.cert.resolve(strict=True)), key=str(args.key.resolve(strict=True)),
                  client_sha256=pin)
    write_json(state / "fixture.json", dict(job=args.job, warm=args.warm,
        old=dict(common, listen=str(args.old_bind), port=args.old_port),
        new=dict(common, listen=str(args.new_bind), port=args.new_port)))
    deadline = time.monotonic() + args.lifetime
    processes = []

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    try:
        old = launch_worker(state, "old", processes, deadline)
        if args.warm:
            launch_worker(state, "new", processes, deadline)
        (state / "ready").touch()
        print("fixture ready", flush=True)
        code = old.wait(timeout=rpc.time_left(deadline))
        if code != DROP_EXIT or not (state / "dropped-receipt.bin").exists():
            raise RuntimeError("old worker exited outside the planned committed-receipt fault")
        if not args.warm:
            launch_worker(state, "new", processes, deadline)
        while time.monotonic() < deadline and not (state / "stop").exists():
            time.sleep(.05)
    finally:
        for child in processes:
            if child.poll() is None:
                child.terminate()
        for child in processes:
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


class Trace:
    def __init__(self):
        self.operation = 1
        self.stream = []
        self.sends = []

    @contextmanager
    def span(self, phase):
        start = time.monotonic_ns()
        failed = False
        try:
            yield
        except BaseException:
            failed = True
            raise
        finally:
            self.stream.append(dict(op=self.operation, phase=phase, start_ns=start,
                                    elapsed_ns=time.monotonic_ns()-start, failed=failed))


def observed_read(args, trace):
    lookup = socket.getaddrinfo

    class Socket(socket.socket):
        def connect(self, address):
            with trace.span("tcp_connect"):
                return super().connect(address)

    class SocketAPI:
        socket = Socket

        def __getattr__(self, name):
            return getattr(socket, name)

        def getaddrinfo(self, hostname, *options):
            with trace.span("resolve"):
                second = any(row["marker"] == "CXR1" and row["op"] == 2 for row in trace.sends)
                endpoint = args.new if second else args.old
                return lookup(str(endpoint), *options)

    class Clock:
        monotonic = staticmethod(time.monotonic)

        @staticmethod
        def sleep(seconds):
            with trace.span("retry_sleep"):
                time.sleep(seconds)

    class TLS:
        def __init__(self, ctx):
            self.ctx = ctx

        def wrap_socket(self, *params, **flags):
            with trace.span("mtls"):
                return self.ctx.wrap_socket(*params, **flags)

    class Peer(rpc.Peer):
        def exchange(self, identity, payload, command, deadline):
            trace.sends.append(dict(op=identity[-1], marker=command.decode(),
                                    address=self.channel.getpeername()[0], at_ns=time.monotonic_ns()))
            with trace.span("read_receipt" if command == b"CXR1" else "lookup_receipt"):
                return super().exchange(identity, payload, command, deadline)

    args.host = "cxf-fixture.test"
    job = bytes.fromhex(args.job)

    def measure(peer, operation):
        write_json(args.output, dict(job=args.job, task=1, op=operation, status="attempting"))
        trace.operation = operation
        start = time.monotonic_ns()
        status, body = peer.request(job, 1, operation, PAYLOAD)
        return dict(op=operation, status=chr(status), elapsed_ns=time.monotonic_ns()-start,
                    receipt_sha256=sha256(body).hexdigest() if body else None,
                    body_matches=body.endswith(TEST_BODY))

    with patch.object(rpc, "socket", SocketAPI()), patch.object(rpc, "time", Clock()):
        with Peer(args, TLS(rpc.tls_context(args, False)), reuse=not args.fresh) as peer:
            first = measure(peer, 1)
            if first["status"] != "O" or not first["body_matches"]:
                return [first]
            return [first, measure(peer, 2)]


def controller(args):
    if args.old == args.new:
        raise ValueError("two distinct IPv4 addresses are required")
    write_json(args.output, dict(job=args.job, task=1, status="attempting"), "x")
    trace = Trace()
    rows = observed_read(args, trace)
    second = [x for x in trace.sends if x["op"] == 2]
    sequence = [(x["marker"], x["address"]) for x in second]
    passed = (len(rows) == 2 and all(x["status"] == "O" and x["body_matches"] for x in rows)
              and len(sequence) >= 2 and sequence[0] == ("CXR1", str(args.old))
              and all(x == ("CXQ1", str(args.new)) for x in sequence[1:]))
    result = dict(job=args.job, task=1, status="confirmed" if passed else "unresolved",
                  fresh=args.fresh, passed=passed, rows=rows, frames=trace.sends, timings=trace.stream)
    write_json(args.output, result)
    print(json.dumps(dict(passed=passed, job=args.job, operations=rows)), flush=True)
    return 0 if passed else 2


def verify(args):
    state = args.workdir
    fixture = json.loads((state / "fixture.json").read_text())
    job = bytes.fromhex(fixture["job"])
    events = [json.loads(line) for line in (state / "server-events.jsonl").read_text().splitlines()]
    witness = state / "executions.jsonl"
    counts = [json.loads(line) for line in witness.read_text().splitlines()] if witness.exists() else []
    with sqlite3.connect((state / "ledger/receipts.sqlite3").resolve().as_uri() + "?mode=ro", uri=True) as db:
        found = db.execute("SELECT op,status,receipt FROM operations WHERE epoch=1 AND job=? AND task=1 ORDER BY op",
                           (job,)).fetchall()
    dropped = (state / "dropped-receipt.bin").read_bytes() if (state / "dropped-receipt.bin").exists() else None
    rows = [dict(op=op,status=chr(status),receipt_sha256=sha256(body).hexdigest() if body else None)
            for op,status,body in found]
    passed = (len(found)==2 and all(status==rpc.OK for _,status,_ in found)
              and [r["op"] for r in counts if r["job"] == job.hex() and r["task"] == 1] == [1,2]
              and dropped==found[-1][2])
    result = dict(job=job.hex(), passed=passed, warm=fixture["warm"], ledger=rows, executions=counts,
                  dropped_receipt_sha256=sha256(dropped).hexdigest() if dropped else None, events=events)
    print(json.dumps(result))
    return 0 if passed else 2


def receipt_only(args):
    args.host, args.epoch = str(args.address), 1
    with rpc.Peer(args,rpc.tls_context(args,False),reuse=False) as peer:
        status, body = peer.request(bytes.fromhex(args.job),1,args.op,PAYLOAD,receipt_only=True)
    print(json.dumps(dict(job=args.job, task=1, op=args.op, status=chr(status),
                          receipt_sha256=sha256(body).hexdigest() if body else None)))
    return 0 if status == rpc.OK else 2


def compare(args):
    client = json.loads(args.controller.read_text())
    linux = json.loads(args.witness.read_text())
    mac_receipts = [(row['op'], row['status'], row['receipt_sha256']) for row in client.get('rows', [])]
    ledger = [(row['op'], row['status'], row['receipt_sha256']) for row in linux.get('ledger', [])]
    passed = bool(client.get('passed') and linux.get('passed') and client['job'] == linux['job']
                  and len(ledger) == 2 and mac_receipts == ledger
                  and ledger[-1][2] == linux['dropped_receipt_sha256'])
    print(json.dumps(dict(passed=passed)))
    return 0 if passed else 2


def credentials(parser):
    for arg in ("ca","cert","key"):
        parser.add_argument("--"+arg, type=Path, required=True)


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest="mode",required=True)
    modes.add_parser("job").set_defaults(handler=lambda _: print(secrets.token_hex(16)))
    server=modes.add_parser("linux",help="start disposable Linux listeners; the workdir must be new")
    server.set_defaults(handler=linux_fixture)
    server.add_argument("--workdir",required=True,type=Path)
    server.add_argument("--job",required=True,type=job_id)
    server.add_argument("--executor",required=True,type=Path)
    server.add_argument("--client-cert",required=True,type=Path)
    server.add_argument("--old-bind",default="127.0.0.1",type=IPv4Address)
    server.add_argument("--new-bind",default="127.0.0.1",type=IPv4Address)
    server.add_argument("--old-port",default=17443,type=port)
    server.add_argument("--new-port",default=17444,type=port)
    server.add_argument("--warm",action="store_true",help="prepare the new listener before injecting the fault")
    server.add_argument("--lifetime",default=90,type=int,choices=range(1,601),metavar="1–600")
    credentials(server)
    child=modes.add_parser("_worker")
    child.set_defaults(handler=worker_child)
    child.add_argument("workdir",type=Path)
    child.add_argument("side",choices=("old","new"))
    client=modes.add_parser("mac",help="read once, then inject lost receipt and move addresses")
    client.set_defaults(handler=controller,epoch=1)
    client.add_argument("--job",required=True,type=job_id)
    client.add_argument("--old",required=True,type=IPv4Address)
    client.add_argument("--new",required=True,type=IPv4Address)
    client.add_argument("--port",default=7443,type=port)
    client.add_argument("--server-name",default="localhost")
    client.add_argument("--output",required=True,type=Path)
    client.add_argument("--fresh",action="store_true",help="open a fresh TLS connection for the faulting read")
    credentials(client)
    check=modes.add_parser("verify",help="read the Linux ledger and execution witness")
    check.set_defaults(handler=verify)
    check.add_argument("--workdir",required=True,type=Path)
    match=modes.add_parser("compare",help="compare Mac receipts with the Linux ledger and execution witness")
    match.set_defaults(handler=compare)
    match.add_argument("--controller",required=True,type=Path)
    match.add_argument("--witness",required=True,type=Path)
    query=modes.add_parser("receipt",help="query only; never submit or replay a read")
    query.set_defaults(handler=receipt_only)
    query.add_argument("--job",required=True,type=job_id)
    query.add_argument("--op",required=True,type=int,choices=(1,2))
    query.add_argument("--address",required=True,type=IPv4Address)
    query.add_argument("--port",default=7443,type=port)
    query.add_argument("--server-name",default="localhost")
    credentials(query)
    args=parser.parse_args()
    try:
        return args.handler(args)
    except KeyboardInterrupt:
        return 130
    except (OSError,ValueError,RuntimeError,sqlite3.Error,subprocess.TimeoutExpired) as error:
        print(error,file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
