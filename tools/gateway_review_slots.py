"""Two isolated local review streams sharing a single model process."""
from contextlib import ExitStack, closing, contextmanager
import socket
from threading import Condition
from time import monotonic
from types import SimpleNamespace

from gateway_sse import DONE, TEXT_LIMIT, ReviewerBusy, cancel_turn, event, require, review_output, review_turn
from native_review_process import native, read_events


class TwoSessionReviewer:
    def __init__(self, command, clock):
        self.command = command
        self.clock = clock
        self.condition = Condition()
        self.active = 0
        self.closed = self.retiring = False
        self.owner = ExitStack()
        self.loads = 0
        self.start()

    def start(self):
        with ExitStack() as resources:
            local, child = socket.socketpair()
            resources.enter_context(local)
            with child:
                fd = child.fileno()
                command = self.command + ['--review-resident', '--review-slot-fd', str(fd)]
                primary = resources.enter_context(native(command, self.clock, pass_fds=(fd,)))
            deadline = monotonic()+90
            _, ready = primary[1](deadline)
            require(ready and 'review-two-slots-v1' in ready.get('features', ()))
            reader = resources.enter_context(local.makefile('rb'))
            writer = resources.enter_context(local.makefile('wb'))
            receive, monitor = read_events(reader, self.clock)
            # Wake both the native reader and the event monitor before joining either.
            resources.callback(monitor.join, 2)
            resources.callback(local.shutdown, socket.SHUT_RDWR)
            require(receive(deadline)[1] == {'event':'slot_ready'})
            self.process = primary[0]
            self.free = [(SimpleNamespace(stdin=writer), receive), primary]
            self.owner = resources.pop_all()
            self.loads += 1
            self.retiring = False

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.wait_for(lambda: self.active == 0)
            self.owner.close()

    @contextmanager
    def slot(self):
        with self.condition:
            require(not self.closed)
            if self.process.poll() is not None:
                self.retiring = True
            if self.retiring and not self.active:
                self.owner.close()
                self.start()
            if self.retiring or not self.free:
                raise ReviewerBusy('local reviewer busy')
            pair = self.free.pop()
            self.active += 1
        clean = False

        def idle():
            nonlocal clean
            clean = True

        try:
            yield pair, idle
        finally:
            with self.condition:
                if clean:
                    self.free.append(pair)
                else:
                    self.retiring = True
                self.active -= 1
                if self.retiring and not self.active:
                    self.owner.close()
                self.condition.notify_all()

    def stream(self, conn, path, body, loads, observe):
        with closing(conn), self.slot() as (pair,idle):
            yield from review_turn(conn,path,body,loads,*pair,monotonic()+90,observe,resident=True,on_idle=idle)

    def review_local(self, parts, observe):
        """The trusted host completes parts only after validating its terminal tool receipt."""
        with self.slot() as ((worker, receive), idle):
            deadline=monotonic()+90
            worker.stdin.write(b'BEGIN\n')
            worker.stdin.flush()
            size=0
            try:
                for text in parts:
                    require(isinstance(text,str) and '\0' not in text)
                    size+=len(text.encode())
                    require(size<=TEXT_LIMIT)
                    if text:
                        worker.stdin.write(event({'content':text}))
                        worker.stdin.flush()
                require(size>0)
            except BaseException:
                cancel_turn(worker,receive,idle)
                raise
            worker.stdin.write(event({},'stop')+DONE)
            worker.stdin.flush()
            for _ in review_output(worker,receive,deadline,observe,True,idle):
                pass
