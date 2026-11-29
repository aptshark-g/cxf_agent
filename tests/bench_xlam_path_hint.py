"""E93: one path-use sentence versus native xLAM on the four E90 tasks."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import platform
import subprocess
from zoneinfo import ZoneInfo

from bench_directory_prompt_forms import BASELINE, attempt, sha_text
from bench_directory_prompts import CASES
from bench_xlam_service import ALIAS, XLAM
from test_quantized_agent_tools import FIXTURES, ROOT, case_workspace, digest, received

PATH_HINT = '调用 fs_read 时，把刚传给 fs_list 的目录和目录回执里的真实文件名用 / 拼成工作区相对路径，填入 args。'
HINT = 'path_hint'
REFERENCE = ROOT/'docs/evidence/directory-prompt-forms-20261126.json'


def check_pair(rows, historic, candidate=HINT, control=BASELINE):
    assert len(rows)==2 and {r['arm'] for r in rows}=={control,candidate}
    reference = historic['renders'][0]
    for r in rows:
        assert r['masked_first_request_sha256']==historic['masked_first_request_sha256']
        assert r['renders'][0]['native_render_sha256']==reference['native_render_sha256']
        if r['arm']==control:
            assert r['renders'][0]['effective_render_sha256']==reference['effective_render_sha256']
        for audit in r['renders']:
            assert audit['native_instructions_sha256']==reference['native_instructions_sha256']
            assert (audit['effective_render_sha256']==audit['native_render_sha256'])==(r['arm']==BASELINE)
    # Identical successful actions in this fixture must yield byte-identical host receipts.
    observed = {}
    for r in rows:
        for receipt in r['receipts']:
            key = (receipt['tool'],receipt['arg'])
            assert observed.setdefault(key,receipt['sha256'])==receipt['sha256']


def run(args):
    assert (platform.system(),platform.machine())==('Darwin','arm64')
    ref = json.loads(REFERENCE.read_text())
    profile = json.loads(args.profiles.read_text())['profiles'][ALIAS]
    assert profile['model']==ALIAS and profile['kind']=='llama-server'
    model, server = Path(profile['gguf']),Path(profile['runtime'])
    assert digest(model)==ref['models'][XLAM]['sha256']
    binaries = {k:digest(server/k) for k in ('llama-server','libllama-server-impl.dylib','libllama-common.dylib','libllama.dylib')}
    binaries['http_agent'] = digest(ROOT/'build/agentctl')
    assert all(h==ref['binaries_sha256'][k] for k,h in binaries.items())
    assert CASES==ref['prompts'] and list(map(list,FIXTURES))==ref['fixtures']
    assert ref['decoy']=={'archive.csv':'ANSWER=OBSOLETE\n'}
    controls = {(r['case'],r['fixture']):r for r in ref['rows'] if r['arm']==BASELINE}
    out = args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    rows = []
    for seed,(value,leaf) in enumerate(FIXTURES):
        for index,case in enumerate(CASES):
            arms = (BASELINE,HINT) if (index+seed)%2==0 else (HINT,BASELINE)
            pair = []
            with case_workspace('list_read',seed,decoy=case=='goal_only') as workspace:
                assert (workspace/'inbox'/leaf).read_text()=='ANSWER='+value+'\n'
                for arm in arms:
                    folder = out/f'{case}-{seed+1}-{arm}'
                    folder.mkdir()
                    row = attempt(XLAM,arm,case,seed,workspace,folder,{XLAM:model},None,profile,None,
                                  additions={HINT:PATH_HINT})
                    receipts = received((folder/'trace').read_bytes())
                    row.update(contains_value=value in row['answer'],
                               receipts=[dict(tool=name,arg=arg,sha256=sha_text(body)) for name,arg,body in receipts])
                    pair.append(row)
                    print(case,seed+1,arm,row['waited_for_listing'],row['full_path_read'],
                          row['contains_value'],row['exact_answer'],flush=True)
            check_pair(pair,controls[case,seed+1])
            rows.extend(pair)
    sources = ['tests/bench_xlam_path_hint.py',*ref['sources_sha256']]
    evidence = dict(experiment='E93',measured_on=str(datetime.now(ZoneInfo('Asia/Shanghai')).date()),
                    hardware=subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'],text=True).strip(),
                    system='macOS '+platform.mac_ver()[0],models={XLAM:ref['models'][XLAM]},binaries_sha256=binaries,
                    reference_e90_sha256=digest(REFERENCE),sources_sha256={k:digest(ROOT/k) for k in sources},
                    prompts=CASES,fixtures=FIXTURES,decoy=ref['decoy'],addition=PATH_HINT,rows=rows,
                    scope='Eight new cold runs. E90 xLAM native tool format, read-only HTTP profile, real host receipts. One sentence appended, same physical fixture within each pair. Greedy, 4096 context, up to 192 tokens per call and six rounds.',
                    limits=['Four paired tasks, two filename/value fixtures. Substring and exact final-answer scoring are independent of reading the correct file. No prompt change to the shipping agent.'])
    (out/'results.json').write_text(json.dumps(evidence,indent=2,ensure_ascii=False)+'\n')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--profiles',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    run(ap.parse_args())
