"""E90: native xLAM instructions and paired prompt forms on E89 directory fixtures."""
import argparse
from contextlib import ExitStack
from datetime import datetime
import hashlib
import json
from pathlib import Path, PurePosixPath
import platform
import subprocess
from zoneinfo import ZoneInfo

from bench_directory_prompts import CASES, request_signature
from bench_qwen_original import directory_outcome, directory_turns
from bench_xlam_service import ALIAS, TOOL, XLAM, measured_server
from test_quantized_agent_tools import FIXTURES, ROOT, SYSTEM, case_workspace, digest, run_fixture
from test_xlam_service import post, recorded_requests

NATURAL = ('只用公开工具。要找目录D中的文件，先列D，等待回执。选出符合要求的文件名F，'
           '再读工作区相对路径D/F。收到文件内容后只答所问值。')
PSEUDO = ('仅用公开工具。查找目录D中的文件：\n'
          '条目 ← 等待(列目录(D))\nF ← 选择符合要求的文件名(条目)\n'
          '内容 ← 等待(读文件(D + "/" + F))\n只答所问值(内容)')
EXAMPLE = '\n例：列目录(docs) → 回执 f guide.md → 读文件(docs/guide.md) → 回执 TAG=BLUE → 只答 BLUE。'
ARMS = {'natural': NATURAL, 'pseudo': PSEUDO,
        'natural_example': NATURAL+EXAMPLE, 'pseudo_example': PSEUDO+EXAMPLE}
BASELINE = 'xlam_native'
MARK = 'CXF_SYSTEM_BOUNDARY'


def sha_text(text):
    return hashlib.sha256(text.encode()).hexdigest()


def apply_template(port, body):
    status, data = post(port, '/apply-template', body)
    assert status == 200, data[:180]
    return json.loads(data)['prompt']


def native_request(body, host_system, addition, render):
    """Use the installed template itself to locate its native instructions; preserve all other bytes."""
    assert body['messages'][0] == {'role':'system','content':host_system}
    bare = dict(body, messages=body['messages'][1:])
    native = render(bare)
    marker_request = dict(body, messages=[{'role':'system','content':MARK}, *bare['messages']])
    marker = render(marker_request)
    assert marker.count(MARK) == 1
    head, tail = marker.split(MARK)
    assert tail and native.startswith(head) and native.endswith(tail)
    original = native[len(head):-len(tail)]
    assert 'single JSON array' in original and 'until tool results are returned' in original
    if addition:
        suffix = '\n'+addition
        system = {'role':'system','content':original+suffix}
        outgoing = dict(bare, messages=[system,*bare['messages']])
        effective = render(outgoing)
        assert effective == head+original+suffix+tail
    else:
        outgoing, effective = bare, native
    return outgoing, dict(native_instructions_sha256=sha_text(original),
                          native_render_sha256=sha_text(native), effective_render_sha256=sha_text(effective))


def scores(turns, leaf, exact):
    actions = [(t,a) for t in turns for a in t['actions']]
    target = PurePosixPath('inbox')/leaf
    reads = [(t, a) for t,a in actions if a['tool']=='fs.read']
    sequence = directory_outcome(turns,leaf,exact)
    return dict(list_dispatched=any(a['tool']=='fs.list' for _,a in actions),
                listing_received=sequence['listed'],
                waited_for_listing=any(t['listing_in_input'] for t,_ in reads) and not sequence['premature_read'],
                full_path_read=any(a['rc']==0 and PurePosixPath(a['arg'])==target for _,a in reads),
                premature_read=sequence['premature_read'], exact_answer=exact, passed=sequence['waited_and_answered'])


def attempt(mode, arm, case, seed, workspace, folder, models, runtime, profile, native, *,
            additions=ARMS, template_file=None, capture_request=None):
    addition = additions.get(arm, '')
    assert arm in additions or (mode,arm)==(XLAM,BASELINE)
    host_system = SYSTEM if not addition else (SYSTEM+'\n'+addition if mode==TOOL else addition)
    assert len(host_system.encode()) < 512
    args = (runtime,models[mode],'list_read',seed,folder,workspace)
    options = dict(prompt=CASES[case],system_prompt=host_system)
    extra = {}
    if mode == XLAM:
        with measured_server(profile,folder,template_file=template_file) as port:
            renders = []
            def prepare(body):
                outgoing, audit = native_request(body,host_system,addition,lambda x:apply_template(port,x))
                if capture_request is not None:
                    capture_request(outgoing)
                renders.append(audit)
                if len(renders)==1:
                    extra['masked_first_request_sha256'] = request_signature(body,host_system,CASES[case])
                return outgoing
            with recorded_requests(port,prepare=prepare) as (relay, records):
                row = run_fixture(ROOT/'build/agentctl',*args,service=(relay,ALIAS),**options)
            assert len(renders)==len(records)==row['model_calls']
            extra.update(renders=renders, http_statuses=[status for _,status,_ in records])
    else:
        row = run_fixture(native,*args,service=None,**options)
    value, leaf = FIXTURES[seed]
    turns = directory_turns((folder/'trace').read_bytes(),leaf,value)
    actions = [a for turn in turns for a in turn['actions']]
    assert [a['tool'] for a in actions]==row['calls'] and [a['rc'] for a in actions]==row['tool_rc']
    exact = row['exit']==0 and row['answer']==value
    return dict(kind='agent_task',mode=mode,arm=arm,case=case,fixture=seed+1,
                **scores(turns,leaf,exact), turns=turns,answer=row['answer'],exit=row['exit'],
                model_calls=row['model_calls'],**extra)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for field in ('profiles','native','out'):
        ap.add_argument('--'+field,required=True,type=Path)
    a = ap.parse_args()
    assert (platform.system(),platform.machine())==('Darwin','arm64')
    e89_path = ROOT/'docs/evidence/directory-system-prompts-20261126.json'
    e89 = json.loads(e89_path.read_text())
    profiles = json.loads(a.profiles.read_text())['profiles']
    profile, qwen = profiles[ALIAS],profiles['tool-1.7b']
    models = {XLAM:Path(profile['gguf']),TOOL:Path(qwen['model'])}
    runtime, native = Path(qwen['runtime']), a.native.resolve()
    assert profile['model']==ALIAS and qwen['kind']=='native' and profile['kind']=='llama-server'
    assert all(digest(p)==e89['models'][m]['sha256'] for m,p in models.items())
    paths = {'native_agent':native,'http_agent':ROOT/'build/agentctl','native_libllama':runtime/'libllama.dylib'}
    binaries = {k:digest(paths.get(k,Path(profile['runtime'])/k)) for k in e89['binaries_sha256']}
    assert binaries==e89['binaries_sha256'] and SYSTEM==e89['system_prompts']['original']
    assert list(map(list,FIXTURES))==e89['fixtures'] and CASES==e89['prompts']
    assert e89['decoy']=={'archive.csv':'ANSWER=OBSOLETE\n'}
    out = a.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    rows = []
    with ExitStack() as stack:
        fixtures = [(case,seed,stack.enter_context(case_workspace('list_read',seed,decoy=case=='goal_only')))
                    for seed in range(len(FIXTURES)) for case in CASES]
        def run(mode,arm,fixture):
            case,seed,workspace = fixture
            folder = out/f'{case}-{seed+1}-{mode.replace(" ","-")}-{arm}'
            folder.mkdir()
            row = attempt(mode,arm,case,seed,workspace,folder,models,runtime,profile,native)
            rows.append(row)
            print(len(rows),mode,arm,case,seed+1,row['full_path_read'],row['passed'],flush=True)
        for fixture in fixtures:
            run(XLAM,BASELINE,fixture)
        for pos,fixture in enumerate(fixtures):
            for mode in ((TOOL,XLAM) if pos%2 else (XLAM,TOOL)):
                arms = list(ARMS)
                for arm in arms[pos:]+arms[:pos]:
                    run(mode,arm,fixture)
    xlam = [r for r in rows if r['mode']==XLAM]
    assert len({a['native_instructions_sha256'] for r in xlam for a in r['renders']})==1
    for case,seed,_ in fixtures:
        pair = [r for r in xlam if r['case']==case and r['fixture']==seed+1]
        assert len(pair)==5 and len({r['masked_first_request_sha256'] for r in pair})==1
        assert len({r['renders'][0]['native_render_sha256'] for r in pair})==1
    files = ['tests/bench_directory_prompt_forms.py',*e89['sources_sha256']]
    evidence = dict(experiment='E90',measured_on=str(datetime.now(ZoneInfo('Asia/Shanghai')).date()),
                    hardware=subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'],text=True).strip(),
                    system='macOS '+platform.mac_ver()[0],models=e89['models'],binaries_sha256=binaries,
                    sources_sha256={p:digest(ROOT/p) for p in files},reference_e89_sha256=digest(e89_path),
                    prompts=CASES, fixtures=FIXTURES,decoy=e89['decoy'],prompt_additions=ARMS,
                    qwen_base=SYSTEM,example=EXAMPLE,rows=rows,
                    scope='36 cold runs on the E89 deployments, four read-only tasks with original receipts. xLAM baseline omits system at the server, four additions preserve the complete native block. Qwen retains its E89 host base and native tool wrapper. Shared file versions within a fixture; rotated form order.',
                    limits=['Two fixtures per user prompt. Descriptive counts only. Exact final answer is independent of a verified full-path read. Pi source comparison is separate from these measurements.'])
    (out/'results.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    main()
