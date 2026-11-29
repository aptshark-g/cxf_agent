"""A single launcher-owned llama-server bound to an OS-selected loopback port."""
from collections import deque
from contextlib import contextmanager
from pathlib import Path
from queue import Empty, Queue
import re
import subprocess
from threading import Thread

from run_inference_gateway import stop


def server_command(profile):
    return [str(Path(profile['runtime']) / 'llama-server'), '--model', profile['gguf'],
            '--alias', profile['model'], '--host', '127.0.0.1', '--port', '0', '--jinja',
            '--ctx-size', '4096', '--parallel', '1', '--threads', '4', '--n-gpu-layers', '99',
            '--n-predict', '192', '--no-ui']


def announced_port(stream, timeout=90):
    """Drain logs for the process lifetime, retaining only startup diagnostics."""
    result = Queue(maxsize=1)

    def drain():
        tail = deque(maxlen=8)
        ready = False
        for line in stream:
            if ready:
                continue
            tail.append(line.decode(errors='replace').strip()[-240:])
            match = re.search(rb'listening on http://127\.0\.0\.1:(\d+)\s*$', line)
            if match and 0 < int(match[1]) <= 65535:
                result.put(int(match[1]))
                ready = True
        if not ready:
            result.put(RuntimeError('llama-server 启动失败。' + '\n'.join(tail)))

    Thread(target=drain, daemon=True).start()
    try:
        port = result.get(timeout=timeout)
    except Empty:
        raise TimeoutError('llama-server 加载模型超时') from None
    if isinstance(port, Exception):
        raise port
    return port


@contextmanager
def local_server(profile, env, cwd):
    server_env = {k:v for k,v in env.items() if not k.startswith(('LLAMA_ARG_', 'CXF_', 'OPENAI_', 'DEEPSEEK_', 'ANTHROPIC_'))}
    with subprocess.Popen(server_command(profile), cwd=cwd, env=server_env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
        try:
            yield proc, announced_port(proc.stdout)
        finally:
            stop(proc)
