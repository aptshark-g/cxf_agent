#!/usr/bin/env python3
"""Check model batch admission against the CLI's effective tool catalog."""
import argparse
from pathlib import Path
import subprocess
import tempfile

from test_agentctl_repl import Fixture
from test_segment_cli import clean_env
from test_tool_names_cli import calls

ROOT = Path(__file__).resolve().parents[1]
DENIED = '[tools] model batch rejected: tool outside published catalog'
APPEND = ('fs_append', 'audit.log\nACCEPTED\n')
READ = ('fs.read', 'audit.log')
HIDDEN = ('agent.step', 'INERT_HIDDEN_ARGUMENT')


def run(binary, name, answers, *, expected_rc=0, flags=(), stdin='Test fixture.\n'):
    fixture = Fixture(answers)
    try:
        with tempfile.TemporaryDirectory(prefix='cxf-public-tools-') as td:
            root = Path(td)
            config = root / 'config.json'
            config.write_text('{}\n')
            trace = root / 'trace.txt'
            audit = root / 'audit.log'
            audit.write_bytes(b'')
            env = clean_env()
            env.update(CXF_LLM_URL=fixture.url, CXF_LLM_MODEL='fixture', CXF_MODEL_SCOPE='local')
            proc = subprocess.run(
                [str(binary), '--config', str(config), '--root', str(root),
                 '--append', str(root), '--trace', str(trace), *flags],
                input=stdin, capture_output=True, text=True, env=env, cwd=ROOT, timeout=20,
            )
            assert proc.returncode == expected_rc, (name, proc.returncode, proc.stderr)
            assert len(fixture.bodies) == len(answers), (name, len(fixture.bodies), proc.stderr)
            for body in fixture.bodies:
                names = {tool['function']['name'] for tool in body.get('tools', [])}
                assert names == (set() if '--cloud-egress' in flags
                                 else {'fs_append', 'fs_grep', 'fs_list', 'fs_read'}), (name, names)
            return proc, audit.read_bytes(), trace.read_text()
    finally:
        fixture.close()


def rejected(proc, audit, trace):
    assert DENIED in proc.stderr
    assert not audit
    assert '-- act (0 B) --' in trace and '"kind":"tool"' not in trace
    assert 'INERT_HIDDEN_ARGUMENT' not in proc.stderr + proc.stdout + trace


def suite(binary):
    done = 'Accepted by host.'
    proc, audit, trace = run(binary, 'public batch', [calls(APPEND, READ), done])
    assert done in proc.stdout and DENIED not in proc.stderr
    assert audit == b'ACCEPTED\n'
    assert trace.count('"name":"impl/fs.append.fs"') == 1
    assert trace.count('"name":"impl/fs.read.fs"') == 1

    for call in (HIDDEN, ('agent_step', HIDDEN[1]), ('fs.write_apply', 'audit.log\nINERT'),
                 ('fs_append_extra', APPEND[1])):
        rejected(*run(binary, call[0], [calls(call)], expected_rc=1))

    rejected(*run(binary, 'public before hidden', [calls(APPEND, HIDDEN)], expected_rc=1))
    rejected(*run(binary, 'text hidden', ['CALL|agent.step\n' + HIDDEN[1]], expected_rc=1))

    cloud_task = ('--model-scope', 'cloud', '--cloud-egress', 'task')
    rejected(*run(binary, 'empty catalog rejects mounted tool', [calls(APPEND)], expected_rc=1,
                  flags=cloud_task))
    proc, audit, _ = run(binary, 'empty catalog permits answer', [done], flags=cloud_task)
    assert done in proc.stdout and not audit

    proc, audit, trace = run(binary, 'REPL recovers on next task', [calls(APPEND, HIDDEN), done],
                             flags=('--repl',), stdin='first\n/context\nsecond\n/quit\n')
    rejected(proc, audit, trace)
    assert '-- act (0 B kept, 0 B lost) --' in proc.stdout and done in proc.stdout
    print('public tool dispatch: 10 CLI cases passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, default=ROOT / 'build/agentctl')
    suite(parser.parse_args().binary.resolve())
