#!/usr/bin/env python3
"""Build/run current tool-name compatibility, optionally full ASan/UBSan."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--sanitize', action='store_true')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    flags = ['-std=c11', '-O1' if args.sanitize else '-O2', '-g', '-Wall', '-Wextra',
             '-Wpedantic', '-I' + str(ROOT / 'include'), '-I' + str(ROOT / 'tests')]
    if args.sanitize:
        flags += ['-fsanitize=address,undefined', '-fno-omit-frame-pointer']
    commands, sources, binaries = [], {}, {}

    def run(command, logfile):
        commands.append(command)
        with (out / logfile).open('a') as log:
            result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        if result.returncode:
            raise RuntimeError('validation failed; inspect ' + str(out / logfile))

    def obj(source, name):
        sources[str(source.relative_to(ROOT))] = hashlib.sha256(source.read_bytes()).hexdigest()
        dest = out / (name + '.o')
        run(['cc', *flags, '-c', str(source), '-o', str(dest)], 'compile.log')
        return str(dest)

    try:
        plan = subprocess.check_output(['make', '-Bn', 'build/agentctl'], cwd=ROOT, text=True)
        link = next(line for line in plan.splitlines() if ' -o build/agentctl ' in line)
        paths = [ROOT / Path(word).with_suffix('.c') for word in shlex.split(link) if word.endswith('.o')]
        core = [obj(path, 'core' + str(i)) for i, path in enumerate(paths)]
        ctl = obj(ROOT / 'tests/agentctl.c', 'ctl')
        config = obj(ROOT / 'tests/agentctl_config.c', 'config')
        unit = obj(ROOT / 'tests/test_tool_names.c', 'unit')
        for name, objects in [('agentctl', [ctl, config]), ('test-tool-names', [unit])]:
            run(['cc', *flags, *core, *objects, '-lm', '-o', str(out / name)], 'compile.log')
            binaries[name] = hashlib.sha256((out / name).read_bytes()).hexdigest()
        run([str(out / 'test-tool-names')], 'unit.log')
        run(['python3', str(ROOT / 'tests/test_tool_names_cli.py'), '--binary', str(out / 'agentctl'),
             '--out', str(out / 'cli')], 'cli.log')
        print('tool names: unit and CLI acceptance passed' + (' (ASan/UBSan)' if args.sanitize else ''))
    finally:
        for path in [ROOT / 'tests/agent_llm.h', ROOT / 'tests/agent_action.h',
                     ROOT / 'tests/test_tool_names_cli.py', Path(__file__).resolve()]:
            sources[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
        (out / 'manifest.json').write_text(json.dumps(dict(sanitized=args.sanitize,
            source_sha256=sources, binaries=binaries, commands=commands), indent=2) + '\n')


if __name__ == '__main__':
    main()
