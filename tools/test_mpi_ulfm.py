#!/usr/bin/env python3
"""Kill one worker within the local three-rank job and check recovery."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess

from test_mpi_local import digest


CASES = {
    'tool-before-read': (2, 1, False),
    'tool-after-read': (2, 1, True),
    'tool-after-receipt': (2, 0, True),
    'inference': (1, 0, True),
}


def verify(result, witness, case):
    failed, unknown, second_read = CASES[case]
    assert result['failed_rank'] == failed
    assert sorted(result['survivors']) == [0, 3 - failed]
    assert result['survivors'][result['new_inference_rank']] == 3 - failed
    assert result['epoch'] == 2 and result['unknown'] == unknown
    assert result['resumed'] == result['confirmed'] == 2 - unknown
    canonical = result['canonical_tokens']
    prefill = result['replayed_prefill_tokens']
    assert len(canonical) == len(prefill) == 2
    for count, replayed in zip(canonical[:2 - unknown], prefill[:2 - unknown]):
        assert count > 0
        if failed == 1:
            assert replayed == count
        else:
            assert 0 < replayed < count
    if unknown:
        assert canonical[1] == prefill[1] == 0
    files = {'1.started': 'ok\n', '1.finished': '0\n'}
    if second_read:
        files.update({'2.started': 'ok\n', '2.finished': '0\n'})
    observed = {file.name: file.read_text() for file in witness.iterdir()}
    assert observed == files, (case, observed)
    return len(files) // 2


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mpirun', required=True)
    p.add_argument('--binary', type=Path, required=True)
    p.add_argument('--model', type=Path, required=True)
    p.add_argument('--runtime', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--repetitions', type=int, default=3, choices=range(1, 11))
    p.add_argument('--gpu-layers', type=int, default=99, choices=(0, 99))
    args = p.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    root = out / 'workspace'
    root.mkdir()
    for slot in (0, 1):
        (root / f'note-{slot}.txt').write_text(f'fixture-{slot}\n')
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(('CXF_', 'OMPI_MCA_', 'PRTE_MCA_', 'OPENAI_', 'ANTHROPIC_', 'DEEPSEEK_'))}
    base = [str(args.binary.resolve()), '--root', str(root), '--model', str(args.model.resolve()),
            '--backend', str(args.runtime.resolve()), '--gpu-layers', str(args.gpu_layers)]
    records = []

    def run(label, case, *, enable=True):
        path = out / label
        path.mkdir()
        witness = path / 'witness'
        witness.mkdir()
        ft = ['--with-ft', 'ulfm'] if enable else []
        argv = [args.mpirun, *ft, '--mca', 'pml', 'ob1', '--bind-to', 'none', '-n', '3',
                *base, '--ulfm-check', case, '--ulfm-witness', str(witness)]
        try:
            result = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired as error:
            (path / 'timeout.stdout').write_bytes(error.stdout or b'')
            (path / 'timeout.stderr').write_bytes(error.stderr or b'')
            raise
        (path / 'stdout').write_text(result.stdout)
        (path / 'stderr').write_text(result.stderr)
        assert 'AddressSanitizer' not in result.stderr and 'runtime error:' not in result.stderr, label
        return result, witness

    denied, witness = run('disabled', 'inference', enable=False)
    assert denied.returncode == 2 and not denied.stdout and not list(witness.iterdir())
    assert 'require mpirun --with-ft ulfm --mca pml ob1' in denied.stderr

    for rep in range(args.repetitions):
        for case in CASES:
            label = f'{rep + 1:02d}-{case}'
            result, witness = run(label, case)
            assert result.returncode == 0, (label, result.returncode, result.stderr[-1800:])
            record = json.loads(result.stdout)
            records.append(dict(record, case=case, repetition=rep + 1,
                                witnessed_reads=verify(record, witness, case)))
            print(f'PASS {label}', flush=True)

    version = subprocess.check_output([args.mpirun, '--version'], text=True).splitlines()[0]
    summary = {'runtime': version, 'platform': platform.platform(), 'binary_sha256': digest(args.binary),
               'model_sha256': digest(args.model), 'gpu_layers': args.gpu_layers, 'disabled_rejected': True,
               'repetitions': args.repetitions, 'cases': records}
    (out / 'results.json').write_text(json.dumps(summary, indent=2) + '\n')


if __name__ == '__main__':
    main()
