"""Attach a window to an existing remote loopback service using OpenSSH."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import re
import socket
import subprocess
import tempfile
from time import monotonic, sleep

from run_inference_gateway import stop


@contextmanager
def ssh_service(host, remote_port, env, *, local_port=None):
    if not isinstance(host, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,252}', host):
        raise ValueError('需要有效的 SSH 主机别名')
    if type(remote_port) is not int or not 1 <= remote_port <= 65535:
        raise ValueError('远端回环端口须在 1..65535')
    with ExitStack() as stack:
        # macOS control sockets must fit in a short Unix-domain socket path.
        folder = stack.enter_context(tempfile.TemporaryDirectory(prefix='cxf-ssh-', dir='/tmp'))
        control = str(Path(folder)/'control')
        errors = stack.enter_context(tempfile.TemporaryFile())
        master = subprocess.Popen(
            ['ssh', '-nNTM', '-S', control, '-o', 'ControlPersist=no', '-o', 'ForkAfterAuthentication=no',
             '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=8',
             '-o', 'ClearAllForwardings=yes', '-o', 'PermitLocalCommand=no', '-o', 'RemoteCommand=none',
             '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=3', host],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors, env=env)
        stack.callback(stop, master)
        deadline = monotonic() + 12
        while not Path(control).is_socket():
            if master.poll() is not None:
                errors.seek(0)
                raise RuntimeError('SSH 连接失败：' + errors.read()[-1000:].decode(errors='replace').strip())
            if monotonic() >= deadline:
                raise TimeoutError('等待 SSH 连接超时')
            sleep(0.05)
        port = local_port
        if port is None:
            with socket.socket() as reservation:
                reservation.bind(('127.0.0.1', 0))
                port = reservation.getsockname()[1]
        # Wait for the master's bind acknowledgement before trusting the local port.
        forward = subprocess.run(
            ['ssh', '-F', '/dev/null', '-S', control, '-O', 'forward',
             '-L', f'127.0.0.1:{port}:127.0.0.1:{remote_port}', host],
            capture_output=True, timeout=8, env=env)
        if forward.returncode:
            raise RuntimeError('SSH 转发失败：' + forward.stderr.decode(errors='replace').strip())
        master.cxf_control_socket = control
        yield master, port
