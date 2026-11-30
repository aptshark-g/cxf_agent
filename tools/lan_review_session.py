"""Provision a session-scoped pair of authenticated Windows callbacks using the saved SSH host."""
import base64
from contextlib import ExitStack, contextmanager
import hashlib
from pathlib import Path
import secrets
import select
import socket
import ssl
import subprocess
import tempfile

from windows_summary import ssh, wire

ROOT = Path(__file__).resolve().parents[1]


def remote_python(host, source):
    return subprocess.run(ssh(host)+['python','-I','-'],input=source.encode(),capture_output=True,
                          check=True,timeout=30).stdout


def free_port(host):
    with socket.socket() as sock:
        sock.bind((host,0))
        return sock.getsockname()[1]


def certificates(base):
    def openssl(*args):
        subprocess.run(["openssl", *args], cwd=base, check=True,capture_output=True,timeout=30)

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


@contextmanager
def deployment(out, host, faults=None, *, service=None, fixture=None):
    ident = 'review-' + secrets.token_hex(16)
    base = "from pathlib import Path\np=Path.home()/'.cxf'/"+repr(ident)+"\n"
    bind = remote_python(host, "import os\nprint(os.environ['SSH_CONNECTION'].split()[0])").decode().strip()
    ports = [free_port(bind),free_port(bind)]
    while ports[1] == ports[0]:
        ports[1] = free_port(bind)
    with ExitStack() as stack:
        tls = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        pin = certificates(tls)
        cfg = dict(ca='ca.pem', cert='server.pem', key='server.key', client_sha256=pin,
                   faults=faults or {}, control=[bind,ports[0]], body=[bind,ports[1]])
        files = {n:(tls/n).read_bytes() for n in ('ca.pem','server.pem','server.key')}
        for n in ('lan_review.py','resident_checkpoint.py','windows_summary.py'):
            files[n] = (ROOT/'tools'/n).read_bytes()
        if service:
            cfg['model_service'] = dict(model=service['model'],port=service['port'])
            if 'generation_limit' in service:
                cfg['model_service']['generation_limit'] = service['generation_limit']
            files['bonsai_stream.py'] = (ROOT/'tools/bonsai_stream.py').read_bytes()
        else:
            files['replay.json'] = fixture.read_bytes()
        files['lan.json'] = wire(cfg)
        remote_python(host,base+'p.mkdir(parents=True,exist_ok=False)\n')
        stack.callback(remote_python,host,base+"(p/'server.key').unlink(missing_ok=True)\n")
        remote_python(host,base+'import base64\n'+''.join(
            f"(p/{n!r}).write_bytes(base64.b64decode('{base64.b64encode(v).decode()}'))\n" for n,v in files.items()))
        entry=f'.cxf/{ident}/lan_review.py'
        cmd=ssh(host)+['python','-Bu',entry]
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=stack.enter_context((out/'remote.log').open('wb')))
        def shutdown():
            try: proc.communicate(b'quit\n', timeout=6)
            except (OSError,subprocess.TimeoutExpired):
                proc.kill()
                proc.wait()
        stack.callback(shutdown)
        if not select.select([proc.stdout],[],[],12)[0] or proc.stdout.readline().strip()!=b'ready':
            raise ConnectionError('source did not start')
        common=dict(bind=bind,ca=str(tls/'ca.pem'),cert=str(tls/'controller.pem'),
                    key=str(tls/'controller.key'),server_name='worker.example.com')
        (out/'deployment.txt').write_text(ident)
        yield [dict(common,port=port) for port in ports],base


