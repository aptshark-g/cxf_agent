#!/usr/bin/env python3
"""Linux test.run acceptance on a real kernel and a dedicated cgroup v2 delegation."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import select
import shutil
import signal
import socket
import shlex
import subprocess
import tempfile
import time

from test_agentctl_repl import Fixture
from test_segment_cli import clean_env
from test_tool_names_cli import calls

ROOT = Path(__file__).resolve().parents[1]


def eventually(check, seconds=4):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(0.01)
    raise AssertionError(f'condition timed out: {check.__name__}')


def counters(path):
    try:
        return {name: int(value) for name, value in (s.split() for s in path.read_text().splitlines())}
    except FileNotFoundError:
        return {}


class Suite:
    def __init__(self, args, base):
        self.args, self.base = args, base
        self.workspace = base / 'workspace'
        self.workspace.mkdir()
        self.config = self.workspace / 'deployment.json'
        self.config.write_text('{}\n')
        (self.workspace / '.env').write_text('SYNTHETIC_PRIVATE\n')
        (self.workspace / 'unit.c').write_text('int main(void){return 0;}\n')
        (self.workspace / 'unit.cpp').write_text('#include <cstdio>\nint main(){ std::puts("CPP_OK"); }\n')
        outside = base / 'outside'
        outside.write_text('OUTSIDE_PRIVATE\n')
        (self.workspace / 'symlink').symlink_to(outside)
        os.link(outside, self.workspace / 'hardlink')
        os.mkfifo(self.workspace / 'fifo')
        shutil.copy2(args.probe, self.workspace / 'probe')

    @contextmanager
    def launch(self, command, *, cgroup=True, timeout=4000, flags=(), wrapper=(), pass_fds=(), no_request=False):
        fixture = Fixture([] if no_request else [calls(('test_run', '')), 'Finished.'])
        env = clean_env()
        env.update(CXF_LLM_URL=fixture.url, CXF_LLM_MODEL='fixture', CXF_MODEL_SCOPE='local',
                   HOST_TEST_MARKER='SYNTHETIC_HOST_ENV', ASAN_OPTIONS='detect_leaks=0')
        argv = [*wrapper, str(self.args.binary), '--root', str(self.workspace),
                '--config', str(self.config), '--test-command', command,
                '--test-timeout-ms', str(timeout), *flags]
        if cgroup is not False:
            argv += ['--test-cgroup', str(self.args.cgroup if cgroup is True else cgroup)]
        try:
            with subprocess.Popen(argv, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, env=env, pass_fds=pass_fds,
                                  start_new_session=True) as proc:
                proc.stdin.write('Run the configured test.\n')
                proc.stdin.close()
                proc.stdin = None
                try:
                    yield proc, fixture
                finally:
                    if proc.poll() is None:
                        proc.kill()
                    proc.communicate(timeout=10)
        finally:
            fixture.close()

    def finish(self, proc, fixture):
        stdout, stderr = proc.communicate(timeout=12)
        assert proc.returncode == 0 and 'Finished.' in stdout, (proc.returncode, stdout, stderr)
        assert 'AddressSanitizer' not in stderr and 'runtime error:' not in stderr, stderr
        assert len(fixture.bodies) == 2, (len(fixture.bodies), stderr)
        result = '\n'.join(m['content'] for m in fixture.bodies[-1]['messages'] if m['role'] == 'tool')
        return result, stderr

    def run(self, command, **kwargs):
        with self.launch(command, **kwargs) as pair:
            return self.finish(*pair)

    def group(self):
        groups = list(self.args.cgroup.glob('cxf-test-*'))
        return groups[0] if len(groups) == 1 else None

    def no_groups(self):
        assert not list(self.args.cgroup.glob('cxf-test-*'))

    def normal_files(self):
        command = (
            'set -eu; test "$(pwd)" = /work; test -z "${HOST_TEST_MARKER+x}"; '
            'for path in .env deployment.json symlink hardlink fifo /proc /sys /etc/passwd; '
            'do test ! -e "$path"; done; '
            'test ! -e ' + shlex.quote(str(self.base / 'outside')) + '; '
            'if touch unit.c 2>/dev/null; then exit 1; fi; '
            'cc unit.c -o "$TMPDIR/c"; "$TMPDIR/c"; '
            'c++ unit.cpp -o "$TMPDIR/cpp"; "$TMPDIR/cpp"; printf LINUX_OK'
        )
        result, stderr = self.run(command)
        assert '#test exit=0 signal=0 timeout=0 io_error=0' in result, (result, stderr)
        assert 'LINUX_OK' in result and 'CPP_OK' in result
        assert not (self.workspace / 'cpp').exists()
        assert (self.workspace / 'unit.c').read_text() == 'int main(void){return 0;}\n'
        self.no_groups()

    def default_network(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as receiver:
            receiver.bind(('127.0.0.1', 0))
            receiver.listen(1)
            with socket.create_connection(receiver.getsockname()) as client:
                accepted, _ = receiver.accept()
                with accepted:
                    client.sendall(b'positive control')
                    assert accepted.recv(32) == b'positive control'
                    inherited = fcntl.fcntl(client, fcntl.F_DUPFD, 64)
                    try:
                        result, stderr = self.run(f'exec ./probe network {inherited}', pass_fds=(inherited,))
                        assert 'SOCKETS_DENIED' in result and '#test exit=0' in result, (result, stderr)
                    finally:
                        os.close(inherited)
        self.no_groups()

    def failed_setup(self):
        command = 'printf MUST_NOT_EXECUTE; touch launched'
        wrong_fs = self.base / 'not-a-cgroup'
        wrong_fs.mkdir()
        missing_controllers = self.args.cgroup / f'cxf-no-controllers-{os.getpid()}'
        missing_controllers.mkdir()
        try:
            for path in (wrong_fs, missing_controllers, wrong_fs / 'missing'):
                result, stderr = self.run(command, cgroup=path)
                assert '#fail' in result and 'isolation refused (cgroup)' in stderr, (result, stderr)
                assert 'MUST_NOT_EXECUTE' not in result + stderr and not (self.workspace / 'launched').exists()
        finally:
            missing_controllers.rmdir()
        result, stderr = self.run(command, wrapper=(str(self.args.probe), 'deny-unshare'))
        assert '#fail' in result and 'isolation refused (namespace)' in stderr, (result, stderr)
        assert 'MUST_NOT_EXECUTE' not in result + stderr and not (self.workspace / 'launched').exists()
        big = self.workspace / 'beyond-budget'
        try:
            with big.open('wb') as fd:
                fd.truncate(65 * 1024 * 1024)
            result, stderr = self.run(command)
            assert '#fail' in result and 'isolation refused (filesystem)' in stderr, (result, stderr)
            assert 'MUST_NOT_EXECUTE' not in result + stderr and not (self.workspace / 'launched').exists()
        finally:
            big.unlink()
        self.no_groups()

    def refused_options(self):
        for cgroup, flags, reason in [
            (False, (), 'requires --test-cgroup'),
            (True, ('--test-net', 'allow'), 'requires clean env'),
            (True, ('--test-env', 'inherit'), 'requires clean env'),
            (True, ('--test-write', str(self.workspace)), 'requires clean env'),
        ]:
            with self.launch('printf MUST_NOT_EXECUTE', cgroup=cgroup, flags=flags, no_request=True) as (p, f):
                stdout, stderr = p.communicate(timeout=10)
                assert p.returncode == 2 and not stdout and reason in stderr and not f.bodies, stderr

    def tree(self, mode, status, *, timeout=4000, host_signal=None):
        with self.launch(f'exec ./probe {mode}', timeout=timeout) as (proc, fixture):
            group = eventually(self.group)

            def descendants():
                try:
                    pids = [int(s) for s in (group / 'cgroup.procs').read_text().split()]
                    sessions = [
                        int(Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[3])
                        for pid in pids
                    ]
                    return pids if len(pids) >= 4 and any(pid == sid for pid, sid in zip(pids, sessions)) else None
                except FileNotFoundError:
                    return None

            pids = eventually(descendants)
            fds = [os.pidfd_open(pid) for pid in pids]
            try:
                if host_signal == signal.SIGTERM:
                    os.killpg(proc.pid, host_signal)
                elif host_signal == signal.SIGKILL:
                    proc.kill()
                if host_signal:
                    assert proc.wait(timeout=10) == -host_signal
                else:
                    result, stderr = self.finish(proc, fixture)
                    assert status in result and 'DETACHED_READY' in result, (result, stderr)
                eventually(lambda: not group.exists())
                for fd in fds:
                    poll = select.poll()
                    poll.register(fd, select.POLLIN)
                    assert poll.poll(1000), 'descendant is still alive'
            finally:
                for fd in fds:
                    os.close(fd)
        self.no_groups()

    def resource_pids(self):
        with self.launch('exec ./probe pids') as (proc, fixture):
            group = eventually(self.group)
            assert (group / 'pids.max').read_text().strip() == '64'
            assert eventually(lambda: counters(group / 'pids.events').get('max', 0)) > 0
            assert (group / 'pids.current').read_text().strip() == '64'
            result, stderr = self.finish(proc, fixture)
            assert 'PIDS_CAP' in result and '#test exit=0' in result, (result, stderr)
        self.no_groups()

    def resource_memory(self):
        with self.launch('exec ./probe memory', timeout=12000) as (proc, fixture):
            group = eventually(self.group)
            assert (group / 'memory.max').read_text().strip() == '536870912'
            assert (group / 'memory.swap.max').read_text().strip() == '0'
            result, stderr = self.finish(proc, fixture)
            assert 'MEMORY_TOUCHING' in result and '#test exit=-1 signal=9 timeout=0 io_error=0' in result, (result, stderr)
        self.no_groups()

    def resource_cpu(self):
        with self.launch('exec ./probe cpu') as (proc, fixture):
            group = eventually(self.group)
            assert (group / 'cpu.max').read_text().strip() == '100000 100000'
            assert eventually(lambda: counters(group / 'cpu.stat').get('nr_throttled', 0)) > 0
            result, stderr = self.finish(proc, fixture)
            assert 'CPU_LOAD_DONE' in result and '#test exit=0' in result, (result, stderr)
        self.no_groups()

    def resource_scratch(self):
        result, stderr = self.run('exec ./probe scratch')
        assert 'SCRATCH_CAP' in result and '#test exit=0' in result, (result, stderr)
        self.no_groups()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, default=ROOT / 'build/agentctl')
    parser.add_argument('--probe', type=Path, default=ROOT / 'build/linux_sandbox_probe')
    parser.add_argument('--cgroup', type=Path, required=True)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    args.binary, args.probe, args.cgroup = args.binary.resolve(), args.probe.resolve(), args.cgroup.resolve()
    with tempfile.TemporaryDirectory(prefix='cxf-verify-linux-') as folder:
        s = Suite(args, Path(folder))
        s.no_groups()
        cases = {
            'normal_files': s.normal_files,
            'default_network': s.default_network,
            'failed_setup': s.failed_setup,
            'refused_options': s.refused_options,
            'tree_normal': lambda: s.tree('detached', '#test exit=0 signal=0 timeout=0 io_error=0'),
            'tree_failure': lambda: s.tree('detached-failure', '#test exit=7 signal=0 timeout=0 io_error=0'),
            'tree_timeout': lambda: s.tree('detached-wait', '#test exit=-1 signal=9 timeout=1 io_error=0', timeout=1800),
            'tree_host_cancel': lambda: s.tree('detached-wait', '', host_signal=signal.SIGTERM),
            'tree_host_killed': lambda: s.tree('detached-wait', '', host_signal=signal.SIGKILL),
            'resource_pids': s.resource_pids,
            'resource_memory': s.resource_memory,
            'resource_cpu': s.resource_cpu,
            'resource_scratch': s.resource_scratch,
        }
        for name, case in cases.items():
            case()
            print('PASS:', name, flush=True)
    if args.report:
        args.report.write_text(json.dumps({'passed': True, 'cases': list(cases)}, indent=2) + '\n')
    print(f'Linux test.run: {len(cases)} kernel suites passed')


if __name__ == '__main__':
    main()
