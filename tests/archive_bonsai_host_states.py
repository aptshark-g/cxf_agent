"""Archive E100 from the E98 fixture and one separate post-inference weight inspection."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from bench_bonsai_host_kv import STATE_ORDER
from test_bonsai_window_lan import assess, ROOT

E99=ROOT/'docs/evidence/bonsai-host-kv-20261126.json'
E98=ROOT/'docs/validation/bonsai-window-tools-20261126.json'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def allocations(lines,slots):
    messages=[s.split(' INFO ',1)[-1].strip() for s in lines]
    cache=next(s for s in messages if s.startswith('context cache |'))
    if not re.search(rf'host {slots} states, 0 B KV\b',cache):
        raise ValueError('effective host state or KV setting differs from request: '+cache)
    sizes=[s.split('|')[1].strip() for s in messages if s.startswith('host state pinned |')]
    if not sizes and slots==0:
        return cache,None
    if len(sizes)!=1 or not re.fullmatch(r'[\d.]+ (?:GiB|MiB|KiB|B)',sizes[0]):
        raise ValueError('unexpected pinned host state log')
    return cache,sizes[0]


def summarize(folder,slots,reference):
    d=json.loads((folder/'monitor.json').read_text())
    workflow=json.loads((folder/'workflow.json').read_text())
    expected=reference['engine_options'].copy()
    expected[expected.index('--host-kv-mib')+1]='0'
    expected+=['--host-state-slots',str(slots)]
    assert d['options']==expected and d['host_state_slots']==slots and d['host_kv_mib']==0
    assert d['owned_process_exited'] and d['weight_file_bytes']==reference['weight_file_bytes']
    ready,after=d['ready_counters'],d['after_counters']
    assert ready['engine_processes']==after['engine_processes']==1
    checks=assess(workflow['turns'],d['wire'],workflow['switched_back'],workflow['final_bytes'])
    assert all(checks[k] for k in ('first_wrote_blue','switched_back','first_request_retained','window_isolation',
                                   'paired_write_in_second','paired_test_receipt'))
    assert (checks['successful_writes'],checks['second_write_attempts'],checks['second_test_dispatches'],checks['final_bytes'])==(1,0,1,'BLUE')
    assert len(d['wire'])==5 and all(r['status']==200 for r in d['wire'])
    cache,pinned=allocations(d['engine_memory_log'],slots)
    peak=d['process_peak_ws_bytes']
    peak_sample=next((r[:2] for r in d['rows'] if r[-1]==peak),None)
    return dict(kind='host_state_slots',slots=slots,host_kv_mib=0,pinned_state_log_size=pinned,
                cache_log=cache,peak_ws_bytes=peak,first_sample_at_peak=peak_sample,ready=ready,after=after,
                after_ws_bytes=after['working_set_bytes'],shared_bytes=after['shared_gpu_bytes'],
                dedicated_bytes=after['dedicated_gpu_bytes'],load_us=d['load_us'],owned_exited=d['owned_process_exited'],
                nvml_before_bytes=d['before_gpu_bytes'],nvml_unloaded_bytes=d['after_unload_gpu_bytes'],
                checks=checks,completion_requests=len(d['wire']),
                receipts=[t['receipts'] for t in workflow['turns']],capture_sha256=digest(folder/'monitor.json'))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('sweep','diagnostic','identity','help_text','sweep_sources','output'):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    ref=json.loads(E99.read_text())
    machine=json.loads(a.identity.read_text(encoding='utf-8-sig'))
    assert machine['running']==0
    assert (machine['engine'].lower(),machine['model'].lower())==(ref['engine_sha256'],ref['model_sha256'])
    help_lines=a.help_text.read_text().splitlines()
    flag=next(s.strip() for s in help_lines if '--host-state-slots N' in s)
    assert 'default 8' in flag
    rows=[dict(run=i,**summarize(a.sweep/f'{i}-{n}',n,ref)) for i,n in enumerate(STATE_ORDER,1)]
    inspection=summarize(a.diagnostic,0,ref)
    audit=json.loads((a.diagnostic/'monitor.json').read_text())['weight_audit']
    assert sum(audit['resident_by_type_bytes'].values())==audit['working_set_snapshot_bytes']
    assert 0<audit['sampled_tensors']<=audit['tensors'] and sum(audit['scanned_by_type_bytes'].values())>0
    sources=json.loads(a.sweep_sources.read_text())
    data=dict(experiment='E100',measured_on='2026-11-26',scope='Windows Bonsai E98 two-turn fixture with host KV fixed at zero. Two fresh starts per host checkpoint setting and one separate literal-weight inspection.',
              hardware=ref['hardware'],model=ref['model'],model_sha256=ref['model_sha256'],engine_sha256=ref['engine_sha256'],
              weight_file_bytes=ref['weight_file_bytes'],host_state_flag=flag,e99_sha256=digest(E99),e98_fixture_sha256=digest(E98),
              measured_sources_sha256=sources,inspection_sources_sha256={s:digest(ROOT/s) for s in [*sources,'tests/bonsai_weight_residency.py']},
              rows=rows,weight_inspection=dict(workflow=inspection,**audit),
              final_engine_count=machine['running'],final_device=machine['gpu'],
              limits=['One Windows machine, short synthetic tasks, two loads per setting. These results do not measure eviction under multi-session load.',
                      'Working set and WDDM shared may count the same pages. Engine sizes are rounded log values.',
                      'Known literals are sampled from tensor objects. Coverage is limited to resident, readable, ordinary private and mapped pages of the test child after the two turns. Device allocations, transformed weights, unsampled tensor regions and the OS file cache are outside the byte comparison.'])
    with a.output.open('x') as f:
        json.dump(data,f,ensure_ascii=False,indent=2)
        f.write('\n')


if __name__=='__main__':
    main()
