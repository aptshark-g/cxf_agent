"""Timestamp native model events as soon as draftctl flushes them."""
from contextlib import contextmanager
import json
from queue import Empty, Queue
import subprocess
from threading import Thread
from time import monotonic, monotonic_ns


@contextmanager
def native(command):
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, bufsize=0) as process:
        observed = Queue()

        def observe():
            with open(process.stdout.fileno(), 'rb', closefd=False) as stream:
                for line in stream:
                    observed.put((monotonic_ns(), line))
            observed.put((monotonic_ns(), None))

        monitor = Thread(target=observe, daemon=True)
        monitor.start()

        def receive(deadline):
            try:
                instant, line = observed.get(timeout=max(0,deadline-monotonic()))
            except Empty as exc:
                raise TimeoutError("native review deadline exceeded") from exc
            return instant, json.loads(line) if line else None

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


