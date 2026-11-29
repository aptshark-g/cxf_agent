#!/usr/bin/env python3
"""Real CLI name compatibility, history and permission checks; loopback only."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from test_agentctl_repl import Fixture
from test_segment_cli import clean_env

ROOT = Path(__file__).resolve().parents[1]


def calls(*steps):
    return {'tool_calls': [
        {'id': f'c{i}', 'type': 'function', 'function': {
            'name': name, 'arguments': json.dumps({'args': args}, ensure_ascii=False)}}
        for i, (name, args) in enumerate(steps)]}


def segment(*steps):
    return calls(('task_segment', json.dumps({
        'revision': 1, 'from': 0,
        'steps': [{'tool': name, 'args': args} for name, args in steps]},
        ensure_ascii=False, separators=(',', ':'))))


def suite(binary, base):
    base.mkdir(parents=True, exist_ok=False)
    results = []

    def run(name, answers, flags=(), command=None, stdin='Run fixture.\n', expected_rc=0, expected_requests=None):
        directory = base / name
        directory.mkdir()
        workspace = directory / 'workspace'
        workspace.mkdir()
        (workspace / 'input.txt').write_bytes('fs.read\n中文\n'.encode())
        (workspace / 'audit.log').write_bytes(b'')
        (workspace / '.env').write_text('SYNTHETIC_NAME_TEST_PRIVATE\n')
        config = directory / 'config.json'
        config.write_text('{}\n')
        trace = directory / 'trace.txt'
        fixture = Fixture(answers + ['DONE\nFinished.'])
        env = clean_env()
        env.update(CXF_LLM_URL=fixture.url, CXF_LLM_MODEL='fixture', CXF_MODEL_SCOPE='local')
        argv = [str(binary.resolve()), '--config', str(config), '--root', str(workspace),
                '--trace', str(trace), '--rounds', '10']
        for flag in flags:
            argv.extend([flag, str(workspace)] if flag in ('--append', '--write') else [flag])
        if command:
            argv.extend(['--test-command', command])
        try:
            proc = subprocess.run(argv, input=stdin, capture_output=True, text=True,
                                  env=env, cwd=ROOT, timeout=30)
        finally:
            fixture.close()
        (directory / 'stdout.txt').write_text(proc.stdout)
        (directory / 'stderr.txt').write_text(proc.stderr)
        assert proc.returncode == expected_rc, (name, proc.returncode, proc.stderr)
        expected_requests = len(answers) + 1 if expected_requests is None else expected_requests
        assert len(fixture.bodies) == expected_requests, (name, len(fixture.bodies))
        for body in fixture.bodies:
            names = [tool['function']['name'] for tool in body.get('tools', [])]
            assert len(names) == len(set(names)) and all(re.fullmatch(r'[A-Za-z0-9_-]{1,63}', s) for s in names)
            assert 'defer_loading' not in json.dumps(body) and 'additional_tools' not in body
            for message in body['messages']:
                for call in message.get('tool_calls', []):
                    assert re.fullmatch(r'[A-Za-z0-9_-]{1,63}', call['function']['name'])
        text = trace.read_text()
        results.append(dict(case=name, passed=True, requests=len(fixture.bodies)))
        return workspace, fixture.bodies, text

    for spelling in ('legacy', 'wire'):
        read, append = ('fs.read', 'fs.append') if spelling == 'legacy' else ('fs_read', 'fs_append')
        w, bodies, trace = run(spelling, [calls((read, 'input.txt')),
            calls((append, 'audit.log\nfs.read\n中文\n'))], ['--append'])
        assert (w / 'audit.log').read_bytes() == 'fs.read\n中文\n'.encode()
        history = [c['function']['name'] for m in bodies[-1]['messages'] for c in m.get('tool_calls', [])]
        assert history == ['fs_read', 'fs_append']
        assert trace.count('"name":"impl/fs.append.fs"') == 1
        assert any('fs.read\n中文' in m.get('content', '') for m in bodies[-1]['messages'] if m['role'] == 'tool')
        assert not any('SYNTHETIC_NAME_TEST_PRIVATE' in json.dumps(b) for b in bodies)
    w, bodies, trace = run('mixed_batch', [calls(('fs_read', 'input.txt'), ('fs.list', '.'))])
    assert trace.count('"name":"impl/fs.read.fs"') == 1 and trace.count('"name":"impl/fs.list.fs"') == 1
    run('text_call', ['CALL|fs_read\ninput.txt'])
    _, bodies, _ = run('repl_reload', [calls(('fs.read', 'input.txt')), 'DONE\nFirst.',
        calls(('fs_read', 'input.txt'))], ['--repl'],
        stdin='first\n/model fixture-reloaded\nsecond\n/quit\n')
    assert bodies[-1]['model'] == 'fixture-reloaded'
    for spelling in ('fs_write_apply', 'fs.write_apply'):
        w, _, trace = run('unmounted_' + spelling, [calls((spelling, 'input.txt\nCHANGED\n'))], expected_rc=1, expected_requests=1)
        assert (w / 'input.txt').read_bytes() == 'fs.read\n中文\n'.encode()
        assert 'impl/fs.write_apply' not in trace
    w, bodies, trace = run('segment_failure', [segment(('fs_append', 'audit.log\nPREFIX\n'),
        ('test_run', ''), ('fs_append', 'audit.log\nSUFFIX\n'))],
        ['--append', '--segments'], "printf 'PASS\\n'; exit 7")
    assert (w / 'audit.log').read_bytes() == b'PREFIX\n'
    assert 'state=notrun' in json.dumps(bodies) and 'exit=7' in json.dumps(bodies)
    w, _, trace = run('segment_semantic_failure', [segment(('fs_replace_line', 'input.txt\nMISSING\nX'),
        ('fs_append', 'audit.log\nWRONG\n'))], ['--write', '--append', '--segments'])
    assert not (w / 'audit.log').read_bytes() and '"state":1' in trace
    w, _, _ = run('segment_direct_bypass', [calls(('fs_append', 'audit.log\nWRONG\n'))], ['--append', '--segments'])
    assert not (w / 'audit.log').read_bytes()
    _, bodies, trace = run('sensitive_alias', [calls(('fs_read', '.env'))])
    assert 'SYNTHETIC_NAME_TEST_PRIVATE' not in json.dumps(bodies) + trace
    malformed = calls(('fs_append', 'audit.log\nWRONG\n'), ('fs_read', 'input.txt'))
    malformed['tool_calls'][1]['function']['arguments'] = '{"args":"input.txt",}'
    w, _, trace = run('invalid_batch', [malformed], ['--append', '--repl'], stdin='first\nsecond\n/quit\n')
    assert not (w / 'audit.log').read_bytes() and '"kind":"tool"' not in trace
    summary = dict(cases=results, passed=True, scope='synthetic loopback; no model or performance measurements')
    (base / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(f'tool names CLI: {len(results)} compatibility/security cases passed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, default=ROOT / 'build/agentctl')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.out:
        suite(args.binary, args.out.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix='cxf-tool-names-') as directory:
            suite(args.binary, Path(directory) / 'cases')


if __name__ == '__main__':
    main()
