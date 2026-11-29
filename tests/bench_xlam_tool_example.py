"""Reproduce the E94 and E95 native xLAM example comparisons on Mac."""
import argparse
from datetime import datetime
import json
from pathlib import Path, PurePosixPath
import platform
import subprocess
from zoneinfo import ZoneInfo

from bench_directory_prompt_forms import BASELINE, MARK, apply_template, attempt, sha_text
from bench_directory_prompts import CASES
from bench_xlam_path_hint import check_pair
from bench_xlam_service import ALIAS, XLAM, measured_server
from test_quantized_agent_tools import FIXTURES, ROOT, case_workspace, chat_template, digest, received

ARM = 'real_tool_example'
SELECTION = 'extension_example'
PLACEHOLDER = ('[{"name": "tool_call_name", "arguments": {"arg1": "value1", "arg2": "value2"}}, '
               '... (additional parallel tool calls as needed)]')
EXAMPLE = '''Assistant:
[{"name": "fs_list", "arguments": {"args": "docs"}}]
Tool result (excerpt):
f guide.md
Assistant:
[{"name": "fs_read", "arguments": {"args": "docs/guide.md"}}]'''
SELECT_EXAMPLE = 'User: Read the .md file in docs.\n' + EXAMPLE.replace('f guide.md', 'f archive.csv\nf guide.md')
EXAMPLES = {ARM: EXAMPLE, SELECTION: SELECT_EXAMPLE}
COMPARISONS = {
    'E94': ('E93', 'xlam-path-hint', BASELINE, ARM),
    'E95': ('E94', 'xlam-tool-example', ARM, SELECTION),
}


def replace_example(text, example=EXAMPLE):
    if text.splitlines().count(PLACEHOLDER) != 1 or text.count(PLACEHOLDER) != 1:
        raise ValueError('Expected exactly one complete native placeholder line')
    return text.replace(PLACEHOLDER, example, 1)


def expected_render(native, arm):
    if arm == BASELINE:
        return native
    instructions, boundary, rest = native.partition('The available tools are:')
    assert boundary and instructions.startswith('<|im_start|>system\n')
    return replace_example(instructions, EXAMPLES[arm]) + boundary + rest


def first_read_choice(turns, leaf):
    for index, turn in enumerate(turns, start=1):
        paths = [a['arg'] for a in turn['actions'] if a['tool'] == 'fs.read']
        if paths:
            names = [PurePosixPath(path.partition('\n')[0]).name for path in paths]
            selected = turn['listing_in_input'] and all(name == leaf for name in names)
            return dict(first_read_turn=index, first_read_args=paths, selected_file=selected)
    return dict(first_read_turn=None, first_read_args=[], selected_file=False)


def verify_rounds(port, rows, requests, controls):
    assert len(rows) == len(requests)
    for row, bodies in zip(rows, requests):
        reference = controls[row['case'], row['fixture']]['renders'][0]
        fixed_fields = {k:v for k,v in bodies[0].items() if k != 'messages'}
        assert len(bodies) == len(row['renders']) == row['model_calls']
        for body, audit in zip(bodies, row['renders']):
            assert fixed_fields == {k:v for k,v in body.items() if k != 'messages'}
            assert body['messages'][0]['role'] == 'user'
            native = apply_template(port, body)
            assert sha_text(expected_render(native, row['arm'])) == audit['effective_render_sha256']
            marker = dict(body, messages=[{'role':'system','content':MARK}, *body['messages']])
            head, tail = apply_template(port, marker).split(MARK)
            assert tail and native.startswith(head) and native.endswith(tail)
            original = native[len(head):-len(tail)]
            expected = original if row['arm'] == BASELINE else replace_example(original, EXAMPLES[row['arm']])
            audit['effective_instructions_sha256'] = audit['native_instructions_sha256']
            assert audit['effective_instructions_sha256'] == sha_text(expected)
            audit['native_render_sha256'] = sha_text(native)
            audit['native_instructions_sha256'] = sha_text(original)
            assert audit['native_instructions_sha256'] == reference['native_instructions_sha256']


def run(args):
    assert (platform.system(), platform.machine()) == ('Darwin', 'arm64')
    previous, stem, control, candidate = COMPARISONS[args.experiment]
    reference = ROOT / f'docs/evidence/{stem}-20261126.json'
    ref = json.loads(reference.read_text())
    assert ref['experiment'] == previous
    profile = json.loads(args.profiles.read_text())['profiles'][ALIAS]
    assert profile['kind'] == 'llama-server' and profile['model'] == ALIAS
    model, runtime = Path(profile['gguf']), Path(profile['runtime'])
    binaries = {k:digest(ROOT/'build/agentctl' if k == 'http_agent' else runtime/k)
                for k in ref['binaries_sha256']}
    assert binaries == ref['binaries_sha256'] and digest(model) == ref['models'][XLAM]['sha256']
    template = chat_template(model, runtime).decode()
    assert sha_text(template) == ref['models'][XLAM]['chat_template_sha256']
    assert CASES == ref['prompts'] and list(map(list, FIXTURES)) == ref['fixtures']
    assert ref['decoy'] == {'archive.csv':'ANSWER=OBSOLETE\n'}
    controls = {(r['case'],r['fixture']):r for r in ref['rows'] if r['arm'] == control}

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    templates = {}
    for arm in (control,candidate):
        if arm != BASELINE:
            templates[arm] = out / f'{arm}.jinja'
            templates[arm].write_text(replace_example(template, EXAMPLES[arm]))
    if control in templates:
        assert EXAMPLES[control] == ref['example']
        assert digest(templates[control]) == ref['candidate_template_sha256']
    rows, requests = [], []
    for seed, (value, leaf) in enumerate(FIXTURES):
        for index, case in enumerate(CASES):
            arms = (candidate, control) if (index + seed) % 2 else (control, candidate)
            with case_workspace('list_read', seed, decoy=case == 'goal_only') as workspace:
                assert (workspace/'inbox'/leaf).read_text() == f'ANSWER={value}\n'
                expected_files = {leaf}
                if case == 'goal_only':
                    assert (workspace/'inbox'/'archive.csv').read_text() == ref['decoy']['archive.csv']
                    expected_files.add('archive.csv')
                assert {p.name for p in (workspace/'inbox').iterdir()} == expected_files
                for arm in arms:
                    folder = out / f'{case}-{seed+1}-{arm}'
                    folder.mkdir()
                    bodies = []
                    row = attempt(XLAM, arm, case, seed, workspace, folder, {XLAM:model}, None,
                                  profile, None, additions={key:'' for key in templates}, capture_request=bodies.append,
                                  template_file=templates.get(arm))
                    row['contains_value'] = value in row['answer']
                    if args.experiment == 'E95':
                        row.update(first_read_choice(row['turns'], leaf))
                    row['receipts'] = [dict(tool=t, arg=a, sha256=sha_text(content))
                                       for t,a,content in received((folder/'trace').read_bytes())]
                    rows.append(row)
                    requests.append(bodies)
                    print(case, seed+1, arm, row['waited_for_listing'], row['full_path_read'],
                          row['contains_value'], row['exact_answer'], flush=True)

    # Replay identical histories through the embedded GGUF template, render only.
    audit_dir = out / 'render-check'
    audit_dir.mkdir()
    with measured_server(profile, audit_dir) as port:
        verify_rounds(port, rows, requests, controls)
    for key, old in controls.items():
        pair = [r for r in rows if (r['case'], r['fixture']) == key]
        check_pair(pair, old, candidate, control)

    sources = [*ref['sources_sha256'], 'tests/bench_xlam_tool_example.py', 'tests/test_xlam_tool_example.py']
    evidence = dict(experiment=args.experiment, measured_on=str(datetime.now(ZoneInfo('Asia/Shanghai')).date()),
                    hardware=subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'],text=True).strip(),
                    system='macOS '+platform.mac_ver()[0], models=ref['models'], binaries_sha256=binaries,
                    sources_sha256={p:digest(ROOT/p) for p in sources},
                    prompts=CASES, fixtures=FIXTURES, decoy=ref['decoy'], placeholder=PLACEHOLDER, example=EXAMPLES[candidate],
                    candidate_template_sha256=digest(templates[candidate]), verified_renders=sum(map(len,requests)), rows=rows,
                    scope='Four paired tasks. Fresh server and agent per task, shared fixture per pair, real host receipts. Only the example in the native instructions changes.',
                    limits=['Two user prompts and two files. Substring and exact final-answer scores include values obtained through search.'])
    evidence[f'reference_{previous.lower()}_sha256'] = digest(reference)
    if control in templates:
        evidence.update(control_example=EXAMPLES[control], control_template_sha256=digest(templates[control]))
        evidence['limits'].append('Only goal_only tests selection among multiple entries. The example and these fixtures share the same first-listed decoy, archive.csv.')
    (out/'results.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+'\n')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--experiment', choices=COMPARISONS, default='E94')
    ap.add_argument('--profiles', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    run(ap.parse_args())
