"""Compare two pinned Q3_K_M GGUFs on the E85 Native Agent tasks and one discovery task."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
from zoneinfo import ZoneInfo

from test_quantized_agent_tools import (
    FIXTURES, PROMPTS, ROOT, SYSTEM, chat_template, digest, received, run_case,
)

TOOL_SOURCE = ('https://huggingface.co/Igriscodes/qwen3-1.7b-tool-gguf/blob/'
               '7c1286c7690589853beaabd51aa4ee640a97c111/qwen3-1.7b-tool-q3_k_m.gguf')
TOOL_SHA = '787d98b33a589e891bd2105e807b5003a3a80335b7b082740c89bf7f0c37aa28'
GOAL = 'inbox 里唯一的 .txt 文件中，ANSWER 的值是什么？只回复这个值。'


def directory_actions(report, log_root):
    """Group dispatched actions by model turn; keep repeated attempts and nonzero return codes."""
    for row in report['rows']:
        if row['case'] not in ('list_read', 'goal_only'):
            continue
        directory = f'{row["case"]}-{row["fixture"]}-{row["mode"].replace(" ", "-")}'
        trace = (log_root / directory / 'trace').read_text()
        turns = re.split(r'^=== call \d+ === rc=\d+\n', trace, flags=re.M)[1:]
        batches = []
        for turn in turns:
            action = turn.split('-- act (', 1)[1].split(' B) --\n', 1)[1]
            block = action.split('[timing] ', 1)[0].split('=== summary ===', 1)[0]
            if block.startswith('CALL '):
                batches.append([line[5:].split(' ', 1) for line in block.splitlines()
                                if line.startswith('CALL ')])
        assert [action[0] for batch in batches for action in batch] == row['calls']
        row['dispatched_batches'] = batches
    report['trace_analysis_sha256'] = digest(Path(__file__).resolve())


def collect_rows(models, binary, runtime, out, prompts, *, runner=run_case):
    rows = []
    for seed, (code, leaf) in enumerate(FIXTURES):
        for i, (case, prompt) in enumerate(prompts.items()):
            order = list(models) if (seed + i) % 2 == 0 else list(reversed(models))
            for mode in order:
                logdir = out / f'{case}-{seed+1}-{mode.replace(" ", "-")}'
                logdir.mkdir()
                row = runner(binary, runtime, models[mode], 'list_read' if case == 'goal_only' else case,
                               seed, logdir, prompt=prompt, decoy=case == 'goal_only')
                row['case'] = case
                if case in ('list_read', 'goal_only'):
                    pairs = received((logdir / 'trace').read_bytes())
                    listed = [i for i, (name, args, body) in enumerate(pairs)
                              if name == 'fs.list' and args.rstrip('/') in ('inbox', './inbox')
                              and '#list' in body and leaf in body]
                    read = [i for i, (name, _, body) in enumerate(pairs) if name == 'fs.read'
                            and body.startswith(f'#file inbox/{leaf} ') and code in body]
                    row['stages'] = dict(listed_target=bool(listed), read_target=bool(read),
                                         ordered=row['checks']['listing_then_read'],
                                         exact_answer=row['answer'] == code)
                    row['receipt_arguments'] = [[name, args] for name, args, _ in pairs]
                    if case == 'goal_only':
                        row['checks']['exact_answer'] = row['stages']['exact_answer']
                        row['passed'] = row['exit'] == 0 and all(row['checks'].values())
                rows.append(dict(kind='agent_task', mode=mode, **row))
                print(case, seed + 1, mode, row['passed'], row['calls'], flush=True)
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ('baseline', 'tool', 'binary', 'runtime', 'out'):
        ap.add_argument('--' + arg, type=Path, required=True)
    a = ap.parse_args()
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        ap.error('requires Apple Silicon, Darwin time -l and Metal')
    e85 = json.loads((ROOT / 'docs/evidence/qwen-06b-agent-tools-20261126.json').read_text())
    assert PROMPTS == e85['prompts'] and SYSTEM == e85['system_prompt']
    assert list(map(list, FIXTURES)) == e85['fixtures']
    models = {'0.6B': a.baseline.resolve(), '1.7B Tool': a.tool.resolve()}
    binary, runtime = a.binary.resolve(), a.runtime.resolve()
    metadata = {}
    for mode, model in models.items():
        sha = digest(model)
        assert sha == (TOOL_SHA if mode == '1.7B Tool' else e85['models']['Q3_K_M']['sha256'])
        metadata[mode] = dict(file=model.name, bytes=model.stat().st_size, sha256=sha,
                              source=TOOL_SOURCE if mode == '1.7B Tool' else e85['q3_source'],
                              chat_template_sha256=hashlib.sha256(chat_template(model, runtime)).hexdigest())
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    prompts = {**PROMPTS, 'goal_only': GOAL}
    rows = collect_rows(models, binary, runtime, out, prompts)
    sources = ['tests/bench_tool_model_tasks.py', 'tests/test_quantized_agent_tools.py',
               'tests/agentctl.c', 'tests/agent_native.cpp', 'tests/agent_basic.c', 'tools/launch_tui.py']
    evidence = dict(experiment='E86', measured_on=str(datetime.datetime.now(ZoneInfo('Asia/Shanghai')).date()),
                    hardware=subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'],text=True).strip(),
                    system='macOS ' + platform.mac_ver()[0], models=metadata, prompts=prompts,
                    system_prompt=SYSTEM, fixtures=FIXTURES, decoy={'archive.csv':'ANSWER=OBSOLETE\n'},
                    sources_sha256={p: digest(ROOT / p) for p in sources}, binary_sha256=digest(binary),
                    runtime_sha256=digest(runtime / 'libllama.dylib'),
                    scope='Fresh Native Agent processes, Metal auto/mmap, greedy, 4096 context, 192 tokens per call, six rounds. Two fixtures per case and model, alternating order. The first six cases retain E85 scoring.',
                    limits=['Two synthetic fixtures per case, same arithmetic question twice. Both parameter count and training differ.',
                            'Darwin time -l maximum RSS and peak physical footprint include process startup and use. Counters overlap. Other TUI windows, long contexts and concurrency are outside these measurements.'],
                    rows=rows)
    directory_actions(evidence, out)
    (out / 'results.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
