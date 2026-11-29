#!/usr/bin/env python3
"""Compare live backing of tied GGUF weights in three cxf Native load modes on Apple Silicon."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PIN = 'f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93'


def digest(path):
    checksum = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            checksum.update(chunk)
    return checksum.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ('model', 'runtime', 'sdk', 'out'):
        ap.add_argument('--' + key, type=Path, required=True)
    args = ap.parse_args()
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        ap.error('requires Apple Silicon, macOS and a Metal device')
    sdk, runtime, model = (p.resolve() for p in (args.sdk, args.runtime, args.model))
    rev = subprocess.check_output(['git','-C',str(sdk),'rev-parse','HEAD'], text=True).strip()
    version = subprocess.run([runtime/'llama-server','--version'], capture_output=True, check=True, text=True)
    if rev != PIN or rev[:9] not in version.stdout + version.stderr:
        ap.error('requires matching llama.cpp b10938 headers and binaries')
    if args.out.exists():
        ap.error('choose a new output file')
    sources = sorted((ROOT/'src').glob('*.c'))
    probe = ROOT/'tests/mac_weight_backing.cpp'
    includes = ['-I' + str(p) for p in (ROOT/'include', ROOT/'src', sdk/'include', sdk/'ggml/include', sdk/'src')]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(['cc','-std=c11','-O2',*includes,'-c',*sources], cwd=tmp, check=True)
        exe = Path(tmp)/'weight-probe'
        subprocess.run(['c++','-std=c++17','-O2',*includes,probe,*sorted(Path(tmp).glob('*.o')),
                        '-L'+str(runtime),'-Wl,-rpath,'+str(runtime),'-lllama','-lggml','-lggml-base','-o',exe], check=True)
        rows = []
        modes = ['auto', 'mmap', 'none']
        reference = None
        for rep in range(-1, 3):
            offset = max(rep, 0)
            for mode in modes[offset:] + modes[:offset]:
                run = subprocess.run([exe, model, runtime, mode], text=True, capture_output=True)
                if run.returncode:
                    raise RuntimeError(run.stderr[-3500:])
                row = json.loads(run.stdout)
                resolved = re.findall(r'load_mode = (\w+)', run.stderr)
                assert resolved == ['none' if mode == 'none' else 'mmap'], resolved
                assert row['mode'] == mode and row['tied_refs'] == 1 and row['payload_bytes'] > 0
                assert len(row['generated_ids']) == 8
                if reference is None:
                    reference = row['generated_ids']
                assert reference == row['generated_ids']
                if mode == 'none':
                    assert row['file_backed_payload_bytes'] == 0 and row['extra_tied_address_bytes'] > 0
                else:
                    assert row['file_backed_payload_bytes'] == row['payload_bytes'] and row['extra_tied_address_bytes'] == 0
                if rep >= 0:
                    rows.append(dict(kind='weight_backing', rep=rep+1, resolved_mode=resolved[0], **row))
                print(f'{rep+1} {mode}: {row["extra_tied_address_bytes"]} extra tied bytes', flush=True)
    tracked = [*sources, *sorted((ROOT/'include/cxf').glob('*.h')), ROOT/'src/llama_internal.h',
               probe, Path(__file__).resolve()]
    report = dict(experiment='E84', measured_on=subprocess.check_output(['date','+%Y-%m-%d'],text=True,
                  env={'TZ':'Asia/Shanghai'}).strip(), model=model.name, model_bytes=model.stat().st_size,
                  model_sha256=digest(model), llama_commit=rev, system='macOS '+platform.mac_ver()[0],
                  hardware=subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'],text=True).strip(),
                  unified_memory_bytes=int(subprocess.check_output(['sysctl','-n','hw.memsize'])),
                  runtime_sha256={n:digest(runtime/n) for n in ('libllama.dylib','libggml-metal.dylib')},
                  settings=dict(context=4096, batch=512, gpu_layers=99, threads=4),
                  method='Default parameters, one process per mode. One warm-up per mode followed by three rotated orders. After eight greedy tokens, compare every live tensor host address, the model file device/inode and file offset across each VM region. Count distinct addresses for repeated references to the same GGUF tensor.',
                  scope='Single-file Qwen3 Q8_0 on Apple Silicon, one Native process and one model. Tied token_embd.weight has both a CPU and a Metal reference.',
                  limits=['Extra tied bytes count distinct live address ranges for the same GGUF tensor, not KV, driver-private copies or a physical-page census.',
                          'Resident size and physical footprint are process-wide snapshots after generation and before reading diagnostic GGUF metadata. Measured separately from tensor storage; no load peak or latency comparison. Windows is outside this run.'],
                  sources_sha256={str(p.relative_to(ROOT)):digest(p) for p in tracked},rows=rows)
    with args.out.open('x') as output:
        json.dump(report,output,indent=2)
        output.write('\n')


if __name__ == '__main__':
    main()
