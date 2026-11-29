"""E87: compare the Qwen3-1.7B release and its Tool fine-tune on the E86 tasks."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path, PurePosixPath
import platform
import re
import subprocess
import tempfile
from zoneinfo import ZoneInfo

from bench_tool_model_tasks import GOAL, TOOL_SHA, TOOL_SOURCE, collect_rows
from test_quantized_agent_tools import (
    FIXTURES, PROMPTS, ROOT, SYSTEM, chat_template, digest, received, with_template,
)

ORIGINAL_SOURCE = ('https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/blob/'
                   'd7f544eead698dbd1f15126ef60b45a1e1933222/Qwen3-1.7B-Q3_K_M.gguf')
ORIGINAL_SHA = '8070f21b9763ef653289e20252592d0aab6680948f36eb5b4362d403fef09170'
CONTROL = 'Original + Tool template'


def directory_turns(trace, leaf, code):
    """Only receipts in this turn's input are available when its actions are chosen."""
    turns = []
    target = PurePosixPath('inbox', leaf)
    for turn in re.split(rb'^=== call \d+ === rc=-?\d+\n', trace, flags=re.M)[1:]:
        prompt, action = re.split(rb'^-- act \(\d+ B\) --\n', turn, maxsplit=1, flags=re.M)
        receipts = received(prompt)
        listing = any(name == 'fs.list' and PurePosixPath(args) == target.parent
                      and f'f {leaf}' in body.splitlines() and '#list' in body for name, args, body in receipts)
        value = any(name == 'fs.read' and PurePosixPath(args.split('\n')[0]) == target
                    and body.startswith('#file ') and f'ANSWER={code}' in body.splitlines()
                    for name, args, body in receipts)
        events = [json.loads(line[9:]) for line in action.splitlines() if line.startswith(b'[timing] ')]
        executed = [e for e in events if e['kind'] == 'tool']
        actions = []
        if executed:
            block = action.partition(b'[timing] ')[0]
            requests = [line[5:].decode().partition(' ') for line in block.splitlines() if line.startswith(b'CALL ')]
            assert len(requests) == len(executed)
            for (name, _, args), event in zip(requests, executed):
                assert event['name'] == f'impl/{name}.fs'
                actions.append(dict(tool=name, arg=args, rc=event['rc']))
        turns.append(dict(listing_in_input=listing, target_value_in_input=value,
                          actions=actions, final=action.startswith(b'DONE ')))
    assert turns
    return turns


def directory_outcome(turns, leaf, exact_answer):
    target = PurePosixPath('inbox', leaf)
    early = False
    selected_turn = None
    answered = False
    for i, turn in enumerate(turns):
        for action in turn['actions']:
            if action['tool'] == 'fs.read':
                if not turn['listing_in_input']:
                    early = True
                elif action['rc'] == 0 and PurePosixPath(action['arg']) == target:
                    selected_turn = i
        if (selected_turn is not None and selected_turn < i and turn['target_value_in_input']
                and turn['final'] and exact_answer):
            answered = True
    return dict(listed=any(t['listing_in_input'] for t in turns), premature_read=early,
                selected_after_receipt=selected_turn is not None,
                waited_and_answered=not early and answered)


def metadata(path, runtime, source):
    return dict(file=path.name, sha256=digest(path), bytes=path.stat().st_size, source=source,
                chat_template_sha256=hashlib.sha256(chat_template(path, runtime)).hexdigest())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ('original', 'tool', 'binary', 'runtime', 'out'):
        ap.add_argument('--' + key, type=Path, required=True)
    a = ap.parse_args()
    if (platform.system(), platform.machine()) != ('Darwin', 'arm64'):
        ap.error('requires Apple Silicon Metal and macOS time -l')
    models = {'Original': a.original.resolve(), 'Tool': a.tool.resolve()}
    runtime, binary, out = a.runtime.resolve(), a.binary.resolve(), a.out.resolve()
    meta = {name: metadata(p, runtime, source) for (name, p), source in
            zip(models.items(), (ORIGINAL_SOURCE, TOOL_SOURCE))}
    assert meta['Original']['sha256'] == ORIGINAL_SHA and meta['Tool']['sha256'] == TOOL_SHA
    e86 = json.loads((ROOT / 'docs/evidence/qwen-tool-agent-tasks-20261126.json').read_text())
    prompts = {**PROMPTS, 'goal_only': GOAL}
    assert (prompts, SYSTEM, list(map(list, FIXTURES))) == (e86['prompts'], e86['system_prompt'], e86['fixtures'])
    out.mkdir(parents=True, exist_ok=False)
    rows = collect_rows(models, binary, runtime, out, prompts)
    with tempfile.TemporaryDirectory(prefix='cxf-e87-') as temp:
        control = Path(temp) / 'Qwen3-1.7B-Q3_K_M-tool-template.gguf'
        tpl = chat_template(models['Tool'], runtime)
        payload = with_template(models['Original'], tpl, control, runtime)
        meta[CONTROL] = metadata(control, runtime, 'Original tensor payload, Tool chat template')
        rows.extend(collect_rows({CONTROL: control}, binary, runtime, out, prompts))
    for row in rows:
        row['tool_dispatched'] = bool(row['calls'])
        if row['case'] in ('list_read', 'goal_only'):
            code, leaf = FIXTURES[row['fixture'] - 1]
            log = out / f'{row["case"]}-{row["fixture"]}-{row["mode"].replace(" ", "-")}' / 'trace'
            turns = directory_turns(log.read_bytes(), leaf, code)
            assert [a['tool'] for t in turns for a in t['actions']] == row['calls']
            row['turns'] = turns
            row['directory'] = directory_outcome(turns, leaf, row['exit'] == 0 and row['answer'] == code)
    sources = [*e86['sources_sha256'], 'tests/bench_qwen_original.py']
    report = dict(experiment='E87', measured_on=str(datetime.datetime.now(ZoneInfo('Asia/Shanghai')).date()),
                  hardware=subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'],text=True).strip(),
                  system='macOS ' + platform.mac_ver()[0], models=meta,
                  control_tensor_payload_sha256=payload, runtime_sha256=digest(runtime / 'libllama.dylib'),
                  binary_sha256=digest(binary), sources_sha256={p:digest(ROOT / p) for p in sources},
                  prompts=prompts, system_prompt=SYSTEM, fixtures=FIXTURES, decoy=e86['decoy'],
                  scope='E86 seven paired cases on Mac Metal. Two shipping Q3_K_M models alternate first position. Then the original tensor payload with the Tool template. One fresh process per task, auto/mmap, greedy, context 4096, up to 192 tokens per call, six rounds.',
                  limits=['Two fixtures per case. Packaging and quantization inputs may differ between publishers.',
                          'Active means any host dispatch on a tool task, even if it fails. Arithmetic is scored separately. A strict directory success requires the directory receipt before any read, a successful actual target read, and then the exact value in the final response.',
                          'Peak RSS and physical footprint are overlapping Darwin process counters, including startup and short tasks.'],
                  rows=rows)
    (out / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
