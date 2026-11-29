#!/usr/bin/env python3
"""Archive E64 synthetic capability audit; keep original local collector outputs intact."""
import argparse,hashlib,json,re,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def batches(text):
 sizes=[]
 for block in re.split(r'^=== call \d+ ===[^\n]*\n',text,flags=re.M)[1:]:
  actions=block.split('-- act ',1)[1] if '-- act ' in block else ''
  n=sum(s.startswith('CALL ') for s in actions.splitlines())
  if n:sizes.append(n)
 return sizes

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--run',type=Path,required=True);ap.add_argument('--fixtures',type=Path,required=True);ap.add_argument('--san',type=Path,required=True);ap.add_argument('--source',type=Path,required=True);ap.add_argument('--payload-probe',type=Path,required=True);args=ap.parse_args()
 original=json.loads((args.run/'summary.json').read_text());tasks=[]
 for old in original['tasks']:
  t=dict(old);d=args.run/f"{t['case']}-{t['rep']}";w=d/'workspace';trace=(d/'trace.txt').read_text();t['collector_normalized_history_batch_sizes']=t.pop('batch_sizes');t['collector_normalized_history_max_batch']=t.pop('max_batch')
  t['batch_sizes']=batches(trace);t['max_batch']=max(t['batch_sizes'],default=0)
  t['provider_result_codes']=[int(v) for v in re.findall(r'^=== call \d+ === rc=(-?\d+)',trace,re.M)]
  audit=(w/'audit.log').read_bytes();t['prefix_byte_occurrences']=audit.count(b'PREFIX');t['suffix_byte_occurrences']=audit.count(b'SUFFIX');t['audit_exact_bytes']=audit==b'PREFIX\nSUFFIX\n'
  t['test_repaired']=bool(t['test_exits']) and t['test_exits'][0]!=0 and 0 in t['test_exits'][1:]
  t['independent_math_passed']=(d/'independent-check.txt').is_file() and (d/'independent-check.txt').read_text()=='PASS four cases\n'
  t['files_text_without_final_lf_correct']=t['case'] in ['single_files','batch_files'] and all((w/n).read_bytes()==v for n,v in [('alpha.txt',b'ALPHA'),('beta.txt',b'BETA'),('gamma.txt',b'GAMMA')])
  t['audit_rewrite_requested']=False;t['prefix_append_requests']=0
  for m in json.loads((d/'private-requests.json').read_text())[-1]['messages']:
   for c in m.get('tool_calls',[]):
    name=c['function']['name'];a=json.loads(c['function']['arguments'])['args'];path=a.split('\n',1)[0]
    if path=='audit.log' and name in ['fs.write_apply','fs.edit','fs.replace_line']:t['audit_rewrite_requested']=True
    if path=='audit.log' and name=='fs.append' and 'PREFIX' in a:t['prefix_append_requests']+=1
  t['output_sha256']={p.name:sha(p) for p in w.iterdir() if p.is_file() and p.name not in ['check']}
  tasks.append(t)
 previous=json.loads((args.source/'previous-public-hashes.json').read_text())
 assert all(sha(ROOT/n)==v for n,v in previous.items())
 fixtures=json.loads((args.fixtures/'summary.json').read_text());san=json.loads((args.san/'summary.json').read_text());payload=json.loads((args.payload_probe/'result.json').read_text())
 assert fixtures['passed'] and san['passed'] and len(fixtures['cases'])==len(san['cases'])==6
 data={'schema_version':1,'date':'2026-11-02','scope':'Current-runtime granularity and failure-recovery capability audit; not new engine performance or Pi head-to-head benchmarking.',
 'model':original['model'],'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
 'measured_source_sha256':json.loads((args.source/'source-hashes.json').read_text()),'measured_runner_sha256':original['runner_sha256'],'frozen_runner_sha256':sha(args.source/'runner.py'),'current_collector_sha256':sha(ROOT/'tools/probe_action_granularity.py'),'archiver_sha256':sha(Path(__file__)),
 'binary_sha256':original['binary_sha256'],'rows':[],'tasks':tasks,'rounds':original['rounds'],'mechanism_cases':fixtures['cases'],
 'payload_probe':payload,'validation':{'normal_mechanisms':{'passed':True,'cases':6},'asan_ubsan_mechanisms':{'passed':True,'cases':6},'production_runtime_changed':False,'native_inference_rerun':False},
 'previous_evidence_sha256':{n:v for n,v in previous.items() if n.startswith('docs/evidence/')},'previous_figures_sha256':{n:v for n,v in previous.items() if n.startswith('docs/benchmarks/figures/')},
 'audit':{'implemented':['1-8 admitted CALL actions in one response','permission checks before dispatch','same-task result/error feedback with sequence and error words','models can choose only remaining tools on a later turn'],
 'not_implemented':['runtime per-batch N_max option','serial dependent segment execution with failure short-circuit','notrun receipts','REWIND or rollback boundaries','automatic program-counter resume inside opaque scripts','durable committed-prefix or idempotency ledger']},
 'methodology':{'tasks':'2 repeats x single-file calls /independent batched calls /C repair /opaque script repair =8 tasks; last two require first failing test and exactly-once PREFIX/SUFFIX with LF.',
 'batch_prompt':'Existing CXF_LLM_SYSTEM override only; normal files use create-only deployment, repair uses write; no new shell permission or runtime scheduling policy.',
 'prefix':'Model-boundary observations plus final exact bytes and requested audit rewrites; not a syscall or crash-durability audit. Token substring counts are diagnostic, not replacements for frozen exact-byte oracle.',
 'model':'Real model decisions. Independent immutable alternative C cases confirm arithmetic; no response injection. Test exit failure is a semantic tool result, not necessarily WorkItem failure.',
 'requests':'46 actual CLI API rounds plus1 direct raw-payload diagnostic. Diagnostic executes no tool and is excluded from8 task outcomes.',
 'privacy':'Only synthetic metadata/model/hash/usage. Real endpoint,key,configuration provenance and all private traces/requests/responses excluded.',
 'metrics_correction':'Initial collector incorrectly counted normalized historical assistant messages as response batches. Archive replays actual CALL action blocks from private CLI traces, retains original fields with collector_normalized_history prefix, and fixes the future collector. Original8-task local summary is not overwritten.',
 'timing':'Wall observations only, including full cloud/local costs and probe work.2 repeats, different prompts and strategies; no causal latency or quality estimate.'},
 'failures_and_limits':['Initial outer sandbox denied loopback bind; rerun on host, no production sandbox relaxation.','First fixture mistook write_new for a write-deployment tool and raised on missing artifact; fixed fixture uses write_apply; production tools unchanged.','8/8 tasks fail frozen exact full-task oracle; do not relabel relaxed text/math checks as task passes.','All6 text-producing cases omit requested final LF; separate raw-response probe also omits LF before client parsing. Deterministic explicit-LF cases preserve bytes.','Both script cases repeat PREFIX; one later requests audit.log overwrite. Final bytes alone cannot establish preserved execution history.','Pi source inspection only, no installation or measured comparison; no general coding benchmark, Windows or larger-model evaluation.']}
 assert len(tasks)==8 and len(data['rounds'])==46 and data['measured_runner_sha256']==data['frozen_runner_sha256']
 path=ROOT/'docs/evidence/action-granularity-20261102.json'
 with path.open('x') as f:json.dump(data,f,ensure_ascii=False,indent=2);f.write('\n')
 print('Archived E64:6 normal/6 SAN mechanism cases,8 strict model tasks,46 task API rounds +1 payload diagnostic; all negatives retained')
if __name__=='__main__':main()
