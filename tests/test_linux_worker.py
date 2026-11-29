#!/usr/bin/env python3
"""Exercise a real unprivileged Linux worker and the controller's local model path."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import select
import shutil
import socket
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import time

from test_agentctl_repl import Fixture
from test_segment_cli import clean_env
from test_tool_names_cli import calls

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import linux_worker as rpc


def run(argv, **kwargs):
    return subprocess.run(argv, capture_output=True, timeout=45, **kwargs)


def certificates(base):
    def openssl(*args):
        run(["openssl", *args], cwd=base, check=True)

    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
            "-subj", "/CN=CXF Fixture CA", "-keyout", "ca.key", "-out", "ca.pem")
    for name in ("server", "controller", "other"):
        (base / "ext").write_text(
            "basicConstraints=CA:FALSE\nextendedKeyUsage=" +
            ("serverAuth\nsubjectAltName=DNS:worker.example.com\n" if name == "server" else "clientAuth\n"))
        openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-subj", f"/CN={name}",
                "-keyout", f"{name}.key", "-out", f"{name}.csr")
        openssl("x509", "-req", "-in", f"{name}.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
                "-CAcreateserial", "-days", "2", "-extfile", "ext", "-out", f"{name}.pem")
    der = ssl.PEM_cert_to_DER_cert((base / "controller.pem").read_text())
    return hashlib.sha256(der).hexdigest()


def read_ready(proc, prefix):
    readable, _, _ = select.select([proc.stdout], [], [], 20)
    line = proc.stdout.readline() if readable else ""
    if not line.startswith(prefix):
        proc.kill()
        _, error = proc.communicate(timeout=5)
        raise AssertionError((prefix, line, error))


@contextmanager
def worker(base, image, fingerprint, epoch=7):
    port = 7443
    # Mount only the fixture and public, selected worker sources. No workspace credentials.
    if image:
        dest = Path("/fixture")
        container = "cxf-worker-" + secrets.token_hex(6)
        prefix = ["docker", "run", "--rm", "--name", container,
                  "--user", f"{os.getuid()}:{os.getgid()}",
                  "-p", "127.0.0.1::7443", "-v", f"{base}:/fixture", image]
        listen = "0.0.0.0"
    else:
        dest = base
        prefix = []
        listen = "127.0.0.1"
        with socket.socket() as listener:
            listener.bind((listen, 0))
            port = listener.getsockname()[1]
    args = [*prefix, "python3", str(dest / "linux_worker.py"), "serve",
            "--listen", listen, "--port", str(port), "--epoch", str(epoch),
            "--root", str(dest / "shared"), "--ledger-dir", str(dest / "ledger"),
            "--executor", str(dest / "observed-read"), "--client-sha256", fingerprint]
    for field, name in (("ca", "ca.pem"), ("cert", "server.pem"), ("key", "server.key")):
        args += [f"--{field}", str(dest / name)]
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as proc:
        try:
            read_ready(proc, "worker ready")
            if image:
                mapped = run(["docker", "port", container, "7443/tcp"], text=True, check=True)
                port = int(mapped.stdout.strip().rsplit(":", 1)[1])
            yield port
        finally:
            if image:
                run(["docker", "rm", "-f", container])
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=8)


def client(base, port, *, cert="controller", name="worker.example.com", epoch=7):
    return argparse.Namespace(host="127.0.0.1", port=port, server_name=name, epoch=epoch,
                              ca=base / "ca.pem", cert=base / f"{cert}.pem", key=base / f"{cert}.key")


def cli_args(kind, settings):
    args = [sys.executable, str(ROOT / "tools/linux_worker.py"), kind]
    for field in ("host", "port", "server_name", "epoch", "ca", "cert", "key"):
        args += ["--" + field.replace("_", "-"), str(getattr(settings, field))]
    return args


@contextmanager
def bridge(base, port):
    path = base / "s"
    settings = client(base, port)
    settings.host = "localhost"
    args = cli_args("bridge", settings) + ["--socket", str(path)]
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as proc:
        try:
            read_ready(proc, "bridge ready")
            yield path
        finally:
            if proc.poll() is None:
                proc.send_signal(2)
                proc.wait(timeout=8)


def agent(base, binary, bridge_path, answers, script="read\n", extra=()):
    fixture = Fixture(answers)
    env = clean_env()
    env.update(CXF_LLM_URL=fixture.url, CXF_LLM_MODEL="fixture", CXF_MODEL_SCOPE="local")
    config = base / "empty.json"
    config.write_text("{}\n")
    try:
        result = run([binary, "--config", config, "--read-worker-socket", bridge_path, *extra],
                     text=True, input=script, env=env)
        return result, fixture.bodies
    finally:
        fixture.close()


def compile_fixture(base, image, executor):
    if not image:
        shutil.copy2(executor, base / "read")
        return
    sources = ROOT / "tests"
    for stem in ("agent_basic", "agent_policy", "agent_caps", "agent_sandbox", "agent_worker_read"):
        for suffix in (".c", ".h"):
            source = sources / (stem + suffix)
            if source.is_file():
                shutil.copy2(source, base)
    shutil.copytree(ROOT / "include", base / "include")
    run(["docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}",
         "-v", f"{base}:/fixture", "-w", "/fixture", image, "cc",
         "-std=c11", "-O2", "-Iinclude", "-ffunction-sections", "-fdata-sections",
         "-Wl,--gc-sections", "agent_worker_read.c", "agent_basic.c", "agent_policy.c", "-o", "read"],
        check=True)


def suite(base, binary, image, executor):
    tests = []
    def passed(name):
        tests.append(name)
        print("PASS", name, flush=True)

    base = base.resolve()
    shared = base / "shared"
    shared.mkdir()
    (base / "ledger").mkdir(mode=0o700)
    (shared / "note.txt").write_text("hello Linux worker\n")
    (shared / "pending.txt").write_text("read succeeds before worker receipt fails\n")
    (shared / ".env").write_text("SYNTHETIC_WORKER_PROTECTED_VALUE\n")
    (shared / "alias").symlink_to("note.txt")
    (shared / "hardlink.txt").write_text("hardlink sentinel\n")
    os.link(shared / "hardlink.txt", shared / "other-hardlink.txt")
    (shared / "marked.txt").write_text("-----BEGIN " + "PRIVATE KEY-----\nsynthetic marker\n")
    shutil.copy2(ROOT / "tools/linux_worker.py", base)
    compile_fixture(base, image, executor)
    fingerprint = certificates(base)
    observed = base / "observed-read"
    interpreter = (run(["docker", "run", "--rm", image, "sh", "-c", "command -v python3"],
                       text=True, check=True).stdout.strip() if image else sys.executable)
    observed.write_text(f"#!{interpreter}\n" + """
import os, pathlib, signal, subprocess, sys
base = pathlib.Path(__file__).parent
data = sys.stdin.buffer.read()
with (base / "exec-count").open("ab") as log:
    log.write(data.split(b"\\n")[0] + b"\\n")
if data == b"pending.txt":
    subprocess.run([base / "read", sys.argv[1]], input=data, stdout=subprocess.DEVNULL, check=True)
    os.kill(os.getpid(), signal.SIGKILL)
sys.exit(subprocess.run([base / "read", sys.argv[1]], input=data).returncode)
""")
    observed.chmod(0o700)
    count = base / "exec-count"
    db = base / "ledger" / "receipts.sqlite3"
    job = bytes.fromhex("01" * 16)

    def direct(port, args, op, *, query=False, **options):
        settings = client(base, port, **options)
        return rpc.request(settings, rpc.tls_context(settings, False), job, 1, op, args, query)

    with worker(base, image, fingerprint) as port:
        first = direct(port, b"note.txt", 1)
        assert first[0] == rpc.OK and b"hello Linux worker" in first[1], first
        assert b"offset=6" in direct(port, b"note.txt\n6", 2)[1]
        passed("native_read_and_offset")
        before = count.read_bytes()
        assert direct(port, b"note.txt", 3, cert="other") == (rpc.UNKNOWN, b"")
        assert direct(port, b"note.txt", 3, name="wrong.example.com") == (rpc.UNKNOWN, b"")
        missing_cert = ssl.create_default_context(cafile=base / "ca.pem")
        assert rpc.request(client(base, port), missing_cert, job, 1, 3, b"note.txt") == (rpc.UNKNOWN, b"")
        assert count.read_bytes() == before
        passed("mutual_tls_pin_hostname_and_missing_certificate")

        for op, path in enumerate((b".env", b"alias", b"../ca.key", b"hardlink.txt", b"marked.txt"), 10):
            assert direct(port, path, op) == (rpc.FAILED, b""), path
        passed("path_and_content_denied")

        before = count.read_bytes()
        assert direct(port, b"note.txt", 1) == first
        assert direct(port, b"changed.txt", 1) == (rpc.FAILED, b"")
        assert direct(port, b"note.txt", 15, epoch=6) == (rpc.FAILED, b"")
        assert direct(port, b"note.txt", 16, query=True) == (rpc.UNKNOWN, b"")
        assert count.read_bytes() == before
        passed("duplicate_conflict_stale_and_lookup_only")

        # Send a new operation, close before consuming the reply, and reconcile by ID.
        settings = client(base, port)
        with socket.create_connection((settings.host, settings.port), timeout=5) as conn:
            with rpc.tls_context(settings, False).wrap_socket(conn, server_hostname=settings.server_name) as tls:
                tls.sendall(rpc.REQUEST.pack(b"CXR1", 7, job, 1, 17, 8) + b"note.txt")
        deadline = time.monotonic() + 5
        with sqlite3.connect(db) as ledger:
            while time.monotonic() < deadline:
                if ledger.execute("SELECT status FROM operations WHERE job=? AND op=17", (job,)).fetchone() == (rpc.OK,):
                    break
                time.sleep(0.01)
        response = direct(port, b"note.txt", 17, query=True)
        assert response[0] == rpc.OK and b"hello Linux worker" in response[1], response
        assert count.read_bytes().splitlines().count(b"note.txt") == 3
        passed("lost_receipt_reconciled_without_reading_again")

        with bridge(base, port) as path:
            result, requests = agent(base, binary, path, [calls(("fs_read", "note.txt")), "First answer"],
                                     script="/tools\nread\n/quit\n", extra=("--repl",))
            assert result.returncode == 0 and "First answer" in result.stdout, result
            catalog = next(json.loads(line) for line in result.stdout.splitlines() if line.startswith("[{"))
            assert [tool["function"]["name"] for tool in catalog] == ["fs_read"], catalog
            assert len(requests) == 2
            assert any(m["role"] == "tool" and "hello Linux worker" in m["content"]
                       for m in requests[1]["messages"]), requests
            passed("agent_catalog_and_remote_receipt")

            before = count.read_bytes()
            result, requests = agent(base, binary, path, [calls(("fs_read", "note.txt"), ("agent.step", ""))])
            assert result.returncode == 1 and len(requests) == 1 and count.read_bytes() == before, result
            passed("agent_batch_rejects_hidden_entry")

            result, requests = agent(base, binary, path, [calls(("fs_read", "pending.txt"), ("fs_read", "note.txt"))])
            assert result.returncode == 1 and len(requests) == 1, result
            unknown = re.search(r"result unknown, task stopped; job=([0-9a-f]{32}) task=1 op=1", result.stderr)
            assert unknown and count.read_bytes() == before + b"pending.txt\n", result
            passed("agent_unknown_stops_remaining_tools_and_inference")

            before = count.read_bytes()
            result, requests = agent(base, binary, path, [], extra=("--model-scope", "cloud"))
            assert result.returncode == 2 and not requests and count.read_bytes() == before, result
            passed("agent_remote_read_requires_local_model")

    (shared / "note.txt").write_text("new content after restart\n")
    with worker(base, image, fingerprint) as port:
        before = count.read_bytes()
        assert direct(port, b"note.txt", 1) == first
        receipt_args = cli_args("call", client(base, port))
        result = run([*receipt_args, "--job", unknown[1], "--task", "1", "--op", "1",
                      "--receipt-only", "pending.txt"])
        assert result.returncode == 2 and b"unknown" in result.stderr
        settings = client(base, port)
        assert rpc.request(settings, rpc.tls_context(settings, False), bytes.fromhex(unknown[1]), 1, 1,
                           b"pending.txt") == (rpc.UNKNOWN, b"")
        assert count.read_bytes() == before
        assert b"new content after restart" in direct(port, b"note.txt", 18)[1]
        passed("worker_restart_preserves_confirmed_and_pending_receipts")

    with sqlite3.connect(db) as conn:
        count_before = conn.execute("SELECT count(*) FROM operations").fetchone()[0]
        conn.executemany("INSERT INTO operations VALUES(7, ?, 2, ?, ?, ?, ?)",
                         ((job, op, b"x", rpc.UNKNOWN, b"") for op in range(rpc.MAX_OPERATIONS-count_before)))
    with worker(base, image, fingerprint) as port:
        before = count.read_bytes()
        assert direct(port, b"note.txt", 19) == (rpc.FAILED, b"")
        assert direct(port, b"note.txt", 1, query=True) == first
        assert count.read_bytes() == before
        passed("full_ledger_refuses_new_operations_and_allows_reconciliation")
    return tests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docker-image")
    parser.add_argument("--binary", type=Path, default=ROOT / "build/agentctl")
    parser.add_argument("--executor", type=Path, default=ROOT / "build/cxf-worker-read")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if not args.docker_image and (sys.platform != "linux" or os.getuid() == 0):
        parser.error("run as an unprivileged user on Linux, or pass --docker-image")
    with tempfile.TemporaryDirectory(prefix="cxw-", dir="/tmp") as directory:
        result = suite(Path(directory), args.binary.resolve(), args.docker_image, args.executor.resolve())
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
