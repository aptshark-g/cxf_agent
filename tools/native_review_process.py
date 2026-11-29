"""Timestamp native model events as soon as draftctl flushes them."""
from contextlib import contextmanager
import json
from queue import Empty, Queue
import subprocess
from threading import Thread
from time import monotonic, monotonic_ns


def read_events(output, clock):
    observed = Queue()

    def observe():
        with open(output.fileno(), 'rb', closefd=False) as stream:
            for line in stream:
                observed.put((clock(), line))
        observed.put((clock(), None))

    monitor = Thread(target=observe, daemon=True)
    monitor.start()

    def receive(deadline):
        try:
            instant, line = observed.get(timeout=max(0,deadline-monotonic()))
        except Empty as exc:
            raise TimeoutError("native review deadline exceeded") from exc
        return instant, json.loads(line) if line else None

    return receive, monitor


@contextmanager
def native(command, clock=monotonic_ns, *, pass_fds=()):
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, bufsize=0, pass_fds=pass_fds) as process:
        receive, monitor = read_events(process.stdout, clock)
        try:
            yield process, receive
        finally:
            if not process.stdin.closed:
                process.stdin.close()
            if process.poll() is None:
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            monitor.join(timeout=2)


