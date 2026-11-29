#!/usr/bin/env python3
"""Check the current tool handbook against real /tools; never request a model."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MANUAL = ROOT / 'docs/tools-manual.md'
SNAPSHOT = ROOT / 'docs/tools-catalog.json'
BASE = {'fs.grep', 'fs.list', 'fs.read'}
WRITE = {'fs.diff', 'fs.edit', 'fs.replace_line', 'fs.write_apply'}
PROFILES = {
    'read': ([], BASE),
    'node_tools': (['--node-worker-socket', '$SOCKET'], {'fs.list', 'fs.read', 'llm.local'}),
    'linux_worker': (['--read-worker-socket', '$SOCKET'], {'fs.read'}),
    'diff': (['--diff', '$ROOT'], BASE | {'fs.diff'}),
    'create': (['--create', '$ROOT'], BASE | {'fs.write_new'}),
    'write': (['--write', '$ROOT'], BASE | WRITE),
    'append': (['--append', '$ROOT'], BASE | {'fs.append'}),
    'test': (['--test-command', 'true'], BASE | {'test.run'}),
    'http': (['--net', '127.0.0.1:9'], BASE | {'http.post'}),
    'local': (['--local-config', '$LOCAL'], BASE | {'llm.local'}),
    'combined': (['--write', '$ROOT', '--append', '$ROOT', '--test-command', 'true',
                  '--net', '127.0.0.1:9', '--local-config', '$LOCAL'],
                 BASE | WRITE | {'fs.append', 'test.run', 'http.post', 'llm.local'}),
    'segments': (['--write', '$ROOT', '--append', '$ROOT', '--test-command', 'true',
                  '--net', '127.0.0.1:9', '--local-config', '$LOCAL', '--segments'],
                 BASE | WRITE | {'fs.append', 'test.run', 'http.post', 'llm.local', 'task.segment'}),
    'task_only': (['--model-scope', 'cloud', '--cloud-egress', 'task'], set()),
}


def capture(binary):
    definitions, profiles, scoped = {}, {}, {}
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(('CXF_', 'OPENAI_', 'ANTHROPIC_', 'DEEPSEEK_'))}
    env.update(CXF_LLM_URL='http://127.0.0.1:9/v1/chat/completions', CXF_LLM_MODEL='catalog-only')
    with tempfile.TemporaryDirectory(prefix='cxf-tool-docs-', dir='/tmp') as folder:
        root = Path(folder)
        config = root / 'empty.json'
        config.write_text('{}\n')
        local = root / 'local.json'
        local.write_text(json.dumps({'api': {'url': 'http://127.0.0.1:9/v1/chat/completions', 'model': 'catalog-only'}}))
        for profile, (flags, expected) in PROFILES.items():
            argv = [str(binary.resolve()), '--config', str(config), '--model-scope', 'local', '--repl']
            if '$SOCKET' not in flags:
                argv += ['--root', folder]
            paths = {'$ROOT': folder, '$LOCAL': str(local), '$SOCKET': str(root / 'worker.sock')}
            argv += [paths.get(flag, flag) for flag in flags]
            proc = subprocess.run(argv, input='/tools\n/quit\n', cwd=ROOT, env=env,
                                  text=True, capture_output=True, timeout=20)
            if proc.returncode:
                raise ValueError('catalog-only CLI failed: ' + profile)
            arrays = [json.loads(line) for line in proc.stdout.splitlines() if line.startswith('[')]
            if len(arrays) != 1 or not isinstance(arrays[0], list):
                raise ValueError('expected one /tools array: ' + profile)
            actual = arrays[0]
            names = [row['function']['name'] for row in actual]
            expected_wire = {s.replace('.', '_') for s in expected}
            if len(names) != len(set(names)) or set(names) != expected_wire:
                raise ValueError('mounted tool set differs: ' + profile)
            profiles[profile] = names
            if profile == 'node_tools':
                scoped[profile] = actual
                continue
            for row in actual:
                name = row['function']['name']
                if name in definitions and definitions[name] != row:
                    raise ValueError('same name has different schema: ' + name)
                definitions[name] = row
    return {'schema_version': 1, 'source': 'actual agentctl /tools; zero model requests',
            'profiles': profiles, 'scoped_tools': scoped, 'tools': [definitions[k] for k in sorted(definitions)]}


def check_manual(text, catalog):
    if catalog['schema_version'] != 1:
        raise ValueError('unsupported catalog revision')
    rows = re.findall(r'^\| `([a-z][a-z0-9_.]*)` \| `([a-z][a-z0-9_]*)` \|', text, re.M)
    pairs = dict(rows)
    tools = {row['function']['name']: row for row in catalog['tools']}
    if len(pairs) != len(rows) or len(set(pairs.values())) != len(rows) or set(pairs.values()) != set(tools):
        raise ValueError('handbook name table differs from /tools catalog')
    sections = dict(re.findall(r'^## ([a-z][a-z0-9_.]*)\n(.*?)(?=^## |\Z)', text, re.M | re.S))
    if set(sections) != set(pairs):
        raise ValueError('handbook tool sections differ from catalog')
    for internal, wire in pairs.items():
        if internal.replace('.', '_') != wire:
            raise ValueError('wrong name mapping: ' + internal)
        section = sections[internal]
        for field in ('名称', '启用', '用途', '参数', '调用示例', '返回值', '错误处理'):
            if '**' + field + '**' not in section:
                raise ValueError('missing field ' + field + ': ' + internal)
        examples = re.findall(r'```json\n(.*?)\n```', section, re.S)
        if not examples:
            raise ValueError('missing JSON example: ' + internal)
        for block in examples:
            example = json.loads(block)
            if set(example) != {'name', 'arguments'} or example['name'] != wire:
                raise ValueError('wrong example name: ' + internal)
            args = example['arguments']
            if set(args) != {'args'} or not isinstance(args['args'], str):
                raise ValueError('wrong args envelope: ' + internal)
            if len(json.dumps(args, ensure_ascii=False, separators=(',', ':')).encode()) > 1024:
                raise ValueError('example exceeds current arguments capacity: ' + internal)
            if internal == 'task.segment':
                plan = json.loads(args['args'])
                if not {'revision', 'from', 'steps'} == set(plan):
                    raise ValueError('wrong segment example')
        parameters = tools[wire]['function']['parameters']
        if parameters != {'type': 'object', 'properties': {'args': parameters['properties']['args']},
                          'required': ['args'], 'additionalProperties': False} or parameters['properties']['args']['type'] != 'string':
            raise ValueError('parameter schema needs handbook review: ' + internal)
    node_rows = re.findall(r'^\| `([a-z_]+)` \| `(\{[^\n]*?\})` \|', text, re.M)
    node_names = [row['function']['name'] for row in catalog['scoped_tools']['node_tools']]
    if sorted(name for name, _ in node_rows) != sorted(node_names):
        raise ValueError('node window examples differ from its scoped /tools declarations')
    node_args = {}
    for name, raw in node_rows:
        args = json.loads(raw)
        if set(args) != {'args'} or not isinstance(args['args'], str):
            raise ValueError('invalid node window arguments: ' + name)
        node_args[name] = args['args']
    node, _, filename = node_args['fs_read'].partition('/')
    if (node_args['fs_list'] != 'windows' or node != 'windows' or not filename
            or '/' in filename or node_args['llm_local'] != 'mac/' + filename):
        raise ValueError('node examples must pass the same listed filename to the Mac')
    if re.search(r'(?<![A-Za-z0-9_])E[0-9]{2,}(?![A-Za-z0-9_])', text):
        raise ValueError('historical experiments belong in history, not the current handbook')
    return len(pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='compare actual mounted /tools across profiles')
    parser.add_argument('--refresh', action='store_true', help='explicitly update the catalog snapshot from a fresh binary')
    parser.add_argument('--binary', type=Path, default=ROOT / 'build/agentctl')
    args = parser.parse_args()
    live = capture(args.binary) if args.live or args.refresh else None
    catalog = live if args.refresh else json.loads(SNAPSHOT.read_text())
    count = check_manual(MANUAL.read_text(), catalog)
    if live is not None and live != catalog:
        raise SystemExit('tool catalog drift: review handbook and schemas before --refresh')
    if args.refresh:
        SNAPSHOT.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + '\n')
    print(f'PASS: {count} tools; names, seven fields, example envelopes and parameter schemas'
          + (f'; {len(PROFILES)} actual /tools profiles, no model requests' if live is not None else ''))


if __name__ == '__main__':
    main()
