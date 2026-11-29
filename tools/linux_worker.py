#!/usr/bin/env python3
"""Bounded, mutually authenticated transport for cxf's Linux fs.read worker."""
import argparse
from concurrent.futures import Future, TimeoutError as FutureTimeout
import hashlib
import hmac
from ipaddress import IPv4Address
import os
from pathlib import Path
import socket
import sqlite3
import ssl
import stat
import struct
import subprocess
import sys
import threading
import time

REQUEST = struct.Struct("!4sI16sIIH")
RECEIPT = struct.Struct("!4sI16sIIBH")
LOCAL_REQUEST = struct.Struct("!16sIIH")
LOCAL_RECEIPT = struct.Struct("!BH")
MAX_ARGS, MAX_OUTPUT, MAX_OPERATIONS = 1024, 8192, 4096
OK, FAILED, UNKNOWN = map(ord, "OFU")
WIRE_TIMEOUT, EXEC_TIMEOUT = 4, 3
RECONNECT_TIMEOUT, IDLE_TIMEOUT = 16, 8
MAX_CONNECTIONS, MAX_REQUESTS = 8, 64
ALPN = "cxf-worker/1"


def time_left(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("deadline expired")
    return remaining


def read_exact(sock, size, deadline):
    data = bytearray()
    while len(data) < size:
        sock.settimeout(time_left(deadline))
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise ValueError("truncated frame")
        data.extend(chunk)
    return bytes(data)


def write_frame(sock, data, deadline):
    sock.settimeout(time_left(deadline))
    sock.sendall(data)


def valid_args(data):
    return 0 < len(data) <= MAX_ARGS and b"\0" not in data


def valid_receipt(status, body):
    if status == OK:
        return body.startswith(b"#file ") and b"\0" not in body and len(body) <= MAX_OUTPUT
    return status in (FAILED, UNKNOWN) and not body


def private_dir(path):
    path = path.resolve(strict=True)
    info = path.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("directory must be owned by the service user and private (0700)")
    return path


class Ledger:
    def __init__(self, directory, binding):
        self.db = sqlite3.connect(directory / "receipts.sqlite3", timeout=1, check_same_thread=False)
        self.lock = threading.RLock()
        self.db.execute("PRAGMA synchronous = FULL")
        with self.db:
            self.db.execute("""CREATE TABLE IF NOT EXISTS deployment (
                id INTEGER PRIMARY KEY CHECK(id=1), epoch INTEGER, root TEXT, controller BLOB)""")
            self.db.execute("INSERT OR IGNORE INTO deployment VALUES(1, ?, ?, ?)", binding)
            if self.db.execute("SELECT epoch, root, controller FROM deployment").fetchone() != binding:
                raise ValueError("ledger belongs to another deployment")
            self.db.execute("""CREATE TABLE IF NOT EXISTS operations (
                epoch INTEGER, job BLOB, task INTEGER, op INTEGER,
                args_hash BLOB, status INTEGER, receipt BLOB,
                PRIMARY KEY(epoch, job, task, op))""")

    def lookup(self, identity, digest):
        with self.lock:
            row = self.db.execute(
                "SELECT args_hash,status,receipt FROM operations WHERE epoch=? AND job=? AND task=? AND op=?",
                identity).fetchone()
        if row is not None:
            return row[1:] if hmac.compare_digest(row[0], digest) else (FAILED, b"")
        return None

    def reserve(self, identity, digest):
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            old = self.lookup(identity, digest)
            if old is not None:
                return old
            if self.db.execute("SELECT count(*) FROM operations").fetchone()[0] >= MAX_OPERATIONS:
                return FAILED, b""
            self.db.execute("INSERT INTO operations VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (*identity, digest, UNKNOWN, b""))
        return None

    def finish(self, identity, status, receipt):
        with self.lock, self.db:
            self.db.execute(
                "UPDATE operations SET status=?,receipt=? WHERE epoch=? AND job=? AND task=? AND op=?",
                (status, receipt, *identity))


def execute(args, ledger, identity, payload):
    previous = ledger.reserve(identity, hashlib.sha256(payload).digest())
    if previous is not None:
        return previous
    try:
        result = subprocess.run([args.executor, args.root], input=payload,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=EXEC_TIMEOUT, env={})
    except (OSError, subprocess.TimeoutExpired):
        return UNKNOWN, b""
    if result.returncode == 0 and valid_receipt(OK, result.stdout):
        status, receipt = OK, result.stdout
    elif result.returncode == 1:
        status, receipt = FAILED, b""
    else:
        return UNKNOWN, b""
    ledger.finish(identity, status, receipt)
    return status, receipt


def tls_context(args, server):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cafile=args.ca)
    context.load_cert_chain(args.cert, args.key)
    if ssl.HAS_ALPN:
        context.set_alpn_protocols([ALPN])
    return context


def serve_connection(conn, slots, context, args, ledger, executor):
    try:
        with conn:
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            conn.settimeout(WIRE_TIMEOUT)
            with context.wrap_socket(conn, server_side=True) as channel:
                if not hmac.compare_digest(
                        hashlib.sha256(channel.getpeercert(binary_form=True)).digest(),
                        args.client_sha256):
                    return
                limit = MAX_REQUESTS if channel.selected_alpn_protocol() == ALPN else 1
                for index in range(limit):
                    timeout = WIRE_TIMEOUT if index == 0 else IDLE_TIMEOUT
                    deadline = time.monotonic() + timeout
                    magic, epoch, job, task, op, size = REQUEST.unpack(
                        read_exact(channel, REQUEST.size, deadline))
                    if magic not in (b"CXR1", b"CXQ1") or not 0 < size <= MAX_ARGS:
                        return
                    payload = read_exact(channel, size, deadline)
                    identity = (epoch, job, task, op)
                    status, receipt = FAILED, b""
                    if epoch == args.epoch and any(job) and task and op and valid_args(payload):
                        try:
                            if magic == b"CXQ1":
                                status, receipt = ledger.lookup(identity, hashlib.sha256(payload).digest()) or (UNKNOWN, b"")
                            elif executor.acquire(timeout=EXEC_TIMEOUT):
                                try:
                                    status, receipt = execute(args, ledger, identity, payload)
                                finally:
                                    executor.release()
                        except sqlite3.Error:
                            status, receipt = UNKNOWN, b""
                    write_frame(channel, RECEIPT.pack(b"CXS1", *identity, status, len(receipt))
                                + receipt, time.monotonic() + WIRE_TIMEOUT)
    except (OSError, ValueError):
        pass
    finally:
        slots.release()


def serve(args):
    if sys.platform != "linux":
        raise ValueError("the worker server requires Linux")
    if os.getuid() == 0:
        raise ValueError("run the worker as an unprivileged user")
    args.root = args.root.resolve(strict=True)
    if not args.root.is_dir():
        raise ValueError("read root must be a directory")
    directory = private_dir(args.ledger_dir)
    for path in (args.ca, args.cert, args.key, args.executor, directory):
        actual = path.resolve(strict=True)
        if actual == args.root or args.root in actual.parents:
            raise ValueError("worker assets must be outside the read root")
    args.executor = args.executor.resolve(strict=True)
    if not args.executor.is_file() or not os.access(args.executor, os.X_OK):
        raise ValueError("executor must be executable")
    context = tls_context(args, server=True)
    ledger = Ledger(directory, (args.epoch, str(args.root), args.client_sha256))
    slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
    executor = threading.Lock()
    with socket.create_server((str(args.listen), args.port), backlog=MAX_CONNECTIONS) as listener:
        print(f"worker ready on {args.listen}:{listener.getsockname()[1]}", flush=True)
        while True:
            conn, _ = listener.accept()
            if not slots.acquire(blocking=False):
                conn.close()
                continue
            threading.Thread(target=serve_connection,
                             args=(conn, slots, context, args, ledger, executor), daemon=True).start()


class Resolver:
    def __init__(self, host, port):
        self.host, self.port = str(host), port
        self.pending = None
        try:
            self.numeric = str(IPv4Address(self.host))
        except ValueError:
            self.numeric = None

    def addresses(self, deadline):
        if self.numeric is not None:
            return [(self.numeric, self.port)]
        if self.pending is None:
            result = self.pending = Future()

            def resolve():
                try:
                    records = socket.getaddrinfo(self.host, self.port, socket.AF_INET, socket.SOCK_STREAM)
                    result.set_result(list(dict.fromkeys(record[4] for record in records))[:8])
                except (OSError, ValueError) as error:
                    result.set_exception(error)

            # An OS lookup can outlive our deadline. Keep at most one in flight.
            threading.Thread(target=resolve, daemon=True).start()
        try:
            return self.pending.result(timeout=time_left(deadline))
        except FutureTimeout as error:
            raise TimeoutError("worker name resolution timed out") from error
        finally:
            if self.pending.done():
                self.pending = None


class Peer:
    def __init__(self, args, context, reuse=True):
        self.epoch = args.epoch
        self.server_name = str(args.server_name).encode("idna").decode("ascii").lower()
        self.context = context
        self.resolver = Resolver(args.host, args.port)
        self.reuse = reuse
        self.channel = None
        self.handshakes = 0
        self.requests = 0
        self.last_used = 0

    def __enter__(self):
        return self

    def __exit__(self, *exception):
        self.close()

    def close(self):
        if self.channel is not None:
            self.channel.close()
            self.channel = None

    def connect(self, deadline):
        if self.channel is not None:
            if time.monotonic() - self.last_used < IDLE_TIMEOUT - 1:
                return
            self.close()
        for address in self.resolver.addresses(min(deadline, time.monotonic() + WIRE_TIMEOUT)):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as conn:
                    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    conn.settimeout(min(1, time_left(deadline)))
                    conn.connect(address)
                    conn.settimeout(min(WIRE_TIMEOUT, time_left(deadline)))
                    channel = self.context.wrap_socket(conn, server_hostname=self.server_name)
                    names = channel.getpeercert().get("subjectAltName", ())
                    if not any(kind in ("DNS", "IP Address") and value.lower() == self.server_name
                               for kind, value in names):
                        channel.close()
                        raise ssl.SSLCertVerificationError("missing matching SAN")
                    self.channel = channel
                    self.handshakes += 1
                    self.requests = 0
                    return
            except ssl.SSLCertVerificationError:
                raise
            except OSError:
                continue
        raise ConnectionError("worker address unavailable")

    def exchange(self, identity, payload, command, deadline):
        frame = REQUEST.pack(command, *identity, len(payload)) + payload
        channel = self.channel
        write_frame(channel, frame, deadline)
        magic, epoch, job, task, op, status, size = RECEIPT.unpack(
            read_exact(channel, RECEIPT.size, deadline))
        if magic != b"CXS1" or (epoch, job, task, op) != identity or size > MAX_OUTPUT:
            raise ValueError("invalid receipt header")
        body = read_exact(channel, size, deadline)
        if not valid_receipt(status, body):
            raise ValueError("invalid receipt body")
        self.requests += 1
        self.last_used = time.monotonic()
        if not self.reuse or channel.selected_alpn_protocol() != ALPN or self.requests == MAX_REQUESTS:
            self.close()
        return status, body

    def request(self, job, task, op, payload, receipt_only=False, retry=True):
        identity = (self.epoch, job, task, op)
        deadline = time.monotonic() + RECONNECT_TIMEOUT
        query = receipt_only
        backoff = 0.1
        while time.monotonic() < deadline:
            try:
                self.connect(deadline)
                command = b"CXQ1" if query else b"CXR1"
                # Once a write can have occurred, reconnect only to query.
                query = True
                return self.exchange(identity, payload, command,
                                     min(deadline, time.monotonic() + WIRE_TIMEOUT + EXEC_TIMEOUT))
            except ssl.SSLCertVerificationError:
                self.close()
                break
            except (OSError, ValueError):
                self.close()
                if not retry:
                    break
                time.sleep(max(0, min(backoff, deadline - time.monotonic())))
                backoff = min(2, backoff * 2)
        return UNKNOWN, b""


def request(args, context, job, task, op, payload, receipt_only=False):
    with Peer(args, context, reuse=False) as peer:
        return peer.request(job, task, op, payload, receipt_only, retry=False)


def bridge(args):
    directory = private_dir(args.socket.parent)
    path = directory / args.socket.name
    context = tls_context(args, server=False)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener, Peer(
            args, context, reuse=not args.fresh_tls) as peer:
        listener.bind(str(path))
        try:
            path.chmod(0o600)
            listener.listen(8)
            print("bridge ready", flush=True)
            while True:
                conn, _ = listener.accept()
                try:
                    with conn:
                        deadline = time.monotonic() + WIRE_TIMEOUT
                        job, task, op, size = LOCAL_REQUEST.unpack(
                            read_exact(conn, LOCAL_REQUEST.size, deadline))
                        if not any(job) or not task or not op or not 0 < size <= MAX_ARGS:
                            continue
                        payload = read_exact(conn, size, deadline)
                        if not valid_args(payload):
                            continue
                        status, receipt = peer.request(job, task, op, payload)
                        write_frame(conn, LOCAL_RECEIPT.pack(status, len(receipt)) + receipt,
                                    time.monotonic() + WIRE_TIMEOUT)
                except (OSError, ValueError):
                    continue
        finally:
            path.unlink()


def call(args):
    payload = args.payload.encode()
    if not valid_args(payload):
        raise ValueError("read argument must contain 1 to 1024 bytes")
    with Peer(args, tls_context(args, server=False), reuse=False) as peer:
        status, receipt = peer.request(args.job, args.task, args.op, payload, args.receipt_only)
    if status == OK:
        sys.stdout.buffer.write(receipt)
        return 0
    print("read refused" if status == FAILED else "result unknown", file=sys.stderr)
    return 1 if status == FAILED else 2


def positive_u32(value):
    number = int(value)
    if not 0 < number <= 0xFFFFFFFF:
        raise argparse.ArgumentTypeError("expected positive uint32")
    return number


def hex_bytes(length):
    def parse(value):
        if len(value) != 2 * length or any(c not in "0123456789abcdefABCDEF" for c in value):
            raise argparse.ArgumentTypeError(f"expected {length} bytes in hexadecimal")
        result = bytes.fromhex(value)
        if not any(result):
            raise argparse.ArgumentTypeError("identifier cannot be zero")
        return result
    return parse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    for name, handler in (("serve", serve), ("bridge", bridge), ("call", call)):
        mode = commands.add_parser(name)
        mode.set_defaults(handler=handler)
        for field in ("ca", "cert", "key"):
            mode.add_argument(f"--{field}", type=Path, required=True)
        mode.add_argument("--port", type=int, default=7443)
        mode.add_argument("--epoch", type=positive_u32, required=True)
        if name == "serve":
            mode.add_argument("--listen", type=IPv4Address, default="127.0.0.1")
            mode.add_argument("--client-sha256", type=hex_bytes(32), required=True)
            for field in ("root", "ledger-dir", "executor"):
                mode.add_argument(f"--{field}", type=Path, required=True)
        else:
            mode.add_argument("--host", required=True, help="DNS name or IPv4 address")
            mode.add_argument("--server-name", required=True)
        if name == "bridge":
            mode.add_argument("--socket", type=Path, required=True)
            mode.add_argument("--fresh-tls", action="store_true", help="open a new TLS connection for every call")
        if name == "call":
            mode.add_argument("--job", type=hex_bytes(16), required=True)
            mode.add_argument("--task", type=positive_u32, required=True)
            mode.add_argument("--op", type=positive_u32, required=True)
            mode.add_argument("--receipt-only", action="store_true")
            mode.add_argument("payload")
    args = parser.parse_args()
    if not 0 < args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    os.umask(0o077)
    try:
        return args.handler(args)
    except KeyboardInterrupt:
        return 130
    except (OSError, sqlite3.Error, ValueError) as error:
        print(f"linux worker: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
