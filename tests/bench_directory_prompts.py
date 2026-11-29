"""E89. Paired system prompts on E88's four read-only directory tasks."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import platform
import subprocess
from zoneinfo import ZoneInfo

from bench_qwen_original import directory_outcome, directory_turns
from bench_tool_model_tasks import GOAL
from bench_xlam_service import ALIAS, TOOL, XLAM, measured_server
from test_quantized_agent_tools import FIXTURES, PROMPTS, ROOT, SYSTEM, case_workspace, digest, run_fixture
from test_xlam_service import recorded_requests


SYSTEM_PROMPTS = {
    'original': SYSTEM,
    'receipt': SYSTEM + '只从本轮公开的工具清单中选择工具，按声明填写参数。查找目录中的文件时，'
               '第一轮只调用列目录工具，然后等待回执。看到目录回执后，把目录和回执里的真实文件名拼成路径，'
               '下一轮只调用读取工具。拿到文件内容后，只回复用户要求的值。',
}
CASES = {'list_read': PROMPTS['list_read'], 'goal_only': GOAL}


def request_signature(body, system, user):
    """Check the actual first HTTP request and fingerprint everything except system text."""
    assert body['messages'] == [{'role':'system','content':system}, {'role':'user','content':user}]
    assert body['tool_choice'] == 'auto' and body['temperature'] == 0
    assert {t['function']['name'] for t in body['tools']} == {'fs_list','fs_read','fs_grep'}
    masked = dict(body, messages=[{'role':'system','content':''}, body['messages'][1]])
    return hashlib.sha256(json.dumps(masked, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def attempt(mode, arm, case, seed, folder, workspace, profile, runtime, native, models):
    system, user = SYSTEM_PROMPTS[arm], CASES[case]
    options = dict(prompt=user, system_prompt=system)
    inputs = (runtime, models[mode], 'list_read', seed, folder, workspace)
    extra = {}
    if mode == XLAM:
        with measured_server(profile, folder) as port, recorded_requests(port) as (relay, records):
            result = run_fixture(ROOT/'build/agentctl', *inputs, service=(relay,ALIAS), **options)
        extra['first_request_masked_sha256'] = request_signature(records[0][0], system, user)
        assert all(request['messages'][0] == {'role':'system','content':system} for request, _, _ in records)
        extra['http_statuses'] = [status for _,status,_ in records]
    else:
        result = run_fixture(native, *inputs, service=None, **options)
    code, leaf = FIXTURES[seed]
    trace = (folder/'trace').read_bytes()
    turns = directory_turns(trace, leaf, code)
    actions = [a for t in turns for a in t['actions']]
    assert [a['tool'] for a in actions] == result['calls']
    assert [a['rc'] for a in actions] == result['tool_rc']
    exact = result['answer'] == code
    directory = directory_outcome(turns, leaf, result['exit'] == 0 and exact)
    return dict(kind='agent_task', mode=mode, arm=arm, case=case, fixture=seed+1,
                tool_dispatched=bool(actions), passed=directory['waited_and_answered'],
                exact_answer=exact, directory=directory, turns=turns, answer=result['answer'],
                exit=result['exit'], model_calls=result['model_calls'], **extra)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ('profiles','native','out'):
        ap.add_argument('--'+key, required=True, type=Path)
    args = ap.parse_args()
    if (platform.system(), platform.machine()) != ('Darwin','arm64'):
        ap.error('Requires the E88 Mac Metal deployment')
    e88_path = ROOT/'docs/evidence/xlam-server-tool-20261126.json'
    e88 = json.loads(e88_path.read_text())
    profiles = json.loads(args.profiles.read_text())['profiles']
    profile, qwen = profiles[ALIAS], profiles['tool-1.7b']
    native, runtime, server = args.native.resolve(), Path(qwen['runtime']), Path(profile['runtime'])
    models = {XLAM:Path(profile['gguf']), TOOL:Path(qwen['model'])}
    assert profile['model'] == ALIAS and profile['kind'] == 'llama-server' and qwen['kind'] == 'native'
    assert all(digest(path) == e88['models'][name]['sha256'] for name,path in models.items())
    executables = {'http_agent':ROOT/'build/agentctl','native_agent':native,
                   'native_libllama':runtime/'libllama.dylib'}
    binaries = {k:digest(executables.get(k, server/k)) for k in e88['binaries_sha256']}
    assert binaries == e88['binaries_sha256']
    assert all(e88['prompts'][k] == prompt for k,prompt in CASES.items())
    assert e88['fixtures'] == list(map(list,FIXTURES)) and e88['system_prompt'] == SYSTEM
    assert all(len(p.encode()) < 512 for p in SYSTEM_PROMPTS.values())
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    for seed in range(len(FIXTURES)):
        for i, case in enumerate(CASES):
            with case_workspace('list_read', seed, decoy=case=='goal_only') as workspace:
                order = (XLAM, TOOL) if (seed+i)%2 == 0 else (TOOL, XLAM)
                for mode in order:
                    arms = list(SYSTEM_PROMPTS)
                    if (seed+i+(mode==TOOL))%2:
                        arms.reverse()
                    for arm in arms:
                        folder = out/f'{case}-{seed+1}-{mode.replace(" ","-")}-{arm}'
                        folder.mkdir()
                        row = attempt(mode,arm,case,seed,folder,workspace,profile,runtime,native,models)
                        rows.append(row)
                        print(mode, arm, case, seed+1, row['tool_dispatched'], row['passed'], flush=True)
                    if mode == XLAM:
                        assert rows[-1]['first_request_masked_sha256'] == rows[-2]['first_request_masked_sha256']
    files = ('tests/bench_directory_prompts.py', 'tests/test_quantized_agent_tools.py',
             'tests/bench_qwen_original.py', 'tests/bench_xlam_service.py', 'tests/test_xlam_service.py',
             'tests/bench_tool_model_tasks.py', 'tools/local_llama_server.py')
    data = dict(experiment='E89', measured_on=str(datetime.now(ZoneInfo('Asia/Shanghai')).date()),
                hardware=subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'], text=True).strip(), system='macOS '+platform.mac_ver()[0],
                reference_e88_sha256=digest(e88_path), binaries_sha256=binaries, models=e88['models'],
                system_prompts=SYSTEM_PROMPTS, prompts=CASES, fixtures=FIXTURES, decoy=e88['decoy'],
                sources_sha256={p:digest(ROOT/p) for p in files}, rows=rows,
                scope='Each of four directory tasks ran with both system prompts on both E88 deployments. One read-only fixture per case and seed, a fresh agent and inference process per attempt. Balanced within-model prompt order. First HTTP requests are identical within each pair after masking system content.',
                limits=['Two fixtures per user prompt. The strict directory score requires actual dispatch, listing before any read, a subsequent successful target read, and an exact answer after receipt. Counts describe these tasks only.'])
    (out/'results.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    main()
