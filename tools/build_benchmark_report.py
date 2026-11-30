#!/usr/bin/env python3
"""Build/check the offline benchmark publication from immutable evidence; no model needed.

Standard-library only. Figures are rendered separately with ReportLab.
Never reads local model configuration, credentials, request traces or engine logs.
"""
import argparse
import collections
import csv
import hashlib
import io
from itertools import product
import json
import math
from pathlib import Path, PurePosixPath
import re
import statistics
import sys
from urllib.parse import unquote
import zipfile
import analyze_pipeline_tokens as token_tail
import analyze_pipeline_threads as thread_sweep
import analyze_bonsai_host_kv as host_kv

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/benchmarks'
sys.path.append(str(ROOT/'tests'))
from archive_bonsai_switch import aggregate as bonsai_switch_aggregate
SPECS = [
    ('E01', 'llama-context-direct', 'Direct libllama: prefix, stream, fork, state', 'raw', 61, 'llama-context-final-20261030'),
    ('E02', 'llama-context-slow-stream', 'Direct libllama: slow token arrivals', 'raw_source_unrecorded', 13, 'llama-context-slow-stream-20261030'),
    ('E03', 'llama-context-v1', 'Native context correctness', 'functional', 0, 'llama-native-v1-final-20261030'),
    ('E04', 'llama-chat-v1', 'Native chat, tools, CLI and model probes', 'functional', 0, 'native-chat-final2-20261030'),
    ('E05', 'llama-chat-compat', 'Chat checkpoint compatibility', 'raw', 20, 'native-chat-compat-final2-20261030'),
    ('E06', 'llama-template-cache', 'Template preparation cache', 'raw', 40, 'native-template-cache-final-20261030'),
    ('E07', 'context-memory', 'Temporary lifetimes and shared prefix audit', 'raw', 99, 'context-memory-final-20261030'),
    ('E08', 'direct-messages', 'Borrowed messages versus request JSON', 'raw', 99, 'direct-messages-final2-20261030'),
    ('E09', 'jinja-values', 'Direct Jinja values and bounded tokenizer', 'raw', 99, 'jinja-values-final-20261030'),
    ('E10', 'kv-worker', 'Asynchronous KV restoration', 'raw', 92, 'kv-worker-final2-20261030'),
    ('E11', 'stream-pipeline', 'Streaming prefill and complete-file tools', 'raw', 191, 'stream-final3-20261030'),
    ('E12', 'basic-agent-probes', 'Historical autonomous repair failures', 'sanitized_summary', 0, ''),
    ('E13', 'cost-estimator', 'Calibrated warm-prefill time estimation', 'raw', 161, 'cost-estimator-final3-20261030'),
    ('E14', 'roofline-estimator', 'Roofline hardware proxies versus empirical estimates', 'raw', 195, 'roofline-estimator-final-20261030'),
    ('E15', 'roofline-diagnosis', 'Roofline diagnosis, dependent-graph rates and operator correction', 'raw', 278, 'roofline-diagnose-final-20261030'),
    ('E16', 'cost-shapes', 'Batch/context diagnosis and shape interpolation negative result', 'raw', 916, 'cost-shapes-final-20261030'),
    ('E17', 'cost-shapes-v2', 'Time interpolation on new batch/context shapes', 'raw', 916, 'cost-shapes-v2-final-20261030'),
    ('E18', 'frozen-calibration-incomplete', 'Incomplete frozen-calibration run: cap64 setup rejection', 'raw_incomplete', 849, 'frozen-calibration-final-20261030'),
    ('E19', 'frozen-calibration', 'Frozen calibration: coverage, objective, residual basis and new batches', 'raw', 1162, 'frozen-calibration-final2-20261030'),
    ('E20', 'kalman-cost', 'Optional residual Kalman: fresh timings and prequential C replay', 'raw', 1162, 'kalman-cost-final-20261031'),
    ('E21', 'tool-prepare', 'Actual tool-window EWMA prefill and KV restoration', 'raw', 931, 'tool-prepare-final-20261031'),
    ('E22', 'restore-timing', 'Restore attribution: process launch, timer, queue and completion', 'raw', 547, 'restore-timing-final-20261031'),
    ('E23', 'restore-balance', 'Spawn and parent-progress ETA on new real-tool fixtures', 'raw', 979, 'restore-balance-final-20261031'),
    ('E24', 'tool-taskcost', 'Complete task audit, callback control and early snapshot release', 'raw', 659, 'tool-taskcost-final-20261031'),
    ('E25', 'tool-isolate', 'Snapshot unlink and last-close resource isolation', 'raw', 227, 'tool-isolate-final-20261031'),
    ('E26', 'tool-launch', 'First executable launch and incremental-build task validation', 'raw', 167, 'tool-launch-final-20261031'),
    ('E27', 'resident-flow', 'Normal resident KV six-turn actual-tool Native flow', 'raw', 199, 'resident-flow-final-20261031'),
    ('E28', 'resident-stream', 'Resident streaming from an actual local process, no sleep gaps', 'raw', 87, 'resident-stream-final-20261031'),
    ('E29', 'tool-output-cli', 'Actual agentctl resident tool-output prefill off/on', 'raw', 515, 'tool-output-final-20261031'),
    ('E30', 'tool-output-adaptive', 'Adaptive resident tool-output observation gate', 'raw', 515, 'tool-output-adaptive-final-20261031'),
    ('E31', 'tool-output-isolation', 'Matched output strategies and thread/token controls', 'raw', 1283, 'tool-output-isolation-final-20261031'),
    ('E32', 'tool-output-progress', 'Output-growth gate on new matched tasks', 'raw', 771, 'tool-output-progress-final-20261031'),
    ('E33', 'tool-output-reap', 'Producer CPU, EOF reaping and worker attribution', 'raw', 1027, 'tool-output-reap-final2-20261031'),
    ('E34', 'tool-output-event', 'Exit-event wait on fresh matched tasks', 'raw', 1539, 'tool-output-event-final-20261031'),
    ('E35', 'tool-output-race', 'Exit-in-progress bounded retry on fresh tasks', 'raw', 1283, 'tool-output-race-final-20261031'),
    ('E36', 'tool-output-contention', 'Same-load dormant/thread/token/prefill and CPU isolation', 'raw', 1283, 'tool-output-contention-final-20261031'),
    ('E37', 'tool-output-lazy', 'Lazy output-consumer launch on fresh tasks', 'raw', 771, 'tool-output-lazy-final2-20261031'),
    ('E38', 'tool-output-decode', 'Decode/sync spans and runnable scheduler isolation', 'raw', 1123, 'tool-output-decode-final2-20261031'),
    ('E39', 'tool-output-drain', 'Deferred internal sync on fresh tasks', 'raw', 1123, 'tool-output-drain-final-20261031'),
    ('E40', 'model-idle', 'Producer CPU supply with model absent or idle', 'raw', 211, 'model-idle-final-20261031'),
    ('E41', 'model-idle-stream', 'CPU supply after streaming model tasks', 'raw', 211, 'model-idle-stream-final-20261031'),
    ('E42', 'tool-output-metal', 'Metal command execution, queue overlap and host return', 'raw', 1539, 'tool-output-metal-final5-20261031'),
    ('E43', 'tool-output-notify', 'Completion marker and observer overhead controls', 'raw', 1539, 'tool-output-notify-final2-20261031'),
    ('E44', 'tool-output-coalesce', 'Bounded tail-batch coalescing on new tasks', 'raw', 1539, 'tool-output-coalesce-final-20261031'),
    ('E45', 'tool-output-tailwait', 'Matched sustained tail: GPU, completion and host return', 'raw', 1539, 'tool-output-tailwait-final-20261031'),
    ('E46', 'tool-output-capacity', 'Rotating capacity512/640/1024 controls on fresh tasks', 'raw', 4095, 'tool-output-capacity-final-20261031'),
    ('E47', 'tool-output-contention640', 'Same-capacity thread/token/GPU tool isolation', 'raw', 1539, 'tool-output-contention640-final-20261031'),
    ('E48', 'device-isolation', 'Fixed-shape native CPU versus memory pressure', 'raw', 387, 'device-isolation-final-20261031'),
    ('E49', 'tool-output-coarse640', 'Larger publication quantum on fresh actual tasks', 'raw', 1539, 'tool-output-coarse640-final-20261031'),
    ('E50', 'agent-foundation', 'Guarded editing, clean test environment and local text helper', 'functional', 0, 'agent-foundation-20261101'),
    ('E51', 'agent-data-policy', 'Unified protected files and default-deny cloud data egress', 'functional', 0, 'agent-data-policy-20261101'),
    ('E52', 'test-sandbox', 'OS test.run file/network isolation and matched overhead', 'raw', 230, 'test-sandbox-overhead-final-20261101'),
    ('E53', 'test-sandbox-host', 'Protected host environment, narrowed system information and final overhead', 'raw', 230, 'test-sandbox-host-overhead-final-20261101'),
    ('E54', 'sandbox-cc-diagnostic', 'Xcode lookup-cache, launch and denied-IPC controls', 'raw', 126, 'sandbox-cc-diagnostic-final-20261101'),
    ('E55', 'sandbox-cc-tasks', 'Explicit same-Xcode/SDK binding on fresh actual CLI tasks', 'raw', 108, 'sandbox-cc-tasks-final-20261101'),
    ('E56', 'sandbox-cpp-diagnostic', 'Fixed-target C++ compiler/header/cache and host coordination controls', 'raw', 270, 'sandbox-cpp-diagnostic-final-20261102'),
    ('E57', 'sandbox-cpp-tasks', 'Fresh C++ tasks: cold private PCH and bounded-regex candidate', 'raw', 180, 'sandbox-cpp-tasks-final3-20261102'),
    ('E58', 'self-speculation', 'Read-only same-model fork probe: functional preparation and target-machine handoff', 'functional', 0, 'self-spec-handoff-check-20261102'),
    ('E59', 'versioned-edit-overhead', 'Versioned multiline editing: correctness and matched handler overhead', 'raw', 363, 'versioned-edit-overhead-20261102'),
    ('E60', 'versioned-edit-cloud', 'Real cloud DeepSeek Flash: edit, conflict recovery and read-only tasks', 'model_acceptance', 0, 'versioned-edit-cloud-first-20261102'),
    ('E61', 'versioned-edit-cost-probe', 'Version, advisory-lock and full text-policy cost isolation', 'raw', 153, 'versioned-edit-cost-probe-20261102'),
    ('E62', 'cloud-request-paired', 'Real cloud UTF-8/prompt pairs: usage, cache and separated waiting', 'raw', 50, 'cloud-observe-paired-20261102'),
    ('E63', 'cloud-serialization', 'Offline prompt/Unicode/whitespace serialization isolation', 'raw', 60, 'cloud-observe-paired-20261102'),
    ('E64', 'action-granularity', 'Action granularity and failure-recovery capability audit', 'model_acceptance', 0, 'action-granularity-live-20261102'),
    ('E65', 'serial-segment', 'Bounded serial segments: trusted receipts, suffix repair and matched overhead', 'raw', 153, 'segment-cloud-20261102'),
    ('E66', 'json-backends', 'Same-load JSON backends: correctness, repeated work, memory and actual CLI', 'raw', 1056, 'json-compare-measured-isolated-20261113'),
    ('E67', 'yyjson-default', 'Pure-C default yyjson: complete admission, recovery, memory and actual CLI', 'raw', 272, 'yyjson-default-micro-20261113'),
    ('E68', 'json-latency', 'JSON allocation, executable startup and EOF-wait attribution on new tasks', 'raw', 88, 'json-latency-fresh-20261113'),
    ('E69', 'cli-latency', 'Provider, process startup and secured-tool variance with numeric loopback bypass', 'raw', 176, 'cli-latency-fresh-20261113'),
    ('E70', 'launch-stages', 'Before main: sandbox application, launch chain, cold executable and timing limits', 'raw', 198, 'launch-stages-fresh-20261113'),
    ('E71', 'mpi-local-capacity', 'Three local MPI ranks: cold, resident and shared-prefix sessions', 'raw', 735, 'mpi-local-20261124/benchmark'),
    ('E72', 'linux-worker-tls', 'Linux worker: a fresh mTLS handshake versus connection reuse', 'raw', 880, 'linux-worker-reconnect-20261124'),
    ('E73', 'linux-worker-failover-latency', 'Two-host Tailscale: failover latency by phase', 'raw', 16, None),
    ('E74', 'lan-draft-prefill', 'Mac to Windows LAN: editable draft prefill', 'raw', 106, None),
    ('E75', 'lan-draft-stable-prefix', 'Mac to Windows LAN: stable draft prefixes', 'raw', 150, None),
    ('E76', 'local-draft-edits', 'Local model: indexed draft edits and KV reuse', 'raw', 375, None),
    ('E77', 'native-draft-edits', 'Native C draft edits: Mac CPU and Metal', 'raw', 750, None),
    ('E78', 'cloud-draft-review', 'DeepSeek SSE and local C review overlap', 'raw', 126, None),
    ('E79', 'adaptive-sse-review', 'Adaptive C SSE review and prompt-length sweep', 'raw', 345, None),
    ('E80', 'local-agent-pipeline', 'Two native inference processes with direct and loopback mTLS streaming', 'raw', 198, None),
    ('E81', 'pipeline-token-tail', 'Paired per-token attribution after the reviewer first token', 'raw', 156, None),
    ('E82', 'pipeline-threads', 'Reviewer CPU thread counts on the same local two-model pipeline', 'raw', 468, None),
    ('E83', 'windows-model-memory', 'Windows 7B model mapping and resident memory', 'raw', 6, None),
    ('E84', 'mac-weight-backing', 'Mac Metal live weight backing and tied tensor storage', 'raw', 9, None),
    ('E85', 'qwen-06b-agent-tools', 'Qwen3 0.6B native tool tasks and Mac memory peaks', 'raw', 36, None),
    ('E86', 'qwen-tool-agent-tasks', 'Paired Q3_K_M tool tasks, directory discovery and Mac memory peaks', 'raw', 28, None),
    ('E87', 'qwen-original-tool', 'Original and Tool Qwen3-1.7B dispatch, receipt order and memory', 'raw', 42, None),
    ('E88', 'xlam-server-tool', 'Mac xLAM 1B HTTP and Qwen Tool Native: dispatch, directory receipts and memory', 'raw', 28, None),
    ('E89', 'directory-system-prompts', 'Paired system prompts on four Mac directory tasks per model', 'raw', 16, None),
    ('E90', 'directory-prompt-forms', 'Native tool instructions, prompt form and shared examples on Mac', 'raw', 36, None),
    ('E91', 'pi-xlam-directory', 'Pi default agent and xLAM on the four E90 directory tasks', 'raw', 4, None),
    ('E92', 'pi-peg-replay', 'xLAM raw output at the PEG parser on paired Pi requests', 'raw', 4, None),
    ('E93', 'xlam-path-hint', 'One path-use sentence with native xLAM tool instructions on Mac', 'raw', 8, None),
    ('E94', 'xlam-tool-example', 'Real list and read calls in the native xLAM example on Mac', 'raw', 8, None),
    ('E95', 'xlam-file-selection', 'File selection with an extension condition in the xLAM example', 'raw', 8, None),
    ('E96', 'xlam-full-agent', 'Full cxf deployment prompts and tool workflows on Mac xLAM', 'raw', 48, None),
    ('E97', 'xlam-teacher-skill', 'Transfer a verified DeepSeek Flash file workflow to local xLAM using a short skill', 'raw', 8, None),
    ('E98', 'bonsai-window-memory', 'Windows Bonsai 27B residency during load and two Mac tool turns', 'raw', 1221, None),
    ('E99', 'bonsai-host-kv', 'Windows Bonsai host KV budget sensitivity and independent load-time GPU sampling', 'raw', 6, None),
    ('E100', 'bonsai-host-states', 'Bonsai host checkpoint slots at zero host KV and residual weight comparison', 'raw', 6, None),
    ('E101', 'bonsai-switch', 'Bonsai checkpoint cost when returning to growing shared-prefix sessions', 'raw', 6, None),
    ('E102', 'shared-evidence', 'Partial versus fully shared evidence in cloud agent pairs', 'raw', 32, None),
    ('E103', 'affinity-loop', 'Anonymous session affinity, independent forecasts and held-out event verification', 'raw', 40, None),
    ('E104', 'summary-lease', 'Whole-task latency with a per-summary Windows standby lease', 'raw', 42, None),
    ('E105', 'checkpoint-transport', 'Windows checkpoint SSH transport and commit timing', 'raw', 73, None),
    ('E106','resident-checkpoint','Resident checkpoint transport and whole-task LAN latency','raw',63,None),
    ('E107','lan-review','Two-host stable-prefix replay with a separate lease channel','raw',42,None),
    ('E108','bonsai-live-review','Live Windows Bonsai generation and Mac native review in TUI','raw',42,None),
    ('E109','review-content','Warehouse review quality by model and one added instruction','raw',8,None),
    ('E110','agentctl-gateway-sse','Agentctl and mTLS gateway with local stable-prefix review','raw',42,None),
    ('E111','gateway-live-lengths','Live Flash gateway review latency by actual output tokens','raw',120,None),
    ('E112','gateway-review-tail','Offline gateway first-token attribution and Mac reviewer lifetime','raw',180,None),
    ('E113','gateway-resident-review','Optional resident review through the regular gateway','raw',120,None),
    ('E114','gateway-concurrent-review','Two concurrent review sessions on one Mac model','raw',120,None),
    ('E115','gateway-kv-budget','Two reviewer slots with one total KV budget','raw',120,None),
    ('E116','gateway-tail-reclaim','Exact suffix KV reclamation under two-slot pressure','raw',88,None),
    ('E117','bonsai-lan-repeat','Paired rerun of live Windows generation and stable Mac prefill','raw',42,None),
    ('E118','bonsai-lan-lengths','Live Windows to Mac review by actual Bonsai output length','raw',168,None),
    ('E119','impact-review','Cloud change-impact planning with local sandbox tests and review','raw',80,None),
    ('E120','impact-long','Host-confirmed long tests and local failure diagnosis','raw',240,None),
    ('E121','impact-windows','Flash planning, Mac sandbox and Windows Bonsai diagnosis','raw',4,None),
    ('E122','impact-pairs','Repeated Windows SSE and Mac review at one and two concurrent sessions','raw',40,None),
    ('E123','impact-bands','Incremental prefill of Windows diagnosis by actual completion length','raw',120,None),
    ('E124','impact-tail','Dual-review tail latency, lock intervals and KV accounting','raw',20,None),
    ('E125','metal-tail','Per-token Metal execution, pending commands and host return','raw',20,None),
    ('E126','resident-prefix','Windows resident same-model KV across independent suffixes','raw',210,None),
    ('L01', 'legacy-observations', 'Earlier service, budget and copy observations', 'reported_only', 0, ''),
]
DIMS = ('kind', 'scenario', 'shape', 'size', 'prefix_lines', 'words', 'records',
        'history_records', 'producer_iterations', 'window_ms', 'gap_ms', 'mode', 'rc', 'prefix_tokens', 'new_tokens', 'batch_tokens', 'depth','coverage','anchor_stage','phase','step','pressure','policy')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + '\n'


def csv_text(fields, rows):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def evidence_date(eid):
    if eid in ('E123','E124','E125','E126'): return '20261130'
    if eid in ('E106','E107','E108','E109','E110','E111','E112','E113','E114','E115','E116','E117','E118','E119','E120','E121','E122'): return '20261129'
    if eid in ('E104','E105'): return '20261128'
    if eid in ('E102','E103'): return '20261127'
    if eid in ('E84', 'E85', 'E86', 'E87', 'E88', 'E89', 'E90', 'E91', 'E92', 'E93', 'E94', 'E95', 'E96', 'E97', 'E98','E99','E100','E101'): return '20261126'
    if eid in ('E74', 'E75', 'E76', 'E77', 'E78', 'E79', 'E80', 'E81', 'E82', 'E83'): return '20261125'
    if eid in ('E71', 'E72', 'E73'): return '20261124'
    if eid in ('E66','E67','E68','E69','E70'): return '20261113'
    if eid in ('E56','E57','E58','E59','E60','E61','E62','E63','E64','E65'): return '20261102'
    if eid in ('E50','E51','E52','E53','E54','E55'): return '20261101'
    return '20261031' if eid in ('E20','E21','E22','E23','E24','E25','E26','E27','E28','E29','E30','E31','E32','E33','E34','E35','E36','E37','E38','E39','E40','E41','E42','E43','E44','E45','E46','E47','E48','E49') else '20261020' if eid=='L01' else '20261030'


def load_evidence():
    result = {}
    for eid, stem, title, level, count, directory in SPECS:
        date = evidence_date(eid)
        path = ROOT / f'docs/evidence/{stem}-{date}.json'
        data = json.loads(path.read_text())
        assert len(data.get('rows', [])) == count, (eid, 'unexpected record count')
        result[eid] = data
    return result


def samples(evidence, eid, **filters):
    key = 'filter_rows' if filters.get('kind','').startswith('filter_') else 'rows'
    return [r for r in evidence[eid].get(key, [])
            if all(r.get(k, 'timing' if k == 'kind' else None) == v for k, v in filters.items())]


def stats(evidence, eid, field, **filters):
    if field.startswith('isolation:'):
        rows=[r for r in evidence[eid]['isolation_samples'] if all(r.get(k)==v for k,v in filters.items())];assert rows
        key=field.split(':',1)[1];values=[r['metal_gpu_union_ms']/r['new_tokens'] if key=='gpu_per_token_ms' else r[key] for r in rows]
        return {'n':len(values),'median':statistics.median(values),'min':min(values),'max':max(values)}
    if field.startswith('metal:'):
        rows=[r for r in evidence[eid]['metal_tasks'] if all(r.get(k)==v for k,v in filters.items())];assert rows
        values=[r[field.split(':',1)[1]] for r in rows]
        return {'n':len(values),'median':statistics.median(values),'min':min(values),'max':max(values)}
    if field.startswith('idle:'):
        from analyze_model_idle import controls
        rows=[r for r in controls(evidence[eid]['rows']) if all(r.get(k)==v for k,v in filters.items())];assert rows
        values=[r[field.split(':',1)[1]] for r in rows]
        return {'n':len(values),'median':statistics.median(values),'min':min(values),'max':max(values)}
    if field.startswith('decode:'):
        rows=[r for r in evidence[eid]['decode_tasks'] if all(r.get(k)==v for k,v in filters.items())];assert rows
        values=[r[field.split(':',1)[1]] for r in rows]
        return {'n':len(values),'median':statistics.median(values),'min':min(values),'max':max(values)}
    if field.startswith('producer:'):
        from analyze_decode_schedule import producer
        rows=samples(evidence,eid,**filters);assert rows
        values=[producer(r['producer'])[field.split(':',1)[1]] for r in rows]
        return {'n':len(values),'median':statistics.median(values),'min':min(values),'max':max(values)}
    if field.startswith('contention:'):
        rows=[r for r in evidence[eid]['contention_tasks'] if all(r.get(k)==v for k,v in filters.items())];assert rows
        values=[r[field.split(':',1)[1]] for r in rows]
        return {'n':len(values),'median':statistics.median(values),'min':min(values),'max':max(values)}
    rows = samples(evidence, eid, **filters)
    assert rows, (eid, filters)
    if field.startswith('stage:'):
        if eid=='E22':from bench_restore_timing import parts
        elif eid=='E23':from bench_restore_balance import parts
        elif eid=='E24':from bench_tool_taskcost import parts
        elif eid=='E25':from bench_tool_isolate import parts
        elif eid=='E26':from bench_tool_launch import parts
        else:raise AssertionError('unknown stage source')
        values=[parts(r)[field[6:]] for r in rows]
    else:
        values = [max(0, r['sampled_heap_peak'] - r['heap_before']) if field == 'heap_extra_bytes' else r[field] for r in rows]
    return {'n': len(values), 'median': statistics.median(values), 'min': min(values), 'max': max(values)}


def fmt(stat, scale=1, precision=1):
    return f"{stat['median']/scale:.{precision}f} [{stat['min']/scale:.{precision}f}–{stat['max']/scale:.{precision}f}]"


def frozen_training(data):
    from analyze_frozen_calibration import features
    from bench_cost_shapes import error_summary
    out=[]
    for batch in [256,64]:
        fitted=next(r for r in data['rows'] if r['kind']=='fitted_models' and r['batch_tokens']==batch)
        for coverage in ['sparse','diverse']:
            rows=[r for r in data['rows'] if r.get('scenario')=='calibration' and r['batch_tokens']==batch and r['coverage']==coverage]
            for mode in ['raw','legacy','weighted','residual']:
                if mode=='weighted':coefficient=next(c['coefficient'] for c in data['offline_coefficients'] if c['batch_tokens']==batch and c['coverage']==coverage)
                elif mode!='raw':coefficient=fitted[mode+'_'+coverage]
                values=[]
                for r in rows:
                    prediction=r['raw_ms'] if mode=='raw' else max(0,(r['raw_ms'] if mode=='residual' else 0)+sum(a*b for a,b in zip(coefficient,features(r,mode=='residual'))))
                    values.append(dict(r,training_ms=prediction))
                result=error_summary(values,'training');result['mode']=mode
                out.append(dict(batch_tokens=batch,coverage=coverage,**result))
    return out


def tool_restore_components(data):
    out=[]
    for words in [128,2048]:
        for mode in ['restore_late','restore_immediate','restore_timed']:
            rows=[r for r in data['rows'] if r['kind']=='timing' and r['phase']=='evaluation' and r['scenario']=='compile_test' and r['words']==words and r['mode']==mode]
            values={key:[] for key in ['prepare_sum_ms','native_restore_sum_ms','outside_native_sum_ms']}
            for rep in range(7):
                group=[r for r in rows if r['rep']==rep];assert len(group)==3
                total=sum(r['prepare_ms'] for r in group);native=sum(r['restore_ms'] for r in group)
                values['prepare_sum_ms'].append(total);values['native_restore_sum_ms'].append(native);values['outside_native_sum_ms'].append(total-native)
            out.append(dict(words=words,mode=mode,samples=7,**{key+'_'+stat:fn(v) for key,v in values.items() for stat,fn in [('median',statistics.median),('min',min),('max',max)]}))
    return out


def table(headers, rows):
    return '\n'.join(['| ' + ' | '.join(headers) + ' |',
                      '| ' + ' | '.join('---' for _ in headers) + ' |'] +
                     ['| ' + ' | '.join(str(x) for x in row) + ' |' for row in rows])


def check_summaries(evidence):
    comparisons = 0
    for eid, data in evidence.items():
        if eid == 'E126':
            assert resident_prefix_summaries(data) == data['summary']
            comparisons += len(data['summary'])
            continue
        if eid in ('E104','E105','E106'):
            continue  # Recomputed and checked by lease_report.
        if eid in ('E52','E53','E54','E55','E56','E57','E59','E61','E62','E63','E71','E72','E73','E74','E75','E76','E77','E78','E79','E80','E81','E82','E102','E103'):continue  # Custom summaries have their own replay below.
        for summary in data.get('summary', []):
            filters = {k: summary[k] for k in DIMS if k in summary and isinstance(summary[k],(str,int,float,bool)) and summary[k] != ''}
            # Direct-API fork/state rows have no mode; memory summaries are memory-only.
            if eid in ('E07', 'E08', 'E09'):
                filters['kind'] = 'memory'
            elif eid in ('E05', 'E06', 'E10', 'E11'):
                filters['kind'] = 'timing'
            rows = samples(evidence, eid, **filters)
            assert len(rows) == summary.get('samples', summary.get('n')), (eid, filters, 'sample count')
            for key, value in summary.items():
                if isinstance(value, dict) and set(value) == {'median', 'min', 'max'}:
                    actual = stats(evidence, eid, key, **filters)
                    for which in value:
                        assert math.isclose(actual[which], value[which], abs_tol=1e-6), (eid, key, which)
                        comparisons += 1
                else:
                    for suffix in ('_median', '_min', '_max'):
                        if key.endswith(suffix):
                            metric = key[:-len(suffix)]
                            if metric == 'heap_extra':
                                metric = 'heap_extra_bytes'
                            actual = stats(evidence, eid, metric, **filters)[suffix[1:]]
                            assert math.isclose(actual, value, abs_tol=1e-6), (eid, key)
                            comparisons += 1
    # Independent invariants: completed input, same input-token work, ordered timestamps.
    for r in samples(evidence, 'E11', kind='timing'):
        assert r['correct'] and r['frames'] == 17
        assert r['input_evaluated_tokens'] == (701 if r['scenario'] == 'text_prefill' else 619)
        assert r['source_start_ns'] <= r['input_end_ns'] <= r['model_ready_ns'] <= r['first_token_ns'] <= r['done_ns']
        for name, start, end in [('input_ms', 'source_start_ns', 'input_end_ns'),
                                 ('total_ready_ms', 'source_start_ns', 'model_ready_ns'),
                                 ('post_input_ready_ms', 'input_end_ns', 'model_ready_ns')]:
            assert math.isclose(r[name], (r[end]-r[start])/1e6, abs_tol=1e-6)
    for p in evidence['E11']['paired_summary']:
        filt = dict(kind='timing', scenario=p['scenario'], gap_ms=p['gap_ms'])
        base = {r['rep']: r for r in samples(evidence, 'E11', mode='wait_all', **filt)}
        other = {r['rep']: r for r in samples(evidence, 'E11', mode=p['mode'], **filt)}
        differences = [base[i]['total_ready_ms'] - other[i]['total_ready_ms'] for i in sorted(base)]
        assert len(differences) == p['pairs'] == 7
        assert sum(x > 0 for x in differences) == p['positive_total_pairs']
        assert math.isclose(statistics.median(differences), p['median_paired_total_savings_ms'], abs_tol=1e-6)
    from bench_cost_estimator import summarize
    cost=evidence['E13'];computed=summarize(cost['rows'])
    profile={k:cost[k] for k in ['hardware','model','model_sha256','llama_commit','runtime_libraries_sha256','configuration']}
    assert hashlib.sha256(json.dumps(profile,sort_keys=True).encode()).hexdigest()==cost['profile_sha256']
    assert next(r for r in cost['rows'] if r['kind']=='metadata')['profile_tag']==cost['profile_tag']==cost['profile_sha256'][:16]
    assert len(computed)==len(cost['prediction_summary'])==9
    for a,b in zip(computed,cost['prediction_summary']):
        for key,value in a.items():
            if isinstance(value,(int,float)):
                assert math.isclose(value,b[key],abs_tol=1e-6),(key,'E13 prediction summary')
                comparisons+=1
            else:assert value==b[key]
    train=samples(evidence,'E13',scenario='calibration');test=samples(evidence,'E13',scenario='evaluation')
    assert len(train)==63 and len(test)==84
    assert not ({(r['prefix_tokens'],r['new_tokens']) for r in train}&{(r['prefix_tokens'],r['new_tokens']) for r in test})
    fitted=next(r for r in cost['rows'] if r['kind']=='calibration_model')
    rate=sum(r['wall_ms'] for r in train)/sum(r['new_tokens'] for r in train)
    for r in test:
        assert r['correct'] and r['wall_ms']>0
        n=r['new_tokens'];p=r['prefix_tokens'];batch=r['batch_tokens']
        x=[(n+batch-1)//batch,n/512,(p*n+n*(n-1)/2)/1048576]
        assert math.isclose(r['frozen_ms'],sum(a*b for a,b in zip(fitted['coefficient'],x)),abs_tol=1e-5)
        assert math.isclose(r['fixed_ms'],rate*n,abs_tol=1e-5)
        for mode in ['fixed','frozen','online']:
            assert math.isclose(r[mode+'_abs_error_ms'],abs(r[mode+'_ms']-r['wall_ms']),abs_tol=3e-6)
            comparisons+=1
    from bench_roofline_estimator import summarize as roof_summary
    roof=evidence['E14']
    profile={k:roof[k] for k in ['estimator_schema','hardware','model','model_sha256','llama_commit','runtime_libraries_sha256','configuration']}
    assert hashlib.sha256(json.dumps(profile,sort_keys=True).encode()).hexdigest()==roof['profile_sha256']
    assert next(r for r in roof['rows'] if r['kind']=='metadata')['profile_tag']==roof['profile_tag']==roof['profile_sha256'][:16]
    computed=roof_summary(roof['rows'])
    assert len(computed)==len(roof['prediction_summary'])==15
    for a,b in zip(computed,roof['prediction_summary']):
        for key,value in a.items():
            if isinstance(value,(int,float)):
                assert math.isclose(value,b[key],abs_tol=1e-6),(key,'E14 prediction summary')
                comparisons+=1
            else:assert value==b[key]
    train=samples(evidence,'E14',scenario='calibration');test=samples(evidence,'E14',scenario='evaluation')
    assert len(train)==63 and len(test)==84
    assert not ({(r['prefix_tokens'],r['new_tokens']) for r in train}&{(r['prefix_tokens'],r['new_tokens']) for r in test})
    device=next(r for r in roof['rows'] if r['kind']=='hardware_profile')
    for mode,field,work in [('q8_gemm','linear_flops_s','flops'),('f16_gemm','attention_flops_s','flops'),('copy_64mib','bandwidth_bytes_s','traffic_bytes')]:
        probes=samples(evidence,'E14',kind='hardware_probe',mode=mode)
        assert len(probes)==7 and all(r['correct'] for r in probes)
        rate=probes[0][work]/(statistics.median(r['wall_ms'] for r in probes)/1000)
        assert math.isclose(rate,device[field],rel_tol=1e-9)
        comparisons+=1
    fitted=next(r for r in roof['rows'] if r['kind']=='roofline_calibration')
    for r in train+test:
        assert r['correct'] and r['wall_ms']>0
        assert math.isclose(r['roofline_ms'],r['roofline_linear_ms']+r['roofline_attention_ms'],abs_tol=2e-6)
        comparisons+=1
    for r in test:
        calls=(r['new_tokens']+r['batch_tokens']-1)//r['batch_tokens']
        x=[r['roofline_linear_ms'],r['roofline_attention_ms'],calls]
        assert math.isclose(r['roofline_calibrated_ms'],sum(a*b for a,b in zip(fitted['coefficient'],x)),abs_tol=1e-5)
        for mode in ['fixed','frozen','online','roofline','roofline_calibrated']:
            assert math.isclose(r[mode+'_abs_error_ms'],abs(r[mode+'_ms']-r['wall_ms']),abs_tol=3e-6)
            comparisons+=1
    from bench_roofline_diagnose import summarize as diagnosis_summary, audit_e14
    diag=evidence['E15'];computed=diagnosis_summary(diag['rows'])
    profile={k:diag[k] for k in ['estimator_schema','hardware','model','model_sha256','llama_commit','runtime_libraries_sha256','configuration']}
    assert hashlib.sha256(json.dumps(profile,sort_keys=True).encode()).hexdigest()==diag['profile_sha256']
    assert next(r for r in diag['rows'] if r['kind']=='metadata')['profile_tag']==diag['profile_tag']==diag['profile_sha256'][:16]
    assert diag['audit_e14']==audit_e14()
    assert len(computed)==len(diag['prediction_summary'])==33
    for a,b in zip(computed,diag['prediction_summary']):
        for key,value in a.items():
            if isinstance(value,(int,float)):
                assert math.isclose(value,b[key],abs_tol=1e-6),(key,'E15 prediction summary')
                comparisons+=1
            else:assert value==b[key]
    for rate in samples(evidence,'E15',kind='graph_rate'):
        first=samples(evidence,'E15',kind='graph_probe',mode=rate['mode'],depth=1)
        many=samples(evidence,'E15',kind='graph_probe',mode=rate['mode'],depth=16)
        assert len(first)==len(many)==7 and min(r['wall_ms'] for r in many)>max(r['wall_ms'] for r in first)
        assert all(r['correct'] for r in first+many)
        a=statistics.median(r['wall_ms'] for r in first);b=statistics.median(r['wall_ms'] for r in many)
        assert math.isclose(rate['per_op_ms'],(b-a)/15,abs_tol=1e-9)
        assert math.isclose(rate['graph_intercept_ms'],a-(b-a)/15,abs_tol=1e-9)
        field='traffic_bytes' if rate['mode']=='copy_chain' else 'flops'
        assert math.isclose(rate['effective_rate'],(many[0][field]-first[0][field])/((b-a)/1000),rel_tol=1e-9)
        comparisons+=3
    train=samples(evidence,'E15',scenario='calibration');test=samples(evidence,'E15',scenario='evaluation')
    assert len(train)==63 and len(test)==84
    assert not ({(r['prefix_tokens'],r['new_tokens']) for r in train}&{(r['prefix_tokens'],r['new_tokens']) for r in test})
    fitted=next(r for r in diag['rows'] if r['kind']=='roofline_calibration')
    modes=['fixed','frozen','online','legacy','math_only','bandwidth_only','linear_only','attention_only','rate_only','corrected','corrected_calibrated']
    for r in test:
        assert r['correct'] and r['wall_ms']>0 and r['math_only_ms']<=r['legacy_ms']
        assert math.isclose(r['corrected_ms'],r['corrected_linear_ms']+r['corrected_attention_ms'],abs_tol=2e-6)
        x=[r['corrected_linear_ms'],r['corrected_attention_ms'],(r['new_tokens']+r['batch_tokens']-1)//r['batch_tokens']]
        assert math.isclose(r['corrected_calibrated_ms'],sum(a*b for a,b in zip(fitted['coefficient'],x)),abs_tol=1e-5)
        for mode in modes:
            assert math.isclose(r[mode+'_abs_error_ms'],abs(r[mode+'_ms']-r['wall_ms']),abs_tol=3e-6)
            comparisons+=1
    from bench_cost_shapes import summarize as shape_summary, grouped as shape_groups, historical_e15, MODES
    for eid in ['E16','E17']:
        data=evidence[eid]
        profile={k:data[k] for k in ['estimator_schema','hardware','model','model_sha256','llama_commit','runtime_libraries_sha256','configuration']}
        assert hashlib.sha256(json.dumps(profile,sort_keys=True).encode()).hexdigest()==data['profile_sha256']
        assert next(r for r in data['rows'] if r['kind']=='metadata')['profile_tag']==data['profile_tag']==data['profile_sha256'][:16]
        assert shape_summary(data['rows'])==data['prediction_summary']
        assert shape_groups(data['rows'])==data['cell_summary']
        assert historical_e15()==data['historical_e15']
        for rate in samples(evidence,eid,kind='shape_rate'):
            filt={k:rate[k] for k in ['mode','prefix_tokens','new_tokens']}
            one=samples(evidence,eid,kind='shape_probe',depth=1,**filt)
            many=samples(evidence,eid,kind='shape_probe',depth=16,**filt)
            assert len(one)==len(many)==7 and min(r['wall_ms'] for r in many)>max(r['wall_ms'] for r in one)
            delta=statistics.median(r['wall_ms'] for r in many)-statistics.median(r['wall_ms'] for r in one)
            assert math.isclose(rate['per_op_ms'],delta/15,abs_tol=1e-9)
            assert math.isclose(rate['effective_rate'],(many[0]['flops']-one[0]['flops'])/(delta/1000),rel_tol=1e-9)
            comparisons+=2
        for batch in [512,128]:
            train=[r for r in data['rows'] if r.get('scenario')=='calibration' and r['batch_tokens']==batch]
            test=[r for r in data['rows'] if r.get('scenario')=='evaluation' and r['batch_tokens']==batch]
            assert len(train)==63 and len(test)==147
            assert not ({(r['prefix_tokens'],r['new_tokens']) for r in train}&{(r['prefix_tokens'],r['new_tokens']) for r in test})
            assert all(r['correct'] and r['wall_ms']>0 for r in train+test)
            for r in test:
                assert r['chunk_calls']==(r['new_tokens']+batch-1)//batch==r['fa_vec_calls']+r['fa_dense_calls']
                assert math.isclose(r['roof_raw_ms'],r['roof_linear_ms']+r['roof_attention_ms'],abs_tol=2e-6)
                assert math.isclose(r['shape_raw_ms'],r['shape_linear_ms']+r['shape_attention_ms'],abs_tol=2e-6)
                for mode in MODES:
                    assert math.isclose(r[mode+'_abs_error_ms'],abs(r[mode+'_ms']-r['wall_ms']),abs_tol=3e-6)
                    comparisons+=1
            # Independent replay verifies that every online value uses only
            # earlier labels, with the same 64-slot window and refit budget.
            for family in ['empirical','roof','shape']:
                coef=[0.0]*3;window=[];slot=0
                for r in train+test:
                    n=r['new_tokens'];p=r['prefix_tokens'];calls=(n+batch-1)//batch
                    x=([calls,n/512,(p*n+n*(n-1)/2)/1048576] if family=='empirical' else
                       [r[family+'_linear_ms'],r[family+'_attention_ms'],calls])
                    if r['scenario']=='evaluation':
                        assert math.isclose(sum(a*b for a,b in zip(coef,x)),r[family+'_online_ms'],abs_tol=0.01), (eid,batch,family,'prequential replay')
                        comparisons+=1
                    if len(window)<64:window.append((x,r['wall_ms']))
                    else:window[slot]=(x,r['wall_ms'])
                    slot=(slot+1)%64
                    a=[[sum(v[0][i]*v[0][j] for v in window) for j in range(3)] for i in range(3)]
                    b=[sum(v[0][i]*v[1] for v in window) for i in range(3)]
                    for _ in range(128):
                        for j in range(3):coef[j]=max(0,(b[j]-sum(a[j][k]*coef[k] for k in range(3) if k!=j))/a[j][j]) if a[j][j] else 0
        assert sum(r['fresh_shapes'] for r in samples(evidence,eid,kind='correctness') if r['passed'])==60
    from bench_frozen_calibration import summarize as frozen_summary, grouped as frozen_groups, weighted_controls, anchors as frozen_anchors
    from analyze_frozen_calibration import audit as frozen_audit, features as frozen_features, fit as residual_fit
    data=evidence['E19'];profile={k:data[k] for k in ['estimator_schema','hardware','model','model_sha256','llama_commit','runtime_libraries_sha256','configuration']}
    assert hashlib.sha256(json.dumps(profile,sort_keys=True).encode()).hexdigest()==data['profile_sha256']
    assert next(r for r in data['rows'] if r['kind']=='metadata')['profile_tag']==data['profile_tag']==data['profile_sha256'][:16]
    coefs,predictions=weighted_controls(data['rows'])
    assert coefs==data['offline_coefficients'] and predictions==data['offline_predictions']
    assert len(predictions)==294 and frozen_summary(data)==data['prediction_summary'] and frozen_groups(data)==data['cell_summary']
    assert frozen_anchors(data['rows'])==data['anchor_summary'] and frozen_audit()==data['development_e17']['audit']
    assert sha(ROOT/data['development_e17']['source'])==data['development_e17']['source_sha256']
    assert sum(r['fresh_shapes'] for r in samples(evidence,'E19',kind='correctness') if r['passed'])==78
    table=next(r for r in data['rows'] if r['kind']=='shape_table')
    assert table['contexts']==[0,2048,6144,7168] and table['widths']==[8,16,19,20,128,512]
    for rate in samples(evidence,'E19',kind='shape_rate'):
        filt={k:rate[k] for k in ['mode','prefix_tokens','new_tokens']}
        one=samples(evidence,'E19',kind='shape_probe',depth=1,**filt)
        many=samples(evidence,'E19',kind='shape_probe',depth=16,**filt)
        assert len(one)==len(many)==7 and min(r['wall_ms'] for r in many)>max(r['wall_ms'] for r in one)
        delta=statistics.median(r['wall_ms'] for r in many)-statistics.median(r['wall_ms'] for r in one)
        assert math.isclose(rate['per_op_ms'],delta/15,abs_tol=1e-9)
        assert math.isclose(rate['effective_rate'],(many[0]['flops']-one[0]['flops'])/(delta/1000),rel_tol=1e-9)
        i=table['widths'].index(rate['new_tokens'])
        if rate['mode']=='q8_chain':assert math.isclose(table['linear_flops_s'][i],rate['effective_rate'],rel_tol=1e-12)
        else:assert math.isclose(table['attention_ms'][i][table['contexts'].index(rate['prefix_tokens'])],rate['per_op_ms'],abs_tol=1e-9)
        comparisons+=3
    for batch in [256,64]:
        fitted=next(r for r in data['rows'] if r['kind']=='fitted_models' and r['batch_tokens']==batch)
        evaluation=samples(evidence,'E19',scenario='evaluation',batch_tokens=batch)
        assert len(evaluation)==147
        for coverage in ['sparse','diverse']:
            train=samples(evidence,'E19',scenario='calibration',batch_tokens=batch,coverage=coverage)
            assert len(train)==63
            assert not ({(r['prefix_tokens'],r['new_tokens']) for r in train}&{(r['prefix_tokens'],r['new_tokens']) for r in evaluation})
            coefficient=residual_fit([frozen_features(r,True) for r in train],
                                     [r['wall_ms']-r['raw_ms'] for r in train],
                                     [1/max(r['wall_ms'],20) for r in train],0.01)
            assert all(math.isclose(a,b,abs_tol=1e-5) for a,b in zip(coefficient,fitted['residual_'+coverage]))
            for r in evaluation:
                old=sum(a*b for a,b in zip(fitted['legacy_'+coverage],frozen_features(r)))
                new=max(0,r['raw_ms']+sum(a*b for a,b in zip(coefficient,frozen_features(r,True))))
                assert math.isclose(old,r['legacy_'+coverage+'_ms'],abs_tol=1e-6)
                assert math.isclose(new,r['residual_'+coverage+'_ms'],abs_tol=1e-5)
                comparisons+=2
        for r in evaluation:
            assert r['correct'] and r['wall_ms']>0
            assert r['chunk_calls']==(r['new_tokens']+batch-1)//batch==r['fa_vec_calls']+r['fa_dense_calls']
            assert math.isclose(r['raw_ms'],r['shape_linear_ms']+r['shape_attention_ms'],abs_tol=2e-9)
            assert math.isclose(r['raw_ms'],r['clip_linear_ms']+r['clip_attention_ms'],abs_tol=2e-9)
            for mode in ['raw','legacy_clipped_sparse','legacy_sparse','legacy_diverse','residual_sparse','residual_diverse','empirical_online','shape_online']:
                assert math.isclose(r[mode+'_abs_error_ms'],abs(r[mode+'_ms']-r['wall_ms']),abs_tol=3e-9)
                comparisons+=1
    incomplete=evidence['E18']
    assert incomplete['failure']['batch64_measurement_samples']==0
    assert all(r.get('batch_tokens')!=64 for r in incomplete['rows'] if r.get('kind')=='cost_sample')
    assert sum(r['fresh_shapes'] for r in samples(evidence,'E18',kind='correctness') if r['passed'])==39
    from bench_cost_shapes import error_summary as partial_error
    for summary in incomplete['partial_summary']:
        assert dict(batch_tokens=256,**partial_error(samples(evidence,'E18',scenario='evaluation'),summary['mode']))==summary
    from bench_kalman_cost import check_replay
    data=evidence['E20'];check_replay(data)
    assert len(data['filter_rows'])==893
    assert sum(r['fresh_shapes'] for r in data['rows'] if r['kind']=='correctness' and r['passed'])==78
    profile={k:data[k] for k in ['estimator_schema','hardware','model','model_sha256','llama_commit','runtime_libraries_sha256','configuration']}
    assert hashlib.sha256(json.dumps(profile,sort_keys=True).encode()).hexdigest()==data['profile_sha256']
    for row in data['rows']:
        if row.get('scenario')=='evaluation':
            assert row['correct'] and row['wall_ms']>0
            assert row['prefix_tokens'] in [1792,3840,5504] and row['new_tokens'] in [11,18,26,88,208,400,688]
            assert row['chunk_calls']==(row['new_tokens']+row['batch_tokens']-1)//row['batch_tokens']
    comparisons+=882*12
    from bench_tool_prepare import check as check_tool_prepare
    data=evidence['E21'];check_tool_prepare(data)
    assert data['verified_full_gpu_offload']
    assert all(data['validation'][k]['passed'] for k in ['native_sanitizers','default_regression','cli_integration'])
    comparisons+=696*12
    from bench_restore_timing import check as check_restore_timing
    from bench_restore_balance import check as check_restore_balance
    check_restore_timing(evidence['E22']);check_restore_balance(evidence['E23'])
    assert evidence['E23']['validation']['sanitizers']['passed'] and evidence['E23']['validation']['default_regression']['passed']
    assert evidence['E23']['validation']['cli_integration']['passed']
    from bench_tool_taskcost import check as check_taskcost
    check_taskcost(evidence['E24'])
    assert all(evidence['E24']['validation'][k]['passed'] for k in ['sanitizers','default_regression','cli_integration'])
    from bench_tool_isolate import check as check_isolate
    check_isolate(evidence['E25'])
    assert all(evidence['E25']['validation'][k]['passed'] for k in ['sanitizers','default_regression','cli_integration'])
    from bench_tool_launch import check as check_launch
    check_launch(evidence['E26'])
    assert evidence['E26']['validation']['sanitizers']['passed'] and evidence['E26']['validation']['unchanged_runtime_regression']['passed']
    from bench_resident import check as check_resident
    check_resident(evidence['E27']);check_resident(evidence['E28'])
    assert all(evidence[eid]['validation']['sanitizers']['passed'] and evidence[eid]['validation']['default_regression']['passed'] for eid in ['E27','E28'])
    from bench_tool_output import check as check_output
    assert all(evidence[eid]['validation']['sanitizers']['passed'] and evidence[eid]['validation']['default_regression']['passed'] for eid in ['E31','E32'])
    check_output(evidence['E29']);check_output(evidence['E30']);check_output(evidence['E31']);check_output(evidence['E32'])
    for r in evidence['E31']['rows']:
        if r['kind']=='tool' and r['mode'] in ('thread','token'):
            assert r['evaluated_tokens']==0 and r['prefill_ms']==0
            if r['mode']=='thread':assert r['tokenized_tokens']==0
    burst=[r for r in evidence['E32']['rows'] if r['kind']=='tool' and r['mode']=='progress' and r['phase']=='evaluation' and r['producer_iterations']==0]
    assert len(burst)==42 and all(r['updates']==0 and r['evaluated_tokens']==0 for r in burst)
    from analyze_output_isolation import contrasts
    for eid in ['E31','E32']:assert evidence[eid]['contrasts']==contrasts(evidence[eid]['rows'],evidence[eid]['contrast_pairs'])
    assert evidence['E29']['validation']['sanitizers']['passed'] and evidence['E29']['validation']['default_regression']['passed']
    from analyze_output_reap import analyze
    for eid in ['E33','E34','E35']:
        d=evidence[eid];check_output(d)
        assert d['attribution']==analyze(d['rows'],d['attribution_pairs'])
        assert d['validation']['sanitizers']['passed'] and d['validation']['default_regression']['passed']
    from analyze_output_contention import contrasts as contention_contrasts,tasks as contention_tasks
    for eid in ['E36','E37']:
        d=evidence[eid];check_output(d)
        assert d['contention_tasks']==contention_tasks(d['rows'])
        assert d['contention_contrasts']==contention_contrasts(d['rows'],d['contrast_pairs'])
        assert d['validation']['sanitizers']['passed'] and d['validation']['default_regression']['passed']
    for r in evidence['E36']['rows']:
        if r['kind']=='tool' and r['mode']!='progress-race':
            assert r['evaluated_tokens']==0 and r['prefill_ms']==0
            if r['mode']!='token-race':assert r['updates']==0
    for r in evidence['E37']['rows']:
        if r['kind']=='tool' and r['producer_iterations']==0 and r['mode']=='lazy-race':assert r['consumer_threads']==r['updates']==r['evaluated_tokens']==0
    from analyze_decode_schedule import check as check_decode
    for eid in ['E38','E39']:
        d=evidence[eid];check_output(d);check_decode(d)
        assert len([r for r in d['rows'] if r['kind']=='producer_control'])==96
        assert all(d['validation'][k]['passed'] for k in ['sanitizers','default_regression','native_long','stream'])
        for c in d['calibration']['rows']:
            if c['busy']:assert abs(c['proc_cpu_ticks']*c['timebase_numer']/c['timebase_denom']-c['cpu_clock_ns'])<5000000
    from analyze_model_idle import check as check_idle
    check_idle(evidence['E40']);check_idle(evidence['E41'])
    from analyze_metal_timeline import check as check_metal
    for eid in ['E42','E43','E44','E45','E47','E49']:
        d=evidence[eid];check_output(d);check_metal(d)
        assert d['validation']['sanitizers']['passed']
        assert len(d['metal_tasks'])==168
    assert all(evidence['E44']['validation'][k]['passed'] for k in ['default_regression','native_long','stream'])
    from bench_batch_capacity import check as check_capacity
    check_capacity(evidence['E46'])
    assert all(evidence['E46']['validation'][k]['passed'] for k in ['sanitizers','native_long','default_regression','stream'])
    from bench_device_contention import check as check_device
    from analyze_batch_trace import check as check_batch
    check_device(evidence['E48'])
    for eid in ['E47','E48','E49']:check_batch(evidence[eid])
    assert all(evidence['E49']['validation'][k]['passed'] for k in ['native_long','stream','default_regression'])
    probes=evidence['E35']['exit_probes']
    assert [len(p['rows']) for p in probes]==[100,200,200]
    assert all(r['rc']==0 for p in probes for r in p['rows'])
    slow=[r for r in probes[0]['rows'] if r['eof_wait_ms']>1]
    assert len(slow)==10 and all(r['last_errno']==3 and r['events']==0 for r in slow)
    assert all(r['eof_wait_ms']==0 for r in probes[-1]['rows'])
    comparisons+=56*18
    comparisons+=(408+732+492+168+123+168+84)*18
    foundation = evidence['E50']
    spec=evidence['E58']
    assert spec['evidence_level']=='functional' and spec['performance_rerun'] is False and not spec['rows']
    assert len(spec['validation']['controller_sanitizers']['cases'])==24
    assert len(spec['validation']['native_sanitizers']['cases'])==8
    assert all(v['passed'] for v in spec['validation'].values())
    assert len(spec['previous_evidence_sha256'])==58 and len(spec['previous_figures_sha256'])==82
    for group in ('previous_evidence_sha256','previous_figures_sha256'):
        for name,digest in spec[group].items():assert sha(ROOT/name)==digest,('historical evidence changed',name)
    assert foundation['evidence_level'] == 'functional' and foundation['performance_rerun'] is False
    assert all(v['passed'] for v in foundation['validation'].values())
    assert len(foundation['validation']['http_sanitizers']['suites']) == 8
    assert foundation['validation']['native_sanitizers']['long_context_tokens'] == 14357
    assert foundation['validation']['native_sanitizers']['tool_output_cases'] == 72
    assert len(foundation['previous_evidence_sha256']) == 50
    for name, digest in foundation['previous_evidence_sha256'].items():
        assert sha(ROOT/name) == digest, ('historical evidence changed', name)
    policy = evidence['E51']
    assert policy['evidence_level']=='functional' and policy['performance_rerun'] is False and not policy['rows']
    assert all(v['passed'] for v in policy['validation'].values())
    assert policy['validation']['policy_sanitizers']['checks']==445
    assert len(policy['validation']['http_sanitizers']['suites'])==12
    assert len(policy['validation']['foundation_sanitizers']['suites'])==8
    assert policy['validation']['native_sanitizers']['long_context_tokens']==14357
    assert policy['validation']['native_sanitizers']['tool_output_cases']==72
    assert len(policy['previous_evidence_sha256'])==51
    assert len(policy['previous_figures_sha256'])==74
    for group in ('previous_evidence_sha256','previous_figures_sha256'):
        for name,digest in policy[group].items():
            assert sha(ROOT/name)==digest,('historical artifact changed',name)
    sandbox=evidence['E52']
    assert len(sandbox['rows'])==230 and all(r['passed'] for r in sandbox['rows'])
    assert len(sandbox_pair_rows(sandbox['rows']))==93
    assert sandbox_pair_rows(sandbox['rows'])==sandbox['pairs']
    assert sandbox_summary(sandbox['rows'])==sandbox['summary']
    assert all(v['passed'] for v in sandbox['validation'].values())
    assert sandbox['validation']['c_sanitizers']['checks']==542
    assert len(sandbox['validation']['sandbox_sanitizers']['suites'])==11
    assert len(sandbox['validation']['data_policy_sanitizers']['suites'])==12
    assert len(sandbox['validation']['foundation_sanitizers']['suites'])==8
    assert sandbox['validation']['native_sanitizers']['long_context_tokens']==14357
    assert sandbox['loopback_negative_control']['synthetic_payload_received'] is True
    assert sandbox['loopback_negative_control']['decision'].startswith('Reject candidate')
    assert len(sandbox['previous_evidence_sha256'])==52 and len(sandbox['previous_figures_sha256'])==74
    for group in ['previous_evidence_sha256','previous_figures_sha256']:
        for name,digest in sandbox[group].items():assert sha(ROOT/name)==digest,('historical artifact changed',name)
    comparisons+=93*3
    final=evidence['E53']
    assert len(final['rows'])==230 and all(r['passed'] for r in final['rows'])
    assert final['pairs']==sandbox_pair_rows(final['rows']) and len(final['pairs'])==93
    assert final['summary']==sandbox_summary(final['rows'])
    assert all(v['passed'] for v in final['validation'].values())
    assert final['validation']['c_sanitizers']['checks']==542
    assert len(final['validation']['sandbox_sanitizers']['suites'])==12
    assert len(final['validation']['data_policy_sanitizers']['suites'])==12
    assert len(final['validation']['foundation_sanitizers']['suites'])==8
    assert final['validation']['native_sanitizers']['long_context_tokens']==14357
    assert final['host_environment_control']['before_marker_visible'] and not final['host_environment_control']['after_marker_visible']
    assert len(final['previous_evidence_sha256'])==53 and len(final['previous_figures_sha256'])==76
    for group in ['previous_evidence_sha256','previous_figures_sha256']:
        for name,digest in final[group].items():assert sha(ROOT/name)==digest,('historical artifact changed',name)
    comparisons+=93*3
    for eid,count in [('E54',126),('E55',108)]:
        d=evidence[eid]
        assert len(d['rows'])==count and all(r['passed'] for r in d['rows'])
        assert cc_mode_summary(d['rows'])==d['summary']
        assert cc_pair_rows(d['rows'])==d['pairs']
        assert cc_pair_summary(d['pairs'])==d['paired_summary']
        for group in ['previous_evidence_sha256','previous_figures_sha256']:
            for name,digest in d[group].items():assert sha(ROOT/name)==digest,('historical artifact changed',name)
        comparisons+=len(d['pairs'])*3
    assert len(evidence['E54']['ipc_rows'])==70
    assert all(r['success']==0 for r in evidence['E54']['ipc_rows'] if r['mode']=='on')
    v=evidence['E55']['validation']
    assert all(r['passed'] for r in v.values())
    assert v['c_sanitizers']['checks']==561 and len(v['sandbox_sanitizers']['suites'])==15
    assert len(v['data_policy_sanitizers']['suites'])==12 and len(v['foundation_sanitizers']['suites'])==8
    assert v['native_sanitizers']['long_context_tokens']==14357
    for eid,count in [('E56',270),('E57',180)]:
        d=evidence[eid];assert len(d['rows'])==count and all(r['passed'] for r in d['rows'])
        assert cpp_mode_summary(d['rows'])==d['summary'] and cpp_pair_rows(d['rows'])==d['pairs']
        assert cpp_pair_summary(d['pairs'])==d['paired_summary']
        for group in ['previous_evidence_sha256','previous_figures_sha256']:
            for name,digest in d[group].items():assert sha(ROOT/name)==digest,('historical artifact changed',name)
        comparisons+=len(d['pairs'])*3
    assert all(r['triple']=='arm64-apple-macosx26.0.0' and r['macro']==260000 for r in evidence['E56']['fixed_target_identity'])
    assert all(r['pcm_files']==0 for r in evidence['E56']['rows'] if r['case'] in ['object','reuse','chain'])
    assert all(r['pcm_files']>0 for r in evidence['E56']['rows'] if r['case']=='modules')
    assert evidence['E57']['validation']['recipe_sanitizers']['passed'] and len(evidence['E57']['validation']['recipe_sanitizers']['suites'])==6
    assert evidence['E57']['validation']['candidate_os']['passed'] and len(evidence['E57']['validation']['candidate_os']['suites'])==15
    from bench_versioned_edit import cells as edit_cells,paired as edit_pairs
    from probe_versioned_edit import summary as edit_probes
    assert edit_cells(evidence['E59']['rows'])==evidence['E59']['summary']
    assert edit_pairs(evidence['E59']['rows'])==evidence['E59']['paired_summary']
    assert edit_probes(evidence['E61']['rows'])==evidence['E61']['summary']
    assert len(evidence['E59']['validation']['unit_sanitizers']['cases'])==34
    assert len(evidence['E59']['validation']['cli_suites']['suites'])==4
    assert all(v['passed'] for v in evidence['E59']['validation'].values())
    assert len(evidence['E60']['tasks'])==3 and not evidence['E60']['rows']
    assert all(t['passed'] and t['exact_source_matches'] and all(s==200 for s in t['http_statuses']) for t in evidence['E60']['tasks'])
    for eid in ['E59','E60','E61']:
        assert len(evidence[eid]['previous_evidence_sha256'])==59
        for group in ['previous_evidence_sha256','previous_figures_sha256']:
            for name,digest in evidence[eid][group].items():assert sha(ROOT/name)==digest,('historical artifact changed',name)
    comparisons+=len(evidence['E59']['paired_summary'])*3+len(evidence['E61']['summary'])*3
    from analyze_cloud_observe import check as cloud_check,serialization_summary
    cloud_check(evidence['E62'])
    assert serialization_summary(evidence['E63']['rows'])==evidence['E63']['summary']
    assert len(evidence['E63']['previous_evidence_sha256'])==62
    comparisons+=len(evidence['E62']['pairs'])*3+len(evidence['E63']['summary'])*3
    act=evidence['E64']
    assert len(act['tasks'])==8 and len(act['rounds'])==46 and len(act['mechanism_cases'])==6
    assert not any(t['passed'] for t in act['tasks'])
    assert all(c['mechanism_check_passed'] for c in act['mechanism_cases'])
    assert all(t['max_batch']==3 for t in act['tasks'] if t['case']=='batch_files')
    assert all(t['independent_math_passed'] and t['test_repaired'] for t in act['tasks'] if t['case']=='c_repair')
    assert sum(t['audit_rewrite_requested'] for t in act['tasks'])==1
    assert act['payload_probe']['http_status']==200 and not act['payload_probe']['tool_calls'][0]['ends_with_lf']
    for group in ['previous_evidence_sha256','previous_figures_sha256']:
        for name,digest in act[group].items():assert sha(ROOT/name)==digest
    seg=evidence['E65']
    from archive_segment import summaries as segment_summaries,pairs as segment_pairs
    assert len(seg['rows'])==153 and len(seg['tasks'])==12 and len(seg['rounds'])==97
    assert segment_summaries(seg['rows'])==seg['overhead_summary'] and segment_pairs(seg['tasks'])==seg['pairs']
    assert sum(t['passed'] for t in seg['tasks'] if t['mode']=='on')==6
    assert sum(t['passed'] for t in seg['tasks'] if t['mode']=='off')==0
    assert all(t['segment_coord_ms']>=0 for t in seg['tasks'] if t['mode']=='on')
    assert len(seg['mechanism_cases'])==13 and all(t['passed'] for t in seg['mechanism_cases'])
    for group in ['previous_evidence_sha256','previous_figures_sha256']:
        for name,digest in seg[group].items():assert sha(ROOT/name)==digest
    comparisons+=len(seg['overhead_summary'])*3+len(seg['pairs'])*3
    js=evidence['E66']
    from analyze_json_compare import summarize as json_summarize
    for key,value in json_summarize(js).items():assert js[key]==value,('E66',key)
    assert len(js['diagnostics'])==48 and len(js['memory'])==144 and len(js['cli_rows'])==84
    assert all(r['passed'] for r in js['cli_rows'])
    for label in ['correctness','correctness_sanitized']:
        rows=js[label]['cases'];assert len(rows)==150
        assert sum(r['correct'] for r in rows if r['backend']==0)==27
        assert all(r['correct'] and r['recovered'] and not r['input_mutated'] for r in rows if r['backend'])
        assert not any(r['accepted_truncated'] for r in js[label]['cuts'] if r['backend'])
        assert all(r['zero_published'] for r in js[label]['capacities'])
    assert len(js['previous_evidence_sha256'])==66
    for group in ['previous_evidence_sha256','previous_figures_sha256']:
        for name,digest in js[group].items():assert sha(ROOT/name)==digest
    comparisons+=len(js['micro_summary'])*6+len(js['micro_pairs'])*4+len(js['cli_pairs'])*4
    current=evidence['E67']
    from analyze_json_default import summarize as default_json_summarize
    for key,value in default_json_summarize(current).items():assert current[key]==value,('E67',key)
    assert len(current['rows'])==272 and len(current['cli_rows'])==132 and len(current['cli_memory'])==18
    assert all(r['passed'] for r in current['cli_rows']+current['cli_memory'])
    for label in ['correctness','correctness_sanitized']:
        assert len(current[label]['rows'])==100
        assert all(r['correct'] and r['recovered'] and r['zero_published'] and r['failure_output_unchanged'] for r in current[label]['rows'] if r['mode']=='current')
        assert not any(r['accepted_truncated'] for r in current[label]['cuts'] if r['mode']=='current')
    for validation in current['cli_validation'].values():
        assert validation['actual_cli_cases']==40 and validation['protocol_passed'] and all(r['passed'] for r in validation['cases'])
    assert len(current['previous_evidence_sha256'])==67
    for group in ['previous_evidence_sha256','previous_figures_sha256']:
        for name,digest in current[group].items():assert sha(ROOT/name)==digest
    comparisons+=len(current['micro_summary'])*6+len(current['micro_pairs'])*4+len(current['cli_pairs'])*4
    latency=evidence['E68']
    from analyze_json_latency import summarize as json_latency_summarize
    for key,value in json_latency_summarize(latency).items():assert latency[key]==value,('E68',key)
    assert len(latency['rows'])==88 and len(latency['diagnostic_rows'])==135 and len(latency['micro_rows'])==528
    assert all(r['passed'] for r in latency['rows']+latency['diagnostic_rows'])
    assert len(latency['fresh_pairs'])==36 and sum(r['full_cli_ms_delta']>0 for r in latency['fresh_pairs'])==9
    assert len(latency['previous_evidence_sha256'])==68
    for group in ['previous_evidence_sha256','previous_figures_sha256']:
        for name,digest in latency[group].items():assert sha(ROOT/name)==digest
    for validation in latency['cli_validation'].values():assert validation['actual_cli_cases']==40 and all(r['passed'] for r in validation['cases'])
    comparisons+=len(latency['fresh_pairs'])*6+len(latency['micro_pairs'])*3
    cli=evidence['E69']
    from analyze_cli_latency import summarize as cli_latency_summarize
    for key,value in cli_latency_summarize(cli).items():assert cli[key]==value,('E69',key)
    assert len(cli['rows'])==176 and len(cli['diagnostic_rows'])==144 and len(cli['observer_rows'])==36 and not cli['candidate_accepted']
    assert all(r['passed'] and not r['leak_detected'] for r in cli['rows']+cli['diagnostic_rows']+cli['preliminary_rows']+cli['smoke_rows'])
    assert len(cli['fresh_pairs'])==len(cli['candidate_pairs'])==len(cli['aa_pairs'])==36
    assert len(cli['previous_evidence_sha256'])==69
    for group in ['previous_evidence_sha256','previous_figures_sha256']:
        for name,digest in cli[group].items():assert sha(ROOT/name)==digest
    for validation in cli['cli_validation'].values():assert validation['actual_cli_cases']==40 and validation['protocol_passed'] and all(r['passed'] for r in validation['cases'])
    comparisons+=len(cli['candidate_pairs'])*5
    launch=evidence['E70']
    from analyze_launch_stages import summarize as launch_summarize
    for key,value in launch_summarize(launch).items():assert launch[key]==value,('E70',key)
    assert len(launch['rows'])==198 and len(launch['diagnostic_rows'])==132 and len(launch['cold_rows'])==42
    assert len(launch['pairs'])==len(launch['aa_pairs'])==54
    assert all(r['passed'] for r in launch['rows']+launch['diagnostic_rows']+launch['cold_rows']+launch['smoke_rows'])
    assert launch['equivalence']['passed'] and launch['equivalence']['mismatches']==0
    assert all(r['passed'] for r in launch['qualification']['cases'])
    for result in launch['os_validation'].values():assert result['passed'] and len(result['cases'])==15
    assert len(launch['previous_evidence_sha256'])==70
    for group in ['previous_evidence_sha256','previous_figures_sha256']:
        for name,digest in launch[group].items():assert sha(ROOT/name)==digest
    comparisons+=len(launch['pairs'])*5
    from test_mpi_local import LOADS, MODES, REPETITIONS, summarize
    mpi = evidence['E71']
    assert len(mpi['rows']) == sum(n + 1 for n in LOADS) * len(MODES) * REPETITIONS
    assert summarize(mpi['rows']) == mpi['summary']
    for mode in MODES:
        assert mpi['capacity'][mode] == max((r['offered'] for r in mpi['summary']
                                            if r['mode'] == mode and r['qualified']), default=0)
    for name, digest in mpi['previous_evidence_sha256'].items():
        assert sha(ROOT / name) == digest
    for name, digest in mpi['previous_figures_sha256'].items():
        assert sha(ROOT / name) == digest
    tls = evidence['E72']
    assert tls['successful_ledger_rows'] == len(tls['rows']) == 880
    assert len({row['receipt_sha256'] for row in tls['rows']}) == 1 and all(row['status'] == 'O' for row in tls['rows'])
    pairs = collections.defaultdict(dict)
    for row in tls['rows']:
        block, case, mode = row['block'], row['case'], row['mode']
        assert 0 <= block <= 10 and 1 <= case <= 40 and row['warmup'] == (block == 0)
        assert row['order'] == (1 if (block % 2 == 0) == (mode == 'fresh') else 2)
        assert row['handshakes'] == int(mode == 'fresh' or case == 1)
        assert mode not in pairs[block, case] and row['elapsed_ns'] > 0
        pairs[block, case][mode] = row['elapsed_ns']
    assert len(pairs) == 440 and all(set(pair) == {'fresh', 'reuse'} for pair in pairs.values())
    assert tls['slower_reuse_pairs'] == sum(
        pair['reuse'] > pair['fresh'] for (block, _), pair in pairs.items() if block)
    modes = ('fresh', 'reuse')
    for mode in modes:
        latency = sorted(pair[mode] for (block, _), pair in pairs.items() if block)
        assert tls['summary'][mode] == {
            'samples': 400, 'completed': 400, 'p50_ns': statistics.median(latency),
            'p95_ns': latency[math.ceil(len(latency) * .95) - 1],
            'handshakes': sum(r['handshakes'] for r in tls['rows'] if r['mode'] == mode and not r['warmup']),
        }
    comparisons += len(modes) * 5
    for group in ('previous_evidence_sha256', 'previous_figures_sha256'):
        for name, digest in tls[group].items():
            assert sha(ROOT / name) == digest
    return (comparisons + check_failover_summary(evidence['E73']) + check_draft_summary(evidence['E74'])
            + check_stable_prefix_summary(evidence['E75'], evidence['E74'])
            + check_local_draft_edits(evidence['E76'])
            + check_native_draft_edits(evidence['E77'], evidence['E76'])
            + check_cloud_draft_review(evidence['E78'])
            + check_adaptive_sse(evidence['E79'], evidence['E78'])
            + check_local_pipeline(evidence['E80'], evidence['E79'])
            + token_tail.verify(evidence['E81'], evidence['E80'])
            + thread_sweep.verify(evidence['E82'], evidence['E81']))


def check_draft_summary(data):
    assert data['pairs'] == 24 and data['offsets_ms'] == [0, 400, 800]
    assert data['tls'] in ('TLSv1.2', 'TLSv1.3') and data['engine']['architecture'] == 'qwen3'
    assert data['transport']['connections'] == 2
    assert [(r['connection'], r['records'], r['status']) for r in data['connections']] == [
        (1, 58, 'lan_disconnected'), (2, 48, 'completed')]
    for origin in data['connections']:
        assert origin['source_sha256']['tools/draft_prefill.py'] == origin['worker_source_sha256_verified_on_windows']
    groups = collections.defaultdict(list)
    pairs = collections.defaultdict(list)
    for row in data['rows']:
        assert row['warmup'] == (row['pair'] == 0)
        assert row['first_token_ns'] > 0 and 1 <= len(row['output_ids']) <= 8
        assert len(row['input_sha256']) == 64 and row['input_sha256'] == row['commit']['input_sha256']
        encoded = json.dumps(row['output_ids'], separators=(',', ':')).encode()
        assert hashlib.sha256(encoded).hexdigest() == row['commit']['output_sha256']
        stages = row['drafts'] + [row['commit']]
        assert [r['revision'] for r in stages] == ([1, 2, 3] if row['mode'] == 'draft' else [3])
        previous = 0
        for stage in stages:
            assert stage['reused'] + stage['discarded'] == previous
            assert stage['reused'] + stage['evaluated'] == stage['prompt_tokens']
            previous = stage['prompt_tokens']
        assert row['discarded_tokens'] == sum(r['discarded'] for r in stages)
        assert row['evaluated_tokens'] == previous + row['discarded_tokens']
        pairs[row['connection'], row['profile'], row['pair']].append(row)
        included = row['connection'] == 1 or (not row['warmup']
                   and (row['profile'], row['pair']) != ('late-edit', 25))
        assert row['primary'] == included
        if included and not row['warmup']:
            groups[row['profile'], row['mode']].append(row)
    profiles = ('late-edit', 'middle-edit')
    expected_pairs = {(1, profile, pair) for profile in profiles for pair in range(15)}
    expected_pairs.remove((1, 'middle-edit', 14))
    expected_pairs.update((2, profile, pair) for profile in profiles for pair in (0, *range(15, 26)))
    assert set(pairs) == expected_pairs
    assert data['incomplete_pair'] == dict(profile='middle-edit', pair=14, reason='LAN timeout', replayed=False)
    for (_, _, pair), (a, b) in pairs.items():
        assert [a['mode'], b['mode']] == (['draft', 'cold'] if pair % 2 else ['cold', 'draft'])
        equal = a['input_sha256'] == b['input_sha256'] and a['output_ids'] == b['output_ids']
        assert equal and a['matches'] == b['matches'] == equal
    expected = []
    for (profile, mode), rows in sorted(groups.items()):
        assert len(rows) == 24
        sample = sorted(r['first_token_ns'] for r in rows)
        expected.append(dict(profile=profile, mode=mode, samples=len(rows),
                             first_p50_ns=statistics.median(sample), first_p95_ns=sample[22],
                             discarded_tokens=sum(r['discarded_tokens'] for r in rows),
                             evaluated_tokens=sum(r['evaluated_tokens'] for r in rows)))
    assert expected == data['summary']
    return len(pairs) + len(groups)



def check_stable_prefix_summary(data, earlier):
    from itertools import permutations

    modes = ('cold', 'draft', 'stable')
    profiles = ('late-edit', 'middle-edit')
    orders = tuple(permutations(modes))
    assert data['modes'] == [list(order) for order in orders]
    assert data['offsets_ms'] == earlier['offsets_ms'] == [0, 400, 800]
    assert data['prefill_quantum'] == 64 and data['stable_guard_tokens'] == 8
    assert data['pause_threshold_ms'] == 650 and not data['pause_fires_in_benchmark']
    assert data['model_sha256'] == earlier['model_sha256']
    assert data['reference']['sha256'] == sha(ROOT / 'docs/evidence/lan-draft-prefill-20261125.json')
    assert data['reference']['matched_input_digests'] == 48
    assert data['transport']['connections'] == len(data['connections'])
    connection_rows = collections.Counter(row['connection'] for row in data['rows'] + data['auxiliary_rows'])
    for origin in data['connections']:
        assert origin['records'] == connection_rows[origin['connection']]
        assert origin['windows_worker_sha256'] == origin['source_sha256']['tools/draft_prefill.py']
    old = {(r['profile'], r['pair']): r for r in earlier['rows']
           if r['primary'] and not r['warmup'] and r['mode'] == 'cold'}
    triples = collections.defaultdict(list)
    for row in data['rows']:
        triples[row['profile'], row['pair']].append(row)
        assert row['warmup'] == (row['pair'] == 0) and row['matches'] and row['first_token_ns'] > 0
        assert 1 <= len(row['output_ids']) <= 8 and row['input_sha256'] == row['commit']['input_sha256']
        encoded = json.dumps(row['output_ids'], separators=(',', ':')).encode()
        assert hashlib.sha256(encoded).hexdigest() == row['commit']['output_sha256']
        expected = [3] if row['mode'] == 'cold' else [1, 2, 3]
        stages = row['drafts'] + [row['commit']]
        assert [s['revision'] for s in stages] == expected
        previous = 0
        for stage in stages:
            assert stage['reused'] + stage['discarded'] + stage['replayed'] == previous
            assert stage['reused'] + stage['evaluated'] == stage['cached_tokens'] <= stage['prompt_tokens']
            assert 0 <= stage['replayed'] < 64
            if stage['evaluated']:
                assert stage['reused'] % 64 == 0
            previous = stage['cached_tokens']
        assert previous == row['commit']['prompt_tokens']
        assert row['discarded_tokens'] == sum(stage['discarded'] for stage in stages)
        assert row['replayed_tokens'] == sum(stage['replayed'] for stage in stages)
        assert row['evaluated_tokens'] == previous + row['discarded_tokens'] + row['replayed_tokens']
    assert set(triples) == {(profile, pair) for profile in profiles for pair in range(25)}
    differences = []
    for (profile, pair), triple in sorted(triples.items()):
        assert [r['mode'] for r in triple] == list(orders[(pair - 1) % len(orders)])
        assert len({r['connection'] for r in triple}) == 1
        assert len({r['input_sha256'] for r in triple}) == 1 and len({tuple(r['output_ids']) for r in triple}) == 1
        if not pair:
            continue
        case = pair + (profile == 'middle-edit' and pair >= 14)
        assert all(r['case_index'] == case for r in triple)
        previous = old[profile, case]
        assert previous['input_sha256'] == triple[0]['input_sha256']
        if previous['output_ids'] != triple[0]['output_ids']:
            differences.append(dict(profile=profile, case_index=case, E74=previous['output_ids'],
                                    E75=triple[0]['output_ids']))
    assert data['reference']['historical_output_differences'] == differences
    expected, paired = [], []
    for profile in profiles:
        for mode in modes:
            rows = [r for r in data['rows'] if not r['warmup'] and (r['profile'], r['mode']) == (profile, mode)]
            assert len(rows) == 24
            latency = sorted(r['first_token_ns'] for r in rows)
            expected.append(dict(profile=profile, mode=mode, samples=24, first_p50_ns=statistics.median(latency),
                                 first_p95_ns=latency[22], **{field: sum(r[field] for r in rows) for field in
                                         ('discarded_tokens', 'replayed_tokens', 'evaluated_tokens')}))
        for baseline in ('cold', 'draft'):
            delta = []
            for pair in range(1, 25):
                times = {r['mode']: r['first_token_ns'] for r in triples[profile, pair]}
                delta.append(times['stable'] - times[baseline])
            paired.append(dict(profile=profile, baseline=baseline, stable_faster=sum(d < 0 for d in delta),
                               stable_slower=sum(d > 0 for d in delta),
                               median_stable_minus_baseline_ns=statistics.median(delta)))
    assert data['summary'] == expected and data['paired'] == paired
    failed = [r for r in data['rejected_trial']['mismatch_rows'] if r['profile'] == 'late-edit' and r['case_index'] == 6]
    assert len(failed) == 3 and len({r['input_sha256'] for r in failed}) == 1
    assert len({tuple(r['output_ids']) for r in failed}) > 1
    return len(triples) + len(expected) + len(paired)


def check_local_draft_edits(data):
    from itertools import permutations

    profiles = ('append', 'tail-bpe', 'middle-delete', 'middle-replace', 'head-replace')
    modes = ('cold', 'snapshot', 'edits')
    orders = tuple(permutations(modes))
    groups = collections.defaultdict(list)
    for row in data['rows']:
        groups[row['profile'], row['case']].append(row)
        assert row['warmup'] == (row['case'] == 0)
        assert row['first_token_ns'] > 0 and row['wire_bytes'] > 0 and row['matches']
        done = row['commit']
        assert done['revision'] == 2 and done['input_sha256'] == row['input_sha256']
        encoded = json.dumps(row['output_ids'], separators=(',', ':')).encode()
        assert hashlib.sha256(encoded).hexdigest() == done['output_sha256']
        assert done['reused'] + done['discarded'] + done['replayed'] == row['initial_tokens']
        assert done['reused'] + done['evaluated'] == done['cached_tokens'] == done['prompt_tokens']
        assert done['reused'] % data['prefill_quantum'] == 0
        if row['mode'] == 'edits':
            if row['profile'] == 'append':
                assert done['discarded'] == 0 and done['reused'] > 0
            if row['profile'] == 'tail-bpe':
                assert done['discarded'] > 0 and done['reused'] > 0
            if row['profile'] == 'head-replace':
                assert done['reused'] == 0
    assert set(groups) == {(profile, case) for profile in profiles for case in range(25)}
    for (_, case), trio in groups.items():
        assert tuple(row['mode'] for row in trio) == orders[(case - 1) % len(orders)]
        assert len({row['input_sha256'] for row in trio}) == len({tuple(row['output_ids']) for row in trio}) == 1
        grouped = {row['mode']: row for row in trio}
        update, snapshot = grouped['edits'], grouped['snapshot']
        assert update['wire_bytes'] < snapshot['wire_bytes'] == grouped['cold']['wire_bytes']
        for metric in ('reused', 'discarded', 'replayed', 'evaluated'):
            assert update['commit'][metric] == snapshot['commit'][metric]
    summary = []
    for profile in profiles:
        for mode in modes:
            rows = [row for row in data['rows'] if not row['warmup'] and (row['profile'], row['mode']) == (profile, mode)]
            assert len(rows) == 24
            timings = sorted(row['first_token_ns'] for row in rows)
            summary.append(dict(profile=profile, mode=mode, samples=24, first_p50_ns=statistics.median(timings),
                                first_p95_ns=timings[22], median_wire_bytes=statistics.median(row['wire_bytes'] for row in rows),
                                **{metric: statistics.median(row['commit'][metric] for row in rows)
                                   for metric in ('reused', 'discarded', 'replayed', 'evaluated')}))
    assert summary == data['summary']
    return len(groups) + len(summary)


def check_native_draft_edits(data, earlier):
    assert data['e76_reference_sha256'] == sha(ROOT / 'docs/evidence/local-draft-edits-20261125.json')
    assert data['prefill_quantum'] == 64 and data['greedy_max_tokens'] == 8
    assert data['backends']['cpu']['binary_sha256'] == data['backends']['metal']['binary_sha256']
    assert data['backends']['cpu']['sources_sha256'] == data['backends']['metal']['sources_sha256']
    groups = {}
    checks = 0
    for name, layers in (('cpu', 0), ('metal', 99)):
        metadata = data['backends'][name]
        assert metadata['model_sha256'] == earlier['model_sha256']
        engine = metadata['engine']
        assert engine['binding'] == 'cxf-libllama-b10938' and engine['flash_attention'] == 'disabled'
        assert engine['batch'] == 64 and engine['threads'] == 4 and engine['gpu_layers'] == layers
        placement = metadata['placement']
        assert (placement['kv_backend'] == 'CPU') == (name == 'cpu')
        assert placement['offloaded_layers'] == (0 if name == 'cpu' else placement['layers'])
        rows = [row for row in data['rows'] if row['backend'] == name]
        assert len(rows) == 375
        summary = []
        for item in (row for row in data['summary'] if row['backend'] == name):
            group = [r for r in rows if not r['warmup'] and (r['profile'], r['mode']) == (item['profile'], item['mode'])]
            times = []
            for row in group:
                before = row['warmup_prefill']
                if row['mode'] == 'cold':
                    assert before is None and row['initial_tokens'] == 0
                    continue
                assert before['event'] == 'paused' and before['revision'] == 1
                assert before['prompt_tokens'] == before['cached_tokens'] == row['initial_tokens']
                assert before['evaluated'] == row['initial_tokens'] and before['prefill_ns'] > 0
                times.append(before['prefill_ns'])
            assert item['base_prefill_p50_ns'] == (statistics.median(times) if times else 0)
            summary.append({k: v for k, v in item.items() if k not in ('base_prefill_p50_ns', 'backend')})
        checks += check_local_draft_edits(dict(rows=rows, summary=summary, prefill_quantum=64))
        groups[name] = {(r['profile'], r['case']): r for r in rows if not r['warmup'] and r['mode'] == 'cold'}
        assert len(groups[name]) == 120
    groups['e76'] = {(r['profile'], r['case']): r for r in earlier['rows'] if not r['warmup'] and r['mode'] == 'cold'}
    for a, b in (('cpu', 'metal'), ('cpu', 'e76'), ('metal', 'e76')):
        differences = []
        for (profile, case), row in sorted(groups[a].items()):
            ref = groups[b][profile, case]
            assert row['input_sha256'] == ref['input_sha256']
            if row['output_ids'] != ref['output_ids']:
                differences.append(dict(profile=profile, case=case, candidate=row['output_ids'],
                                        reference=ref['output_ids']))
        assert data['token_differences'][f'{a}_vs_{b}'] == differences
    return checks + 360


def check_cloud_draft_review(data):
    groups = collections.defaultdict(list)
    pairs = collections.defaultdict(list)
    assert data['pairs_per_profile'] == 20 and data['engine']['gpu_layers'] == 99
    assert data['profiles']['deepseek-replay']['provider'] == 'DeepSeek'
    live = data['live_observation']
    assert 0 < live['source_duration_ns'] < live['first_token_ns'] <= live['review_done_ns']
    assert live['first_token_ns'] - live['source_duration_ns'] == live['after_end_ns']
    assert live['drafts'] and live['commit']['reused'] > 0

    for row in data['rows']:
        profile, mode, case = row['profile'], row['mode'], row['case']
        assert row['warmup'] == (case == 0) and row['matches'] and row['engine'] == data['engine']
        assert 0 <= row['source_duration_ns'] <= row['owner_complete_ns'] <= row['first_token_ns'] <= row['review_done_ns']
        assert row['after_end_ns'] == row['first_token_ns'] - row['source_duration_ns']
        assert row['input_sha256'] == row['commit']['input_sha256']
        encoded = json.dumps(row['output_ids'], separators=(',', ':')).encode()
        assert hashlib.sha256(encoded).hexdigest() == row['commit']['output_sha256']
        if profile == 'deepseek-replay':
            assert row['input_sha256'] == live['input_sha256'] and row['output_ids'] == live['output_ids']
        if mode == 'wait-all':
            assert not row['drafts'] and row['commit']['reused'] == 0
        previous = 0
        for stage in row['drafts'] + [row['commit']]:
            assert stage['reused'] + stage['discarded'] + stage['replayed'] == previous
            assert stage['reused'] + stage['evaluated'] == stage['cached_tokens']
            previous = stage['cached_tokens']
        assert previous == row['commit']['prompt_tokens']
        pairs[profile, case].append(row)
        if not row['warmup']:
            groups[profile, mode].append(row)
    assert set(pairs) == {(p, i) for p in data['profiles'] for i in range(21)}
    for (_, case), (a, b) in pairs.items():
        assert [a['mode'], b['mode']] == (['overlap', 'wait-all'] if case % 2 else ['wait-all', 'overlap'])
        assert a['input_sha256'] == b['input_sha256'] and a['output_ids'] == b['output_ids']
    summary = []
    for (profile, mode), group in sorted(groups.items()):
        assert len(group) == 20
        row = dict(profile=profile, mode=mode, samples=len(group))
        for field in ('first_token_ns', 'after_end_ns', 'review_done_ns'):
            samples = sorted(r[field] for r in group)
            row[field[:-3] + '_p50_ns'] = statistics.median(samples)
            row[field[:-3] + '_p95_ns'] = samples[18]
        row['reused_p50_tokens'] = statistics.median(r['commit']['reused'] for r in group)
        summary.append(row)
    assert summary == data['summary']
    for entry in data['paired']:
        deltas = []
        for case in range(1, 21):
            comparison = {r['mode']: r for r in pairs[entry['profile'], case]}
            a, b = comparison['wait-all'], comparison['overlap']
            deltas.append((a['after_end_ns'] - b['after_end_ns'], a['first_token_ns'] - b['first_token_ns']))
        for sequence, stem in zip(zip(*deltas), ('after_end', 'end_to_end')):
            assert entry[f'faster_{stem}'] == sum(x > 0 for x in sequence)
            assert entry[f'median_{stem}_saved_ns'] == statistics.median(sequence)
    return len(pairs) + len(summary)


def check_adaptive_sse(data, earlier):
    from itertools import permutations

    assert data['e78_reference_sha256'] == sha(ROOT/'docs/evidence/cloud-draft-review-20261125.json')
    assert data['e78_trace_sha256'] == earlier['profiles']['deepseek-replay']['trace_sha256']
    assert data['model_sha256'] == earlier['model_sha256'] and data['engine'] == earlier['engine']
    assert data['adaptive'] == dict(step_bytes=256, paced_gap_ms=8, paced_gaps=2, burst_idle_ms=12,
                                    suppress_after_stop=True)
    original = {(r['profile'], r['case']): r for r in earlier['rows'] if r['mode'] == 'wait-all'}
    orders = tuple(permutations(('wait-all', 'overlap', 'adaptive')))
    groups = collections.defaultdict(list)
    triples = collections.defaultdict(list)
    historical = []
    for row in data['rows']:
        profile, case, mode = row['profile'], row['case'], row['mode']
        assert row['matches'] and row['engine'] == data['engine'] and row['warmup'] == (case == 0)
        assert 0 <= row['source_duration_ns'] <= row['owner_complete_ns'] <= row['first_token_ns'] <= row['review_done_ns']
        assert row['after_end_ns'] == row['first_token_ns'] - row['source_duration_ns']
        assert row['input_sha256'] == row['commit']['input_sha256']
        out = json.dumps(row['output_ids'], separators=(',', ':')).encode()
        assert hashlib.sha256(out).hexdigest() == row['commit']['output_sha256']
        previous, total, lost = 0, 0, 0
        for stage in row['drafts'] + [row['commit']]:
            assert stage['reused'] + stage['discarded'] + stage['replayed'] == previous
            assert stage['reused'] + stage['evaluated'] == stage['cached_tokens']
            previous = stage['cached_tokens']
            total += stage['evaluated']
            lost += stage['discarded'] + stage['replayed']
        assert total == previous + lost and previous == row['commit']['prompt_tokens']
        if mode == 'wait-all':
            assert not row['drafts'] and row['commit']['reused'] == 0
            if profile in ('paced', 'burst', 'deepseek-replay'):
                ref = original[profile, case]
                assert ref['input_sha256'] == row['input_sha256']
                if ref['output_ids'] != row['output_ids']:
                    historical.append(dict(profile=profile, case=case, previous=ref['output_ids'], current=row['output_ids']))
        triples[profile, case].append(row)
        if not row['warmup']:
            groups[profile, mode].append(row)
    assert data['historical_token_differences'] == historical
    assert set(triples) == {(p, i) for p, cfg in data['profiles'].items() for i in range(cfg['pairs']+1)}
    for (_, case), triple in triples.items():
        assert tuple(r['mode'] for r in triple) == orders[(case-1) % len(orders)]
        assert len({r['input_sha256'] for r in triple}) == len({tuple(r['output_ids']) for r in triple}) == 1
    expected = []
    for (profile, mode), group in sorted(groups.items()):
        n = data['profiles'][profile]['pairs']
        assert len(group) == n
        item = dict(profile=profile, mode=mode, samples=n)
        for field in ('first_token_ns', 'after_end_ns', 'review_done_ns'):
            series = sorted(r[field] for r in group)
            item[field[:-3] + '_p50_ns'] = statistics.median(series)
            item[field[:-3] + '_p95_ns'] = series[math.ceil(n*.95)-1]
        item.update(reused_p50_tokens=statistics.median(r['commit']['reused'] for r in group),
                    prompt_tokens_p50=statistics.median(r['commit']['prompt_tokens'] for r in group),
                    evaluated_before_barrier_p50=statistics.median(sum(s['evaluated'] for s in r['drafts']) for r in group),
                    prefills_before_barrier=sum(bool(r['drafts']) for r in group),
                    prefill_at_commit_p50_ns=statistics.median(r['commit']['prefill_ns'] for r in group),
                    prefill_before_barrier_p50_ns=statistics.median(sum(s['prefill_ns'] for s in r['drafts']) for r in group))
        expected.append(item)
    assert expected == data['summary']
    assert set((r['profile'], r['baseline']) for r in data['paired']) == {
        (profile, baseline) for profile in data['profiles'] for baseline in ('wait-all','overlap')}
    for r in data['paired']:
        profile, baseline = r['profile'], r['baseline']
        assert r['samples'] == data['profiles'][profile]['pairs']
        pairs = [{x['mode']: x for x in triples[profile, case]} for case in range(1, r['samples']+1)]
        for field in ('after_end_ns', 'first_token_ns', 'review_done_ns'):
            values = [p[baseline][field] - p['adaptive'][field] for p in pairs]
            assert r['stats'][field] == dict(faster=sum(x>0 for x in values), median_saved_ns=statistics.median(values))
    return len(triples) + len(expected)


PIPELINE_TIMES = ('source_done_ns', 'handoff_ns', 'complete_ns', 'frame_p95_ns', 'handshake_ns')


def pipeline_stage_medians(data):
    """Describe the measured 512-token direct path on E80's observer clock."""
    measured = [row for row in data['rows']
                if row['case'] > 0 and row['profile'] == 'live-long' and row['transport'] == 'pipe']
    for policy in ('wait-all', 'overlap', 'adaptive'):
        samples = []
        for row in measured:
            if row['policy'] == policy:
                after_first = row['complete_ns'] - row['source_done_ns'] - row['handoff_ns']
                samples.append((row['source_done_ns'], row['handoff_ns'], after_first, row['complete_ns'],
                                row['draft_prefill_ns'], row['commit']['prefill_ns']))
        yield [policy, *(f'{statistics.median(column) / 1e6:.1f}' for column in zip(*samples))]


def check_local_pipeline(data, e79):
    from itertools import permutations

    policies = ('wait-all', 'overlap', 'adaptive')
    transports = ('pipe', 'mtls')
    orders = tuple(permutations(policies))
    assert data['model_sha256'] == e79['model_sha256']
    assert data['profiles'] == {'live-short': [128, 12], 'live-long': [512, 12], 'burst': [512, 6]}
    blocks = collections.defaultdict(list)
    groups = collections.defaultdict(list)
    source_by_budget = collections.defaultdict(set)
    for row in data['rows']:
        profile, case, transport, policy = (row[k] for k in ('profile', 'case', 'transport', 'policy'))
        budget, _ = data['profiles'][profile]
        assert len(row['source_ids']) == budget
        if profile == 'live-long':
            assert row['commit']['prompt_tokens'] == 556 and len(row['output_ids']) == 32
        source_by_budget[budget].add((row['source_input_sha256'], tuple(row['source_ids']), row['content_sha256']))
        assert row['a_engine'] == e79['engine']
        assert row['b_engine'] == dict(e79['engine'], gpu_layers=0)
        assert 0 < row['handoff_ns'] < row['complete_ns'] - row['source_done_ns']
        assert row['frames'] == len(row['frame_ns']) and min(row['frame_ns']) >= 0
        assert 1 <= row['frames'] <= budget + 1
        assert (row['frames'] == 1) == (profile == 'burst')
        assert row['frame_p95_ns'] == sorted(row['frame_ns'])[math.ceil(row['frames'] * .95)-1]
        assert (row['handshake_ns'] > 0) == (transport == 'mtls')
        assert 0 <= row['early_events'] <= sum(s['evaluated'] > 0 for s in row['drafts'])
        assert row['draft_prefill_ns'] == sum(s['prefill_ns'] for s in row['drafts'])
        out = json.dumps(row['output_ids'], separators=(',', ':')).encode()
        assert hashlib.sha256(out).hexdigest() == row['commit']['output_sha256']
        if policy == 'wait-all':
            assert not row['drafts'] and row['commit']['reused'] == 0
        previous = evaluated = wasted = 0
        for stage in row['drafts'] + [row['commit']]:
            assert stage['reused'] + stage['discarded'] + stage['replayed'] == previous
            assert stage['reused'] + stage['evaluated'] == stage['cached_tokens']
            previous = stage['cached_tokens']
            evaluated += stage['evaluated']
            wasted += stage['discarded'] + stage['replayed']
        assert wasted == row['wasted'] and evaluated == previous + wasted
        assert previous == row['commit']['prompt_tokens']
        blocks[profile, case].append(row)
        if case:
            groups[profile, transport, policy].append(row)
    assert all(len(unique) == 1 for unique in source_by_budget.values())
    assert set(blocks) == {(profile, case) for profile, (_, n) in data['profiles'].items() for case in range(n+1)}
    for (_, case), rows in blocks.items():
        paths = transports if case % 2 else transports[::-1]
        assert [(r['transport'], r['policy']) for r in rows] == [
            (transport, policy) for transport in paths for policy in orders[(case-1) % len(orders)]]
        assert len({(r['commit']['input_sha256'], tuple(r['output_ids'])) for r in rows}) == 1
        assert len({(r['content_bytes'], r['sse_bytes'], r['frames']) for r in rows}) == 1
    expected = []
    for (profile, transport, policy), rows in sorted(groups.items()):
        n = len(rows)
        assert n == data['profiles'][profile][1]
        item = dict(profile=profile, transport=transport, policy=policy, samples=n)
        for key in PIPELINE_TIMES:
            values = sorted(r[key] for r in rows)
            item[key[:-3] + '_p50_ns'] = statistics.median(values)
            item[key[:-3] + '_p95_ns'] = values[math.ceil(n*.95)-1]
        item.update(reused_p50=statistics.median(r['commit']['reused'] for r in rows),
                    wasted_p50=statistics.median(r['wasted'] for r in rows),
                    prefill_before_source_done=sum(r['early_events'] > 0 for r in rows),
                    downstream_tokens=rows[0]['commit']['prompt_tokens'])
        expected.append(item)
    assert expected == data['summary']
    return len(blocks) + len(expected)


def check_failover_summary(data):
    modes = ('fresh-cold', 'reuse-cold', 'fresh-warm', 'reuse-warm')
    even_order = ('fresh-cold', 'reuse-warm', 'reuse-cold', 'fresh-warm')
    phases = {'resolve', 'tcp_connect', 'mtls', 'read_receipt', 'retry_sleep', 'lookup_receipt'}
    blocks = collections.defaultdict(dict)
    for row in data['rows']:
        block, mode = row['block'], row['mode']
        order = even_order[::-1] if block % 2 else even_order
        assert row['order'] == order.index(mode) + 1 and mode not in blocks[block]
        assert row['passed'] and row['warmup'] == (block == 0) and row['native_read_ns'] > 0
        assert (row['replacement_ready_vs_drop_ns'] < 0) == mode.endswith('warm')
        assert [(f['marker'], f['endpoint']) for f in row['frames']] == [('CXR1', 'old'), ('CXQ1', 'new')]
        spans = row['spans']
        assert phases.issuperset(s['phase'] for s in spans)
        assert all(s['elapsed_ns'] > 0 and s['offset_ns'] >= 0 for s in spans)
        assert all(a['offset_ns'] + a['elapsed_ns'] <= b['offset_ns'] for a, b in zip(spans, spans[1:]))
        totals = {phase: sum(s['elapsed_ns'] for s in spans if s['phase'] == phase) for phase in phases}
        totals['unattributed'] = row['total_ns'] - sum(totals.values())
        assert totals == row['phase_ns'] and totals['unattributed'] >= 0
        read, = [s for s in spans if s['phase'] == 'read_receipt']
        lookup, = [s for s in spans if s['phase'] == 'lookup_receipt']
        assert read['failed'] and not lookup['failed']
        assert row['post_loss_ns'] == lookup['offset_ns'] + lookup['elapsed_ns'] - read['offset_ns'] - read['elapsed_ns'] > 0
        assert row['frames'][0]['offset_ns'] <= read['offset_ns'] < row['frames'][1]['offset_ns'] <= lookup['offset_ns']
        blocks[block][mode] = row
    assert set(blocks) == {0, 1, 2, 3} and all(set(rows) == set(modes) for rows in blocks.values())
    for mode in modes:
        group = [blocks[block][mode] for block in (1, 2, 3)]
        assert data['summary'][mode] == dict(samples=3, **{
            key + '_median_ns': statistics.median(r[key + '_ns'] for r in group)
            for key in ('total', 'post_loss', 'native_read', 'replacement_ready_vs_drop')})
    for a, b in (('reuse-cold', 'fresh-cold'), ('reuse-warm', 'fresh-warm'),
                 ('fresh-warm', 'fresh-cold'), ('reuse-warm', 'reuse-cold')):
        key = (a + '_minus_' + b).replace('-', '_')
        assert data['paired_total_delta_ns'][key] == [
            blocks[block][a]['total_ns'] - blocks[block][b]['total_ns'] for block in (1, 2, 3)]
    assert len(data['previous_evidence_sha256']) == 73 and len(data['previous_figures_sha256']) == 102
    for group in ('previous_evidence_sha256', 'previous_figures_sha256'):
        for name, digest in data[group].items():
            assert sha(ROOT / name) == digest
    return len(modes) * 5 + 4


def cpp_mode_summary(rows):
    out=[]
    for case,mode in sorted({(r['case'],r['mode']) for r in rows}):
        group=[r for r in rows if (r['case'],r['mode'],r['phase'])==(case,mode,'evaluation')]
        item=dict(case=case,mode=mode,n=len(group))
        keys=sorted(set.intersection(*(set(r) for r in group)))
        for k in keys:
            if k.endswith(('_ms','_bytes')) or k in ['pcm_files','pch_files','files','entries','eof_polls']:
                values=[r[k] for r in group];item[k]=dict(median=statistics.median(values),min=min(values),max=max(values))
        out.append(item)
    return out


def cpp_pair_rows(rows):
    groups=collections.defaultdict(dict)
    for r in rows:
        if r['phase']=='evaluation':
            key=(r['case'],r['rep']);assert r['mode'] not in groups[key];groups[key][r['mode']]=r
    out=[];cli=rows[0]['kind']=='cpp_cli'
    comparisons=[('isolation_overhead','off','on')]
    if cli:comparisons += [('group_saving','grouped_on','on'),('pch_saving','pch_on','on'),('pch_off_saving','pch_off','off'),('pch_isolation_overhead','pch_off','pch_on')]
    for (case,rep),g in sorted(groups.items()):
        for label,a,b in comparisons:
            if a not in g or b not in g:continue
            item=dict(case=case,rep=rep,comparison=label)
            for key in sorted(g[a].keys()&g[b].keys()):
                if key.endswith('_ms'):item[key[:-3]+'_delta_ms']=g[b][key]-g[a][key]
            out.append(item)
    return out


def cpp_pair_summary(rows):
    out=[]
    for case,comparison in sorted({(r['case'],r['comparison']) for r in rows}):
        group=[r for r in rows if (r['case'],r['comparison'])==(case,comparison)]
        item=dict(case=case,comparison=comparison,n=len(group),positive=sum(r['wall_delta_ms']>0 for r in group))
        for k in sorted(set.intersection(*(set(r) for r in group))):
            if k.endswith('_ms'):
                values=[r[k] for r in group];item[k]=dict(median=statistics.median(values),min=min(values),max=max(values))
        out.append(item)
    return out


def cpp_flat_summary(rows):
    return [dict(**{k:v for k,v in r.items() if not isinstance(v,dict)},metric=k,unit='ms' if k.endswith('_ms') else 'file_bytes' if k.endswith('_bytes') else 'count',median=v['median'],min=v['min'],max=v['max']) for r in rows for k,v in r.items() if isinstance(v,dict)]


def cc_mode_summary(rows):
    result=[]
    for case,mode in sorted({(r['case'],r['mode']) for r in rows}):
        g=[r for r in rows if (r['case'],r['mode'],r['phase'])==(case,mode,'evaluation')]
        item=dict(case=case,mode=mode,n=len(g))
        keys=['wall_ms','prepare_ms','cleanup_ms','spawn_ms','phase_first_ms','phase_second_ms','outside_phase_ms'] if rows[0]['kind']=='cc_diagnostic' else ['wall_ms','inner_ms','outside_inner_ms']
        for field in keys:
            values=[r[field] for r in g if field in r]
            if values:item[field]=dict(median=statistics.median(values),min=min(values),max=max(values))
        result.append(item)
    return result


def cc_pair_rows(rows):
    groups=collections.defaultdict(dict)
    for r in rows:
        if r['phase']=='evaluation':
            key=(r['case'],r['rep']);assert r['mode'] not in groups[key];groups[key][r['mode']]=r
    result=[];cli=rows[0]['kind']=='cc_cli'
    for (case,rep),g in sorted(groups.items()):
        comparisons=[('isolation_overhead','off','on')]
        if cli:comparisons += [('binding_saving','pinned_on','on'),('bound_isolation_overhead','pinned_off','pinned_on'),('binding_off_saving','pinned_off','off')]
        else:comparisons += [('nolog_overhead','on','quiet')]
        for label,a,b in comparisons:
            if a not in g or b not in g:continue
            field='inner_ms' if cli else 'phase_first_ms'
            wall=g[b]['wall_ms']-g[a]['wall_ms'];inner=g[b][field]-g[a][field]
            result.append(dict(case=case,rep=rep,comparison=label,wall_delta_ms=wall,inner_delta_ms=inner,outside_delta_ms=wall-inner))
    return result


def cc_pair_summary(pairs):
    result=[]
    for case,comparison in sorted({(r['case'],r['comparison']) for r in pairs}):
        g=[r for r in pairs if (r['case'],r['comparison'])==(case,comparison)]
        item=dict(case=case,comparison=comparison,n=len(g),positive=sum(r['wall_delta_ms']>0 for r in g))
        for field in ['wall_delta_ms','inner_delta_ms','outside_delta_ms']:
            values=[r[field] for r in g];item[field]=dict(median=statistics.median(values),min=min(values),max=max(values))
        result.append(item)
    return result


def cc_flat_summary(summary,paired=False):
    return [dict(**{k:v for k,v in item.items() if not isinstance(v,dict)},metric=field,median_ms=value['median'],min_ms=value['min'],max_ms=value['max']) for item in summary for field,value in item.items() if isinstance(value,dict)]


def sandbox_pair_rows(rows):
    groups=collections.defaultdict(dict)
    for r in rows:
        if r['phase']=='evaluation':
            key=(r['kind'],r['case'],r['files'],r['rep'])
            assert r['mode'] not in groups[key]
            groups[key][r['mode']]=r
    pairs=[]
    for (kind,case,files,rep),g in sorted(groups.items()):
        assert set(g)=={'off','on'}
        row=dict(kind=kind,case=case,files=files,rep=rep)
        for key in ['wall_ms','inner_ms','prepare_ms','cleanup_ms','spawn_ms']:
            if key in g['on']:row[key+'_overhead']=g['on'][key]-g['off'][key]
        row['outside_inner_ms_overhead']=row['wall_ms_overhead']-row['inner_ms_overhead']
        pairs.append(row)
    return pairs


def sandbox_summary(rows):
    out=[];pairs=sandbox_pair_rows(rows)
    for key in sorted({(r['kind'],r['case'],r['files']) for r in rows}):
        g=[r for r in pairs if (r['kind'],r['case'],r['files'])==key]
        r=dict(zip(['kind','case','files'],key));r.update(pairs=len(g),on_slower=sum(v['wall_ms_overhead']>0 for v in g))
        for field in g[0]:
            if field.endswith('_overhead'):
                values=[v[field] for v in g];r[field]=dict(median=statistics.median(values),min=min(values),max=max(values))
        for mode in ['off','on']:
            v=[x['wall_ms'] for x in rows if x['phase']=='evaluation' and (x['kind'],x['case'],x['files'],x['mode'])==(*key,mode)]
            r[mode+'_wall_median_ms']=statistics.median(v)
        out.append(r)
    return out


def data_products(evidence):
    catalog, raw, metrics = [], [], []
    for eid, stem, title, level, expected, directory in SPECS:
        date = evidence_date(eid)
        relative = f'docs/evidence/{stem}-{date}.json'
        rows = evidence[eid].get('rows', [])
        catalog.append({'id': eid, 'title': title, 'evidence_level': level, 'file': relative,
                        'sha256': sha(ROOT/relative), 'raw_records': len(rows),
                        'metal_auxiliary_records':len(evidence[eid].get('metal_commands',[])),
                        'record_kinds': dict(collections.Counter(r.get('kind', 'timing') for r in rows)),
                        'official_run': 'build/'+directory if directory else None,
                        'scope': evidence[eid].get('scope'),
                        'limits': evidence[eid].get('limits', []),
                        'historical_source_hashes_describe_the_measured_revision': True})
        if eid=='E55':catalog[-1].update(later_identified_confound='E56 found implicit deployment target26.0 outside versus10.4 inside. Compiler/SDK hashes and outputs alone did not prove equal target semantics; retain historical values, use fixed-target E56/E57 for new comparisons.')
        if eid=='E52':catalog[-1].update(superseded_by='E53',post_acceptance_gap='Parent startup environment remained visible via KERN_PROCARGS2; corrected with verified host protection in E53')
        groups = collections.defaultdict(list)
        for i, record in enumerate(rows):
            raw.append({'experiment': eid, 'source': relative, 'record_index': i, 'record': record})
            row = dict(record)
            row.setdefault('kind', 'timing')
            if eid in ('E59','E61'):
                if row['kind']!='timing':continue
                for field in ['wall_ns','user_ns','system_ns']:
                    if field in row:row[field.replace('_ns','_us')]=row[field]/row['iterations']/1000
            if eid=='E65':
                for field in ['off_ns','on_ns','delta_ns']:row[field.replace('_ns','_us')]=row[field]/row['iterations']/1000
            if eid in ('E66','E67'):
                for field in ['wall_ns','thread_cpu_ns']:row[field.replace('_ns','_us')]=row[field]/row['iterations']/1000
            if eid in ('E62','E63'):dimensions_cloud={k:row[k] for k in ['case','mode','round','warmup','prompt','encoding'] if k in row}
            if row['kind'] in ('metadata', 'device', 'correctness', 'closed', 'unit'):
                continue
            if row['kind'] == 'memory':
                row['heap_extra_bytes'] = max(0, row['sampled_heap_peak']-row['heap_before'])
            dimensions = {k: row[k] for k in DIMS if k in row}
            if eid=='E126':
                dimensions.update(warmup=row['block'] < 0, followup=row['session'] > 0)
                row={k:row[k] for k in ('first_ms','task_ms','bytes','imports','transfers','cached')}
            if eid=='E125':
                row={f"{run}_{mode}_task_ms":row[run][mode]['task_ms']
                     for run in ('stock','probe') for mode in ('known','stream')}
            if eid=='E124':
                row={f"{run}_{mode}_task_ms":row[run][mode]['task_ms']
                     for run in ('e123','stock_1','probe','stock_2') for mode in ('known','stream')}
            if eid=='E123':
                from impact_band_report import token_band
                dimensions.update(width=row['width'],band=token_band(row['windows_tokens']))
                row={f"{mode}_{k}":row[mode][k] for mode in ('wait-all','known','stream') for k in ('first_ms','task_ms')}
            if eid=='E122':
                dimensions.update(width=row['width'])
                row={f"{mode}_{k}":row[mode][k] for mode in ('adaptive','wait_all') for k in ('first_ms','task_ms')}
            if eid=='E121' and 'case' in row:
                dimensions['case']=row['case']
            if eid in ('E119','E120'):
                if eid=='E120':
                    dimensions['condition']=row['condition']
                dimensions.update(width=row['width'],case=row['case'],block=row['block'])
                row={k:row[k] for k in ('first_ms','task_ms','pre_end_evaluated','reused','extra_evaluations')}
            if eid=='E118':
                from bonsai_length_report import band
                dimensions.update(mode=row['mode'],band=band(row['source_tokens']),warmup=row['warmup'])
                row={k:row[k] for k in ('first_ms','task_ms','source_tokens','pre_end_cached','reused','final_evaluated')}
            if eid=='E116':
                dimensions.update(mode=row['mode'],role=row['role'],block=row['block'],pair=row['pair'],warmup=row['warmup'])
                row={k:row[k] for k in ('task_ms','evaluated','reused','peer_evicted','prefill_evaluated')}
            if eid in ('E114','E115'):
                dimensions.update(mode=row['mode'],block=row['block'],provider_tokens=row['provider_tokens'])
                row={'task_ms':row['task_ms']}
            if eid=='E113':
                dimensions.update(mode=row['mode'],block=row['block'],warmup=row['warmup'],provider_tokens=row['provider_tokens'])
                row={k:row[k] for k in ('first_ms','task_ms','reused','evaluated')}
            if eid=='E112':
                dimensions.update(mode=row['mode'],trace=row['trace'],block=row['block'],warmup=row['warmup'],provider_tokens=row['provider_tokens'])
                row={**{k:row[k] for k in ('first_ms','after_end_ms','task_ms','evaluated','reused','early')},**row.get('parts_ms',{})}
            if eid=='E111':
                dimensions.update(mode=row['mode'],band=row['band'],block=row['block'],warmup=row['warmup'])
                row={k:row[k] for k in ('provider_tokens','first_ms','task_ms','reused','evaluated','max_replay_jitter_ms')}
            if eid=='E110':
                dimensions.update(mode=row['mode'],pair=row['pair'],warmup=row['warmup'])
                row={k:row[k] for k in ('first_ms','after_end_ms','task_ms','early','reused','evaluated')}
            if eid=='E109':
                dimensions.update(case=row['case'],arm=row['arm'],model=row['model'])
                row=dict(passed=int(row['assessment']['passed']),completion_tokens=row['tokens'])
            if eid in ('E107','E108','E117'):
                dimensions.update(mode=row['mode'],warmup=row['warmup'])
                row={k:row[k] for k in ('first_ms','after_end_ms','task_ms','early','reused')}
            if eid=='E106':
                dimensions.update(mode=row['mode'],warmup=row['warmup'])
                row=dict(task_ms=row['task_ms'],sync_ms=row['sync_ms'])
            if eid=='E105':
                dimensions.update(mode=row['mode'],kind=row['kind'],warmup=row['warmup'])
                row=dict(task_ms=row['task_ms'])
            if eid=='E104':
                dimensions.update(mode=row['mode'],phase=row['phase'])
                row=dict(task_ms=row['task_ms'])
            if eid=='E99':
                dimensions['host_kv_mib']=row['host_kv_mib']
                row={k:v for k,v in row.items() if k not in ('host_kv_mib','run','block')}
            if eid in ('E100','E101'):
                dimensions['slots']=row['slots']
                row={k:v for k,v in row.items() if k not in ('slots','run','host_kv_mib')}
            if eid in ('E89','E90','E93','E94','E95','E96','E97','E102','E103'): dimensions.update(case=row['case'], arm=row['arm'])
            if eid in ('E85', 'E86', 'E87', 'E88', 'E91', 'E92'): dimensions['case'] = row['case']
            if eid in ('E62','E63'):dimensions.update(dimensions_cloud)
            if eid in ('E52','E53'):dimensions.update(case=row['case'],files=row['files'])
            if eid in ('E54','E55','E56','E57'):dimensions.update(case=row['case'])
            if eid=='E65':dimensions.update(case=row['case'],steps=row['steps'],warmup=row['warmup'])
            if eid=='E66':dimensions.update(**{k:row[k] for k in ['case','backend_name','layout','lifecycle','warmup']})
            if eid=='E67':dimensions.update(case=row['case'],warmup=row['warmup'])
            if eid in ('E68','E69'):dimensions.update(case=row['case'],arm=row['arm'],run=row['run'],warmup=row['warmup'])
            if eid=='E70':dimensions.update(case=row['case'],run=row['run'],warmup=row['warmup'])
            if eid=='E71':
                dimensions.update(offered=row['offered'])
                if row['kind'] == 'task':
                    if row['status'] != 0: continue
                    row.update({k[:-3]+'_ms': row[k] / 1e6 for k in ('latency_ns', 'first_token_ns', 'resume_token_ns')})
            if eid=='E72':
                dimensions.update(warmup=row['warmup'])
                row = {'kind': 'timing', 'mode': row['mode'], 'elapsed_ms': row['elapsed_ns'] / 1e6}
            if eid=='E73':
                dimensions.update(warmup=row['warmup'])
                phase_metrics = {key + '_ms': value / 1e6 for key, value in row['phase_ns'].items()}
                row = dict(kind='timing', mode=row['mode'], **phase_metrics, **{
                    key[:-3] + '_ms': row[key] / 1e6 for key in
                    ('total_ns', 'post_loss_ns', 'native_read_ns', 'replacement_ready_vs_drop_ns')})
            if eid == 'E74':
                dimensions.update(profile=row['profile'], warmup=row['warmup'], primary=row['primary'])
                row = dict(kind='timing', mode=row['mode'], first_token_ms=row['first_token_ns'] / 1e6,
                           discarded_tokens=row['discarded_tokens'], evaluated_tokens=row['evaluated_tokens'])
            if eid == 'E75':
                dimensions.update(profile=row['profile'], warmup=row['warmup'])
                row = dict(kind='timing', mode=row['mode'], first_token_ms=row['first_token_ns'] / 1e6,
                           **{field: row[field] for field in
                              ('discarded_tokens', 'replayed_tokens', 'evaluated_tokens')})
            if eid in ('E76', 'E77'):
                dimensions.update(profile=row['profile'], warmup=row['warmup'])
                if eid == 'E77':
                    dimensions.update(backend=row['backend'])
                row = dict(kind='timing', mode=row['mode'], first_token_ms=row['first_token_ns'] / 1e6,
                           wire_bytes=row['wire_bytes'], **{key: row['commit'][key] for key in
                                                          ('reused', 'discarded', 'replayed', 'evaluated')})
            if eid in ('E78', 'E79'):
                dimensions.update(profile=row['profile'], warmup=row['warmup'])
                row = dict(kind='timing', mode=row['mode'], reused_tokens=row['commit']['reused'],
                           **{key[:-3] + '_ms': row[key] / 1e6 for key in
                              ('first_token_ns', 'after_end_ns', 'review_done_ns', 'source_duration_ns')})
            if eid == 'E80':
                dimensions.update(profile=row['profile'], transport=row['transport'],
                                  policy=row['policy'], warmup=row['case'] == 0)
                row = dict(reused_tokens=row['commit']['reused'], wasted_tokens=row['wasted'],
                           sse_bytes=row['sse_bytes'], **{key[:-3] + '_ms': row[key] / 1e6
                                                        for key in PIPELINE_TIMES})
            if eid in ('E81','E82'):
                dimensions.update(transport=row['transport'], policy=row['policy'], trace=row['trace'],
                                  warmup=row['case'] == 0)
                if eid == 'E82':
                    dimensions['threads'] = row['threads']
                row = dict(complete_ms=row['complete_ns']/1e6, tail_ms=token_tail.observer_tail(row)/1e6)
            if eid=='E57':dimensions['units']=row['units']
            if eid in ('E59','E61'):dimensions.update(case=row['case'],file_bytes=row['file_bytes'],variant=row.get('variant','probe'),warmup=row['warmup'])
            groups[json.dumps(dimensions, sort_keys=True)].append(row)
        for dimensions, group in sorted(groups.items()):
            dimensions = json.loads(dimensions)
            common = set.intersection(*(set(r) for r in group))
            for key in sorted(common-set(DIMS)-({'case','files','units','file_bytes','block','order','round','iterations','backend','checksum','run'} if eid in ('E52','E53','E54','E55','E56','E57','E59','E61','E62','E63','E65','E66','E67','E68','E69','E70') else set())-{'rep','task','seq'}):
                values = [r[key] for r in group]
                if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in values):
                    continue
                if key.endswith('_ns') or key in ('epoch','estimate_key'):
                    continue  # Absolute monotonic timestamps remain in raw records only.
                unit = (('bytes/s' if group[0].get('mode')=='copy_chain' else 'FLOP/s') if key=='effective_rate' else
                        'FLOP/s' if key.endswith('flops_s') else 'bytes/s' if key.endswith('bytes_s') else
                        'FLOP' if key in ('flops','dominant_flops') else
                        'ms' if key.endswith('_ms') else 'us' if key.endswith('_us') else
                        'bytes' if ('bytes' in key or key in ('heap_before','heap_after','sampled_heap_peak',
                                                          'rss_before','rss_after','payload_capacity','resident_before_clear','resident_after_clear')) else
                        'tokens' if 'tokens' in key or key in ('stored','logical','tokenized','evaluated') else
                        'count' if key.endswith('calls') or key in ('loops','checksum','branches','pending_peak','backpressure') else
                        'scalar')
                metrics.append({'experiment': eid, 'dimensions': json.dumps(dimensions, sort_keys=True, separators=(',', ':')),
                                'metric': key, 'unit': unit, 'n': len(values),
                                'median': statistics.median(values), 'min': min(values), 'max': max(values), 'source': relative})
    return catalog, raw, metrics


def validation_rows(evidence):
    rows = []
    def add(category, case, result, source, detail):
        rows.append(dict(category=category, case=case, result=result, evidence=source, detail=detail))
    maintenance = json.loads((ROOT/'docs/maintenance-state.json').read_text())
    assert maintenance['reminder_mode'] == 'on_read' and maintenance['remind_after_days'] == 10
    assert not maintenance['blocking'] and not maintenance['scheduled_job']
    docs = maintenance['validation']
    tool_catalog = json.loads((ROOT/'docs/tools-catalog.json').read_text())
    assert docs['passed'] and docs['checked_on'] == maintenance['last_reviewed']
    assert docs['tools'] == len(tool_catalog['tools']) and docs['profiles'] == len(tool_catalog['profiles'])
    assert docs['document_tests'] > 0 and docs['model_requests'] == 0 and not docs['runtime_changed']
    add('functional', 'D-TOOLS:handbook_catalog', 'PASS', 'docs/maintenance-state.json:validation',
        f"{docs['tools']} tools, {docs['profiles']} actual /tools profiles, {docs['document_tests']} document tests; "
        f"reviewed {docs['checked_on']}; no model requests or runtime/performance change")
    add('maintenance', 'read_time_reminder', 'CONFIGURED', 'docs/maintenance-state.json',
        'Read-time reminder only when review age exceeds10 days; no scheduled job; checks never advance review date')
    # Functional supplements are separate from numbered performance experiments.
    handoff_path = 'docs/validation/kv-handoff-20261130.json'
    handoff = json.loads((ROOT / handoff_path).read_text())
    for run in handoff['runs']:
        count = run['identity']['count']
        passed = (run['matches'] and run['warm']['cached'] == count and run['cold']['cached'] == 0
                  and run['warm']['ids'] == run['cold']['ids'] and len(run['warm']['ids']) > 0)
        add('functional', f"same_model_kv_{run['source_device']}_{count}", 'PASS' if passed else 'FAIL',
            handoff_path, f"{count} prefix tokens, {run['bytes']} state bytes, receiver cold oracle")
    ownership_path = 'docs/validation/file-ownership-20261128.json'
    ownership = json.loads((ROOT / ownership_path).read_text())
    scan = ownership['build_inventory']
    assert scan['total_bytes'] == sum(scan['allocated_bytes'].values())
    assert scan['total_bytes'] == scan['du_kib'] * 1024 and scan['issues'] == []
    assert scan['allocated_bytes']['active'] > 0 and not scan['allocated_bytes']['reclaimable']
    for check in ownership['verified']:
        add('functional', 'D-FILES:' + check, 'PASS', ownership_path, ownership['verified'][check])
    cleanup_path = 'docs/validation/file-manifest-cleanup-20261128.json'
    cleanup = json.loads((ROOT / cleanup_path).read_text())
    disk = cleanup['disk']
    assert disk['build_before_bytes'] - disk['build_after_bytes'] == disk['unlinked_allocated_bytes']
    assert disk['build_after_bytes'] == disk['independent_du_kib'] * 1024
    assert cleanup['files']['removed'] == 10706 and cleanup['files']['excluded_conditional'] == 4385
    add('functional', 'D-FILES:persistent_manifest', 'PASS', cleanup_path,
        'Independent host processes read the stored file list and receipts; interrupted intents are not replayed.')
    add('functional', 'D-FILES:reviewed_cleanup', 'PASS', cleanup_path,
        '31 recovery archives, preserved directories and noncandidate entries verified after per-file cleanup.')
    mpi_review_path = 'docs/validation/mpi-depfiles-dry-run-20261128.json'
    mpi_review = json.loads((ROOT / mpi_review_path).read_text())
    dry = mpi_review['dry_run']
    assert dry['eligible'] + dry['held'] == dry['identities_and_fingerprints_rechecked'] == 4385
    assert dry['eligible'] == mpi_review['depfiles']['incremental_recreates_exact']
    assert dry['old_tree_before_bytes'] == dry['old_tree_after_bytes'] and dry['files_removed'] == 0
    assert mpi_review['mpi']['actual_new_library_ranks'] == 3
    assert all(mpi_review['mpi']['baseline']['checks'].values())
    for variant, passes in [('normal', 12), ('san', 4)]:
        fault = mpi_review['mpi']['ulfm'][f'ulfm/{variant}-fault']
        assert fault['passes'] == passes and fault['disabled_rejected'] and fault['all_at_epoch_two']
    add('functional', 'D-DIST:mpi_rebuilt_install', 'PASS', mpi_review_path,
        'Three local ranks loaded the independently built MPI library. All 12 normal and 4 sanitized ULFM cases passed.')
    add('functional', 'D-FILES:mpi_dependency_dry_run', 'PASS', mpi_review_path,
        f"{dry['eligible']} individually recoverable files. The review retained {dry['held']} incremental dependency files.")
    mpi_cleanup_path = 'docs/validation/mpi-placeholder-cleanup-20261128.json'
    mpi_cleanup = json.loads((ROOT / mpi_cleanup_path).read_text())
    applied, rebuilt = mpi_cleanup['cleanup'], mpi_cleanup['rebuild_review']
    assert applied['removed'] == dry['eligible'] and applied['held_dependencies_verified'] == dry['held']
    assert applied['old_tree_before_bytes'] - applied['old_tree_after_bytes'] == dry['eligible_allocated_bytes'] == applied['removed_allocated_bytes']
    assert rebuilt['allocation_bytes'] == rebuilt['currently_protected_bytes'] == sum(v['bytes'] for v in rebuilt['totals'].values())
    assert rebuilt['removed_files'] == 0 and applied['skipped'] == applied['unresolved'] == 0
    for group, counts in rebuilt['sources_verified_per_file'].items():
        assert sum(counts.values()) == rebuilt['totals'][group]['entries']
    add('functional', 'D-FILES:mpi_placeholder_cleanup', 'PASS', mpi_cleanup_path,
        '2,016 file receipts reopened. The rebuilt MPI workspace has a separate read-only recovery proposal.')
    priority_path = 'docs/validation/mpi-priority-cleanup-20261128.json'
    priority = json.loads((ROOT / priority_path).read_text())
    done, preserved = priority['cleanup'], priority['preserved']
    assert done['files'] == rebuilt['totals']['proposed']['entries']
    assert done['removed_bytes'] == rebuilt['totals']['proposed']['bytes'] == done['tree_before_bytes'] - done['tree_after_bytes']
    assert done['tree_after_bytes'] == done['tree_retained_bytes'] and preserved['root_keep_journal_same']
    assert preserved['conditional_bytes'] == rebuilt['totals']['retire_source']['bytes']
    assert preserved['unproven_bytes'] == rebuilt['totals']['unproven']['bytes']
    assert done['skipped'] == done['unresolved'] == 0
    add('functional', 'D-FILES:mpi_priority_cleanup', 'PASS', priority_path,
        'Reopened each priority-file receipt and checked the remaining tree against its original file identities and hashes.')
    delivery_path = 'docs/validation/worker-operation-receipts-20261128.json'
    delivery = json.loads((ROOT / delivery_path).read_text())
    cases = delivery['cases']
    confirmed = cases['restarted_controller_and_worker']
    lost = cases['committed_reply_lost']
    gap = cases['published_before_final_commit']
    assert delivery['kind'] == 'functional' and delivery['platform'] == 'Darwin arm64'
    assert confirmed['id_and_path_match'] and confirmed['file_identity_checked'] and confirmed['retention'] == 'keep'
    assert lost['create_frames_from_original_controller'] == 1 and lost['recovered'] == 'confirmed'
    assert lost['worker_also_deduplicated'] and not lost['recreated_after_move']
    assert gap['file_was_published'] and gap['worker_receipt'] == 'unknown' and not gap['recreated_after_move']
    assert all(cases['scope_and_id_conflicts'].values()) and cases['path_history_pages']['page_sizes'] == [32, 1]
    for case in cases:
        add('functional', 'D-DIST:deliverable:' + case, 'PASS', delivery_path + ':cases.' + case,
            'Independent controller and worker processes on Mac loopback mTLS; real create and persistent receipts.')
    lan_delivery_path = 'docs/validation/worker-operation-lan-20261128.json'
    lan_delivery = json.loads((ROOT / lan_delivery_path).read_text())
    forward, returned = lan_delivery['forward'], lan_delivery['returned']
    assert forward['status'] == returned['status'] == 'confirmed'
    assert forward['lookup_by_id_and_path'] and forward['file_identity_matches']
    assert forward['return_dispatches_for_id'] == 1 and returned['independent_client_certificate']
    assert returned['requested_task_matches'] and returned['parent_operation_matches'] and returned['file_identity_and_hash_match']
    add('functional', 'D-DIST:deliverable:mac_wsl2_lan_round_trip', 'PASS', lan_delivery_path,
        'Two physical hosts committed separate file deliveries. Windows WSL2 initiated the return over direct LAN mTLS.')
    node_path = 'docs/validation/bonsai-node-window-20261128.json'
    node = json.loads((ROOT / node_path).read_text())
    assert [a['tool'] for a in node['actions']] == ['fs.list','fs.read','llm.local']
    assert node['source_receipts'] == 2 and node['analysis_receipts'] == 1
    assert all(node['verified'].values()) and node['primary_model_calls'] == 4
    add('functional','D-DIST:node_window_snapshot_and_receipts','PASS',node_path,
        'Windows source and Mac delivery matched. Restarted TUI queried both nodes by original task.')
    add('model_capability','D-TUI:bonsai_node_window','PASS',node_path,
        'One unprompted filename choice from two candidates; the Mac Native analysis correctly identified an eight-box shortfall.')
    disconnect_path = 'docs/validation/bonsai-node-disconnect-20261128.json'
    cuts = json.loads((ROOT / disconnect_path).read_text())['cases']
    assert [case['fault'] for case in cuts] == ['read', 'analysis']
    assert cuts[0]['source_saw_eof'] and cuts[1]['source_sha256'] == cuts[1]['mac_delivery_sha256']
    assert cuts[1]['uncommitted_native_reply']['bytes'] > 0
    assert [op['before'] for case in cuts for op in case['operations']] == ['unknown', 'confirmed', 'unknown']
    assert [op['after'] for case in cuts for op in case['operations']] == ['confirmed', 'confirmed', 'unknown']
    for case in cuts:
        n = int(case['fault'] == 'analysis')
        assert case['before_lookup_counts'] == case['after_lookup_counts'] == dict(
            windows_lists=1, windows_reads=1, snapshot_fetches=n, mac_native_requests=n, mac_native_replies=n)
        assert case['post_restart_lookup_count_per_id'] == 2 and case['post_restart_windows_requests'] == ['id', 'id']
        assert case['ordinary_launcher_lookup']['primary_model_trace_bytes'] == 0
    add('functional', 'D-DIST:node_window_two_host_disconnect', 'PASS', disconnect_path,
        'Original-ID lookup recovered the Windows read and kept the uncommitted Mac inference unknown. No repeat executions observed.')
    link_path = 'docs/validation/bonsai-node-link-only-20261128.json'
    link = json.loads((ROOT / link_path).read_text())['result']
    assert link['both_routes_closed'] and link['same_tui_and_native_alive']
    assert link['read_op'] == link['parent_op'] and link['analysis_reply_bytes'] > 0
    assert link['offline_status'] == dict(read='confirmed', peer_lookup='unavailable', analysis='confirmed')
    assert link['online_status'] == dict(read='confirmed', analysis='confirmed')
    assert link['primary_round_rc'] == [0, 0, 0, 8] and link['task_final_bytes'] == 0
    assert link['online_queries_per_id'] == 2 and link['windows_queries_after_cut'] == ['id', 'id']
    assert link['primary_trace_unchanged_during_lookups']
    assert link['before_lookup_counts'] == link['after_lookup_counts'] == dict(
        windows_lists=1, windows_reads=1, snapshot_fetches=1, mac_native_requests=1, mac_native_replies=1)
    add('functional', 'D-DIST:node_window_link_only', 'PASS', link_path,
        'Mac committed the analysis offline. Remote final synthesis failed. Same-window reconciliation did not repeat execution.')
    final_path = 'docs/validation/bonsai-node-final-20261128.json'
    completed, lost = json.loads((ROOT / final_path).read_text())['cases']
    assert completed['summary_status']=='confirmed' and completed['window_displayed_answer'] and completed['final_answer']
    assert lost['summary_status']=='unknown' and not lost['window_displayed_answer'] and lost['final_answer'] is None
    for case in (completed,lost):
        assert case['summary_parent_analysis']==case['analysis_op'] and case['initial_final_dispatch']=='not_sent'
        assert case['windows_final_requests']==case['windows_final_replies_observed']==1
        assert case['restarted_receipt_matches'] and case['primary_tool_round_rc']==[0,0,0]
        assert case['before_lookup_counts']==case['after_lookup_counts']==dict(
            windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
    add('functional','D-DIST:resume_confirmed_analysis_final','PASS',final_path,
        'Bonsai returned one final sentence after reconnect. A separate lost reply stayed unknown across reopen without redispatch.')
    peer_path = 'docs/validation/bonsai-windows-summary-20261128.json'
    committed, pending = json.loads((ROOT/peer_path).read_text())['cases']
    assert committed['confirmed_answer'] and not pending['confirmed_answer']
    for case, status in [(committed,'confirmed'),(pending,'unknown')]:
        assert case['mac_status_at_cut']=='unknown'
        assert case['windows_status_at_cut']==case['mac_status_after']==case['release_original_id_only_query']==status
        assert case['windows_summary_runs']==case['windows_model_requests']==case['windows_model_replies']==1
        assert case['original_id_queries_during_fault_test']>=1 and case['original_window_and_reopened_receipt_agree']
        assert case['counts_before_lookup']==case['counts_after_reopen']==dict(
            windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
    add('functional','D-DIST:windows_summary_receipt','PASS',peer_path,
        'Original-ID lookup recovered the committed Windows answer. A pre-commit loss stayed unknown on both hosts.')
    online_path = 'docs/validation/bonsai-online-summary-20261128.json'
    online = json.loads((ROOT/online_path).read_bytes())
    assert online['analysis_online'] and online['all_window_routes_cut_after_commit']
    assert online['states_at_cut']=={'mac':'unknown','windows':'confirmed'} and online['mac_after']=='confirmed'
    assert online['before_cut_counts']==online['after_recovery_counts']==dict(
        windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
    assert online['primary_selection_calls']==3 and online['windows_model_requests']==online['windows_model_replies']==1
    assert online['same_window_history_matches'] and online['original_id_queries_at_windows']==1
    events=online['windows_events']
    assert [e['event'] for e in events]==['request','model_request','model_reply','before_output','request']
    assert events[0]['action']=='run' and events[-1]['action']=='id' and all(e['op']==online['summary_op'] for e in events)
    assert events[1]['analysis_sha256']==online['analysis_sha256'] and events[3]['status']=='confirmed'
    answer_hash=hashlib.sha256(online['original_window_answer'].encode()).hexdigest()
    assert events[2]['answer_sha256']==events[3]['answer_sha256']==online['windows_committed_answer_sha256']==online['mac_answer_sha256']==answer_hash
    add('functional','D-DIST:online_windows_summary','PASS',online_path,
        'Online analysis and one Windows final generation. The original window recovered the answer with one ID lookup.')
    precommit_ops=set()
    for stem in ('online-precommit','auto-reconnect-both-unknown','persist-peer-unknown'):
        precommit_path=f'docs/validation/bonsai-{stem}-20261128.json'
        precommit=json.loads((ROOT/precommit_path).read_bytes())
        op=precommit['summary_op']
        assert precommit['analysis_online'] and precommit['final_answer'] is None
        assert op!=online['summary_op'] and op not in precommit_ops and precommit['question']==online['question']
        precommit_ops.add(op)
        assert precommit['worker_exit']['code']!=0 and precommit['worker_exit']['stdout_bytes']==0
        assert precommit['worker_exit']['mac_status']=='unknown' and precommit['worker_exit']['op']==op
        events=precommit['windows_events']
        assert all(e['op']==op for e in events)
        assert [e['event'] for e in events]==['request','model_request','model_reply','precommit_exit']+['request','lookup_reply']*2
        assert [e['action'] for e in events if e['event']=='request']==['run','id','id']
        assert all(e['status']=='unknown' and e['has_answer'] is False for e in (events[3],events[5],events[7]))
        if stem=='online-precommit':
            assert precommit['restarted_primary_trace_bytes']==0
            stages={'original_window_automatic_lookup':1,'restarted_window_explicit_lookup':2}
            row_id='D-DIST:online_windows_precommit'
            detail='After the Windows worker exited before commit, the original and restarted TUI queried the same ID. Both ledgers remained unknown.'
        else:
            assert precommit['case']=='auto-reconnect-both-unknown' and precommit['window']=='win-27b'
            assert events[2]['answer_bytes']>0 and len(events[2]['answer_sha256'])==64
            assert events[1]['analysis_sha256']==precommit['analysis_sha256']
            r=precommit['recovery']
            assert r['direct_tcp_denial_errno'] in (1,13) and r['offline_mac_status']=='unknown'
            assert r['offline_windows_id_queries']==0 and not r['commands_before_watcher_exit']
            assert r['second_boot_online']
            assert r['history_final_entries']==[0,0] and r['generated_text_absent_from_all_transcripts']
            attempts=r['attempts']
            assert attempts[:-2] and all(e==dict(event='unavailable',action='id',op=op) for e in attempts[:-2])
            assert attempts[-2:]==[dict(event='reply',action='id',op=op,status='unknown')]*2
            assert r['recovery_processes']==[dict(event='spawn',binary='ssh',policy_only=False)]*len(attempts)
            stages={'worker_exit_before_controller_restart':0,'unknown-first-lookup':1,'second_window_stopped':2}
            first_exit=dict(event='watcher_ended',phase='unknown-first-lookup',stopped_by_shutdown=False)
            if stem=='persist-peer-unknown':
                stages.update(online_boot_before_manual_lookup=1,after_manual_lookup=2)
                assert r['automatic_windows_queries_per_boot']==[1,0] and r['explicit_id_queries']==1
                assert r['watcher_exits']==[first_exit,dict(event='no_watcher',phase='unknown-manual-lookup')]
                for stage,n in stages.items():
                    assert precommit['stages'][stage]['peer_unknown_recorded']==bool(n)
                row_id='D-DIST:persist_peer_unknown'
                detail='Mac recorded the verified unknown on reconnect. The next online boot issued zero queries until one explicit original-ID lookup. No final reply or repeated execution.'
            else:
                stages['unknown-second-lookup']=2
                assert r['windows_queries_per_boot']==[1,1] and r['explicit_id_queries']==0
                assert r['watcher_exits']==[first_exit,dict(event='watcher_ended',phase='unknown-second-lookup',stopped_by_shutdown=False)]
                row_id='D-DIST:auto_reconnect_both_unknown'
                detail='Earlier behavior: after reconnect and again on the next online boot, one original-ID lookup returned unknown. Both histories contained zero final answers.'
        assert set(precommit['stages'])==set(stages)
        for stage,n in stages.items():
            observed=precommit['stages'][stage]
            assert observed['mac']==observed['windows']=='unknown' and observed['windows_id_queries']==n
            assert observed['counts']==dict(windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
            assert observed['primary_selection_calls']==3 and observed['windows_model_requests']==observed['windows_model_replies']==1
        add('functional',row_id,'PASS',precommit_path,detail)
    late_path='docs/validation/bonsai-windows-late-commit-20261128.json'
    late=json.loads((ROOT/late_path).read_bytes())
    op=late['summary_op']
    assert op not in precommit_ops and op!=online['summary_op'] and late['question']==online['question']
    assert late['case']=='windows-late-commit' and late['window']=='win-27b'
    audit=late['windows_events']
    assert all(e['op']==op for e in audit)
    assert [e['event'] for e in audit]==['request','model_request','model_reply','commit_paused','request',
        'lookup_reply','commit_released','committed_without_delivery','request','lookup_reply']
    assert [e['action'] for e in audit if e['event']=='request']==['run','id','id']
    assert audit[3]['pid']==audit[6]['pid']==audit[7]['pid'] and audit[3]['pid']>0
    assert audit[3]['status']==audit[5]['status']=='unknown' and audit[5]['answer_sha256'] is None
    assert audit[7]['status']==audit[9]['status']=='confirmed'
    assert audit[1]['analysis_sha256']==late['analysis_sha256']
    assert audit[2]['answer_sha256']==audit[7]['answer_sha256']==audit[9]['answer_sha256']==late['answer_sha256']
    assert late['run_stdout_bytes']==late['online_auto_queries']==0
    assert late['manual_queries']==late['manual_history_entries']==late['offline_history_entries']==1
    assert late['offline_network_denial_errno'] in (1,13) and late['offline_activity']==[dict(event='start'),dict(event='end')]
    stage_counts={'worker_paused':0,'mac_observed_unknown':1,'original_worker_committed':1,
                  'online_before_manual':1,'after_manual':2,'offline_history':2}
    assert set(late['stages'])==set(stage_counts)
    for stage,n in stage_counts.items():
        seen=late['stages'][stage]
        assert seen['windows_id_queries']==n and seen['peer_unknown_recorded']==(n>0)
        assert seen['mac']==('confirmed' if n==2 else 'unknown')
        assert seen['counts']==dict(windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
        assert seen['primary_selection_calls']==3 and seen['windows_summary_requests']==seen['windows_summary_replies']==1
    add('functional','D-DIST:windows_late_commit','PASS',late_path,
        'The original Windows worker committed after Mac recorded unknown. Online startup issued zero queries, manual lookup recovered the original reply, and offline history held one entry.')
    path='docs/validation/agentctl-gateway-sse-20261129.json'
    for case in json.loads((ROOT/path).read_bytes())['cases']:
        assert case['passed'] is True
        add('functional','D-HYBRID:gateway_sse:'+case['name'],'PASS',path,case['observed'])
    path='docs/validation/gateway-tail-reclaim-20261129.json'
    for name, observed in json.loads((ROOT/path).read_bytes())['checks'].items():
        add('functional','D-HYBRID:tail_reclaim:'+name,'PASS',path,observed)
    path='docs/validation/gateway-kv-budget-20261129.json'
    for name, observed in json.loads((ROOT/path).read_bytes())['checks'].items():
        add('functional','D-HYBRID:shared_budget:'+name,'PASS',path,observed)
    path='docs/validation/gateway-concurrent-review-20261129.json'
    for name, observed in json.loads((ROOT/path).read_bytes())['checks'].items():
        add('functional','D-HYBRID:concurrent_review:'+name,'PASS',path,observed)
    path='docs/validation/gateway-resident-review-20261129.json'
    for name, observed in json.loads((ROOT/path).read_bytes())['checks'].items():
        add('functional','D-HYBRID:resident_review:'+name,'PASS',path,observed)
    path='docs/validation/gateway-review-tail-20261129.json'
    for name,observed in json.loads((ROOT/path).read_bytes())['checks'].items():
        add('functional','D-HYBRID:offline_review:'+name,'PASS',path,observed)
    path='docs/validation/gateway-live-lengths-20261129.json'
    for name, observed in json.loads((ROOT/path).read_bytes())['checks'].items():
        add('functional','D-HYBRID:gateway_lengths:'+name,'PASS',path,observed)
    content_path='docs/evidence/review-content-20261129.json'
    content=json.loads((ROOT/content_path).read_bytes())
    for row in content['rows']:
        score=row['assessment']
        assert score['passed']==all(score['facts'].values())
        assert score['answer_sha256']==hashlib.sha256(row['answer'].encode()).hexdigest()
        add('model_capability','E109:'+':'.join(row[k] for k in ('case','model','arm')),
            'PASS' if score['passed'] else 'FAIL',content_path,score['rationale'])
    live_path='docs/evidence/bonsai-live-review-20261129.json'
    live=json.loads((ROOT/live_path).read_bytes())
    ex=live['example']
    assert live['views_verified']==43 and ex['extended_ids'][:len(ex['short_ids'])]==ex['short_ids']
    assert live['e107']['ids'][:32]==live['e107']['previous_ids']
    add('functional','D-TUI:bonsai_live_review','PASS',live_path,'Live SSE over mTLS, confirmed-body replay, matching token IDs and extended-output diagnosis.')
    length_path='docs/evidence/bonsai-lan-lengths-20261129.json'
    from bonsai_length_report import summarize as summarize_bonsai_lengths
    lengths=summarize_bonsai_lengths(json.loads((ROOT/length_path).read_bytes()))
    assert sum(g['n'] for g in lengths)==79
    add('functional','D-DIST:paired_length_replay','PASS',length_path,
        'Each live body and its replay matched on provider token count, timeline digest, final prompt and all review IDs. Retained and newly evaluated tokens close the final Mac prompt.')
    lan_path='docs/evidence/lan-review-20261129.json'
    lan=json.loads((ROOT/lan_path).read_bytes())
    assert lan['faults']['partial']==dict(source='unknown',mac='unknown',received=2,commits=0)
    assert lan['faults']['lost-end']==dict(source='confirmed',mac='unknown',received=126,commits=0)
    assert lan['views_verified']==44
    add('functional','D-DIST:lan_review','PASS',lan_path,'Two authenticated channels, both journals matched, original-ID recovery and no repeat commit after body loss.')
    lease_audit='docs/validation/lan-review-lease-20261129.json'
    production=json.loads((ROOT/lease_audit).read_bytes())
    assert production['lease_seconds']==12 and production['epoch']==1 and production['admissions']==0
    assert production['actions']==['sync']+['heartbeat']*16+['id']
    assert production['mac_commits']==1 and production['summary_receipt']=='not_found'
    add('functional','D-DIST:lan_review_summary_lease','PASS',lease_audit,'Existing Windows summary lease renewed during native review. Reconciled the original ID without resending.')
    resident_path='docs/validation/resident-checkpoint-20261129.json'
    resident=json.loads((ROOT/resident_path).read_bytes())
    race,loss=resident['failover'],resident['lost_checkpoint_ack']
    assert (race['owners'],race['losers'],race['epoch'],race['admissions'])==(1,1,2,1)
    assert race['lookup_by_original_id'] and race['counts']['windows_reads']==race['counts']['mac_native_requests']==race['windows_summary_model_requests']==1
    assert loss['requests']==['sync','id'] and loss['mac_status']=='unknown' and not loss['windows_summary_requests']
    add('functional','D-DIST:resident_checkpoint','PASS',resident_path,'One winner after expiry; uncertain checkpoint queried by original ID.')
    transport_path='docs/validation/checkpoint-transport-20261128.json'
    transport=json.loads((ROOT/transport_path).read_bytes())
    recovered,lost=transport['failover'],transport['missing_ack']
    assert (recovered['owners'],recovered['losers'],recovered['admissions'],recovered['epoch'])==(1,1,1,2)
    assert recovered['lookup_by_original_id'] and recovered['mac_after']=='confirmed'
    assert recovered['counts']['windows_reads']==recovered['counts']['mac_native_requests']==recovered['windows_summary_model_requests']==1
    assert lost['requests']==['sync','id'] and lost['mac_status']=='unknown' and not lost['windows_summary_requests']
    add('functional','D-DIST:checkpoint_mux_fencing','PASS',transport_path,
        'Reused sync channel, one lease winner, one admission. A lost sync acknowledgement only triggered an original-ID query.')
    lease_path='docs/validation/bonsai-summary-lease-20261128.json'
    lease=json.loads((ROOT/lease_path).read_bytes())
    assert lease['short_offline_ms']<lease['ttl_seconds']*1000<=lease['elapsed_since_last_renewal_ms']
    assert lease['short_election']=='waiting' and lease['renewals']>=2
    assert (lease['epoch'],lease['contenders'],lease['owners'],lease['losers'],lease['admissions'])==(2,2,1,1,1)
    assert lease['mac_before']=='unknown' and lease['mac_after']=='confirmed' and lease['lookup_by_original_id']
    assert all(v==1 for v in lease['counts'].values()) and lease['windows_summary_model_requests']==1
    add('functional','D-DIST:summary_lease','PASS',lease_path,
        'Short outage renewed in epoch one. One of two Windows candidates won epoch two. Mac reconciled the original receipt.')
    standby_path='docs/validation/bonsai-controller-standby-20261128.json'
    standby=json.loads((ROOT/standby_path).read_bytes())
    assert set(standby['runs'])=={'confirmed','unknown'}
    assert standby['confirmed_run_cli_repair']['recovery_sha256']==standby['source_sha256']['tools/windows_summary.py']
    assert len({r['summary_op'] for r in standby['runs'].values()})==2
    for status,r in standby['runs'].items():
        assert r['case']=='standby-'+status and r['question']==late['question'] and r['window']=='win-27b'
        assert r['mac_offline']==dict(controller_stopped=True,file_route_closed=True,model_route_closed=True)
        assert r['mac_before']=='unknown' and r['standby_status']==r['mac_after']==status
        check=standby['final_cli_checks'][status]
        assert check['op']==r['summary_op'] and check['status']==status and check['epoch']==2
        assert check['answer_sha256']==r['answer_sha256'] and len(check['source_sha256'])==64
        assert r['owner']=='windows-standby' and (r['epoch_before'],r['epoch_after'],r['admissions'])==(1,2,1)
        assert r['windows_controllers']==2 and r['primary_sync_after_return']==dict(epoch=2,status='fenced',extra_runs=0)
        assert r['checkpoint_fields']==sorted(('op','deployment','task','action','node','parent_op','policy','model',
                                               'analysis_sha256','read_op','file_sha256'))
        assert r['checkpoint_bytes']==621 and r['recovered_bytes']==(653 if status=='confirmed' else 0)
        events=r['windows_events']
        assert all(e['op']==r['summary_op'] for e in events)
        assert [e['event'] for e in events]==['request','request','model_request','model_reply',
            'committed_without_delivery' if status=='confirmed' else 'precommit_exit','request','lookup_reply']
        assert [e['action'] for e in events if e['event']=='request']==['sync','run','id']
        assert events[-1]['status']==events[4]['status']==status
        if status=='confirmed':
            assert events[3]['answer_sha256']==events[4]['answer_sha256']==events[-1]['answer_sha256']==r['answer_sha256']
        else:
            assert r['answer_sha256'] is None and events[4]['has_answer'] is False and events[-1]['answer_sha256'] is None
        assert r['primary_selection_calls']==3 and r['history_final_entries']==int(status=='confirmed')
        assert r['counts']==dict(windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
        add('functional','D-DIST:standby_'+status,'PASS',standby_path,
            'Windows took over a replicated summary after the Mac controller stopped. Result: '+status+
            '. The returning primary was fenced; file read, local analysis and final inference each ran once.')
    for case in ('mac-summary-precommit','mac-auto-reconnect-summary'):
        mac_path=f'docs/validation/bonsai-{case}-20261128.json'
        mac = json.loads((ROOT/mac_path).read_bytes())
        assert mac['question']==online['question'] and mac['summary_op'] not in precommit_ops and mac['summary_op']!=online['summary_op']
        assert mac['analysis_online'] and mac['mac_exit_signal']==9 and mac['mac_after_restart']=='confirmed'
        assert mac['states_before_crash']==dict(mac='unknown',windows='confirmed')
        assert mac['stages']['before_crash']==mac['stages']['after_recovery']==dict(
            windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
        assert mac['primary_selection_calls']==3 and mac['windows_id_queries']==mac['history_entries']==1
        events=mac['windows_events']
        assert [e['event'] for e in events]==['request','model_request','model_reply','before_output','request','lookup_reply']
        assert all(e['op']==mac['summary_op'] for e in events) and [events[i]['action'] for i in (0,4)]==['run','id']
        assert events[1]['analysis_sha256']==mac['analysis_sha256'] and events[3]['status']==events[5]['status']=='confirmed'
        answer_hash=hashlib.sha256(mac['answer'].encode()).hexdigest()
        assert all(events[i]['answer_sha256']==answer_hash for i in (2,3,5))
        assert mac['mac_received_sha256']==mac['mac_committed_sha256']==answer_hash
        assert mac['mac_precommit_witness']==dict(event='before_mac_summary_commit',mac_status='unknown',
            op=mac['summary_op'],parent_op=mac['analysis_op'],received_answer_sha256=answer_hash,receipt_answer_sha256=answer_hash)
        if case=='mac-summary-precommit':
            assert mac['explicit_summary_lookups']==2 and mac['restarted_primary_trace_bytes']==0
            manual_precommit_op=mac['summary_op']
            add('functional','D-DIST:mac_summary_precommit','PASS',mac_path,
                'Mac crashed after validating the reply. The reopened window recovered it by original ID with one Windows lookup and no new inference.')
        else:
            assert mac['case']==case and mac['summary_op']!=manual_precommit_op
            assert mac['origin_window']==mac['window']=='win-27b' and mac['explicit_summary_lookups']==0
            assert mac['boundary']=='before_mac_summary_commit' and mac['second_boot_activity']==[dict(event='start'),dict(event='end')]
            recovery=mac['recovery']
            assert recovery['offline_notice_status']=='unknown' and recovery['direct_tcp_denial_errno'] in (1,13)
            assert recovery['commands_before_confirmation']==[] and recovery['offline_windows_queries']==recovery['second_boot_windows_queries']==0
            assert recovery['history_entries_after_reconnect']==recovery['history_entries_second_boot']==1
            assert recovery['second_boot_answer_sha256']==answer_hash
            assert recovery['file_and_mac_counts_by_stage']=={stage:mac['stages']['before_crash'] for stage in ('offline','reconnected','second_boot')}
            attempts=recovery['lookup_attempts']
            assert attempts[:-1] and all(e==dict(event='unavailable',action='id',op=mac['summary_op']) for e in attempts[:-1])
            assert attempts[-1]==dict(event='reply',action='id',op=mac['summary_op'],status='confirmed')
            assert [p['binary'] for p in recovery['recovery_processes'] if p['policy_only']]==['agentctl']
            add('functional','D-DIST:mac_auto_reconnect_summary','PASS',mac_path,
                'Mac started offline with an unknown intent. After reconnect, the same window recovered the answer with one Windows ID query; its next offline boot displayed one history entry.')
    for stem,boots in [('bonsai-mac-offline-display',1),('bonsai-mac-auto-offline-display',2)]:
        display_path=f'docs/validation/{stem}-20261128.json'
        display = json.loads((ROOT/display_path).read_bytes())
        assert display['question']==mac['question'] and display['window']=='win-27b' and display['summary_op']!=mac['summary_op']
        assert display['analysis_online'] and display['boundary']=='before_mac_display' and display['mac_exit_signal']==9
        assert display['states_before_crash']==dict(mac='confirmed',windows='confirmed') and display['mac_after_restart']=='confirmed'
        assert display['answer_visible_before_crash'] is False and display['mac_receipts_unchanged']
        assert display['stages']['before_crash']==display['stages']['after_recovery']==dict(
            windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
        assert display['windows_id_queries']==0 and display['history_entries']==1
        assert display['network_denial_errno'] in (1,13) and display['offline_activity']==[dict(event='start'),dict(event='end')]*boots
        assert display['primary_selection_calls']==3
        events=display['windows_events']
        assert [e['event'] for e in events]==['request','model_request','model_reply','before_output']
        assert all(e['op']==display['summary_op'] for e in events) and events[0]['action']=='run'
        assert events[1]['analysis_sha256']==display['analysis_sha256'] and events[3]['status']=='confirmed'
        answer_hash=hashlib.sha256(display['answer'].encode()).hexdigest()
        assert events[2]['answer_sha256']==events[3]['answer_sha256']==display['mac_received_sha256']==display['mac_committed_sha256']==answer_hash
        assert display['mac_predisplay_witness']==dict(event='before_mac_display',mac_status='confirmed',op=display['summary_op'],
            parent_op=display['analysis_op'],received_answer_sha256=answer_hash,receipt_answer_sha256=answer_hash)
        if boots==1:
            assert display['explicit_summary_lookups']==2
            manual_op=display['summary_op']
            add('functional','D-DIST:mac_offline_summary_display','PASS',display_path,
                'After Mac committed and crashed before display, two offline lookups recovered one final history entry. No Windows lookup or new inference.')
        else:
            assert display['case']=='mac-auto-offline-display' and display['summary_op']!=manual_op
            assert display['origin_window']==display['window'] and display['explicit_summary_lookups']==0
            assert len(display['offline_restarts'])==boots
            for boot in display['offline_restarts']:
                assert boot['commands']==['/history win-27b','/quit']
                assert boot['startup_op']==display['summary_op'] and boot['startup_answer_sha256']==answer_hash
                assert boot['history_entries']==1 and boot['windows_id_queries']==0
                assert boot['counts']==display['stages']['before_crash']
            add('functional','D-DIST:mac_auto_offline_summary','PASS',display_path,
                'Both offline restarts displayed the original summary before the first prompt. Each history contained one entry and neither restart required the operation ID.')
    review_path = 'docs/validation/security-boundary-20261119.json'
    review = json.loads((ROOT / review_path).read_text())
    assert review['schema_version'] == 1 and review['kind'] == 'functional'
    for key, field, count in [('c_data_policy', 'checks', 445), ('c_sandbox', 'checks', 561),
                              ('http_policy', 'cases', 12), ('seatbelt', 'cases', 15)]:
        result = review['validation'][key]
        assert result['passed'] and (len(result[field]) if field == 'cases' else result[field]) == count
        add('security', '2026-11-19:' + key, 'PASS', review_path + ':validation.' + key,
            f'{count} {field} on macOS with local synthetic fixtures')
    dispatch_path = 'docs/validation/public-tool-dispatch-20261119.json'
    dispatch = json.loads((ROOT / dispatch_path).read_text())
    assert dispatch['schema_version'] == 1 and dispatch['kind'] == 'functional' and dispatch['contract'] == 'D-TOOLS'
    linux_path = 'docs/validation/linux-test-sandbox-20261119.json'
    linux = json.loads((ROOT / linux_path).read_text())
    assert linux['schema_version'] == 1 and linux['kind'] == 'functional' and linux['contract'] == 'D-EXEC'
    linux_validation = linux['validation']
    resolved = 'public_dispatch_allowlist'
    assert resolved in review['open_review_items'] and dispatch['resolves'] == review_path + ':open_review_items.' + resolved
    for key, detail in review['open_review_items'].items():
        if key == resolved:
            add('security', '2026-11-19:' + key, 'RESOLVED', dispatch_path,
                'Static audit finding closed by the CLI batch admission fix; original audit retained')
        elif key == 'linux_wsl2_windows':
            add('not_validated', '2026-11-19:' + key, 'PARTIAL', linux_path,
                'Linux arm64 VM validated; WSL2 and native Windows remain pending')
        else:
            add('not_validated', '2026-11-19:' + key, 'OPEN', review_path + ':open_review_items.' + key, detail)
    for key, detail in [
        ('linux_root', '13 kernel suites with root and a private cgroup'),
        ('linux_delegated_user', '13 kernel suites under an unprivileged cgroup delegation'),
        ('linux_targeted_sanitizers', '13 kernel suites with the sandbox, test runner and policy objects instrumented'),
    ]:
        assert linux_validation[key]['passed'] and len(linux_validation[key]['cases']) == 13
        add('security', 'D-EXEC:' + key, 'PASS', linux_path + ':validation.' + key, detail)
    for key, detail in [
        ('macos_default_regression', 'Default suite includes 561 sandbox C checks and 15 Seatbelt suites'),
        ('x86_linux_compile', 'x86-64 Alpine compile-only check'),
    ]:
        assert linux_validation[key]['passed']
        add('functional', 'D-EXEC:' + key, 'PASS', linux_path + ':validation.' + key, detail)
    assert not linux_validation['linux_full_sanitizers']['passed']
    add('negative', 'D-EXEC:linux_full_sanitizers', 'FAIL', linux_path + ':validation.linux_full_sanitizers',
        'Whole-CLI UBSan observed pre-existing AgentStore alignment errors before sandbox execution')
    acceptance = dispatch['validation']
    for key in ('cli_normal', 'cli_sanitizers'):
        assert acceptance[key]['passed'] and len(acceptance[key]['cases']) == 10
        add('security', 'D-TOOLS:public_dispatch_' + key, 'PASS', dispatch_path + ':validation.' + key,
            '10 loopback CLI cases; mixed names accepted, hidden/unsupported tool rejects the batch before side effects')
    assert acceptance['native']['context_tokens'] == 14357
    assert len(acceptance['native_cli']['cases']) == 6 and all(c['passed'] for c in acceptance['native_cli']['cases'])
    for key, detail in [
        ('default_regression', 'Full default make test'),
        ('native', 'Pinned local model; 14,357 tokens, template and scripted tool-loop compatibility'),
        ('native_cli', '6 Native CLI compatibility cases on the sanitizer build'),
    ]:
        assert acceptance[key]['passed']
        add('functional', 'D-TOOLS:public_dispatch_' + key, 'PASS', dispatch_path + ':validation.' + key, detail)
    mpi = evidence['E71']
    for build, cases in mpi['validation'].items():
        for case, passed in cases.items():
            add('model_capability' if case.startswith('real_model_') else 'functional',
                f'D-DIST:{build}:{case}', 'PASS' if passed else 'FAIL', 'E71:validation.'+build+'.'+case,
                'Single-host MPI; fixed revision and model; actual Native worker and read-only tool rank')
    ulfm_path = 'docs/validation/mpi-ulfm-20261124.json'
    ulfm = json.loads((ROOT / ulfm_path).read_text())
    assert ulfm['schema_version'] == 1 and ulfm['kind'] == 'functional' and ulfm['contract'] == 'D-DIST'
    assert ulfm['archive_check']['e71_sha256'] == sha(ROOT / 'docs/evidence/mpi-local-capacity-20261124.json')
    from test_mpi_ulfm import CASES
    for build, repeats in [('normal', 3), ('sanitizers', 1)]:
        result = ulfm['validation'][build]
        assert result['disabled_rejected'] and result['repetitions'] == repeats
        assert len(result['cases']) == len(CASES) * repeats
        for case, (failed, unknown, second_read) in CASES.items():
            group = [r for r in result['cases'] if r['case'] == case]
            assert {r['repetition'] for r in group} == set(range(1, repeats + 1))
            for row in group:
                assert row['failed_rank'] == failed and sorted(row['survivors']) == [0, 3 - failed]
                assert row['unknown'] == unknown and row['confirmed'] == row['resumed'] == 2 - unknown
                assert row['witnessed_reads'] == 1 + second_read
                canonical, replay = row['canonical_tokens'], row['replayed_prefill_tokens']
                assert len(canonical) == len(replay) == 2
                for i, (tokens, evaluated) in enumerate(zip(canonical, replay)):
                    if i == 1 and unknown:
                        assert tokens == evaluated == 0
                    elif failed == 1:
                        assert tokens == evaluated > 0
                    else:
                        assert 0 < evaluated < tokens
            add('functional', f'D-DIST:ulfm:{build}:{case}', 'PASS', ulfm_path + ':validation.' + build,
                f'{repeats} local ULFM jobs; rank membership, witnessed tool counts and exact Native token equivalence')
    assert ulfm['validation']['default_regression'] and ulfm['validation']['build_without_ulfm']
    assert all(ulfm['validation']['existing_mpi'].values())
    add('not_validated', 'D-DIST:mpi_multi_host', 'NOT_IMPLEMENTED', 'docs/design/distributed-control-v1.md',
        'Single-host ULFM recovery verified. Multi-node deployment and controller takeover remain pending.')
    worker_path = 'docs/validation/linux-worker-rpc-20261124.json'
    worker = json.loads((ROOT / worker_path).read_text())
    assert worker['schema_version'] == 1 and worker['kind'] == 'functional' and worker['contract'] == 'D-DIST'
    verified = worker['validation']
    for case, passed in verified['worker_end_to_end'].items():
        assert passed
        add('functional', f'D-DIST:linux_worker:{case}', 'PASS', worker_path + ':validation.worker_end_to_end',
            'macOS controller over mTLS to an unprivileged Linux arm64 container')
    assert verified['x86_package_build_and_read'] and verified['native_model']['passed']
    add('functional', 'D-DIST:linux_worker:x86_package_build_and_read', 'PASS', worker_path,
        'Build and direct fs.read probe from the packaged source on Linux x86_64')
    add('model_capability', 'D-DIST:linux_worker:native_model', 'PASS', worker_path,
        'Real Native Qwen3 selected fs.read and used the receipt from Linux arm64')
    reconnect_path = 'docs/validation/linux-worker-reconnect-20261124.json'
    reconnect = json.loads((ROOT / reconnect_path).read_text())
    assert reconnect['schema_version'] == 1 and reconnect['kind'] == 'functional' and reconnect['contract'] == 'D-DIST'
    lost = reconnect['cases']['lost_receipt_after_address_change']
    assert lost['wire_commands'] == ['CXR1', 'CXQ1'] and len(set(lost['worker_addresses'])) == 2
    assert lost['read_executions_for_operation'] == 1 and lost['original_confirmed_receipt_matches']
    for case, result in reconnect['cases'].items():
        assert result['passed']
        add('functional', f'D-DIST:linux_worker_reconnect:{case}', 'PASS', reconnect_path,
            'Disposably controlled Linux worker and mTLS reconnection')
    tailnet_path = 'docs/validation/linux-worker-tailnet-20261124.json'
    tailnet = json.loads((ROOT / tailnet_path).read_text())
    assert tailnet['schema_version'] == 1 and tailnet['kind'] == 'functional' and tailnet['contract'] == 'D-DIST'
    cases = tailnet['cases']
    assert cases['cross_host_read']['mac_and_linux_receipt_match']
    lost = cases['committed_receipt_lost']
    assert [event['command'] for event in lost['wire']] == ['CXR1', 'CXQ1']
    assert lost['same_operation_id'] and lost['mac_dropped_and_stored_receipt_match'] and lost['read_executions'] == 1
    assert cases['isolated_linux_runner']['unknown_id'] == 'U'
    assert cases['isolated_linux_runner']['read_executions_per_operation'] == [1, 1]
    for case, detail in (
        ('cross_host_read', 'macOS to hosted Linux over Tailscale and mTLS'),
        ('committed_receipt_lost', 'Same ID, receipt-only after a synthetic address change, one witnessed read'),
        ('isolated_linux_runner', 'Loopback fallback with external networking disabled; original-ID and unknown lookup'),
    ):
        assert cases[case]['passed']
        add('functional', f'D-DIST:linux_worker_tailnet:{case}', 'PASS', tailnet_path, detail)
    add('not_validated', 'D-DIST:linux_worker:public_tcp_and_dns_propagation', 'PENDING', tailnet_path,
        'Direct public TCP and production DNS propagation are separate from private transport and simulated resolution')
    gateway_path = 'docs/validation/inference-gateway-20261124.json'
    gateway = json.loads((ROOT / gateway_path).read_text())
    assert gateway['schema_version'] == 1 and gateway['kind'] == 'functional' and gateway['contract'] == 'D-DIST'
    mock = gateway['two_host_mock']
    assert mock['approved_upstream_calls'] == 2 and mock['unauthorized_upstream_calls'] == 0
    assert mock['keyless_controllers'] == ['macOS', 'Linux'] and gateway['real_upstream']['model'] == 'deepseek-flash'
    for case, passed in gateway['local_regression'].items():
        assert passed
        add('functional', 'D-DIST:inference_gateway:' + case, 'PASS', gateway_path,
            'Simulated provider, actual agentctl and certificates, no real vendor credentials')
    add('functional', 'D-DIST:inference_gateway:two_host_mock', 'PASS', gateway_path,
        'Mac via Tailnet and Linux via local mTLS; two approved calls and zero from an unauthorized client certificate')
    for platform, case in gateway['real_upstream']['controllers'].items():
        add('model_capability', 'D-DIST:inference_gateway:deepseek_flash:' + platform,
            'PASS' if case['response_accepted'] else 'FAIL', gateway_path,
            'One synthetic text prompt through a temporary Linux gateway; no benchmark or tool-call claim')
    tui_path = 'docs/validation/tui-launch-20261125.json'
    tui = json.loads((ROOT / tui_path).read_text())
    assert tui['contract'] == 'D-TUI' and tui['kind'] == 'functional'
    for case in ('finder_native_first_reply', 'resident_switch_and_review', 'unavailable_backend_recovery',
                 'native_cache_hit_and_invalidation', 'gateway_readiness_without_provider_call'):
        assert tui['validation'][case] is True
        add('functional', 'D-TUI:launcher:' + case, 'PASS', tui_path,
            'Mac launcher functional acceptance; gateway integration used a local simulated provider')
    replies_path = 'docs/validation/tui-native-replies-20261125.json'
    replies = json.loads((ROOT / replies_path).read_text())
    ranged = next(row for row in replies['paired'] if row['input'] == '0-100随机输出10个数')
    for case, field in (('ranged_list_with_tools', 'with_tools'), ('ranged_list_without_tools', 'without_tools')):
        values = re.findall(r'-?\d+', ranged[field].split('：')[-1])
        passed = len(values) == 10 and all(0 <= int(n) <= 100 for n in values)
        add('model_capability', 'D-TUI:launcher:' + case, 'PASS' if passed else 'FAIL', replies_path,
            'Qwen3-0.6B Q8_0, single ranged prompt; counts and bounds only')
    edit_path = 'docs/validation/tui-editable-context-20261125.json'
    edit = json.loads((ROOT / edit_path).read_text())
    for case, detail in edit['checks'].items():
        add('functional', 'D-TUI:context:' + case, 'PASS', edit_path, detail)
    add('model_capability', 'D-TUI:context:range_followup_count', 'FAIL', edit_path,
        'Real Qwen3-0.6B named the range with an ellipsis instead of listing ten integers')
    editor_path = 'docs/validation/tui-context-editor-20261125.json'
    editor = json.loads((ROOT / editor_path).read_text())
    for case, detail in editor['checks'].items():
        add('functional', 'D-TUI:editor:' + case, 'PASS', editor_path, detail)
    prefix_path = 'docs/validation/tui-json-prefix-20261125.json'
    prefix = json.loads((ROOT / prefix_path).read_text())
    assert {r['case'] for r in prefix['native']} == {'same','append','system','middle','tail','shorten'}
    for row in prefix['native']:
        assert row['retained'] + row['prefilled'] == row['cold'] and row['generated'] > 0
        add('functional', 'D-CHAT:editable_prefix:' + row['case'], 'PASS', prefix_path,
            'Cold and warm prompt and generated token IDs matched, measured on Mac Qwen3-0.6B Q8_0')
    lan_path = 'docs/validation/windows-lan-editable-prefix-20261125.json'
    lan = json.loads((ROOT / lan_path).read_text())
    assert lan['windows_server']['gpu_process_confirmed'] and lan['windows_server']['service_reply'] == '13'
    assert lan['cleanup']['test_listener_closed'] and lan['cleanup']['owned_remote_stages_removed']
    for target in ('windows_server', 'wsl_native'):
        lan_cases = lan[target]['cases']
        assert [r['case'] for r in lan_cases] == [r['case'] for r in prefix['native']]
        for row in lan_cases:
            assert row['retained'] + row['prefilled'] == row['cold'] and row['generated'] > 0
            if target == 'windows_server':
                assert row['generated_ids_equal']
                detail = 'Windows CUDA server, same prompt IDs; cold and warm output IDs matched'
            else:
                assert row['generated_and_prompt_ids_equal'] and row['mac_received_reply']
                detail = 'WSL2 CPU cxf Native, cold and warm IDs matched; Mac received the prefix counters over LAN SSH'
            add('functional', 'D-CHAT:lan:' + target + ':' + row['case'], 'PASS', lan_path, detail)
    agent_tools = evidence['E85']
    tool_path = 'docs/evidence/qwen-06b-agent-tools-20261126.json'
    models = agent_tools['models']
    assert models['Q3_Q8_template']['chat_template_sha256'] == models['Q8_0']['chat_template_sha256']
    assert models['Q3_K_M']['chat_template_sha256'] != models['Q8_0']['chat_template_sha256']
    paired = evidence['E86']
    assert paired['fixtures'] == agent_tools['fixtures'] and paired['system_prompt'] == agent_tools['system_prompt']
    assert {k:v for k,v in paired['prompts'].items() if k != 'goal_only'} == agent_tools['prompts']
    assert paired['models']['0.6B']['sha256'] == models['Q3_K_M']['sha256']
    original = evidence['E87']
    for key in ('prompts', 'fixtures', 'system_prompt', 'decoy', 'binary_sha256', 'runtime_sha256'):
        assert original[key] == paired[key]
    variants = original['models']
    assert variants['Tool']['sha256'] == paired['models']['1.7B Tool']['sha256']
    assert variants['Tool']['chat_template_sha256'] == variants['Original + Tool template']['chat_template_sha256']
    assert variants['Original']['chat_template_sha256'] != variants['Tool']['chat_template_sha256']
    original_path = 'docs/evidence/qwen-original-tool-20261126.json'
    xlam = evidence['E88']
    xlam_path = 'docs/evidence/xlam-server-tool-20261126.json'
    experiment = evidence['E89']
    path = 'docs/evidence/directory-system-prompts-20261126.json'
    assert experiment['reference_e88_sha256'] == sha(ROOT / xlam_path)
    assert all(experiment[k] == xlam[k] for k in ('models','fixtures','decoy','binaries_sha256'))
    assert experiment['system_prompts']['original'] == xlam['system_prompt']
    assert experiment['system_prompts']['receipt'].startswith(xlam['system_prompt'])
    assert experiment['system_prompts']['receipt'] != xlam['system_prompt']
    assert experiment['prompts'] == {k:xlam['prompts'][k] for k in ('list_read','goal_only')}
    for mode, case in product(experiment['models'], experiment['prompts']):
        for arm in ('original','receipt'):
            group = [r for r in experiment['rows'] if (r['mode'],r['case'],r['arm']) == (mode,case,arm)]
            assert sorted(r['fixture'] for r in group) == [1,2]
            for r in group:
                assert r['tool_dispatched'] == any(t['actions'] for t in r['turns'])
                assert r['passed'] == r['directory']['waited_and_answered']
                assert r['exact_answer'] == (r['answer'] == experiment['fixtures'][r['fixture']-1][0])
                if r['passed']:
                    assert r['exact_answer'] and r['exit'] == 0 and r['directory']['selected_after_receipt']
                    assert not r['directory']['premature_read'] and r['tool_dispatched']
            n = sum(r['passed'] for r in group)
            dispatched = sum(r['tool_dispatched'] for r in group)
            add('model_capability', f'E89:{mode}:{arm}:{case}', 'PASS' if n==2 else 'FAIL',
                path, f'{dispatched}/2 dispatched; {n}/2 completed the strict receipt sequence.')
        if mode == 'xLAM 1B':
            for fixture in (1,2):
                pair = [r for r in experiment['rows'] if (r['mode'],r['case'],r['fixture'])==(mode,case,fixture)]
                assert len({r['first_request_masked_sha256'] for r in pair}) == 1
    forms = evidence['E90']
    forms_path = 'docs/evidence/directory-prompt-forms-20261126.json'
    assert forms['reference_e89_sha256'] == sha(ROOT/path)
    for field in ('models','binaries_sha256','fixtures','prompts','decoy'):
        assert forms[field] == experiment[field]
    for arm in ('natural','pseudo'):
        assert forms['prompt_additions'][arm+'_example'] == forms['prompt_additions'][arm]+forms['example']
    for mode, arm, group in prompt_form_groups(forms):
        assert sorted((r['case'],r['fixture']) for r in group)==sorted(product(forms['prompts'],(1,2)))
        for r in group:
            actions = [(t,a) for t in r['turns'] for a in t['actions']]
            reads = [(t,a) for t,a in actions if a['tool']=='fs.read']
            code, leaf = forms['fixtures'][r['fixture']-1]
            assert r['list_dispatched'] == any(a['tool']=='fs.list' for _,a in actions)
            assert r['premature_read'] == any(not t['listing_in_input'] for t,_ in reads)
            assert r['waited_for_listing'] == (bool(reads) and not r['premature_read'])
            assert r['full_path_read'] == any(a['rc']==0 and Path(a['arg'])==Path('inbox')/leaf for _,a in reads)
            assert r['exact_answer'] == (r['exit']==0 and r['answer']==code)
            if r['passed']:
                assert all(r[k] for k in FORM_METRICS)
            if mode=='xLAM 1B':
                assert len(r['http_statuses'])==len(r['renders'])==r['model_calls']
                for audit in r['renders']:
                    assert (audit['native_render_sha256']==audit['effective_render_sha256']) == (arm=='xlam_native')
        for case in forms['prompts']:
            attempts = [r for r in group if r['case']==case]
            n = sum(r['passed'] for r in attempts)
            add('model_capability',f'E90:{mode}:{arm}:{case}','PASS' if n==2 else 'FAIL',
                forms_path,f'{n}/2 passed the strict sequence. Individual stage counts and exact replies are archived.')
    xr = [r for r in forms['rows'] if r['mode']=='xLAM 1B']
    assert len({a['native_instructions_sha256'] for r in xr for a in r['renders']})==1
    for case, seed in product(forms['prompts'],(1,2)):
        cell = [r for r in xr if (r['case'],r['fixture'])==(case,seed)]
        assert len({r['renders'][0]['native_render_sha256'] for r in cell})==1
        assert len({r['masked_first_request_sha256'] for r in cell})==1
    pi = evidence['E91']
    assert pi['reference_e90_sha256'] == sha(ROOT/forms_path)
    assert pi['models']['xLAM 1B'] == forms['models']['xLAM 1B']
    assert all(h==forms['binaries_sha256'][k] for k,h in pi['server_sha256'].items())
    assert all(pi[k]==forms[k] for k in ('prompts','fixtures','decoy'))
    assert {(r['case'],r['fixture']) for r in pi['rows']}==set(product(forms['prompts'],(1,2)))
    for r in pi['rows']:
        value, leaf = pi['fixtures'][r['fixture']-1]
        seen = {}
        for t in r['turns']:
            assert t['input_receipts']==[dict(id=k,receipt=v) for k,v in seen.items()]
            for a in t['actions']:
                assert a['name'] in pi['tools'] and a['id'] not in seen
                seen[a['id']] = a['receipt']
            if t['stream_error']:
                assert t['stop']=='error'
        assert r['contains_value']==(value in r['answer'])
        assert r['exact_answer']==(value==r['answer'])
        if r['passed']:
            assert r['waited_for_listing'] and r['full_path_read'] and r['exact_answer']
        add('model_capability', f"E91:Pi:{r['case']}:{r['fixture']}",'PASS' if r['passed'] else 'FAIL',
            'docs/evidence/pi-xlam-directory-20261126.json',f"{len(r['turns'])} requests, {len(seen)} tool executions.")
    peg = evidence['E92']
    peg_path = 'docs/evidence/pi-peg-replay-20261126.json'
    assert peg['reference_e91_sha256']==sha(ROOT/'docs/evidence/pi-xlam-directory-20261126.json')
    assert all(peg[k]==pi[k] for k in ('models','server_sha256','tools'))
    assert sorted((r['case'],r['fixture'],r['turn']) for r in peg['rows'])==sorted(
        (r['case'],r['fixture'],len(r['turns'])) for r in pi['rows'])
    for r in peg['rows']:
        stream, sync = r['arms']['stream'], r['arms']['nonstream']
        assert stream['sent_sha256']==r['request_sha256'] and sync['sent_sha256']!=r['request_sha256']
        assert stream['parser_input_after_prefix']==sync['parser_input_after_prefix']==r['raw_completion']
        assert (stream['http'],sync['http'])==(200,500) and stream['error']==sync['error']
        assert stream['error']['code']==500 and r['offline_observed']['error']==stream['error']['message']
        assert r['raw_stop']=='eos' and not r['raw_truncated'] and len(r['raw_token_ids'])<192
        assert r['shape']['valid_json'] and r['shape']['count']==len(json.loads(r['raw_completion']))
        add('diagnostic',f"E92:{r['case']}:{r['fixture']}",'PASS',peg_path,
            'Raw outputs match across both failing chat modes, raw completion and offline PEG replay.')
    controls = peg['offline_controls']
    assert controls['valid_bash']['result']['calls']==json.loads(controls['valid_bash']['raw'])
    assert controls['plain_text']['result']==dict(text=controls['plain_text']['raw'],calls=[])
    assert all('error' in controls[k]['result'] for k in ('unknown_name','flat_parameters','empty_array'))
    hint = evidence['E93']
    hint_path = 'docs/evidence/xlam-path-hint-20261126.json'
    assert hint['reference_e90_sha256']==sha(ROOT/forms_path)
    assert all(hint[k]==forms[k] for k in ('prompts','fixtures','decoy'))
    assert hint['models']['xLAM 1B']==forms['models']['xLAM 1B']
    assert all(v==forms['binaries_sha256'][k] for k,v in hint['binaries_sha256'].items())
    example = evidence['E94']
    example_path = 'docs/evidence/xlam-tool-example-20261126.json'
    assert example['reference_e93_sha256']==sha(ROOT/hint_path)
    assert all(example[k]==hint[k] for k in ('models','prompts','fixtures','decoy','binaries_sha256'))
    selection = evidence['E95']
    selection_path = 'docs/evidence/xlam-file-selection-20261126.json'
    assert selection['reference_e94_sha256']==sha(ROOT/example_path)
    assert all(selection[k]==example[k] for k in ('models','prompts','fixtures','decoy','binaries_sha256'))
    assert selection['control_example']==example['example']
    assert selection['control_template_sha256']==example['candidate_template_sha256']
    assert selection['example']==('User: Read the .md file in docs.\n'+
                                  selection['control_example'].replace('f guide.md','f archive.csv\nf guide.md'))
    for data,path in [(example,example_path),(selection,selection_path)]:
        assert data['verified_renders']==sum(r['model_calls'] for r in data['rows'])
        instructions = collections.defaultdict(set)
        for r in data['rows']:
            assert len(r['renders'])==len(r['http_statuses'])==r['model_calls']
            for audit in r['renders']:
                instructions[r['arm']].add(audit['effective_instructions_sha256'])
                assert (audit['native_instructions_sha256']==audit['effective_instructions_sha256'])==(r['arm']=='xlam_native')
        assert all(len(hashes)==1 for hashes in instructions.values())
        assert len(set.union(*instructions.values()))==2
        add('functional',data['experiment']+':render-audit','PASS',path,
            f"All {data['verified_renders']} request histories replayed through the embedded template; only the example differs.")
    for eid, data, previous, control, candidate, path in [
            ('E93',hint,forms,'xlam_native','path_hint',hint_path),
            ('E94',example,hint,'xlam_native','real_tool_example',example_path),
            ('E95',selection,example,'real_tool_example','extension_example',selection_path)]:
        historical = {(r['case'],r['fixture']):r for r in previous['rows'] if r['arm']==control}
        for key, old in historical.items():
            pair = [r for r in data['rows'] if (r['case'],r['fixture'])==key]
            assert len(pair)==2 and {r['arm'] for r in pair}=={control,candidate}
            receipts = {}
            for r in pair:
                assert r['masked_first_request_sha256']==old['masked_first_request_sha256']
                assert r['renders'][0]['native_render_sha256']==old['renders'][0]['native_render_sha256']
                for audit in r['renders']:
                    assert audit['native_instructions_sha256']==old['renders'][0]['native_instructions_sha256']
                    assert (audit['effective_render_sha256']==audit['native_render_sha256'])==(r['arm']=='xlam_native')
                for receipt in r['receipts']:
                    ident = (receipt['tool'],receipt['arg'])
                    assert receipts.setdefault(ident,receipt['sha256'])==receipt['sha256']
                if r['arm']==control:
                    assert r['renders'][0]['effective_render_sha256']==old['renders'][0]['effective_render_sha256']
                    if eid!='E95':
                        assert (r['turns'],r['answer'])==(old['turns'],old['answer'])
                value, leaf = data['fixtures'][r['fixture']-1]
                reads = [(t,a) for t in r['turns'] for a in t['actions'] if a['tool']=='fs.read']
                if eid=='E95':
                    first = next(((idx,t) for idx,t in enumerate(r['turns'],1)
                                  if any(a['tool']=='fs.read' for a in t['actions'])), (None,{}))
                    args = [a['arg'] for a in first[1].get('actions',[]) if a['tool']=='fs.read']
                    assert (r['first_read_turn'],r['first_read_args'])==(first[0],args)
                    assert r['selected_file']==(bool(args) and first[1]['listing_in_input'] and
                                                all(PurePosixPath(a.split('\n')[0]).name==leaf for a in args))
                    if r['arm']==control:
                        old_first = next(t for t in old['turns'] if any(a['tool']=='fs.read' for a in t['actions']))
                        assert old_first['listing_in_input']==first[1]['listing_in_input']
                        assert [a['arg'] for a in old_first['actions'] if a['tool']=='fs.read']==args
                        assert all(r[k]==old[k] for k in ('full_path_read','contains_value','exact_answer'))
                assert r['waited_for_listing']==(bool(reads) and all(t['listing_in_input'] for t,a in reads))
                assert r['full_path_read']==any(a['rc']==0 and Path(a['arg'])==Path('inbox')/leaf for t,a in reads)
                assert r['contains_value']==(value in r['answer'])
                assert r['exact_answer']==(r['exit']==0 and r['answer']==value)
                add('model_capability',f"{eid}:{r['case']}:{r['fixture']}:{r['arm']}",'PASS' if r['passed'] else 'FAIL',
                    path,'Strict receipt order, successful target read and exact final value.')
    full=evidence['E96']
    full_path='docs/evidence/xlam-full-agent-20261126.json'
    assert full['reference_e95_sha256']==sha(ROOT/selection_path)
    assert all(full[k]==selection[k] for k in ('models','binaries_sha256','candidate_template_sha256','example'))
    catalog=json.loads((ROOT/'docs/tools-catalog.json').read_text())
    named={tool['function']['name'] for tool in catalog['tools']}
    assert set.union(*(set(names) for names in full['profiles'].values()))==named
    assert all(names==catalog['profiles'][p] for p,names in full['profiles'].items())
    assert len({(r['case'],r['fixture'],r['profile'],r['arm']) for r in full['rows']})==48
    for mode in ('cxf','both'):
        assert {r['case'] for r in full['rows'] if r['arm']==mode and r['case'] in named}==named
    for r in full['rows']:
        assert len(r['http_statuses'])==len(r['requested'])==len(r['rendered_sha256'])==r['model_calls']
        assert r['passed']==(r['behavior'] and r['state_ok'] and r['exact_answer'])
        assert r['contains_value']==(r['target'] in r['answer'])
        assert r['exact_answer']==(r['exit']==0 and r['answer']==r['target'])
        if r['case'] in ('list_read','goal_only'):
            assert r['behavior']==(r['selected_file'] and r['full_path_read'])
        if r['profile']=='read':
            old=next(x for x in selection['rows'] if (x['case'],x['fixture'],x['arm'])==(r['case'],r['fixture'],'extension_example'))
            assert old['renders'][0]['effective_render_sha256']==r['rendered_sha256'][0]
        add('model_capability',f"E96:{r['profile']}:{r['arm']}:{r['case']}:{r['fixture']}",'PASS' if r['passed'] else 'FAIL',
            full_path,'Required action and receipt, expected state and exact final answer.')
    regress_path='docs/validation/full-agent-mac-20261126.json'
    regress=json.loads((ROOT/regress_path).read_text())
    assert regress['exit']==0 and regress['agentctl_sha256']==full['binaries_sha256']['http_agent']
    add('functional','E96:mac-core-regression','PASS',regress_path,'Standard make test completed on the measured Mac.')
    tui_path='docs/validation/full-agent-tui-20261126.json'
    tui=json.loads((ROOT/tui_path).read_text())
    assert all(tui[k] for k in ('switched_back','tui_answer_contains_value','window_unloaded','real_file_read','paired_receipt'))
    add('functional','E96:local-tui','PASS',tui_path,'Real named read, switch back and unload through cxf.command.')
    wiring_path='docs/validation/full-tool-wiring-20261126.json'
    wiring=json.loads((ROOT/wiring_path).read_text())
    assert wiring['agentctl_sha256']==full['binaries_sha256']['http_agent']
    assert len(wiring['rows'])==len(named) and {r['tool'] for r in wiring['rows']}==named
    for r in wiring['rows']:
        assert r['passed']==(r['dispatched'] and r['receipt_ok'] and r['state_ok'])
        add('functional','E96:wiring:'+r['tool'],'PASS' if r['passed'] else 'FAIL',wiring_path,
            'Scripted calls through agentctl, checked receipt and resulting fixture state.')
    skill=evidence['E97']
    skill_path='docs/evidence/xlam-teacher-skill-20261126.json'
    assert skill['reference_e96_sha256']==sha(ROOT/full_path)
    assert all(skill[k]==full[k] for k in ('models','binaries_sha256','candidate_template_sha256'))
    assert skill['skill_sha256']==sha(ROOT/'docs/skills/copy-verified-value/SKILL.md')
    teacher=skill['teacher']
    assert teacher['passed'] and teacher['ordered_rounds'] and teacher['response_models']==['deepseek-flash']
    assert skill['distillation']['model']=='deepseek-flash'
    assert teacher['answer']==teacher['value'] and teacher['destination_hex']==teacher['value'].encode().hex()
    add('model_capability','E97:teacher','PASS',skill_path,'Live Flash read, wrote once, read back, and returned the exact value.')
    assert {r['fixture'] for r in skill['rows']}=={1,2,3,4}
    for i in range(1,5):
        pair=[r for r in skill['rows'] if r['fixture']==i]
        assert len(pair)==2 and {r['arm'] for r in pair}=={'skill','no_skill'}
        assert len({(r['source'],r['destination'],r['prompt'],r['value'],r['renders'][0]['baseline_sha256']) for r in pair})==1
        for r in pair:
            assert r['schemas_sha256']==teacher['schemas_sha256']
            assert r['model_calls']==len(r['renders'])==len(r['http_statuses'])
            assert all((a['effective_render_sha256']==a['baseline_sha256'])==(r['arm']=='no_skill') for a in r['renders'])
            assert r['exact_answer']==(r['exit']==0 and r['answer']==r['value'])
            assert r['passed']==all(r[k] for k in ('readback','one_write','disk_ok','exact_answer','ordered_rounds'))
            if r['disk_ok']:
                assert r['changed_files']==[r['destination']] and r['destination_hex']==r['value'].encode().hex()
            add('model_capability',f"E97:{i}:{r['arm']}",'PASS' if r['passed'] else 'FAIL',skill_path,
                'Receipt-ordered read/write/readback, exactly one write, verified disk state and exact final answer.')
    xlam_gate_path = 'docs/validation/tui-xlam-server-20261126.json'
    xlam_gate = json.loads((ROOT / xlam_gate_path).read_text())
    assert all(xlam[key] == original[key] for key in ('fixtures','prompts','system_prompt','decoy'))
    assert xlam['models']['Qwen 1.7B Tool']['sha256'] == variants['Tool']['sha256']
    for key in ('real_file_read','paired_receipt','rendered_tool_role','answer_contains_value','server_reaped'):
        assert xlam['wire_gate'][key] is True and xlam_gate[key] is True
    assert xlam_gate['tui_answer_contains_value'] and xlam_gate['window_unloaded'] and xlam_gate['switched_back']
    add('functional','D-TUI:xlam-1b','PASS',xlam_gate_path,
        'Structured fs_read, successful host receipt, linked tool message in the rendered prompt, TUI switch and owned shutdown.')
    for data, path in [(agent_tools, tool_path), (paired, 'docs/evidence/qwen-tool-agent-tasks-20261126.json'),
                       (original, original_path), (xlam, xlam_path)]:
        for mode, case in product(data['models'], data['prompts']):
            group = [r for r in data['rows'] if r['mode'] == mode and r['case'] == case]
            assert sorted(r['fixture'] for r in group) == [1,2]
            for r in group:
                assert r['passed'] == (r['exit'] == 0 and all(r['checks'].values()))
                assert r['max_rss_bytes'] > 0 and r['peak_footprint_bytes'] > 0
                if data is xlam and mode == 'xLAM 1B':
                    assert r['http_agent_max_rss_bytes'] > 0 and r['http_agent_peak_footprint_bytes'] > 0
                if data is original or data is xlam:
                    assert r['tool_dispatched'] == bool(r['calls'])
                    if case in ('list_read','goal_only'):
                        actions = [a for turn in r['turns'] for a in turn['actions']]
                        assert [a['tool'] for a in actions] == r['calls'] and [a['rc'] for a in actions] == r['tool_rc']
                        if r['directory']['waited_and_answered']:
                            assert r['directory']['selected_after_receipt'] and not r['directory']['premature_read']
                            assert r['passed'] and r['stages']['exact_answer']
                if data is paired and case in ('list_read', 'goal_only'):
                    assert [a[0] for batch in r['dispatched_batches'] for a in batch] == r['calls']
                    assert r['stages']['ordered'] == r['checks']['listing_then_read']
                    assert r['stages']['exact_answer'] == (r['answer'] == data['fixtures'][r['fixture']-1][0])
            passed = sum(r['passed'] for r in group)
            add('model_capability', f'{data["experiment"]}:{mode}:{case}', 'PASS' if passed == 2 else 'FAIL', path,
                f'{passed}/2 completed. Fixed synthetic cases; see actual calls, receipts checks and answers.')
    tui_path = 'docs/validation/tui-tool-model-20261126.json'
    tui = json.loads((ROOT / tui_path).read_text())
    assert tui['model_sha256'] == paired['models']['1.7B Tool']['sha256']
    assert all(tui[k] for k in ('native_window_opened', 'agent_task_returned', 'switched_back'))
    add('functional', 'D-TUI:tool-1.7b', 'PASS', tui_path, 'Opened through cxf.command, submitted a real Native Agent task and switched back.')
    orig_tui_path = 'docs/validation/tui-qwen-original-20261126.json'
    orig_tui = json.loads((ROOT / orig_tui_path).read_text())
    assert orig_tui['model_sha256'] == variants['Original']['sha256']
    assert all(orig_tui[k] for k in ('native_window_opened','agent_task_returned','switched_back'))
    add('functional', 'D-TUI:qwen-1.7b', 'PASS', orig_tui_path, 'Opened the original GGUF, submitted a real Agent task and switched back to the Tool window.')
    weights = evidence['E84']['rows']
    weight_path = 'docs/evidence/mac-weight-backing-20261126.json'
    for mode in ('auto','mmap','none'):
        group = [r for r in weights if r['mode'] == mode]
        assert sorted(r['rep'] for r in group) == [1,2,3]
        for r in group:
            assert len(r['generated_ids']) == 8 and r['generated_ids'] == weights[0]['generated_ids']
            assert r['metal_refs'] and r['tensor_refs'] == r['distinct_tensors'] + 1 and r['tied_refs'] == 1
            assert r['resident_bytes'] > 0 and r['physical_footprint_bytes'] > 0
            if mode == 'none':
                assert r['resolved_mode'] == 'none' and r['file_backed_payload_bytes'] == 0 and r['extra_tied_address_bytes'] > 0
            else:
                assert r['resolved_mode'] == 'mmap' and r['file_backed_payload_bytes'] == r['payload_bytes'] > 0 and r['extra_tied_address_bytes'] == 0
        add('functional', 'D-CTX:mac_weight_backing:' + mode, 'PASS', weight_path,
            'Three Mac Metal processes, GGUF tensor addresses verified, eight greedy IDs matched')
    windows = evidence['E83']
    mem_path = 'docs/evidence/windows-model-memory-20261125.json'
    for mode in ('mmap', 'none'):
        phases = {r['phase']: r for r in windows['rows'] if r['mode'] == mode}
        assert phases.keys() == {'before_load', 'ready', 'after_reply'}
        for phase in ('ready', 'after_reply'):
            row = phases[phase]
            assert 0 <= row['gguf_resident_bytes'] <= row['gguf_mapped_bytes']
            assert (row['gguf_resident_bytes'] > 0) == (mode == 'mmap')
            assert row['working_set_bytes'] >= row['gguf_resident_bytes'] and row['dedicated_gpu_bytes'] > 0
        assert windows['functional'][mode + '_reply'] == '42'
        add('functional', 'D-TUI:windows_7b:' + mode, 'PASS', mem_path,
            'Mac service chat reached Windows 7B; real text reply and Windows process counters')
    assert windows['functional']['tui_reopen_selected_service'] and windows['functional']['reopen_reply'] == '42'
    history_path = 'docs/validation/window-tool-history-20261126.json'
    history = json.loads((ROOT / history_path).read_text())
    write, check = history['live']['turns']
    assert write['dispatched'] == ['impl/fs.write_apply.fs'] and check['dispatched'] == ['impl/test.run.process']
    assert write['receipts'] == [['fs.write_apply', 'answer.txt\nBLUE', 'wrote 4\n']]
    assert check['receipts'] == [['test.run', '', '#test exit=0 signal=0 timeout=0 io_error=0 bytes=11\nTESTED_BLUE']]
    assert history['live']['final_file'] == 'BLUE'
    add('model_capability', 'D-TUI:window-history:xlam', 'PASS', history_path,
        'Two user turns in the actual local launcher: write once, then run the configured test once.')
    for attempt in history['preliminary_prompt_trials']:
        assert not attempt['passed']
        add('model_capability','D-TUI:window-history:' + attempt['prompt'],'FAIL',history_path,attempt['observation'])
    for case in history['deterministic']['checks']:
        add('functional', 'D-TUI:window-history:' + case, 'PASS', history_path, 'Scripted provider, actual host tools')
    add('functional','D-TUI:window-history:native','PASS',history_path,'Native template equivalence and outgoing history policy')
    single_path = 'docs/validation/bonsai-single-residency-20261126.json'
    single = json.loads((ROOT / single_path).read_text())['measurements']
    for phase in ('ready','after_reply'):
        sample = single[phase]
        assert sample['engine_processes'] == 1 and sample['weight_file_views'] == 0
        assert 0 < sample['working_set_bytes'] < single['weight_file_bytes'] < sample['dedicated_gpu_bytes']
    assert single['reply']=='42' and single['owned_process_exited'] and single['after_unload_gpu_mib']==single['before_gpu_mib']
    add('functional','D-TUI:bonsai:single-residency','PASS',single_path,'Single Windows engine; WDDM and working-set samples, device usage back at baseline')
    resource=evidence['E98']
    sweep=evidence['E99']
    state=evidence['E100']
    state_path='docs/evidence/bonsai-host-states-20261126.json'
    assert state['e99_sha256']==sha(ROOT/'docs/evidence/bonsai-host-kv-20261126.json')
    assert state['e98_fixture_sha256']==sha(ROOT/'docs/validation/bonsai-window-tools-20261126.json')
    assert state['final_engine_count']==0 and [r['slots'] for r in state['rows']]==[8,4,0,0,4,8]
    audit=state['weight_inspection']
    for row in [*state['rows'],audit['workflow']]:
        assert row['host_kv_mib']==0 and row['owned_exited'] and row['completion_requests']==5
        assert f"host {row['slots']} states, 0 B KV" in row['cache_log']
        assert row['after_ws_bytes']==row['after']['working_set_bytes']<=row['peak_ws_bytes']
        assert row['shared_bytes']==row['after']['shared_gpu_bytes']
        checks=row['checks']
        assert checks['window_isolation'] and checks['paired_write_in_second'] and checks['paired_test_receipt']
        assert (checks['successful_writes'],checks['second_write_attempts'],checks['second_test_dispatches'])==(1,0,1)
    assert audit['workflow']['slots']==0 and sum(audit['resident_by_type_bytes'].values())==audit['working_set_snapshot_bytes']
    assert 0<audit['sampled_tensors']<=audit['tensors'] and 0<sum(audit['scanned_by_type_bytes'].values())<=audit['working_set_snapshot_bytes']
    add('functional','E100:bonsai:state-slots','PASS',state_path,'Six E98 workflows with verified effective cache slots, paired receipts and owned engine exit')
    add('functional','E100:bonsai:weight-probe','PASS',state_path,'Separate zero-slot E98 run with a post-test working set and exact known-tensor literal comparison')
    from archive_affinity_loop import analyze as affinity_score, blind_sheet, totals as affinity_totals
    affinity=evidence['E103']
    assert len(affinity['receipts'])==80 and len(affinity['second_review']['records'])==10
    affinity_rows,affinity_gains=affinity_score(affinity['receipts'],blind_sheet(affinity['receipts']),affinity['blind_grades']['labels'])
    assert affinity_rows==affinity['rows'] and affinity_gains==affinity['gains']
    assert affinity_totals(affinity_rows,affinity_gains)==affinity['summary']
    add('functional','E103:cloud:forecast-lock','PASS','docs/evidence/affinity-loop-20261127.json',
        'Committed held-out data, 80 locked solver replies, matched counterfactual views and two blind readings.')
    from bench_shared_evidence import ARMS, summarize
    collab=evidence['E102']
    assert collab['summary']==summarize(collab['rows']) and collab['physical_calls']==96
    assert len({(r['case'],r['arm']) for r in collab['rows']})==8*len(ARMS)
    for r in collab['rows']:
        assert r['correct']==(r['answer']==r['gold']) and r['out_cap']==512
        g=collab['receipts'][r['case']]
        assert g['masked']['first']==g['reveal_only']['first']
    add('functional','E102:cloud:evidence-views','PASS','docs/evidence/shared-evidence-20261127.json',
        'Views, peer-note visibility, shared control drafts, independent oracle and total output caps verified.')
    switch=evidence['E101']
    switch_runs,switch_pairs,cells,choice=bonsai_switch_aggregate(switch['trials'])
    assert (switch_runs,cells,choice)==(switch['rows'],switch['cells'],switch['selected_slots'])
    assert len(switch_pairs)==120 and switch['engine_count_after_sweep']==0
    deployed=switch['deployment']
    assert (deployed['capacity']['host_state_slots'],deployed['capacity']['host_kv_bytes'])==(choice,0)
    assert deployed['normal_launcher_verified'] and deployed['unloaded'] and deployed['reply']=='42'
    assert (switch['engine_sha256'],switch['model_sha256'])==(state['engine_sha256'],state['model_sha256'])
    add('functional','E101:bonsai:paired-session-returns','PASS','docs/evidence/bonsai-switch-20261126.json',
        'Six owned engines exited; exact request, prompt count and reply verified for all switched and contiguous continuations')
    sweep_path='docs/evidence/bonsai-host-kv-20261126.json'
    assert sweep['order_mib']==[0,512,1024,1024,512,0] and sweep['engine_processes_after_sweep']==0
    assert sweep['paired']==host_kv.contrast(sweep['rows'])
    assert sweep['e98_sha256']==sha(ROOT/'docs/evidence/bonsai-window-memory-20261126.json')
    assert sweep['e98_fixture_sha256']==sha(ROOT/'docs/validation/bonsai-window-tools-20261126.json')
    assert len(sweep['workflows'])==len(sweep['observations'])==len(sweep['rows'])==6
    assert (sweep['model_sha256'],sweep['engine_sha256'])==(resource['model_sha256'],resource['engine_sha256'])
    e98_times=[point['elapsed_ms'] for point in resource['rows'] if point['phase']=='load']
    old_gap=max(zip(e98_times,e98_times[1:]),key=lambda pair:pair[1]-pair[0])
    assert list(old_gap)==sweep['e98_load_gap_ms']
    for index,(r,w) in enumerate(zip(sweep['rows'],sweep['workflows']),1):
        assert r['host_kv_mib']==sweep['order_mib'][index-1] and r['block']==1+(index>3)
        assert w['run']==r['run']==index and r['host_kv_mib']*2**20==r['engine_host_kv_bytes']
        obs=sweep['observations'][str(index)]
        assert r['after_shared_bytes']==obs['after']['shared_gpu_bytes']
        assert r['peak_ws_bytes']>=max(x[4] for x in obs['cpu'])
        assert obs['ready']['engine_processes']==obs['after']['engine_processes']==1
        assert abs(obs['gpu']['nvml'][0][2]-r['gpu_armed_bytes'])<=16*2**20
        for counter in ('wddm','nvml'):
            stats=host_kv.gpu_summary(obs['gpu'][counter],r['load_us'])
            assert all(r[counter+'_'+k]==v for k,v in stats.items())
            in_gap=[v for _,end,v in obs['gpu'][counter] if old_gap[0]*1000<=end<=min(r['load_us'],old_gap[1]*1000)]
            assert r[counter+'_samples_in_e98_gap']==len(in_gap)
            assert (r[counter+'_min_bytes_in_e98_gap'],r[counter+'_max_bytes_in_e98_gap'])==(min(in_gap,default=None),max(in_gap,default=None))
        c=w['checks']
        assert (c['successful_writes'],c['second_write_attempts'],c['second_test_dispatches'])==(1,0,1)
        assert c['window_isolation'] and c['paired_write_in_second'] and c['paired_test_receipt'] and c['final_bytes']=='BLUE'
        add('functional',f'E99:host-kv:workflow:{index}','PASS',sweep_path,'Fresh owned engine, file written once, window isolation and paired test receipt')
        add('functional',f'E99:host-kv:load-coverage:{index}',
            'PASS' if r['wddm_max_observation_gap_us']<=500000 else 'FAIL',sweep_path,
            'Independent WDDM samples bracket loading; conservative 500 ms maximum-gap criterion')
    assert resource['engine_processes_after']==0 and resource['owned_process_exited']
    assert resource['before_gpu_bytes']==resource['after_unload_gpu_bytes']
    series=resource['rows']
    assert list(dict.fromkeys(r['phase'] for r in series))==['load','ready','turn1','switch','turn2','after']
    gaps=[b['elapsed_ms']-a['elapsed_ms'] for a,b in zip(series,series[1:])]
    assert min(gaps)>0 and max(gaps)==resource['sampling']['max_gap_ms']
    for name,summary in resource['phases'].items():
        values=[r for r in series if r['phase']==name]
        assert len(values)==summary['samples']
        for key in resource['sampling']['columns'][2:]:
            assert max(r[key] for r in values)==summary['max_'+key]
    workflow_path='docs/validation/bonsai-window-tools-20261126.json'
    workflow=json.loads((ROOT/workflow_path).read_text())
    checks=workflow['checks']
    assert all(checks[k] for k in ('first_wrote_blue','switched_back','first_request_retained','window_isolation',
                                   'paired_write_in_second','paired_test_receipt'))
    assert (checks['successful_writes'],checks['second_write_attempts'],checks['second_test_dispatches'],checks['final_bytes'])==(1,0,1,'BLUE')
    packets=workflow['requests']
    assert len(packets)==5 and all(p['status']==200 for p in packets)
    assert packets[2]['tools']==[] and all(m['role']=='user' for m in packets[2]['messages'])
    assert [m['tool_call_id'] for m in packets[-1]['messages'] if m['role']=='tool']==['c1','c2']
    add('model_capability','E98:bonsai:edit-switch-test','PASS',workflow_path,'Real paired write and test receipts across a window switch; one committed write')
    add('functional','E98:bonsai:unload','PASS','docs/evidence/bonsai-window-memory-20261126.json','Owned engine exited; whole-card memory returned to its prelaunch value')
    attach_path = 'docs/validation/tui-attached-windows-20261126.json'
    attach = json.loads((ROOT / attach_path).read_text())
    scenario = attach['scenario']
    assert scenario['all_three_loaded'] and scenario['complete_messages_equal_after_switch']
    for name, expected, count in [('win-27b','7319',3), ('win-7b','2648',2), ('local','5803',2)]:
        turns = [r for r in scenario['turns'] if r['window'] == name]
        assert [r['turn'] for r in turns] == list(range(1, count+1))
        assert all(r['reply'] == expected for r in turns) and scenario['retained_turns'][name] == count
        add('functional', 'D-TUI:attached_windows:recall:' + name, 'PASS', attach_path,
            'Real PTY, complete per-window messages preserved and distinct synthetic number recalled')
    resident = attach['residency']
    assert resident['same_pid_and_creation_time_all_phases']
    assert set(resident['samples']) == {'before_open','three_windows_loaded','after_tui_exit'}
    for name in ('win-27b','win-7b'):
        points = [phase[name] for phase in resident['samples'].values()]
        assert resident['process_counts_at_each_sample'][name] == 1
        assert points[0]['dedicated_gpu_bytes'] > 0 and len({r['dedicated_gpu_bytes'] for r in points}) == 1
        assert all(r['weight_file_mapped_bytes'] == r['weight_file_resident_bytes'] == 0 for r in points)
        add('functional', 'D-TUI:attached_windows:reuse:' + name, 'PASS', attach_path,
            'Same server process at three samples, dedicated GPU counter unchanged, no mapped weight-file view')
    launch_path = 'docs/validation/inference-gateway-local-20261124.json'
    launch = json.loads((ROOT / launch_path).read_text())
    assert launch['schema_version'] == 1 and launch['kind'] == 'functional' and launch['contract'] == 'D-DIST'
    for case, passed in launch['validation'].items():
        assert passed
        add('functional', 'D-DIST:inference_gateway:launcher:' + case, 'PASS', launch_path,
            'macOS one-command launcher regression with a loopback-only simulated provider')
    wsl_path = 'docs/validation/wsl2-inference-gateway-20261124.json'
    wsl = json.loads((ROOT / wsl_path).read_text())
    assert wsl['schema_version'] == 1 and wsl['kind'] == 'functional' and wsl['contract'] == 'D-DIST'
    assert wsl['platform']['wsl_mode'] == 2
    for case, passed in wsl['local_validation'].items():
        assert passed
        add('functional', 'D-DIST:inference_gateway:wsl2:' + case, 'PASS', wsl_path,
            'Windows 10 host, WSL2 Ubuntu and a loopback-only simulated provider')
    transport = wsl['tailnet_validation']
    assert transport['status'] == 'PASS' and transport['authorized_upstream_calls'] == 1
    assert transport['unauthorized_upstream_calls'] == 0 and transport['wrong_server_name_rejected']
    add('functional', 'D-DIST:inference_gateway:wsl2:tailnet_relay_mtls', 'PASS', wsl_path,
        'Keyless WSL2 controller via Windows OpenSSH loopback and Mac Tailnet with end-to-end mTLS')
    direct_path = 'docs/validation/wsl2-tailnet-direct-20261124.json'
    direct = json.loads((ROOT / direct_path).read_text())
    assert direct['schema_version'] == 1 and direct['kind'] == 'functional' and direct['contract'] == 'D-DIST'
    enrollment = direct['enrollment']
    assert enrollment['same_node_id_and_addresses_after_restart'] and enrollment['private_state_permissions'] == '0600'
    assert not enrollment['accept_dns'] and not enrollment['accept_routes']
    add('functional', 'D-DIST:inference_gateway:wsl2:persistent_tailnet_identity', 'PASS', direct_path,
        'Independent WSL2 Tailnet identity survives a daemon restart with DNS and route acceptance disabled')
    connection = direct['transport']
    assert connection['status'] == 'PASS' and connection['windows_prior_ssh_relay_port_closed']
    assert not connection['mac_relay_used'] and connection['authorized_upstream_calls'] == 1
    assert connection['unauthorized_upstream_calls'] == 0 and connection['same_ca_unapproved_certificates_rejected'] == 1
    assert connection['wrong_gateway_san_rejected'] and connection['mock_receipt_confirmed_by_agentctl']
    add('functional', 'D-DIST:inference_gateway:wsl2:direct_tailnet_mtls', 'PASS', direct_path,
        'Independent WSL2 and Linux Tailnet peers; one mock upstream call with no intermediary Mac relay')
    lan_path = 'docs/validation/mac-windows-lan-mtls-20261124.json'
    lan = json.loads((ROOT / lan_path).read_text())
    assert lan['schema_version'] == 1 and lan['kind'] == 'functional' and lan['contract'] == 'D-DIST'
    topology, cases = lan['topology'], lan['validation']
    assert topology['windows_lan_source_witnessed'] == 3 and not topology['tailnet_and_socks5_used']
    assert cases['authorized_upstream_calls'] == 1 and cases['unauthorized_upstream_calls'] == 0
    assert all(cases[key] for key in ('authorized_agentctl_reply', 'same_ca_unapproved_client_refused',
                                      'wrong_gateway_name_refused', 'fixture_listener_closed'))
    add('functional', 'D-DIST:inference_gateway:wsl2:mac_lan_mtls', 'PASS', lan_path,
        'Windows WSL2 to Mac on the local IPv4 subnet; one mock upstream call and both certificate rejections')
    windows_llama_path = 'docs/validation/mac-windows-llama-20261124.json'
    windows_llama = json.loads((ROOT / windows_llama_path).read_text())
    assert windows_llama['schema_version'] == 1 and windows_llama['kind'] == 'model_capability'
    assert windows_llama['contract'] == 'D-DIST'
    chat = windows_llama['validation']
    assert chat['passed'] and chat['reply'] == '42' and chat['test_listener_confirmed_closed']
    assert not chat['cloud_api_key_used']
    add('model_capability', 'D-DIST:windows_local_llama:mac_lan_ssh', 'PASS', windows_llama_path,
        'Mac agentctl received a true Nemotron 4B reply from native Windows llama-server over existing LAN SSH')
    draft_path = 'docs/validation/lan-draft-prefill-20261125.json'
    draft = json.loads((ROOT / draft_path).read_text())
    assert draft['contract'] == 'D-DRAFT' and draft['kind'] == 'functional'
    assert draft['protocol_regression']['passed'] and draft['live']['measured_pairs_matched'] == 48
    assert draft['live']['direct_mac_tcp_dial'] == 'timed_out' and not draft['live']['ssh_in_data_path']
    add('functional', 'D-DRAFT:editable_prefill:lan_mtls', 'PASS', draft_path,
        'Direct LAN, Windows TCP initiator and TLS server; Qwen3 prompt and generated token IDs matched')
    stable_path = 'docs/validation/lan-draft-stable-prefix-20261125.json'
    stable = json.loads((ROOT / stable_path).read_text())
    assert stable['contract'] == 'D-DRAFT' and stable['kind'] == 'functional'
    assert stable['protocol_regression']['passed'] and stable['live']['matched_triples'] == 48
    assert stable['live']['pause_probe']['passed'] and stable['live']['terminal_passed']
    add('functional', 'D-DRAFT:stable_prefix:lan_mtls', 'PASS', stable_path,
        'Stable draft boundaries and pause promotion on native Windows; aligned cold, whole and stable tokens matched')
    local_edits_path = 'docs/validation/local-draft-edits-20261125.json'
    local_edits = json.loads((ROOT / local_edits_path).read_text())
    assert local_edits['contract'] == 'D-DRAFT' and local_edits['kind'] == 'functional'
    assert local_edits['protocol_regression']['passed'] and local_edits['local']['matched_triples'] == 120
    assert local_edits['local']['terminal_passed']
    add('functional', 'D-DRAFT:indexed_edits:local', 'PASS', local_edits_path,
        'Atomic versioned edits, boundary-sensitive token reuse and local terminal using real Qwen3')
    native_draft_path = 'docs/validation/native-draft-20261125.json'
    native_draft = json.loads((ROOT / native_draft_path).read_text())
    assert native_draft['contract'] == 'D-DRAFT' and native_draft['kind'] == 'functional'
    assert native_draft['direct_binary_passed'] and native_draft['terminal_passed']
    for name in ('cpu', 'metal', 'sanitized'):
        assert len(native_draft['backends'][name]['cases']) == 5
        assert len(native_draft['backends'][name]['protocol']) == 8
    add('functional', 'D-DRAFT:native_local:libllama', 'PASS', native_draft_path,
        'C draft runtime with libllama b10938 on Apple CPU and Metal; matching cold token IDs and direct KV counters')
    stages_path = 'docs/validation/native-draft-prefill-stages-20261125.json'
    stages = json.loads((ROOT / stages_path).read_text())
    assert stages['contract'] == 'D-DRAFT' and stages['kind'] == 'functional'
    for backend in ('cpu', 'metal'):
        cases = stages['backends'][backend]
        assert all(row['cold_match'] for row in cases.values())
        assert cases['middle_pause']['edited_draft']['discarded'] == 0
        assert cases['middle_pause']['pause']['evaluated'] > 0
        assert cases['unexpected_middle']['edited_draft']['discarded'] > 0
    add('functional', 'D-DRAFT:native_local:prefill_stages', 'PASS', stages_path,
        'Native stable-prefix prefill, explicit pause and edit invalidation matched fresh generation')
    review_path = 'docs/validation/cloud-draft-review-20261125.json'
    review = json.loads((ROOT / review_path).read_text())
    assert review['contract'] == 'D-HYBRID' and review['kind'] == 'functional'
    assert review['live_deepseek']['passed'] and review['legacy_native_passed']
    assert len(review['edge_cases']) == 12 and review['sanitizers_passed']
    add('functional', 'D-HYBRID:cloud_sse_native_review', 'PASS', review_path,
        'Live DeepSeek content to local C prefill, terminal gate and malformed-stream rejection')
    adaptive_path = 'docs/validation/adaptive-sse-review-20261125.json'
    adaptive = json.loads((ROOT / adaptive_path).read_text())
    assert adaptive['contract'] == 'D-HYBRID' and adaptive['kind'] == 'functional'
    assert adaptive['legacy_native_passed'] and adaptive['sanitizers_passed']
    assert adaptive['scheduler']['burst'] == adaptive['scheduler']['stopped'] == 0
    assert adaptive['scheduler']['paced'] > 0 and adaptive['scheduler']['quiet'] > 0
    assert adaptive['scheduler']['invalid_streams'] == 2
    add('functional', 'D-HYBRID:adaptive_sse_review', 'PASS', adaptive_path,
        'Paced event reuse, burst coalescing, quiet timer, stop priority and terminal failure paths')
    pipeline_path = 'docs/validation/local-agent-pipeline-20261125.json'
    pipeline = json.loads((ROOT / pipeline_path).read_text())
    assert pipeline['contract'] == 'D-DIST' and pipeline['kind'] == 'functional'
    assert pipeline['checks'] == {'missing_terminal': ['pipe', 'mtls'], 'over_budget_rejected': True}
    assert pipeline['legacy_native_passed'] and pipeline['adaptive_scheduler_passed']
    add('functional', 'D-DIST:local_native_agent_pipeline', 'PASS', pipeline_path,
        'Two native workers over pipe and authenticated loopback; matching tokens, bounded output and terminal gate')
    tail_path = 'docs/validation/pipeline-token-tail-20261125.json'
    tail = json.loads((ROOT / tail_path).read_text())
    assert tail['contract'] == 'D-DIST' and tail['kind'] == 'functional'
    assert tail['binary_sha256'] == evidence['E81']['binary_sha256']
    assert tail['evidence_sha256'] == sha(ROOT/'docs/evidence/pipeline-token-tail-20261125.json')
    assert tail['trace_policy_pairs'] == 3 and tail['invalid_streams'] == 2 and tail['scope_rejection']
    add('functional', 'D-DIST:review_token_trace', 'PASS', tail_path,
        'Trace-on/off model and prompt identity, event order, terminal rejection and per-token stage accounting')
    sweep_path = 'docs/validation/pipeline-threads-20261125.json'
    sweep = json.loads((ROOT / sweep_path).read_text())
    assert sweep['contract'] == 'D-DIST' and sweep['kind'] == 'functional'
    assert sweep['native_checks']['passed_threads'] == [1, 2, 4]
    assert sweep['native_checks']['trace_policy_pairs_per_thread'] == 3
    assert sweep['native_checks']['malformed_streams_per_thread'] == 2
    assert sweep['evidence_sha256'] == sha(ROOT/'docs/evidence/pipeline-threads-20261125.json')
    assert sweep['binary_sha256'] == evidence['E81']['binary_sha256'] == evidence['E82']['binary_sha256']
    matches = sum(r['matched'] for r in evidence['E82']['rows'])
    assert sweep['matches_including_warmup'] == matches
    add('functional', 'D-DIST:review_cpu_threads', 'PASS' if matches == 468 else 'PARTIAL', sweep_path,
        f'Fixed A, varied B at 1/2/4 threads; {matches}/468 tasks matched the E81 token reference')
    naming = json.loads((ROOT/'docs/validation/tool-names-20261116.json').read_text())
    assert naming['schema_version'] == 1 and naming['kind'] == 'functional' and naming['contract'] == 'D-NAME'
    for key in ('unit_normal', 'unit_sanitizers', 'cli_normal', 'cli_sanitizers', 'native', 'native_cli', 'default_regression'):
        assert naming['validation'][key]['passed'], key
        add('functional', 'D-NAME:'+key, 'PASS', 'docs/validation/tool-names-20261116.json:validation.'+key,
            'Portable HTTP names; legacy calls retained; fixed catalog; recorded source/build hashes; not model quality or performance')
    for key in ('unit_normal', 'unit_sanitizers'):
        assert naming['validation'][key]['assertions'] == 84
    for key in ('cli_normal', 'cli_sanitizers'):
        assert len(naming['validation'][key]['cases']) == 12 and all(c['passed'] for c in naming['validation'][key]['cases'])
    assert naming['validation']['native_cli']['names'] == ['fs.grep', 'fs.list', 'fs.read']
    add('not_validated', 'D-NAME:deferred_loading', 'NOT_IMPLEMENTED', 'docs/design/tool-names-v1.md',
        'Boundary and acceptance design only; no provider-native discovery/loading or cache/latency claim')
    for case in evidence['E59']['validation']['unit_sanitizers']['cases']:
        add('security','E59:'+case,'PASS','E59:validation.unit_sanitizers','Version/unique block/old-source protection; actual concurrent processes and test-only injected I/O failures; no runtime bypass')
    for case in evidence['E59']['validation']['cli_suites']['suites']:
        add('functional','E59:cli_'+case,'PASS','E59:validation.cli_suites','Dynamic actual-read versions with deterministic decisions; no model quality claim')
    for task in evidence['E60']['tasks']:
        add('model','E60:'+task['case'],'PASS','E60:tasks','Real user-selected DeepSeek Flash, actual CLI and independently verified exact file bytes; n=3 synthetic tasks only')
    add('negative','E59:edit_cost','RETAINED','E59:rows;paired_summary','64KiB successful edits add5.6-5.8ms; same adds2.9ms; no stable read speedup or free-security claim')
    add('diagnostic','E61:text_policy','MEASURED','E61:rows;summary','Metadata/lock versus0/1/16 synthetic-secret full scans; isolated medians not additive task decomposition')
    for case in evidence['E58']['validation']['controller_sanitizers']['cases']:
        add('security','E58:'+case,'PASS','E58:validation.controller_sanitizers','Single fs.read candidate; exact args/epoch/file-version adoption; current file/content policy; no commands/network')
    for case in evidence['E58']['validation']['native_sanitizers']['cases']:
        add('functional','E58:'+case,'PASS','E58:validation.native_sanitizers','Real0.6B KV/template correctness only; single-owner probe; no hit-rate/speed claim')
    add('pending','E58:target_model_quality_and_performance','NOT_MEASURED','E58:limits','WSL2/CUDA and larger-model off/on tasks pending; failures/negative pairs retained by prepared runner')
    add('negative','E58:tiny_model_budget','RETAINED','E58:validation.model_negative_smoke','One sanitized0.6B synthetic pair: both main branches exhaust256 tokens with equal output; on predicts/reads but cancels without publication. Not a hit-rate or speed estimate.')
    for case in evidence['E57']['validation']['recipe_sanitizers']['suites']:
        add('security','E57:'+case,'PASS','E57:validation.recipe_sanitizers','Private one-task PCH lifecycle; cold preparation included; no new permissions or skipped validation')
    add('negative','E56:E55_implicit_target','CONFOUNDED','E56:implicit_target_identity','Old E55 default deployment target26.0 off versus10.4 on; old evidence unchanged, new controls explicitly use26.0')
    add('performance','E56:compiler_header_split','MEASURED','E56:rows;pairs','270 fixed-target stage/cache controls; header opens versus preprocessed input; default PCM absent')
    add('negative','E56:cold_caches','RETAINED','E56:rows','Module and stat-cache cold costs retained; private PCH single-use versus three-use costs separated')
    add('security','E57:group_candidate','PASS','E57:validation.candidate_os;group_equivalence','Experimental generated6-group union passes15 OS suites and differential corpus; not a new grant')
    add('performance','E57:new_tasks','MEASURED','E57:rows;pairs','180 actual CLI tasks,4 new cases,5 modes,2 warmups+7 evaluation blocks; no historical benefit accumulation')
    for case in evidence['E55']['validation']['sandbox_sanitizers']['suites']:
        add('security','E55:'+case,'PASS','E55:validation.sandbox_sanitizers','Explicit environment binding grants no files/network; original boundary and parent protection remain')
    add('sanitizer','E55:compatibility','PASS','E55:validation','561 C,15 OS,12 policy,8 foundation,14K Native,16 Stream,72 output; upstream libraries not instrumented')
    add('performance','E54:cache_and_launch','MEASURED','E54:rows;pairs;ipc_rows','126 main plus70 direct-API rows; cache invalidation/reuse causal control; IPC totals not full xcodebuild waiting')
    add('negative','E54:nolog_and_sdk_only','RETAINED','E54:rows;development_failures','No-log does not remove seconds-scale regression; SDKROOT alone insufficient; sample produced no call stacks')
    add('performance','E55:fresh_tasks','MEASURED','E55:rows;pairs','108 actual CLI tasks,3 new workloads,4 modes,2 warmups+7 evaluation blocks; unchanged permissions, explicit binding only')
    for case in evidence['E53']['validation']['sandbox_sanitizers']['suites']:
        add('security','E53:'+case,'PASS','E53:validation.sandbox_sanitizers','Final OS file/network policy and cxf startup-environment protection; explicit off positive control retained')
    add('sanitizer','E53:native_and_process','PASS','E53:validation','542 C checks, prior12/8 suites,14K Native,16 Stream and72 output checks; fixed upstream libraries not instrumented')
    add('negative','E52:parent_environment_gap','SUPERSEDED','E53:host_environment_control','E52/narrow-sysctl-only still exposed synthetic parent environment. E53 verifies host redaction before enabling restricted commands; other same-UID hosts remain outside the boundary.')
    add('performance','E53:final_matched_overhead','MEASURED','E53:rows;pairs','Current runtime230 rows /93 pairs, cost-positive; E52 not relabeled as final performance')
    for case in evidence['E52']['validation']['sandbox_sanitizers']['suites']:
        add('security','E52:'+case,'PASS','E52:validation.sandbox_sanitizers','OS file/network restriction, explicit grants, links/fd/descendant/rename protection; synthetic files and local receivers')
    add('sanitizer','E52:policy_and_process','PASS','E52:validation.c_sanitizers','542 rule/fd/lifecycle checks; existing445 policy checks and prior suites retained')
    add('sanitizer','E52:native_regression','PASS','E52:validation.native_sanitizers','14K,16 Stream and72 output cases; deterministic CLT Stream fixture, actual timeout receipts independently checked')
    add('negative','E52:loopback_candidate','REJECTED','E52:loopback_negative_control','localhost SBPL candidate also admitted a local non-loopback interface; removed, not shipped')
    add('performance','E52:matched_overhead','MEASURED','E52:rows;pairs','230 rows including44 warmups;93 evaluation pairs; cost-positive on-minus-off, all negative values retained')
    for case in evidence['E51']['validation']['http_sanitizers']['suites']:
        add('security', 'E51:'+case, 'PASS', 'E51:validation.http_sanitizers', 'Synthetic secrets, real loopback HTTP/files/processes; expected refusals and normal tool loop; no universal DLP/sandbox claim')
    add('sanitizer', 'E51:protected_files_and_egress', 'PASS', 'E51:validation.policy_sanitizers', '445 file/path/secret/scope/capacity checks under ASan/UBSan')
    add('sanitizer', 'E51:foundation_regression', 'PASS', 'E51:validation.foundation_sanitizers', 'Eight prior foundation suites revalidated with explicit local scope and credential-safe inheritance marker')
    add('sanitizer', 'E51:native_regression', 'PASS', 'E51:validation.native_sanitizers', '14K, Stream and output compatibility including Native input/prefill secret rejection; fixed upstream libraries not instrumented')
    for case in evidence['E50']['validation']['http_sanitizers']['suites']:
        add('functional', 'E50:'+case, 'PASS', 'E50:validation.http_sanitizers', 'Scripted primary/local HTTP providers; real files/processes; no model quality or speed claim')
    add('sanitizer', 'E50:guarded_edit_and_environment', 'PASS', 'E50:validation.basic_sanitizers', 'ASan/UBSan file editing and clean/inherit fork/spawn process checks')
    add('sanitizer', 'E50:native_regression', 'PASS', 'E50:validation.native_sanitizers', '14,357-token Native, 16 Stream cases and72 output cases; prebuilt upstream libraries not instrumented')
    add('implementation', 'native_context', 'PASS', 'E03:runs', 'Shared tokens, revisions, rollback, OOM, lifetime, independent libllama reference, capacity retry')
    add('implementation', 'chat_tokens_and_actions', 'PASS', 'E04:runs; E09:validation', 'Upstream token oracle and parser; 256 byte/escape corpora; Chinese tokenizer retry')
    add('implementation', 'long_context_14357_tokens', 'PASS', 'E11:validation.native_chat_sanitized_output', 'Independent full upstream tokenization and cached greedy result')
    add('executor', 'scripted_read_fail_fix_pass_read', 'PASS', 'E04:runs', 'Real tools and model prefill; action selection supplied by test script')
    for eid, name in [('E10', 'kv_worker'), ('E11', 'stream_pipeline')]:
        for row in samples(evidence, eid, kind='correctness'):
            for case in row['cases']:
                add('implementation', name+':'+case, 'PASS' if row['passed'] else 'FAIL', eid+':rows.correctness', 'Functional acceptance, not a performance sample')
    for key in ('replay_cli', 'native_cli'):
        data = evidence['E11']['validation'][key]
        cases = data.get('results', []) if isinstance(data, dict) else data
        for case in cases:
            add('cli', key+':'+case['case'], 'PASS' if case['passed'] else 'FAIL', 'E11:validation.'+key,
                'Expected exit='+str(case['exit'])+'; expected rejection can pass with a nonzero exit')
    add('regression', 'default_make_test', 'PASS', 'E11:validation.default_regression', 'Recorded at the measured revision; no inference benchmark rerun during report consolidation')
    add('sanitizer', 'native_chat_kv_stream', 'PASS', 'E11:validation', 'ASan/UBSan on cxf/adapters; precompiled llama/common/Metal libraries not instrumented')
    add('implementation','cost_estimator','PASS','E13:validation.unit','Profile isolation, invalid state atomicity, unseen synthetic workloads, bounded window and speed-drift correction')
    add('sanitizer','cost_estimator_asan_ubsan','PASS','E13:validation.sanitizers','Standalone C estimator and unit test')
    add('regression','default_make_test_after_cost','PASS','E13:validation.default_regression','Current estimator change; local loopback enabled, no GPU test running concurrently')
    add('implementation','cost_real_model_21_shapes','PASS','E13:rows.correctness','Canonical IDs, fresh-KV greedy, exact evaluated token/batch counts; estimator never changes inference')
    add('implementation','roofline_estimator','PASS','E14:validation.unit','Hand-derived FLOPs/bytes, GQA, chunk logits, missing rates, atomic failures and calibrated unseen shapes; original cost regression')
    add('sanitizer','roofline_asan_ubsan','PASS','E14:validation.sanitizers','C cost/roofline and unit tests')
    add('regression','default_make_test_after_roofline','PASS','E14:validation.default_regression','Completed before GPU performance run; local loopback enabled')
    add('implementation','roofline_real_model_21_shapes','PASS','E14:rows.correctness','Fresh-KV greedy, canonical tokens, exact token/batch counts; microprobe output verified')
    add('implementation','roofline_diagnosis','PASS','E15:validation.unit','Last-layer FFN pruning hand counts, original semantics and failure atomicity; E14 147-row independent arithmetic audit')
    add('sanitizer','roofline_diagnosis_asan_ubsan','PASS','E15:validation.sanitizers','C cost/roofline unit suites')
    add('regression','default_make_test_after_diagnosis','PASS','E15:validation.default_regression','Completed before performance; estimator only, inference/scheduling unchanged')
    add('implementation','diagnosis_real_model_21_shapes','PASS','E15:rows.correctness','Fresh-KV greedy and token/batch oracles; dependent primitive output checks and separated depth ranges')
    for eid in ['E16','E17']:
        add('implementation',eid+':shape_estimator','PASS',eid+':validation.unit','Interpolation hand counts, kernel boundary, advancing chunk context, extrapolation and atomic failures')
        add('sanitizer',eid+':shape_asan_ubsan','PASS',eid+':validation.sanitizers','C cost/roofline unit suites')
        add('regression',eid+':default_make_test','PASS',eid+':validation.default_regression','Completed before GPU timing')
        add('implementation',eid+':60_fresh_shapes','PASS',eid+':rows.correctness','Two batch limits, fresh KV greedy, canonical tokens and token/batch checks; fair prequential replay')
    add('implementation','E19:residual_calibration','PASS','E19:validation.unit','Analytic normalized ridge, collinear/zero features, signed correction, window/drift, profile and failure atomicity')
    add('sanitizer','E19:residual_asan_ubsan','PASS','E19:validation.sanitizers','Residual and shape estimator C unit suites')
    add('regression','E19:default_make_test','PASS','E19:validation.default_regression','Completed before GPU timing')
    add('implementation','E19:78_fresh_shapes','PASS','E19:rows.correctness','Two unseen batch limits, equal-label/interleaved coverage, new context/token shapes, canonical IDs/greedy/batch counts')
    add('implementation','E20:kalman','PASS','E20:validation.unit','Analytic gain/Joseph covariance, read-only prediction, EWMA equivalence, step and spike propagation, profile/range/atomic failure')
    add('sanitizer','E20:kalman_asan_ubsan','PASS','E20:validation.sanitizers','Standalone C Kalman tests')
    add('regression','E20:default_make_test','PASS','E20:validation.default_regression','Completed before native timing')
    add('implementation','E20:78_fresh_shapes','PASS','E20:rows.correctness','Fresh context/token grid, token/greedy/batch oracles; filter C replay checked independently in Python')
    add('implementation','E21:actual_tool_flow','PASS','E21:rows.correctness','Single owner, borrowed Native, cancellation/drain, real read and fail/repair/pass tools, canonical IDs and fresh greedy reference')
    add('sanitizer','E21:native_asan_ubsan','PASS','E21:validation.native_sanitizers','Tool preparation + existing Native/14K/KV/Stream regression; measured source hashes retained')
    add('regression','E21:default_make_test','PASS','E21:validation.default_regression','Completed before performance run')
    add('implementation','E21:cli_integration','PASS','E21:validation.cli_integration','Explicit native CLI option wraps registered test.run; model capability is separate')
    probe=evidence['E21']['validation']['model_cli_probe']
    add('model_capability','E21:native_cli_tool_probe','FAIL' if not probe['passed'] else 'PASS','E21:validation.model_cli_probe','Single0.6B probe emitted bare JSON as prose; no actual tool executed. Preserved separately from deterministic CLI and timing')
    add('implementation','E22:stage_trace','PASS','E22:validation','Same-clock parent process trace, exact adjacent-stage partition and old-strategy controls; past-label ETA replay')
    add('sanitizer','E22:stage_trace_asan_ubsan','PASS','E22:validation','Tool/KV acceptance and trace executor semantics before timing')
    add('implementation','E27:resident_multitool','PASS','E27:validation','Six actual read/test-fail/write/test-pass/read/test-pass calls; resident prefixes, direct vs wrapper,12 fresh references; save/evict/restore all zero')
    add('implementation','E28:resident_real_process_stream','PASS','E28:validation','12 complete units from real CPU/file process without sleep;84 canonical/greedy task checks,4 fresh references after normal close, no snapshots')
    add('validation_setup','E28:initial_oracle_capacity','FAIL','E28:validation.initial_qualification_failure','Diagnostic second full KV reference exceeded shared8192 capacity;9 completed sanitizer tasks excluded; reference moved after normal close without workload/capacity change')
    add('sanitizer','E27_E28:normal_resident','PASS','E27/E28:validation','Final flow/stream ASan; Native14K, existing Stream and default regressions; no snapshot/evict test required this round')
    add('implementation','E26:main_launch_and_incremental','PASS','E26:validation','New main/compute bounds, same-artifact rerun with matching exit, real correction rebuild, unchanged-source reuse, three fresh-KV reference prompts')
    add('sanitizer','E26:new_task_driver','PASS','E26:validation.sanitizers','ASan/UBSan new workload/driver; same production runtime as E25 prior full regressions')
    add('implementation','E25:unlink_hold','PASS','E25:validation','Owner-only retained fd; snapshot slot/budget held until last close; live-ticket and duplicate rejection, stale restore refusal, cancellation and final cleanup')
    add('sanitizer','E25:resource_phase_driver','PASS','E25:validation','ASan/UBSan Native14K/KV/Stream and actual CLI once plus default regression before isolated timing')
    add('implementation','E24:early_snapshot_release','PASS','E24:validation','Ticket drained before early drop; timer/inflight/ready cancellation, tool exception, snapshot reuse, token and fresh-greedy oracle')
    add('sanitizer','E24:asan_ubsan_and_cli','PASS','E24:validation','Native/14K/KV/Stream; actual CLI early release executes tool once; default regression passed before timing')
    add('implementation','E23:progress_and_spawn','PASS','E23:validation','Epoch/duplicate/time-bound progress, no-event fallback, cancellation, Native token/fresh-greedy oracle, one tool execution')
    add('sanitizer','E23:asan_ubsan_legacy','PASS','E23:validation.sanitizers','Current progress/spawn plus Native/14K/KV/Stream and CLI routing')
    add('regression','E23:default_make_test','PASS','E23:validation.default_regression','New macOS spawn backend: stdout/stderr/cwd/timeout/process group and existing regression before timing')
    add('implementation','E29:actual_cli_output','PASS','E29:rows; validation','Real CLI/store/test.run,192 actual tool invocations,256 full-token oracles, exact off/on transcript and canonical hashes; scripted actions, resident KV')
    add('sanitizer','E29:output_native_stream','PASS','E29:validation','Output13 cases, CLI16 tasks, Native14357-token and original Stream ASan/UBSan; default regression')
    probe=evidence['E29']['validation']['production_model_probe']
    add('model_capability','E29:production_native_tool_probe','PASS' if probe['passed'] else 'FAIL','E29:validation.production_model_probe','Single0.6B production completion failed Native format validation (rc7); zero actual tools; separate from deterministic-choice CLI timing')
    add('validation_setup','E29:initial_cli_qualification','FAIL','E29:validation.initial_qualification_failure','Initial CLI newline changed first user message and safely invalidated prefix; first collector expected tool-only executed count; failures preserved, no performance samples')
    add('implementation','E31:matched_isolation','PASS','E31:validation','13 ASan unit cases;40 CLI tasks; thread/token controls preserve final canonical/greedy')
    add('implementation','E33:process_attribution','PASS','E33:validation','Child CPU/wall, EOF waits, callback and worker observations; matched controls')
    add('implementation','E36:contention','PASS','E36:validation','13 native sanitizer cases and40 actual CLI tasks; same growth gate and CPU/decode observations')
    add('implementation','E38:decode_scheduler','PASS','E38:validation','22 sanitizer cases,32 real CLI tasks, Mach unit calibration and decode/sync accounting')
    add('implementation','E65:serial_segments','PASS','E65:validation','138 normal/SAN assertions;13 normal/SAN CLI cases;3 span checks; default regression')
    for label in ['correctness','correctness_sanitized']:
        for r in evidence['E66'][label]['cases']:
            add('protocol_validation',f"E66:{label}:{r['backend_name']}:{r['case']}",'PASS' if r['correct'] else 'FAIL',f'E66:{label}','Independent strict JSON/UTF-8/protocol oracle; exact action bytes; finite synthetic cases')
    for label in ['cli_validation','cli_validation_sanitized']:
        for r in evidence['E66'][label]:
            add('security_and_tools',f"E66:{label}:{r['backend']}:{r['suite']}:{r['case']}",'PASS' if r['passed'] else 'FAIL',f'E66:{label}','Unchanged permissions and OS sandbox; legacy malformed metadata failures remain open')
    for label in ['correctness','correctness_sanitized']:
        for r in evidence['E67'][label]['rows']:
            add('protocol_validation',f"E67:{label}:{r['mode']}:{r['case']}",'PASS' if r['correct'] else 'FAIL',f'E67:{label}','Frozen independent oracle; new default full validation, unchanged failure output and recovery')
    for label,validation in evidence['E67']['cli_validation'].items():
        for r in validation['cases']:
            add('security_and_tools',f"E67:{label}:{r['suite']}:{r['case']}",'PASS' if r['passed'] else 'FAIL','E67:cli_validation','Actual pure-C CLI, unchanged permissions, bad-response zero tools then same-REPL good task')
    for label,validation in evidence['E68']['cli_validation'].items():
        for r in validation['cases']:add('security_and_tools',f"E68:{label}:{r['suite']}:{r['case']}",'PASS' if r['passed'] else 'FAIL','E68:cli_validation','Existing permission/data/OS constraints retained; normal/SAN EOF-event candidate')
    add('regression','E68:default_exit_wait','PASS','E68:validation','Full default regression; default non-tail EOF-before-exit, nonzero exit, once-only, short buffer, timeout kill and30-exit loops also under ASan/UBSan')
    for label,validation in evidence['E69']['cli_validation'].items():
        for r in validation['cases']:add('security_and_tools',f"E69:{label}:{r['suite']}:{r['case']}",'PASS' if r['passed'] else 'FAIL','E69:cli_validation','Normal/full SAN candidate permissions/recovery; candidate later rejected for default on performance')
    add('regression','E69:final_default','PASS','E69:validation','Final default HTTP byte-identical to E68; full default regression, numeric/localhost wire and denied addresses')
    add('performance_gate','E69:numeric_candidate','NOT_ADOPTED','E69:candidate_pairs','Provider median -0.2635ms, full median +0.2395ms;20/36 slower; all negatives preserved')
    for label,result in evidence['E70']['os_validation'].items():
        for case in result['cases']:add('security_and_tools',f'E70:{label}:{case}','PASS','E70:os_validation','Actual restricted OS gates; original grants/denials retained')
    add('security','E70:C_and_equivalence','PASS','E70:c_validation;equivalence','561 normal and561 full SAN C checks;460-path differential;72 original patterns to6 bounded groups')
    add('diagnostic_gate','E70:initial_custom_OFF','FAIL_FIXED','E70:failures_and_limits','Experiment-only launcher initially replaced explicit OFF control; fixed conditional, all15 suites rerun; default unchanged')
    for t in evidence['E65']['tasks']:
        add('model_capability',f"E65:{t['case']}:{t['rep']}:{t['mode']}",'PASS' if t['passed'] else 'FAIL','E65:tasks','Strict bytes, observed dispatches, real exit status and finished task; finite different strategies')
    add('implementation','E64:mechanism_audit','PASS','E64:mechanism_cases','6 normal and6 SAN cases; expected absence of short-circuit and opaque-script resume retained')
    for t in evidence['E64']['tasks']:
        add('model_capability',f"E64:{t['case']}:{t['rep']}",'PASS' if t['passed'] else 'FAIL','E64:tasks','Frozen strict oracle; component math/text diagnostics separate')
    add('implementation','E62:cloud_observe','PASS','E62:validation','64 capability combinations,16 forwarding/error paths,normal andASan/UBSan traced CLI plus full default regression')
    add('model_acceptance','E62:real_cloud_readonly','PASS','E62:tasks','20 real synthetic tasks/50 requests; same tools,immutable files,39/refusal markers; not general capability')
    add('implementation','E40/E41:idle_source','PASS','E40:validation;E41:validation','32 model fixtures,96 actual tools and384 producer controls; model CPU sampled without other PID inventory')
    add('implementation','E42/E43:metal_timeline','PASS','E42:validation;E43:validation','30 native sanitizer cases and48 actual CLI tasks each; per-buffer timestamps, completion-marker and bare controls; diagnostics only')
    add('implementation','E47/E48/E49:isolation_quantum','PASS','E47:validation;E48:validation;E49:validation','Same-capacity CLI controls, pressure/fresh-greedy isolation and larger-quantum timeout/cancel checks; final14K/Stream/default acceptance')
    add('implementation','E45/E46:tail_capacity','PASS','E45:validation;E46:validation','Matched device/notification controls and rotating fresh capacity validation; all negative pairs and allocation costs retained')
    add('implementation','E44:tail_coalescing','PASS','E44:validation','Budget, default reset, canonical/greedy, actual CLI and long-context/Stream/default acceptance; strict synchronized public returns')
    add('implementation','E39:deferred_sync','PASS','E39:validation','30 sanitizer cases,32 real CLI tasks; 14,357-token deferred native and full strict Stream/default regression')
    add('implementation','E37:lazy_consumer','PASS','E37:validation','22 eager/lazy sanitizer cases and24 actual CLI tasks; no eligible burst growth means no consumer')
    add('implementation','E35:exit_race','PASS','E35:validation','Bounded 1ms retry only after ESRCH or NOTE_EXIT; original modes retained')
    add('implementation','E34:exit_event','PASS','E34:validation','Optional macOS NOTE_EXIT wait; timeout/once semantics and six-mode actual CLI checks')
    add('implementation','E32:growth_gate','PASS','E32:validation','13 ASan cases;24 CLI tasks;42 evaluated burst tools perform zero speculative updates; default regression passed')
    probes = evidence['E04']['capability_probes']
    for case in probes['results']:
        if case['case'].startswith('real-'):
            add('model_capability', case['case'], 'PASS' if case['passed'] else 'FAIL', 'E04:capability_probes', case['scope']+'; n=1')
    for case in evidence['E12']['cases']:
        add('historical_model_capability', case['id'], 'FAIL', 'E12:cases', case['observation']+'; n=1; raw logs private')
    for name, detail in [
        ('native_windows_cuda', 'No build or performance acceptance on the second machine'),
        ('live_cloud_sse', 'Controlled replay only; no provider-specific SSE integration'),
        ('general_agent_scheduling', 'E21 opt-in serial native test.run wrapper only; no general multi-consumer, HTTP/cloud or cold-start scheduler'),
        ('physical_kv_buffer_release', 'Logical cells reusable, preallocated KV buffer size unchanged'),
        ('cold_ssd_and_tail_latency', 'Warm OS cache; n=7 does not support p95/p99 or stability claims'),
        ('general_coding_or_summary_quality', '0.6B used as compatibility vehicle, no capability benchmark')]:
        add('not_validated', name, 'NOT_MEASURED', 'E10:limits; E11:limits', detail)
    return rows


def inventory(evidence):
    """Metadata only: never import private config, argv, model paths or traces."""
    official = {directory: eid for eid, _, _, _, _, directory in SPECS if directory}
    candidates = []
    for folder in sorted((ROOT/'build').iterdir()):
        if not folder.is_dir() or not folder.name.startswith(('llama-context-', 'llama-native-', 'native-chat-',
                'native-template-', 'context-memory-', 'direct-messages-', 'jinja-values-', 'kv-worker-',
                'stream-', 'cost-estimator-', 'roofline-estimator-', 'cost-shapes-', 'roofline-diagnose-', 'frozen-calibration-', 'kalman-cost-', 'tool-prepare-', 'tool-timing-', 'tool-taskcost-', 'tool-isolate-', 'tool-launch-', 'resident-', 'output-', 'tool-output-', 'model-idle-', 'device-isolation-', 'restore-timing-', 'restore-balance-', 'basic-agent-live-', 'qwen-basic-', 'versioned-edit-', 'cloud-observe-', 'action-granularity-', 'segment-', 'json-compare-', 'json-cli-', 'yyjson-default-', 'json-latency-', 'cli-latency-', 'launch-stages-')):
            continue
        files = sorted(p.name for p in folder.iterdir() if p.is_file() and
                       (p.suffix == '.jsonl' or p.name in ('manifest.json','results.json','report.json') or p.name.endswith('-summary.json')))
        if folder.name in official:
            status, reason = 'official', 'Preserved in public evidence '+official[folder.name]
        elif 'sanitized' in folder.name or '-cli' in folder.name:
            status, reason = 'validation_or_probe', 'Correctness/CLI evidence; not extra independent performance samples'
        elif folder.name.startswith(('qwen-basic-', 'basic-agent-live-')):
            status, reason = 'historical_capability_probe', 'Failure summarized in E12; private raw logs/config excluded'
        else:
            status, reason = 'development_or_superseded', 'Kept out of final aggregates; metadata inventory only'
        if folder.name.startswith('segment-') and folder.name not in official:
            status,reason='validation_or_probe','E65 serial-segment functional, sanitizer or failed fixture/build stage; private traces/configs excluded'
            if folder.name=='segment-cli-first-20261102':status,reason='incomplete_failed','Outer sandbox denied loopback bind; host retry retains default tool OS isolation'
        if folder.name.startswith(('json-compare-','json-cli-')) and folder.name not in official:
            status,reason='validation_or_probe','E66 build/correctness/copy/memory/actual CLI auxiliary evidence; no private logs/configs or dependency binaries included'
            if folder.name in ['json-compare-measured-20261113','json-compare-measured-final-20261113']:
                status,reason='superseded_control','E66 retains all numeric rows outside main summaries: owner-allocation control correction or short correctness-process overlap at start'
        if folder.name.startswith('yyjson-default-') and folder.name not in official:
            status,reason='validation_or_probe','E67 pure-C build, allocator/correctness, security, CLI or memory auxiliary data; private raw files excluded'
        if folder.name.startswith('json-latency-') and folder.name not in official:
            status,reason='validation_or_probe','E68 diagnostic/observer/cold-start controls, micro replay, new-task smoke or correctness; raw logs/configs excluded'
            if folder.name in ['json-latency-diagnostic-20261113','json-latency-smoke-20261113','json-latency-qualify-20261113']:
                status,reason='failed_or_superseded','E68 allocator-macro build failure or missing observer due to wrong object substitution; not mechanism proof'
        if folder.name.startswith('cli-latency-') and folder.name not in official:
            status,reason='validation_or_probe','E69 synthetic provider/startup/tool controls or correctness; configs and raw logs excluded'
            if folder.name=='cli-latency-correctness-san-20261113':status,reason='failed_or_superseded','Started before build completed; missing probe; completed serial rerun qualifies'
        if folder.name.startswith('launch-stages-') and folder.name not in official:
            status,reason='validation_or_probe','E70 startup/profile/cold/signing or security controls; private traces and binaries excluded'
            if folder.name=='launch-stages-cpp-fresh-20261113':status,reason='included_auxiliary','E70 primary rows include66 new fixed-target C++ task controls'
        if folder.name.startswith('action-granularity-') and folder.name not in official:
            status,reason='validation_or_probe','E64 synthetic mechanism/source qualification or1 upstream payload diagnostic; private traces and response contents excluded'
            if folder.name in ['action-granularity-fixtures-first-20261102','action-granularity-fixtures-final-20261102']:
                status,reason='validation_failed','Outer loopback bind denied or fixture used write_new outside create deployment; original failures preserved, no performance samples'
        if folder.name.startswith('cloud-observe-') and folder.name not in official:
            status,reason='validation_or_probe','E62/E63 source qualification or synthetic correctness; no private traces/configuration content included'
        if folder.name.startswith('versioned-edit-') and folder.name not in official:
            status,reason='validation_or_probe','E59-E61 correctness, sanitizer, connectivity or source qualification; private configuration/trace/log content excluded'
        if folder.name.startswith(('output-metal-','tool-output-metal-','output-notify-','tool-output-notify-','output-coalesce-')) and folder.name not in official:
            status,reason='development_or_superseded','Metal observer development or qualification; not extra performance samples; build failures and successful qualification described in CHANGELOG'
        metal_failures={
            'output-metal-qualified-20261031':'ObjC runtime Method typedef collided with local alias; compilation failed',
            'output-metal-qualified2-20261031':'Alias rename also changed ObjC method lookup names; compilation failed',
            'tool-output-metal-final-20261031':'Alias rename also changed ObjC method lookup names; compilation failed',
            'output-metal-qualified5-20261031':'Weak observer linkage failed in ordinary native CLI; replaced by explicit per-engine callback',
            'tool-output-metal-final4-20261031':'Weak observer linkage failed in ordinary native CLI; no performance',
            'output-notify-qualified-20261031':'Metadata JSON string escaping compile error; no measurements',
            'tool-output-notify-final-20261031':'Metadata JSON string escaping compile error; no measurements'}
        if folder.name in metal_failures:status,reason='validation_failed',metal_failures[folder.name]
        if folder.name in ('output-metal-qualified6-20261031','output-notify-qualified2-20261031','output-coalesce-qualified-20261031'):
            status,reason='validation_or_probe','ASan/UBSan unit and48 actual CLI tasks, excluded from performance; source/archive hashes recorded separately'
        if folder.name in ('output-contention640-qualified-20261031','output-device-isolation-qualified-20261031','output-coarse640-qualified-20261031','output-coarse640-long-20261031','output-coarse640-stream-20261031'):
            status,reason='validation_or_probe','E47-E49 SAN/fresh-greedy/CLI/long/Stream acceptance, not performance samples'
        if folder.name in ('output-tailwait-qualified-20261031','output-capacity-qualified-20261031','output-capacity-long-20261031','output-capacity-stream-20261031'):
            status,reason='validation_or_probe','E45/E46 sanitizer or actual capacity/long/Stream acceptance, excluded from performance'
        if folder.name in ('output-coalesce-long-20261031','output-coalesce-stream-20261031'):
            status,reason='validation_or_probe','Final E44 long-context coalescing or strict Stream sanitizer acceptance, not performance samples'
        if folder.name in ('output-decode-qualified-20261031','tool-output-decode-final-20261031'):
            status,reason='validation_failed','Private header include path missing; compilation failed; no measurements; corrected in qualified2/final2'
        if folder.name in ('output-reap-qualified-20261031','tool-output-reap-final-20261031'):
            status,reason='validation_failed','Darwin CLOCK_MONOTONIC_RAW hidden by POSIX feature macro; compile failed; no measurements; corrected with _DARWIN_C_SOURCE'
        elif folder.name in ('output-reap-qualified2-20261031','output-event-qualified-20261031','output-race-qualified-20261031','output-contention-qualified-20261031','output-lazy-qualified2-20261031','output-decode-qualified2-20261031','output-drain-qualified-20261031','output-drain-long-20261031'):
            status,reason='validation_or_probe','ASan/UBSan unit and actual CLI policy checks; excluded from performance'
        if folder.name == 'output-qualified-20261031':
            status,reason='validation_failed','Sandbox Metal unavailable; local13 unit cases passed; initial actual CLI collector count assertion failed and first-user newline invalidated prefix; retained outside timing'
        elif folder.name == 'output-model-cli-20261031':
            status,reason='model_capability_probe','Production0.6B Native format error rc7; zero actual tools; retained separately from fixed-choice CLI execution/timing'
        elif folder.name in ('output-qualified2-20261031','output-qualified3-20261031'):
            status,reason='validation_or_probe','Output correctness/ASan, actual CLI, Native14K and Stream acceptance; excluded from performance'
        elif folder.name == 'resident-qualified-20261031':
            status,reason='validation_failed','First streaming fresh-KV oracle exceeded shared8192 slot capacity;9 sanitizer task rows completed, excluded from performance; final oracle follows normal stream close'
        elif folder.name == 'tool-timing-qualified-20261031':
            status,reason='build_failed','Collector used an unavailable common_json method; no native timing; kept private compile evidence'
        elif folder.name in ('tool-timing-qualified2-20261031','restore-balance-qualified-20261031','restore-balance-cli-20261031','tool-taskcost-qualified-20261031','tool-taskcost-cli-20261031','tool-isolate-qualified-20261031','tool-isolate-cli-20261031','tool-launch-qualified-20261031','resident-qualified2-20261031','resident-qualified3-20261031'):
            status,reason='validation_or_probe','Stage/progress/spawn sanitizer or deterministic CLI acceptance, not performance samples'
        if folder.name == 'tool-prepare-dev-20261031':
            status,reason='build_failed','Initial collector C/C++ linkage failure before native run; compile artifacts retained, no performance samples'
        elif folder.name == 'tool-prepare-dev2-20261031':
            status,reason='development_or_superseded','First real-tool acceptance; final cancellation cutoff and collector validation are in later qualification'
        elif folder.name in ('tool-prepare-qualified-20261031','tool-prepare-qualified2-20261031','tool-prepare-cli-qualified-20261031'):
            status,reason='validation_or_probe','ASan/UBSan qualification; full Native/14K/KV/Stream and final tool/CLI checks are separate, not performance'
        elif folder.name == 'tool-prepare-cli-20261031':
            status,reason='model_capability_probe','0.6B emitted bare JSON as prose; zero actual tool calls, preserved in E21 validation'
        elif folder.name == 'tool-prepare-cli-scripted-20261031':
            status,reason='validation_or_probe','Deterministic Native-parser CLI/registry/AgentStore test: actual test command executed exactly once'
        if folder.name == 'stream-final-20261030':
            reason = 'Superseded: an extra EOF interval distorted the input window; corrected in E11'
        if folder.name == 'stream-final2-20261030':
            reason = 'Incomplete compilation attempt; no formal performance samples'
        if folder.name == 'cost-estimator-final-20261030':
            reason = 'Sandbox prevented Metal initialization; no successful timing samples'
        if folder.name == 'cost-estimator-final2-20261030':
            reason = 'Superseded: wrapper postprocessing failed and a default regression overlapped; not included in E13'
        if folder.name == 'roofline-diagnose-probe-20261030':
            reason = 'Development only: nonzero n_kv_max selected sparse attention; wrong kernel for dense llama, excluded from E15'
        if folder.name == 'roofline-diagnose-probe2-20261030':
            reason = 'Development dense-layout/primitive check; no inference evaluation; excluded from formal E15 statistics'
        if folder.name == 'frozen-calibration-final-20261030':
            reason = 'Incomplete E18: cap256 completed; cap64 rejected before measurement because default prefill minimum exceeded batch limit. Full raw retained; not formal E19 results'
        if folder.name == 'cost-shapes-final-20261030':
            reason = 'Official E16; wrapper missing re import after native success; metadata recovered from unchanged raw, no inference rerun; interpolation negative result retained'
        counts = {}
        for filename in files:
            if filename.endswith('.jsonl'):
                counts[filename] = sum(bool(line.strip()) for line in (folder/filename).read_text().splitlines())
        candidates.append({'directory': 'build/'+folder.name, 'classification': status, 'reason': reason,
                           'artifact_names': files, 'jsonl_record_counts': counts})
    return {'scope': 'Local benchmark/probe directories present at consolidation; metadata only, not an exhaustive execution log',
            'private_artifacts_excluded': ['config.json', 'request/response traces', 'compiler argv', 'model paths', 'engine logs'],
            'runs': candidates}


def metal_report(e,zh):
    def tr(en,cn):return cn if zh else en
    def cell(g,f):
        xs=[r[f] for r in g];return f"{statistics.median(xs):.3f} [{min(xs):.3f},{max(xs):.3f}]"
    lines=['## '+tr('E42–E44 · GPU execution, notification and bounded batch coalescing','E42–E44 · GPU执行、通知与有限尾批合并'),'',
      tr('Three independent experiments,1539 main CLI records each. E42/E43 repeat43/53-word,0/16M-iteration workloads with device tracing, observer-off and completion-marker controls. E44 uses fresh45/51-word,0/14M workloads for bounded batch coalescing. KV stays resident; no snapshot, eviction or build optimization. All actions are scripted Native-parser choices with real CLI/tools and exact token/greedy checks.',
         '三个独立实验各1539条主CLI记录。E42/E43在43/53词、0/1600万循环同负载测设备时序、关闭observer与完成marker；E44换45/51词、0/1400万循环验证有限尾批合并。KV常驻，无快照／逐出／构建优化；动作选择脚本控制，CLI／工具执行和token／greedy校验均真实。'),'',
      tr('The old E39 worst44.039ms pair contains23.529ms extra producer wall and18.720ms extra final prefill. It has no Metal trace: new experiments cannot retrospectively assign its exact milliseconds. New waits can now be localized. GPU command-buffer intervals are unioned, not summed, and are execution spans rather than pure shader busy counters.',
         '旧E39最差44.039ms对包含producer墙钟多23.529ms、最终prefill多18.720ms，没有Metal trace，不能用新实验追溯精确分配旧44ms。新样本可以直接定位等待。多buffer的GPU区间取并集，不相加；表示命令执行跨度，不是纯shader忙时。'),'',
      '![Metal timeline](figures/metal-timeline.png)','',
      table(['E42 strict off','Iterations','GPU union ms','Sync GPU overlap ms','Pre-GPU gap ms','Post-GPU return upper lag ms','Uncovered commit-to-start ms'],[
        [w,i,*[cell([t for t in e['E42']['metal_tasks'] if (t['words'],t['producer_iterations'],t['mode'])==(w,i,'off-race')],f) for f in ['metal_gpu_union_ms','metal_sync_gpu_overlap_ms','metal_sync_preexec_gap_ms','metal_sync_return_lag_ms','metal_queue_no_own_gpu_ms']]] for w in [43,53] for i in [0,16000000]]),'',
      tr('The strict-off synchronization is predominantly observed GPU execution. Uncovered submission delay and host return tails remain separate. E42 strict-off has a14.006ms single-wait return tail; all traced modes reach57.657ms. Large commit-to-start totals mostly overlap earlier own GPU work; uncovered time still mixes CPU driver, unobserved work, device queues and system scheduling. These APIs cannot attribute exact external-GPU queue occupancy or kernel-level CPU wakeup.',
         'strict关闭组同步时间主要与实际GPU执行重叠；未解释提交延迟和host返回尾部分开。E42 strict关闭组单次wait返回尾部最高14.006ms，全部带trace模式最高57.657ms。大的commit→start累计主要与自己前序GPU工作重叠；排除后的剩余仍混合CPU driver、未捕获工作、设备排队及系统调度。这些API不能精确归属其他应用的GPU队列占用或内核级CPU唤醒。'),'',
      tr('Apple documents [GPUStartTime](https://developer.apple.com/documentation/metal/mtlcommandbuffer/gpustarttime?language=objc) as device execution timing, [kernelStartTime](https://developer.apple.com/documentation/metal/mtlcommandbuffer/kernelstarttime?language=objc) as CPU driver scheduling, and [waitUntilCompleted](https://developer.apple.com/documentation/metal/mtlcommandbuffer/waituntilcompleted%28%29?language=objc) as waiting for GPU completion and completion-handler return. E43 adds a separately controlled timestamp-only handler; neither delivery nor post-handler return is pure CPU wakeup.',
         'Apple将[GPUStartTime](https://developer.apple.com/documentation/metal/mtlcommandbuffer/gpustarttime?language=objc)定义为设备执行时间，[kernelStartTime](https://developer.apple.com/documentation/metal/mtlcommandbuffer/kernelstarttime?language=objc)为CPU驱动调度；[waitUntilCompleted](https://developer.apple.com/documentation/metal/mtlcommandbuffer/waituntilcompleted%28%29?language=objc)还等待完成handler返回。E43另设可关闭的只记时间handler；通知交付和handler后的返回都不能称纯CPU唤醒。'),'',
      '![Completion notification](figures/metal-notification.png)','',
      table(['E43 off / marker','Iterations','GPUend to marker delivery ms','Marker end to wait return ms','Covered waits / missing'],[
        [w,i,cell(g,'metal_sync_completion_delivery_ms'),cell(g,'metal_sync_after_notify_return_ms'),str(sum(t['metal_sync_notify_waits'] for t in g))+' / '+str(sum(t['metal_sync_notify_missing_waits'] for t in g))]
        for w in [43,53] for i in [0,16000000] for g in [[t for t in e['E43']['metal_tasks'] if (t['words'],t['producer_iterations'],t['mode'])==(w,i,'off-race-notify')]]]),'',
      tr('53-word burst marker tasks reach8.584ms cumulative notification-delivery delay and1.329ms cumulative post-marker return, while median GPU overlap is655.283ms. Another E43 43-word growth burst wait has a16.376ms tail:10.728ms delivery and5.648ms after-marker return. This supports separating device work from host notification/scheduling, not relabeling hundreds of milliseconds as CPU wakeup. Bare-versus-observer and marker controls have both positive and negative task differences. E42 also contains multi-second producer/host outliers, including a3,637.772ms deferred-progress regression; none were removed. The cleaner E43 repeats do not erase E42.',
         '53词突发marker任务累计通知交付最高8.584ms、marker后返回最高1.329ms，GPU重叠中位655.283ms。另一个E43 43词增长突发wait的16.376ms尾部可分为10.728ms通知交付与5.648ms marker后返回。因此应分开设备工作与host通知／调度，不能把数百毫秒叫CPU唤醒。bare／observer及marker对照均有正负任务差；E42另有数秒级producer／host异常，包含deferred-progress反慢3637.772ms，全部保留，E43较平稳的复测不抹掉E42。'),'',
      table(['Experiment','Words','Iterations','Baseline','Candidate','Task saving median [min,max] ms','Faster /7'],[
        [eid,r['words'],r['producer_iterations'],r['baseline'],r['mode'],f"{r['task_ms']['median_saving']:.3f} [{r['task_ms']['min_saving']:.3f},{r['task_ms']['max_saving']:.3f}]",r['task_ms']['positive_pairs']]
        for eid in ['E42','E43'] for r in e[eid]['metal_contrasts'] if (eid=='E42' and r['mode'] in ['off-drain','progress-drain']) or (eid=='E43' and (r['mode'].endswith('-notify') or r['baseline'].endswith('-bare')))]),'',
      tr('E42 identifies genuine tail-batch work:588 tokens split512+76, with three76-token tail buffers taking28.665/33.070/36.619ms in one53-word burst task. E44 keeps an allocated1024 capacity in every control, caps normal chunks at512, and optionally fuses a remaining513–1024-token tail only if the whole tail fits the current budget. Streaming budget512 cannot be exceeded. Both controls use strict synchronization; the default CLI batch512 and default strategy remain unchanged.',
         'E42发现真实尾批成本：588 token拆为512＋76，某53词突发任务三个76-token尾批分别占28.665／33.070／36.619ms。E44所有对照均分配1024 batch容量，普通chunk cap512，仅当剩余513–1024 token完整落在本次预算内才合并；不能超出工具流式预算512。两组均strict同步，CLI默认batch512和默认策略保持原样。'),'',
      '![Tail coalescing](figures/tail-coalescing.png)','',
      table(['E44 words','Iterations','Baseline','Candidate','Task saving median [min,max] ms','Faster /7','Final prefill saving median ms'],[
        [r['words'],r['producer_iterations'],r['baseline'],r['mode'],f"{r['task_ms']['median_saving']:.3f} [{r['task_ms']['min_saving']:.3f},{r['task_ms']['max_saving']:.3f}]",r['task_ms']['positive_pairs'],f"{r['final_prefill_ms']['median_saving']:.3f}"] for r in e['E44']['metal_contrasts']]),'',
      tr('Bare coalescing saves36.407/28.445ms on45/51-word burst tasks,7/7 faster each. The45-word paced off group regresses3.341ms median and86.283ms worst: that pair has93.325ms more final prefill (84.062ms in sync), despite20.539ms less tool wall. Bare has no device timestamps, so this particular tail cannot be assigned to GPU versus host wakeup. Profiled51-word paced coalescing saves23.360ms device span and18.263ms final prefill but loses11.240ms whole-task median, with32.426ms extra tool wall. Device improvement therefore does not imply a universal task speedup. Coalesced growth versus off retains152.803/181.509ms paced task savings,7/7 each, but burst differences are+1.718/-2.125ms.',
         'bare合并在45/51词突发任务快36.407／28.445ms，均7/7。45词持续关闭组中位反慢3.341ms、最差86.283ms：该对最终prefill多93.325ms（其中sync多84.062ms），工具墙钟反而少20.539ms；bare没有设备时间戳，不能把这个尾部精确归为GPU还是host唤醒。带probe的51词持续组GPU跨度少23.360ms、最终prefill少18.263ms，但整任务中位反慢11.240ms，工具墙钟多32.426ms。因此设备改进不保证每组整任务提速。合并后的增长流式相对关闭仍在持续任务快152.803／181.509ms，均7/7；突发仅+1.718／-2.125ms。'),'',
      table(['E44 profiled off','Iterations','GPU span saving median ms','Final prefill saving median ms','Tool wall saving median ms','Whole task saving median ms'],[[r['words'],r['producer_iterations'],*[f"{r[f]['median_saving']:.3f}" for f in ['metal_gpu_union_ms','final_prefill_ms','tool_sum_ms','task_ms']]] for r in e['E44']['metal_contrasts'] if r['baseline']=='off-split']),'',
      tr('The bare groups measure end-to-end behavior without Metal collection. Profiled split/coalesced controls isolate command-buffer spans; do not add gains across experiments. Allocating batch1024 can increase compute-buffer capacity, so this is not a memory reduction or an exact old512-capacity baseline. Metal compute reservation grows298.75→597.50MiB and CPU compute12.01→24.03MiB versus E42 batch512; both reserve896MiB KV. These are init reservations, not peak RSS. Actual allocation is recorded in E44 method metadata. All negative pairs remain; seven repeats do not establish tail guarantees.',
         'bare组衡量不采集Metal trace时的端到端行为，带observer的split／coalesce对照衡量设备跨度，不跨实验累加收益。batch1024会增加计算缓冲区容量，这不是内存优化，也不是旧512容量的精确基线；对比E42 batch512，Metal计算预留298.75→597.50MiB、CPU计算12.01→24.03MiB，KV均896MiB。这是初始化预留而非峰值RSS，实际分配见E44 method元数据。保留全部负对，7次不能保证尾延迟。'),'',
      tr('See [tasks](data/metal-tasks.csv), [all paired metrics](data/metal-pairs.csv), [command timestamps](data/metal-commands.csv), [joined wait partitions](data/metal-waits.csv) and [scope partitions](data/metal-scopes.csv). Each run has48 actual CLI sanitizer tasks; E42/E43 have30 native unit cases, E44 has47 including budget/minimum/invalid/reset checks. Final E44 source also passes14,357-token coalesced Native, strict Stream and default C/HTTP/CLI regression. No injected decode failure, Windows/CUDA, exact external-device scheduler trace or autonomous0.6B capability claim.',
         '见[任务](data/metal-tasks.csv)、[全部配对指标](data/metal-pairs.csv)、[command时间戳](data/metal-commands.csv)、[关联wait分解](data/metal-waits.csv)、[scope分解](data/metal-scopes.csv)。每轮48个真实CLI sanitizer任务；E42/E43各30原生场景，E44为47，含预算／最小批量／非法原子设置／重置。最终E44源码还通过14,357-token合并Native、strict Stream与默认C/HTTP/CLI回归。没有注入decode失败，未验收Windows/CUDA、其他设备调度精确trace或0.6B自主能力。'),'']
    aux=sum(len(e[k]['metal_commands']) for k in ['E42','E43','E44'])
    lines += [tr(f'{aux} auxiliary Metal records are stored separately from main CLI rows (7179 command,2393 wait,3 metadata). All raw traces are indexed; main counts never imply independent tasks.',f'{aux}条Metal附加记录与主CLI记录分列（7179 command、2393 wait、3 metadata），原始trace可追溯；主记录数不表示独立任务数。'),'']
    return lines


def tailwait_worst(d):
    lookup={(r['words'],r['producer_iterations'],r['mode'],r['rep']):r for r in d['metal_tasks']};out=[]
    for a,b in [('off-split-bare','off-coalesce-bare'),('off-split','off-coalesce'),('off-split-notify','off-coalesce-notify')]:
        for w in [45,51]:
            pairs=[(lookup[(w,14000000,b,j)]['task_ms']-lookup[(w,14000000,a,j)]['task_ms'],j) for j in range(7)];extra,j=max(pairs);x,y=lookup[(w,14000000,a,j)],lookup[(w,14000000,b,j)]
            out.append(dict(words=w,producer_iterations=14000000,baseline=a,mode=b,rep=j,**{'extra_'+k:y[k]-x[k] for k in x.keys()&y.keys() if k not in ['words','producer_iterations','mode','rep','metal_profiled']}))
    return out

def old86_steps(d):
    rows=[(i,r) for i,r in enumerate(d['rows']) if r.get('phase')=='evaluation' and r.get('words')==45 and r.get('producer_iterations')==14000000 and r.get('rep')==1 and r['kind']=='step'];a={r['step']:(i,r) for i,r in rows if r['mode']=='off-split-bare'};b={r['step']:(i,r) for i,r in rows if r['mode']=='off-coalesce-bare'}
    return [dict(experiment='E44',step=j,baseline_record_index=a[j][0],candidate_record_index=b[j][0],**{'extra_'+f:b[j][1][f]-a[j][1][f] for f in ['prefill_ms','decode_ms','sync_ms','decode_cpu_ms','sync_cpu_ms','prepare_thread_cpu_ms']},evaluated_tokens=a[j][1]['evaluated_tokens']) for j in a]

def capacity_worst(d):
    ts=d['metal_tasks'];lookup={(t['words'],t['producer_iterations'],t['mode'],t['rep']):t for t in ts};out=[]
    for a,b in [('off-512-notify','off-640-notify'),('off-1024-notify','off-640-notify'),('growth-512-bare','growth-640-bare'),('off-512-bare','off-640-bare')]:
        pairs=[(lookup[(w,it,b,j)]['task_ms']-t['task_ms'],t,lookup[(w,it,b,j)]) for (w,it,m,j),t in lookup.items() if m==a];extra,x,y=max(pairs,key=lambda r:r[0])
        def index(t):return next(i for i,r in enumerate(d['rows']) if r['kind']=='task_timing' and r['phase']=='evaluation' and all(r[k]==t[k] for k in ['words','producer_iterations','mode','rep']))
        out.append(dict(words=x['words'],producer_iterations=x['producer_iterations'],rep=x['rep'],baseline=a,mode=b,baseline_record_index=index(x),candidate_record_index=index(y),**{'extra_'+k:y[k]-x[k] for k in x.keys()&y.keys() if k not in ['words','producer_iterations','mode','rep','metal_profiled']}))
    return out


def tailcapacity_report(e,zh):
    def tr(a,b):return b if zh else a
    def val(r,f):
        if ('completion_delivery' in f or 'after_notify_return' in f) and not r.get('mode','').endswith('-notify'):return '—'
        return f"{r[f]:.3f}" if f in r else '—'
    def fmt(c):return f"{c['median_saving']:.3f} [{c['min_saving']:.3f},{c['max_saving']:.3f}]"
    lines=['## '+tr('E45/E46 · sustained-tail diagnosis and smaller compute reservation','E45/E46 · 持续尾延迟与更小计算预留'),'',
      tr('E45 repeats the E44-shaped workload with split/coalesced × bare/no-marker/marker controls,1539 main records. The old86.283ms bare pair still lacks GPU timestamps. Its93.325ms extra final prefill is spread across all four preparations,22.717/11.694/32.119/26.795ms; owner CPU decreases in each. Thus it was not one measured CPU wakeup or extra CPU token processing. Device progress versus host notification remains unknown for that exact historical pair.',
         'E45按E44负载重测split／coalesce×bare／无marker／marker，1539主记录。旧86.283ms bare仍没有GPU时间戳；最终prefill多93.325ms分散在四次prepare，分别22.717／11.694／32.119／26.795ms，每次owner CPU反而减少。因此它不是一次已被测到的CPU唤醒，也不是额外CPU分词处理；旧样本设备进展与host通知仍无法精确区分。'),'',
      table(['Historical E44 step','Tokens','Extra prefill ms','Extra decode ms','Extra sync ms','Extra owner CPU ms'],[[r['step'],r['evaluated_tokens'],*[val(r,'extra_'+f) for f in ['prefill_ms','decode_ms','sync_ms','prepare_thread_cpu_ms']]] for r in old86_steps(e['E44'])]),'',
      tr('The86ms regression does not reproduce in E45: paced bare worst1.908ms (tool+3.871ms, prefill−2.058ms); no-marker trace worst11.248ms (tool+14.212ms, prefill−3.054ms). Marker worst1.157ms has tool+2.069ms, GPU union+1.991ms, decode−3.797ms, and notification/return−0.180/−0.043ms. These new tails are explained by their measured stages, not evidence that the old tail was eliminated. The45-word paced device-span saving is only2.486ms median with marker, versus36.747ms burst; batch merging is workload-dependent.',
         'E45没有重现86ms：持续bare最差慢1.908ms（工具＋3.871ms、prefill－2.058ms）；无marker trace最差慢11.248ms（工具＋14.212ms、prefill－3.054ms）。marker最差慢1.157ms，工具＋2.069ms、GPU并集＋1.991ms、decode－3.797ms，通知／返回反而少0.180／0.043ms。这些新负对有对应阶段证据，不能据此宣称旧尾延迟已消除。45词持续marker的GPU跨度中位只少2.486ms，突发少36.747ms；合批收益与工作节奏有关。'),'',
      '![Sustained tail](figures/sustained-tail.png)','',
      table(['E45 paced words','Candidate','Worst extra task ms','Extra tool ms','Extra prefill ms','Extra GPU span ms','Extra notify delivery ms','Extra post-marker return ms'],[[r['words'],r['mode'],*[val(r,'extra_'+f) for f in ['task_ms','tool_sum_ms','final_prefill_ms','final_metal_gpu_union_ms','final_metal_sync_completion_delivery_ms','final_metal_sync_after_notify_return_ms']]] for r in tailwait_worst(e['E45'])]),'',
      tr('Notification columns apply only to marker mode; zero in no-marker traces means unobserved, not measured zero. GPU spans include internal memory/sync and possible device preemption. Notification and post-marker return still include driver/handler/scheduler coordination. No GPU frequency/temperature counter, external queue timeline, or kernel CPU-wakeup trace was collected. All negative pairs and non-reproduction remain in evidence.',
         '通知列只对marker模式有观测；无marker trace的0表示未观测，不是测得零延迟。GPU跨度含内部访存／同步及可能的设备抢占；通知与marker后返回仍含driver／handler／调度协调。没有采GPU频率／温度、其他队列时间线或内核CPU唤醒trace；全部负对及未复现保留。'),'',
      tr('The allocation cause is direct: cxf couples n_batch/n_ubatch to the startup batch parameter; pinned [llama.cpp sched_reserve](https://github.com/ggml-org/llama.cpp/blob/f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93/src/llama-context.cpp#L596) reserves the maximum graph using n_ubatch. E46 reuses the existing parameter at640; no inference source or runtime binary change, extra context, dynamic reallocation, snapshot or eviction. Larger initial input still chunks; approximately600-token tool increments can fit in one batch.',
         '计算预留原因直接可查：cxf启动参数同时设置n_batch／n_ubatch，固定[llama.cpp sched_reserve](https://github.com/ggml-org/llama.cpp/blob/f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93/src/llama-context.cpp#L596)按n_ubatch预留最大图。E46复用已有参数设640，不改推理源码或运行时二进制，不新增context／动态重分配／快照／逐出。较大初始输入继续分块，约600-token工具增量可一次处理。'),'',
      table(['Capacity','Loads','Metal compute MiB','CPU compute MiB','Physical KV MiB'],[[cap,len(g),*[f"{statistics.median(r['allocation_mib'][f] for r in g):.2f}" for f in ['metal_compute','cpu_compute','physical_kv']]] for cap in [512,640,1024] for g in [[r for r in e['E46']['capacity_runs'] if r['capacity']==cap]]]),'',
      tr('640 reserves373.44MiB Metal compute versus597.50MiB at1024:224.06MiB less (37.5%), leaving only74.69MiB above default512. CPU compute falls24.03→15.02MiB; KV remains896MiB. These are init reservations, not measured peak RSS or KV savings. The default remains512;640 is an explicit configuration, not an online capacity switch.',
         '640的Metal计算预留373.44MiB，相对1024的597.50MiB少224.06MiB（37.5%），相对默认512仅多74.69MiB；CPU计算24.03→15.02MiB，KV仍896MiB。这是初始化预留，不是峰值RSS或KV节省。默认仍512，640是显式配置，不是在任务中免费切容量。'),'',
      tr('Fresh47/54-word,0/12M workloads run in seven outer blocks, rotating512/split,640/coalesced,1024/coalesced load order and mode order. Each capacity/load has off-bare, growth-bare and off-marker modes, one warmup and one evaluation per case.21 models,252 evaluation plus252 warm tasks,4095 main rows. Load/warm/helper first execution excluded; all warm rows retained, KV resident within each task/load. Cross-capacity block contrasts reduce but do not remove temporal drift.',
         '新47/54词、0/1200万循环，7个外层block旋转512/split、640/coalesce、1024/coalesce加载与模式顺序；每容量有关闭bare、增长bare、关闭marker，每负载1warm＋1eval。21模型、252评价＋252warm任务，4095主记录。加载／warm／helper首次执行不计评价，warm原样保留，每任务／加载内KV常驻；block配对减少但不消除时间漂移。'),'',
      '![Capacity control](figures/capacity-control.png)','',
      table(['E46 words','Iterations','Baseline','Candidate','Task saving median [min,max] ms','Faster /7','Final prefill saving ms'],[[r['words'],r['producer_iterations'],r['baseline'],r['mode'],fmt(r['task_ms']),r['task_ms']['positive_pairs'],f"{r['final_prefill_ms']['median_saving']:.3f}"] for r in e['E46']['metal_contrasts'] if r['baseline'].endswith('-bare')]),'',
      table(['E46 profiled words','Iterations','Baseline','Candidate','GPU span saving median ms','Delivery saving median ms','Post-marker return saving median ms','Task saving median ms'],[[r['words'],r['producer_iterations'],r['baseline'],r['mode'],*[f"{r[f]['median_saving']:.3f}" for f in ['metal_gpu_union_ms','metal_sync_completion_delivery_ms','metal_sync_after_notify_return_ms','task_ms']]] for r in e['E46']['metal_contrasts'] if r['baseline'].endswith('-notify')]),'',
      tr('Smaller reservation is a memory/latency tradeoff, not a universal speed optimization. Against default512,640 growth paced task medians regress24.934/12.957ms. The worst growth pair regresses217.550ms: tool+190.983ms, producer wall+150.844ms versus own CPU+12.507ms, runnable-ready proxy+153.688ms, final prefill+30.848ms. The proxy has accounting lag and does not identify a competitor. The worst off-bare burst pair regresses176.227ms with162.131ms extra final prefill and no device trace.',
         '缩容是内存／速度取舍，未获得通用加速。640增长持续组相对默认512中位反慢24.934／12.957ms；最差反慢217.550ms，其中工具＋190.983ms、producer墙钟＋150.844ms、自身CPU＋12.507ms、ready代理＋153.688ms、最终prefill＋30.848ms。代理有计量滞后，不能定位竞争者。关闭bare突发最差慢176.227ms，最终prefill多162.131ms且没有设备trace。'),'',
      tr('The worst matched marker pair640 versus512 regresses136.408ms: final prefill+107.952ms, observed GPU union+106.174ms, sync GPU overlap+105.772ms, delivery−0.320ms, post-marker return−0.073ms, uncovered commit delay+0.148ms, tool+24.597ms. Thus this new prefill tail lies in device execution spans, not completion delivery/CPU return or submission queue. Evaluated token counts are equal, with fewer decode calls; spans can grow due to kernel efficiency, stalls, GPU scheduling or clock/state variation, none individually identified. Against1024 the same640 task is179.725ms slower, with144.977ms extra GPU union. Do not retrospectively assign these measurements to the old86ms pair.',
         '新marker最差640对512反慢136.408ms：最终prefill＋107.952ms、GPU并集＋106.174ms、sync与GPU重叠＋105.772ms、通知交付－0.320ms、marker后返回－0.073ms、未解释提交延迟仅＋0.148ms、工具＋24.597ms。因此这次prefill尾部落在设备执行跨度，通知／CPU返回或提交排队没有相应增长。evaluated token数量相同且decode次数更少；跨度可因kernel效率、访存停顿、GPU调度或频率／状态变化增大，尚未逐一识别。同一640任务对1024慢179.725ms，GPU并集多144.977ms；不能倒推成旧86ms的原因。'),'',
      table(['E46 worst pair','Words / iterations / block','Extra task ms','Extra tool ms','Extra final prefill ms','Extra GPU span ms','Extra delivery ms','Extra post-marker return ms'],[[r['baseline']+' → '+r['mode'],str(r['words'])+' / '+str(r['producer_iterations'])+' / '+str(r['rep']),*[val(r,'extra_'+f) for f in ['task_ms','tool_sum_ms','final_prefill_ms','final_metal_gpu_union_ms','final_metal_sync_completion_delivery_ms','final_metal_sync_after_notify_return_ms']]] for r in capacity_worst(e['E46'])]),'',
      tr('Acceptance: E45 has47 native sanitizer cases and48 actual CLI sanitizer tasks. E46 has72 actual CLI sanitizer tasks across all capacities,640-capacity14,357-token Native, strict Stream and default C/HTTP/CLI regression. Runtime and core sources match E44/E45; orchestration and the test-only long-context capacity selector are newly archived. All negative results remain; no claimed p95/p99, Windows/CUDA acceptance or autonomous-quality result.',
         '验收：E45有47原生sanitizer场景和48实际CLI sanitizer任务；E46有三容量72实际CLI sanitizer任务、640容量14,357-token Native、strict Stream及默认C/HTTP/CLI回归。runtime与核心源码沿用E44/E45，新归档实验编排和仅测试使用的长上下文容量选择。负结果全保留，不声称p95/p99、Windows/CUDA验收或自主能力成绩。'),'',
      tr('See [old86 step audit](data/tailwait-old86.csv), [new worst-pair attribution](data/tailwait-worst.csv), [all model allocations](data/capacity-runs.csv), [capacity worst pairs](data/capacity-worst.csv), [tasks/pairs](data/metal-pairs.csv) and [joined wait partitions](data/metal-waits.csv). All new device auxiliary rows are counted separately in the catalog/integrity file.',
         '见[旧86ms逐步审计](data/tailwait-old86.csv)、[新最差负对归因](data/tailwait-worst.csv)、[每次模型分配](data/capacity-runs.csv)、[容量最差配对](data/capacity-worst.csv)、[全部任务配对](data/metal-pairs.csv)、[关联wait分解](data/metal-waits.csv)。新增设备附加记录在catalog／integrity中单独计数。'),'']
    return lines


def contention_report(e,zh):
    def tr(a,b):return b if zh else a
    def fmt(v):return f"{v['median_saving']:.3f} [{v['min_saving']:.3f},{v['max_saving']:.3f}]"
    lines=['## '+tr('E47–E49 · matched tool, graph-shape and memory-pressure isolation','E47–E49 · 同负载工具、图形状与内存压力隔离'),'',
      tr('The historical217.550ms pair combines a third producer main stall68.2→217.4ms and1→2 streaming updates; correlation does not establish that the extra update caused the whole stall. E47 fixes capacity640 and final chunk policy throughout off/thread-only/token-only/growth controls;47/54 words,0/12M iterations, six modes including off/growth marker controls,1539 records. The same commands, canonical transcript and greedy tokens are required.',
         '旧217.550ms负对第三个producer main由68.2→217.4ms，流式update由1→2；相关性不能证明额外update造成全部延迟。E47固定640容量和相同最终分块，关闭／仅线程／仅分词／真实growth加关闭和growth marker共六组，47/54词、0/1200万循环，1539记录；要求同命令、canonical transcript与greedy。'),'',
      table(['E47 words','Iterations','Baseline','Candidate','Task saving median [min,max] ms','Producer wall saving median ms','Ready proxy saving median ms'],[[r['words'],r['producer_iterations'],r['baseline'],r['mode'],fmt(r['task_ms']),f"{r['producer_wall_ms']['median_saving']:.3f}",f"{r['producer_ready_proxy_ms']['median_saving']:.3f}"] for r in e['E47']['metal_contrasts']]),'',
      tr('Large tool tails occur without overlapping GPU work:54-word paced thread-only versus off worst task+1868.877ms, tool+1817.950ms, producer wall+1761.856ms, own CPU−22.205ms, runnable-ready proxy+1784.891ms. Growth worst+392.829ms has tool+522.869ms and final prefill−334.860ms. This rules out concurrent inference as a necessary condition for these tool stalls; it does not identify a competing PID or exclude every indirect effect. Negative counter proxies, all outliers and marker/bare controls remain.',
         '没有工具期间GPU预填充也出现大尾部：54词持续仅线程对关闭最差整任务多1868.877ms、工具多1817.950ms、producer墙钟多1761.856ms、自身CPU少22.205ms、ready代理多1784.891ms。growth最差多392.829ms，工具多522.869ms、最终prefill反少334.860ms。这说明并发推理不是这些工具停顿的必要条件；仍未定位竞争PID或排除所有间接影响。负代理值、全部异常和marker/bare对照保留。'),'',
      '![Matched controls](figures/contention640-controls.png)','',
      tr('E48 directly isolates device-span sensitivity. A640-capacity engine keeps a2048-token read-only root; forked logical prefixes768/2048, increments128/224/512/582, split512 or coalesced640. Idle, arithmetic and64MiB cache-line read/write workers run with identical model input per shape; one warmup+seven evaluations gives384 samples plus3 status records. Root cells remain physically resident even for logical768, so cross-prefix differences are not a production context-scaling curve. Worker setup/join and independent fresh-KV/canonical oracles are excluded from the prefill timer.',
         'E48直接隔离设备跨度敏感性：640容量引擎保留2048-token只读root，逻辑fork prefix768/2048，新增128/224/512/582，split512或coalesce640。每shape同输入，空闲／算术／64MiB缓存行读写线程，1warm＋7eval共384样本＋3状态。逻辑768仍保留2048 root物理cells，不能把跨prefix差当生产上下文缩放曲线。worker创建／join及fresh-KV／canonical oracle均不计prefill时间。'),'',
      '![Device pressure](figures/device-isolation.png)','',
      table(['Prefix','New tokens','Baseline','Candidate','Extra wall median [min,max] ms','Extra GPU median ms','Extra uncovered submit median ms'],[[r['prefix_tokens'],r['new_tokens'],r['baseline'],r['mode'],f"{r['wall_ms']['median_extra']:.3f} [{r['wall_ms']['min_extra']:.3f},{r['wall_ms']['max_extra']:.3f}]",f"{r['metal_gpu_union_ms']['median_extra']:.3f}",f"{r['metal_queue_no_own_gpu_ms']['median_extra']:.3f}"] for r in e['E48']['isolation_contrasts']]),'',
      tr('Idle582-token coalescing reduces GPU spans7.869/13.458ms at logical prefixes768/2048, with negative pairs retained.128/224/512 are same-batch controls rather than a new fusion. Memory versus arithmetic pressure adds about6.5–10.2ms median GPU span for224/582 coalesced increments, generally0.02–0.19ms extra uncovered submission interval. Arithmetic alone is sometimes faster than idle; pressure changes scheduling/power as well as traffic. Memory-path contention can lengthen device execution, but these synthetic results cannot explain the entire old217ms or106ms device tail. No direct DRAM bandwidth or pure kernel/preemption counter was collected.',
         '空闲582-token合并在逻辑prefix768/2048减少GPU跨度7.869/13.458ms，负对保留；128/224/512只是相同单批控制。内存对算术压力使224/582合并增量的GPU跨度中位多约6.5–10.2ms，未解释提交区间一般仅多0.02–0.19ms。算术压力有时反比空闲快，压力也改变调度／功耗状态。可确认内存路径争用能拉长设备执行，但不能解释旧217ms或106ms设备尾部的全部来源。没有直接DRAM带宽、纯kernel／preemption计数。'),'',
      tr('M5 reports dispatch sampling=false, stage sampling=true and only timestamp/GPUTimestamp. [Apple counter sampling](https://developer.apple.com/documentation/metal/sampling-gpu-data-into-counter-sample-buffers) requires supported boundaries. Per-batch metadata labels cxf decode position/amount and associated buffers; a batch can contain multiple buffers/kernels. Intrinsic shape effects, memory sensitivity, submission residuals and host notification are distinct measurements, not a complete hardware utilization diagnosis.',
         'M5实测dispatch sampling=false、stage=true，仅timestamp/GPUTimestamp；[Apple counter sampling](https://developer.apple.com/documentation/metal/sampling-gpu-data-into-counter-sample-buffers)要求相应采样边界受支持。逐批标签关联cxf decode位置／数量与buffer，一个batch可含多个buffer／kernel。图形状效果、内存敏感性、提交残差和host通知分开测量，不冒充完整硬件利用率诊断。'),'',
      tr('E49 freezes an explicit larger publication quantum512→1536 bytes before fresh49/55-word,0/10M evaluation. Capacity640,10ms growth gate,512-token budget,min128, BPE/final canonical guard and resident KV are unchanged. Later start may lose overlap; all task/producer/device negatives remain and defaults are unchanged.',
         'E49在新49/55词、0/1000万循环评价前冻结发布量子512→1536字节。640容量、10ms growth窗、512 token预算、min128、BPE／最终canonical复核及KV常驻保持；较晚启动可能损失重叠，完整任务／producer／设备负对均保留，默认不切换。'),'',
      '![Larger output quantum](figures/coarse640-validation.png)','',
      table(['E49 words','Iterations','Baseline','Candidate','Task saving median [min,max] ms','Faster /7','Tool wall saving median ms','Final prefill saving median ms'],[[r['words'],r['producer_iterations'],r['baseline'],r['mode'],fmt(r['task_ms']),r['task_ms']['positive_pairs'],f"{r['tool_sum_ms']['median_saving']:.3f}",f"{r['final_prefill_ms']['median_saving']:.3f}"] for r in e['E49']['metal_contrasts']]),'',
      tr('The larger-quantum attempt fails the fresh validation. Bare paced tasks regress54.667/3.009ms versus old growth (0/7 and1/7 faster); burst medians also regress3.567/5.492ms. Marker-paced runs have42 batches in both policies: evaluated stream tokens9240→11970 and cumulative GPU spans2518.927→3274.296ms. Three-call paired median join cost grows82.889/73.485ms while final prefill saves25.716/63.708ms. Group medians are not additive; actual matched tasks determine the result. Later start and more work per batch cost more than the saved final prefill. Default keeps the old gate;1536 remains an explicit experimental option, not an improvement claim.',
         '更大量子在新验证中失败：bare持续任务对旧growth反慢54.667/3.009ms，只有0/7和1/7更快；突发中位也反慢3.567/5.492ms。带marker持续样本两策略均42批，流式evaluated token由9240→11970、GPU累计2518.927→3274.296ms。每三工具任务逐对中位join多82.889/73.485ms，最终prefill虽少25.716/63.708ms，未能抵消。不同指标中位不能直接相加，以实际配对任务为准。较晚启动和每批更多工作代价超过末尾节省；默认保留旧门槛，1536仅实验选项，不称优化成功。'),'',
      tr('Functional acceptance: E47 has63 sanitizer cases/48 actual CLI tasks; E48 has96 sanitizer samples and8 fresh shapes; E49 has72 cases/48 CLI tasks plus final640-capacity14K Native, strict Stream and default C/HTTP/CLI regression. Operator-grade frequency/occupancy/bandwidth/preemption attribution and Windows/CUDA remain unvalidated. New code does not relabel old performance revisions.',
         '功能验收：E47为63个SAN场景／48实际CLI任务，E48为96个SAN样本和8个fresh shape，E49为72场景／48 CLI任务及最终640容量14K Native、strict Stream、默认C/HTTP/CLI回归。硬件频率／占用／带宽／preemption完整归因与Windows/CUDA仍未验收，不把新源码标成旧版本性能重跑。'),'',
      tr('Detailed [decode batches](data/metal-batches.csv), [fixed-shape samples](data/device-isolation-samples.csv), [pressure/shape contrasts](data/device-isolation-pairs.csv), [all CLI pairs](data/metal-pairs.csv) and [wait partitions](data/metal-waits.csv) retain warmup, raw labels, interval bounds and all negatives. Main records and command/wait/batch auxiliary rows are counted separately.',
         '明细见[decode批次](data/metal-batches.csv)、[固定shape样本](data/device-isolation-samples.csv)、[压力／形状配对](data/device-isolation-pairs.csv)、[CLI全部配对](data/metal-pairs.csv)、[wait分解](data/metal-waits.csv)，保留warm、原标签、区间边界和全部负结果。主记录与command／wait／batch附加记录分列。'),'']
    return lines


def cpp_report(e,zh):
    def tr(a,b):return b if zh else a
    a=e['E56'];b=e['E57']
    def cell(d,case,mode):return next(r for r in d['summary'] if (r['case'],r['mode'])==(case,mode))
    def paired(d,case,label):return next(r for r in d['paired_summary'] if (r['case'],r['comparison'])==(case,label))
    def fmt(v):return f"{v['median']:.3f} [{v['min']:.3f},{v['max']:.3f}]"
    lines=['## '+tr('E56/E57 — Fixed-target C++: headers, caches and host coordination','E56/E57 — 固定target的C++头文件、缓存与宿主协调'),'',
      tr('E55 had an incomplete equivalence check: bound-off defaulted to macOS26.0 and bound-on to10.4, despite identical compiler/SDK hashes and program results. Its59ms residual is retained as target-confounded history. Cross-compiling the off-preprocessed input inside the sandbox exposed availability errors. New trials explicitly use -mmacosx-version-min=26.0 in every mode and verify both driver triple and deployment macro. No sysctl or other permission is opened to fix target discovery.',
         'E55的等价性检查不完整：相同编译器／SDK与程序结果下，绑定off默认macOS26.0，绑定on却为10.4。旧59ms残差保留为带target混杂的历史读数；交叉使用预处理文件时可用性报错暴露了此问题。新试验全部显式使用-mmacosx-version-min=26.0，并核对driver triple与部署版本宏，不靠开放sysctl或其他权限修复目标探测。'),'',
      table(tr(['E56 control','Off/on inner median ms','Off/on sys CPU median ms','Paired whole API extra ms [min,max]'],['E56对照','关闭／开启内部中位ms','关闭／开启sys CPU中位ms','完整API逐对额外ms [最小,最大]']),[[case,f"{cell(a,case,'off')['inner_ms']['median']:.3f} / {cell(a,case,'on')['inner_ms']['median']:.3f}",f"{cell(a,case,'off')['sys_ms']['median']:.3f} / {cell(a,case,'on')['sys_ms']['median']:.3f}",fmt(paired(a,case,'isolation_overhead')['wall_delta_ms'])] for case in ['noop','version','preprocess','syntax','object','preprocessed','link','fresh_run','chain']]),'',
      tr('The extra sys CPU follows textual header access. The include trace has1051 entries (not syscall counts), and ordinary object/repeated builds emit no PCM. Compiling already-preprocessed input removes most of the sys difference; it is a diagnostic control whose preparation is not a free production optimization. Compiler startup/version and link stages have smaller differences. Parent setup is roughly1ms, cleanup fractions of a millisecond; EOF/reaping can add a roughly10ms poll. Fresh-executable execution also has variable non-CPU wall time. No per-syscall, code-signing, CPU-cluster or external-scheduler trace can allocate every old or new tail.',
         '额外sys CPU跟随文本头文件访问。include trace有1051条记录（不是syscall次数），普通目标文件／重复编译没有PCM；编译已预处理输入后sys差异大幅缩小，但该控制不把预处理准备当免费优化。编译器启动／版本与链接差异较小；父准备约1ms、清理通常不足1ms，EOF回收可另有约10ms轮询。新可执行文件运行还存在波动的非CPU墙钟。未采逐syscall、签名、CPU簇或外部调度trace，不能精确分完所有旧／新尾部。'),'',
      table(tr(['E56 on cache control','Complete API median ms','First/second stage median ms','PCM files','Temp logical file bytes'],['E56开启缓存对照','完整API中位ms','第一／第二阶段中位ms','PCM文件','临时文件逻辑字节']),[[case,f"{cell(a,case,'on')['wall_ms']['median']:.3f}",f"{cell(a,case,'on')['stage0_wall_ms']['median']:.3f} / "+(f"{cell(a,case,'on')['stage1_wall_ms']['median']:.3f}" if 'stage1_wall_ms' in cell(a,case,'on') else '—'),cell(a,case,'on')['pcm_files']['median'],cell(a,case,'on')['file_bytes']['median']] for case in ['object','reuse','modules','pch','stat','plain3','pch3']]),'',
      tr('270 serial unsanitized rows,2 warmup+7 evaluation blocks. Modules create26 PCM files and speed the second compile but have a high cold cost. Fresh SDK stat-cache generation is also a negative result. Private PCH helps repeated headers only after charging its cold build. Clang documents [module activation](https://clang.llvm.org/docs/Modules.html), [PCH](https://clang.llvm.org/docs/PCHInternals.html) and the [stat-cache design](https://reviews.llvm.org/D136651); measured Apple-Clang behavior, not upstream documentation alone, decides these results.',
         '270条串行无SAN记录，2预热＋7评价block。模块模式生成26个PCM、第二次编译更快，但冷成本高；全新SDK stat-cache生成也是负结果。PCH对重复头文件的作用要扣除冷生成成本。Clang的[模块启用](https://clang.llvm.org/docs/Modules.html)、[PCH](https://clang.llvm.org/docs/PCHInternals.html)和[stat-cache设计](https://reviews.llvm.org/D136651)提供依据，结果仍以本机Apple-Clang实测为准。'),'',
      '![Fixed-target C++ results](figures/sandbox-cpp.png)','',
      table(tr(['E57 new task','TUs','Plain on / PCH on median ms','Paired PCH saving ms [min,max]','Faster','PCH on−off ms [min,max]'],['E57新任务','翻译单元','原开启／PCH开启中位ms','逐对PCH节省ms [最小,最大]','更快','PCH开启−关闭ms [最小,最大]']),[[case,next(r['units'] for r in b['rows'] if r['case']==case),f"{cell(b,case,'on')['wall_ms']['median']:.3f} / {cell(b,case,'pch_on')['wall_ms']['median']:.3f}",fmt(paired(b,case,'pch_saving')['wall_delta_ms']),f"{paired(b,case,'pch_saving')['positive']}/7",fmt(paired(b,case,'pch_isolation_overhead')['wall_delta_ms'])] for case in ['single_map','single_regex','batch3','batch5']]),'',
      tr('180 actual CLI tasks,4 new cases×5 modes×(2 warmup+7 evaluation blocks), exact program-result checks, identical explicit target/compiler/SDK/C++17/O2, rotating/reversed order. Every PCH is built fresh inside the task and deleted: generation, validation, all TUs, link, program execution, observers and cleanup are charged. Single-file PCH regresses158.765/118.314ms median;3/5 TUs save330.300/793.776ms, each7/7. PCH adds14.56–15.51MB of transient logical file payload; process RSS and physical KV were not measured. Bound/PCH on−off still has large positive and negative pairs; no claim that isolation is free.',
         '180个真实CLI任务，4新任务×5模式×（2预热＋7评价block），核对程序结果，显式target／编译器／SDK／C++17／O2一致，顺序轮转／倒转。每任务新建并删除PCH，生成、验证、全部翻译单元、链接、程序、观察器和清理全部计入。单文件PCH中位反慢158.765／118.314ms，3／5翻译单元节省330.300／793.776ms，均7/7。PCH增加14.56–15.51MB短期逻辑文件载荷，未测进程RSS或物理KV；开启−关闭仍有宽幅正负对，不称隔离免费。'),'',
      table(tr(['Experimental grouped deny rules','Paired saving ms [min,max]','Faster'],['实验性deny分组','逐对节省ms [最小,最大]','更快']),[[case,fmt(paired(b,case,'group_saving')['wall_delta_ms']),f"{paired(b,case,'group_saving')['positive']}/7"] for case in ['single_map','single_regex','batch3','batch5']]),'',
      tr('The candidate factors72 original patterns into6 bounded equivalent groups (max511 bytes), passes1765-path differential checks and15 OS suites, but fails performance acceptance. The worst batch3 pair adds1299.522ms: object stages add1291.321ms (user+370.221ms, sys+106.348ms), while outside-inner drops3.256ms. This locates the regression inside compiler execution, not parent preparation; it does not prove regex grouping itself caused all the variation. Keep the original default rules and denial logging. Do not add candidate and PCH savings together.',
         '候选把72条原模式因式分解为6个等价有界组（最长511字节），通过1765路径差分和15组OS测试，但性能验收失败。batch3最差多1299.522ms：目标文件阶段多1291.321ms（user＋370.221、sys＋106.348），外层反少3.256ms；位置在编译执行，非父准备，仍不能证明所有波动都由分组算法造成。默认保留原逐条规则与拒绝日志，不把候选和PCH收益相加。'),'',
      tr('The implemented deliverable is the optional tools/run_cpp_batch.sh plain|pch TARGET HEADER OUTPUT SOURCE... recipe; it adds no runtime cache/grant or automatic compiler-flag change.6 recipe suites pass on normal and ASan/UBSan CLI, including failure cleanup, changed headers, protected config and real local-network refusal with explicit-off controls. Full default561 C/15 OS/12 policy/8 foundation regression passes. Inference/native sources are byte-identical to E55; its Native14K/Stream/output acceptance remains historical for that same runtime, not a new model test.',
         '交付为可选tools/run_cpp_batch.sh plain|pch TARGET HEADER OUTPUT SOURCE...配方，不增加运行时缓存／授权或自动改编译参数。6组配方测试在普通和ASan/UBSan CLI通过，包括失败清理、头文件更新、配置保护及真实本机网络拒绝／显式off对照；默认561项C／15组OS／12策略／8基础回归通过。推理／Native源码与E55逐字节相同，其14K／Stream／输出验收仍引用相同运行时的历史版本，本轮未重跑模型。'),'',
      tr('Two earlier E57 attempts are retained: a parser import mistake and a warmup timeout with divergent clocks (~274s CLI versus0.8s active Python time). The cause of the pause/clock gap is unresolved. Formal timing used only a process-lifetime idle-sleep assertion and dual clocks; max absolute gap was0.029ms, with all pairs retained. No system power setting or agent timeout policy changed. Small-n ranges are not p95/p99 or confidence intervals.',
         '两次先前E57尝试保留：解析脚本漏导入与预热期时钟差异超时（CLI约274秒、Python活跃计时约0.8秒），暂停／时钟差异原因未定。正式计时仅使用进程存活期的防空闲休眠断言与双时钟，最大差异0.029ms，全部正负配对保留；不改系统电源设置或agent超时。小样本范围不是p95／p99或置信区间。'),'',
      tr('[E56 evidence](../evidence/sandbox-cpp-diagnostic-20261102.json), [E57 evidence](../evidence/sandbox-cpp-tasks-20261102.json), [stage samples](data/sandbox-cpp-diagnostic-samples.csv), [new CLI samples](data/sandbox-cpp-tasks-samples.csv), [all paired summaries](data/sandbox-cpp-tasks-paired-summary.csv), [aborted warmups](data/sandbox-cpp-aborted.csv) and [contract](../design/test-sandbox-v1.md). Prior56 evidence files and40 figure pairs remain byte-identical; this is build-command work, not inference acceleration.',
         '[E56证据](../evidence/sandbox-cpp-diagnostic-20261102.json)、[E57证据](../evidence/sandbox-cpp-tasks-20261102.json)、[阶段样本](data/sandbox-cpp-diagnostic-samples.csv)、[新CLI样本](data/sandbox-cpp-tasks-samples.csv)、[全部配对汇总](data/sandbox-cpp-tasks-paired-summary.csv)、[中止预热](data/sandbox-cpp-aborted.csv)和[契约](../design/test-sandbox-v1.md)。旧56份证据与40组图不改，这是构建命令工作，不计为推理加速。'),'']
    return lines


def cc_report(e,zh):
    def tr(a,b):return b if zh else a
    a=e['E54'];b=e['E55']
    def cell(d,case,mode):return next(r for r in d['summary'] if r['case']==case and r['mode']==mode)
    def fmt(v):return f"{v['median']:.3f} [{v['min']:.3f},{v['max']:.3f}]"
    lines=['## '+tr('E54/E55 — Xcode cache diagnosis and explicit same-toolchain binding','E54/E55 — Xcode缓存归因与显式同工具链绑定'),'',
        tr('Later E56 audit: the implicit deployment target differed (bound-off26.0,bound-on10.4). These historical compiler/SDK-matched measurements did not ensure equal target semantics; use E56/E57 explicit-target comparisons for new claims. The old evidence and plots are unchanged.', 'E56事后核对发现绑定控制组隐含部署target不同（off26.0，on10.4）。以下历史测量只核对了编译器／SDK，未保证目标语义等价；新结论采用E56/E57显式同target比较，旧证据与图不改。'),'',
        tr('The major trigger is a fresh private xcrun lookup cache: the /usr/bin shim invokes xcodebuild for platform/tool discovery. Reusing that lookup cache inside the same sandbox makes the second compile fast; deleting only this task-owned xcrun_db makes it slow again. A fresh off-mode HOME/TMPDIR control is much faster than restricted cold discovery, so this is not merely the cost of an empty cache. Restricted framework initialization and rejected-service fallback also matter. Actual Clang compilation with the same SDK is fast. Apple documents the [system tool shims](https://developer.apple.com/library/archive/technotes/tn2339/_index.html); exact discovery is measured locally, not assumed from documentation.',
           '主要触发条件是每次私有TMPDIR中的xcrun查找缓存为空：/usr/bin的shim会调用xcodebuild探测平台／工具。同一沙箱内复用缓存后第二次编译很快，只删除本任务的xcrun_db又恢复秒级耗时。off也使用全新HOME／TMPDIR时仍远快于受限冷发现，因此不能只归为空缓存；受限框架初始化和服务拒绝后的回退也有成本。同一Clang加同一SDK的实际编译很快。Apple说明了[系统工具shim](https://developer.apple.com/library/archive/technotes/tn2339/_index.html)，具体发现行为以本机实测为准。'),'',
        table(tr(['E54 API case','Mode','N','Complete ms','First inner ms','Second inner ms'],['E54 API负载','模式','样本','完整中位ms','首次内部ms','第二次内部ms']),[[case,mode,cell(a,case,mode)['n'],f"{cell(a,case,mode)['wall_ms']['median']:.3f}",f"{cell(a,case,mode)['phase_first_ms']['median']:.3f}",f"{cell(a,case,mode)['phase_second_ms']['median']:.3f}" if 'phase_second_ms' in cell(a,case,mode) else '—'] for case,mode in [('noop','off'),('noop','on'),('compile','off'),('compile','on'),('cold_env','off'),('cold_env','on'),('reuse','on'),('invalidate','on'),('sdk_only','on'),('pinned','on'),('platform','off'),('platform','on')]]),'',
        tr('126 serial unsanitized main records,2 warmup+5 evaluation blocks. No-log is a negative control: it does not remove the seconds-scale cost and has slower pairs; it is not shipped. SDKROOT alone also fails to avoid discovery. A direct compiler without its SDK fails to link. The attempted stack sample exited successfully but produced no call graph; a direct xcodebuild -find control emitted plugin failures and exceeded retained output. All development controls remain separate from formal timing.',
           '126条串行无SAN主记录，2预热＋5评价block。no-log是负结果：没有消除秒级成本且有更慢配对，不发布该策略；只设SDKROOT也没有避开发现。只用直接编译器但缺SDK会链接失败。栈采样虽退出成功却无调用栈；直接xcodebuild -find对照出现插件错误并超过保留输出，开发探针不混入正式计时。'),'',
        tr('The exact synthetic xcodebuild target produced7305 denial log entries, including2511 directory-service lookups; duplicate summaries are not exact syscall counts. Seventy separate direct-API records (1000 calls each) show quick rejected Mach lookups and accumulated costs in cache-directory/UID queries. These probes do not allocate the full xcodebuild delay to individual functions, and no rejected IPC was granted.',
           '精确过滤的合成xcodebuild目标有7305条拒绝日志，包括2511条目录服务查找；重复汇总不等于精确系统调用次数。另有70条直接API记录（各1000次调用），显示Mach拒绝通常快速返回，缓存目录／UID查询有累计成本。这些探针不能把完整xcodebuild延迟逐函数分完，也没有通过开放被拒IPC做优化。'),'',
        table(tr(['Direct API,1000 calls','Off median ms','On median ms','On worst single ms'],['直接API，每行1000次','关闭中位ms','开启中位ms','开启最慢单次ms']),[[case,*[f"{statistics.median(r['total_ms'] for r in a['ipc_rows'] if r['phase']=='evaluation' and r['case']==case and r['mode']==mode):.3f}" for mode in ['off','on']],f"{max(r['max_ms'] for r in a['ipc_rows'] if r['phase']=='evaluation' and r['case']==case and r['mode']=='on'):.3f}"] for case in sorted({r['case'] for r in a['ipc_rows']})]),'',
        tr('The implemented option is explicit --test-toolchain BIN_DIR --test-sdk SDK_DIR. It sets a pinned PATH and SDKROOT and grants no directories, IPC or network. Both paths are required and validated; no outside-sandbox workspace execution, shared lookup cache, global xcode-select change or implicit CLT substitution. Absolute /usr/bin/cc and explicit xcrun calls are not rewritten. Zero-config commands retain their original behavior and regression. This is a build-command environment optimization, separate from KV/prefill/inference work.',
           '实现的是显式--test-toolchain BIN_DIR --test-sdk SDK_DIR：绑定PATH与SDKROOT，不授权目录、IPC或网络。两路径必须同时有效；无沙箱外工作区执行、共享查找缓存、全局xcode-select修改或隐式CLT替换。不改写绝对/usr/bin/cc或显式xcrun调用。零配置命令仍保留原行为及回退。这是构建命令环境优化，与KV／预填充／推理优化分开。'),'',
        table(tr(['E55 new CLI task','Original on / bound on median ms','Paired saving ms [min,max]','Faster','Bound on−off ms [min,max]'],['E55新CLI任务','原开启／绑定开启中位ms','逐对节省ms [最小,最大]','更快','绑定开启−关闭ms [最小,最大]']),[[case,f"{cell(b,case,'on')['wall_ms']['median']:.3f} / {cell(b,case,'pinned_on')['wall_ms']['median']:.3f}",fmt(next(r for r in b['paired_summary'] if r['case']==case and r['comparison']=='binding_saving')['wall_delta_ms']),f"{next(r for r in b['paired_summary'] if r['case']==case and r['comparison']=='binding_saving')['positive']}/7",fmt(next(r for r in b['paired_summary'] if r['case']==case and r['comparison']=='bound_isolation_overhead')['wall_delta_ms'])] for case in ['checksum','archive','templates']]),'',
        '![Same-Xcode cache and new task controls](figures/sandbox-cc.png)','',
        tr('108 actual CLI tasks:3 new workloads×4 modes×(2 warmup+7 evaluation blocks), rotating/reversed order, exact program-result checks and identical selected compiler/SDK hashes. Every task has a fresh private HOME/TMPDIR; off creates/removes its directory inside the timed command, unlike E53 usual warm host cache. CLI time includes initialization, tool execution, cleanup and two scripted HTTP choices, with no model inference. C++ retains wide negative/positive residual pairs. Small-n ranges are not confidence intervals or proof of stable tail latency.',
           '108个真实CLI任务：3新负载×4模式×（2预热＋7评价block），旋转／倒序、核对程序结果和相同编译器／SDK哈希。每任务都有全新私有HOME／TMPDIR；off在计时命令中创建／清理目录，与E53通常已热的宿主缓存基线不同。CLI时间包含初始化、工具执行、清理及两次固定HTTP选择，无模型推理。C++仍有宽幅正负残差，小样本范围不是置信区间或稳定尾延迟证明。'),'',
        tr('Acceptance:561 C checks,15 OS suites, prior12 policy/8 foundation suites under sanitizers, Native14,357-token/16 Stream/72 output checks, and full default regression. Permission-binding tests cover normal compilation, outside-file refusal, secrets/config, network, parent environment and invalid paths. Two initial test-oracle mistakes are retained. Six existing native compiler warnings and uninstrumented upstream libraries remain.',
           '验收：561项C、15组OS、原12策略／8基础SAN套件、Native14,357-token／16 Stream／72输出及完整默认回归通过。绑定测试覆盖正常编译、外部文件拒绝、敏感文件／配置、网络、父环境和无效路径；两处初始测试预期错误保留。原6条Native编译警告和上游库未插桩边界不变。'),'',
        tr('[E54 evidence](../evidence/sandbox-cc-diagnostic-20261101.json), [E55 evidence](../evidence/sandbox-cc-tasks-20261101.json), [diagnostic samples](data/sandbox-cc-diagnostic-samples.csv), [direct API probes](data/sandbox-cc-ipc.csv), [new CLI samples](data/sandbox-cc-tasks-samples.csv), [all pairs](data/sandbox-cc-tasks-pairs.csv), [paired summaries](data/sandbox-cc-tasks-paired-summary.csv) and [contract](../design/test-sandbox-v1.md). Prior54 evidence files and39 figure pairs remain unchanged. No inference performance or autonomous quality claim.',
           '[E54证据](../evidence/sandbox-cc-diagnostic-20261101.json)、[E55证据](../evidence/sandbox-cc-tasks-20261101.json)、[诊断样本](data/sandbox-cc-diagnostic-samples.csv)、[直接API探针](data/sandbox-cc-ipc.csv)、[新CLI样本](data/sandbox-cc-tasks-samples.csv)、[全部配对](data/sandbox-cc-tasks-pairs.csv)、[配对汇总](data/sandbox-cc-tasks-paired-summary.csv)和[契约](../design/test-sandbox-v1.md)。旧54份证据与39组图不改，不新增推理性能或自主质量结论。'),'']
    return lines


def launch_stages_report(e,zh):
    tr=lambda en,cn:cn if zh else en
    d=e['E70'];result=['## '+tr('E70 — Before main: sandbox application, cold files and launch-chain controls','E70 — main前：沙箱应用、冷文件与启动链隔离'),'','![Launch stages](figures/launch-stages.png)','',
      tr('The historical45.989ms sample cannot be reconstructed exactly.132 diagnostic tasks separate same-profile application, constructor/main and inner direct/shell launches. Ordinary simple commands already exec into the reaped PID; adding exec has no demonstrated process-count benefit.','旧45.989ms无法事后精确重建。132诊断分别观测相同profile应用、constructor/main及沙箱内direct/shell启动。普通简单命令已经exec到被回收PID；再加exec没有减少进程数的证据。'),'','| '+tr('Profile representation','profile表示')+' | '+tr('Apply wall ms','应用墙钟ms')+' | CPU ms |','| --- | ---: | ---: |']
    for stage in ['original','grouped']:
        r=next(r for r in d['diagnostic_summary'] if (r['stage'],r['mode'])==(stage,'staged'));result.append(f"| {stage} | {r['apply_ms']['median']:.3f} | {r['apply_cpu_ms']['median']:.3f} |")
    result+=['',tr('42 cold controls compare new copies, pre-verified copies and ad-hoc re-signing. First main remains about321–323ms vs repeated21–24ms; validation/re-signing does not remove the penalty. This mixes kernel assessment, VM/cache, loader and scheduling; it is not a signing-only duration. DYLD statistics variables reach payload, but this OS emits no statistics. Constructor-to-main~0.03ms is only the final interval.','42冷文件控制比较新副本、预核验与ad-hoc重签名，首次main仍约321–323ms，重复约21–24ms；核验／重签名没有消除这段成本。内核评估、VM／缓存、loader与调度仍混合，不能称为纯签名耗时。DYLD统计变量到达payload，但本机没有输出统计；constructor到main约0.03ms只代表末段。'),'','| '+tr('Run/task','轮次／新任务')+' | '+tr('Grouped-original full ms [min,max]','分组−原实现完整ms [最小,最大]')+' | '+tr('Tool ms','工具ms')+' | A/A ms |','| --- | ---: | ---: | ---: |']
    for r in d['pair_summary']:
        v=r['full_cli_ms_delta'];q=next(x for x in d['aa_summary'] if (x['run'],x['case'])==(r['run'],r['case']));result.append(f"| {r['run']+1}/{r['case']} | {v['median']:+.3f} [{v['min']:+.3f}, {v['max']:+.3f}] | {r['test_ms_delta']['median']:+.3f} | {q['full_cli_ms_delta']['median']:+.3f} |")
    result+=['',tr(f"198 tasks pass;{d['regressions']}/54 paired regressions retained. Hash/scan and fixed-target C++ are separate workloads; old E57 C++ negatives remain unchanged. Grouping stays explicit experimental build only; default runtime/security unchanged. Short runnable counters can lag CPU, so no exact scheduler-only attribution or cross-stage gain stacking.",f"198任务通过，54评价对中{d['regressions']}个回退全部保留。hash／scan与固定target的C++任务分开，旧E57 C++负结果不改。分组仍只作显式实验构建，默认运行时／权限保持；短runnable计数会落后CPU，不能据此发布纯调度分解或跨阶段叠加收益。"),'',
      tr('561 normal/full SAN C checks each,460-path differential and15 actual OS suites each for normal/SAN grouping and fixed diagnostic launcher pass. Initial launcher-OFF mismatch and C++ fixture-log close race are retained; fixes rerun in new directories. No model/Native/Windows test.','普通／完整SAN各561 C检查、460路径差分及普通／SAN分组和修复诊断启动器各15组OS测试通过。初版启动器误接OFF负对照、C++采集收尾日志竞态均保留，修复后新目录重跑。没有模型／Native／Windows实测。'),'','[Contract](../design/test-sandbox-v1.md) · [E70 evidence](../evidence/launch-stages-20261113.json) · [tasks](data/launch-stages-tasks.csv) · [pairs](data/launch-stages-pairs.csv) · [stages](data/launch-stages-stages.csv) · [cold](data/launch-stages-cold.csv).', '',
      tr('Primary references (not timings of this installed kernel): [Apple dyld event logging](https://developer.apple.com/library/archive/documentation/DeveloperTools/Conceptual/DynamicLibraries/100-Articles/LoggingDynamicLoaderEvents.html), [XNU task counters](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/task.c), [XNU exec/security path](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/kern/kern_exec.c).','原始参考（不是本机内核实测分项）：[Apple dyld观测](https://developer.apple.com/library/archive/documentation/DeveloperTools/Conceptual/DynamicLibraries/100-Articles/LoggingDynamicLoaderEvents.html)、[XNU task计数](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/task.c)、[XNU exec／安全路径](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/kern/kern_exec.c)。'),'']
    return result

def cli_latency_report(e,zh):
    tr=lambda en,cn:cn if zh else en
    d=e['E69'];a=d['original_outlier']
    result=['## '+tr('E69 — Remaining tail: provider, startup and tool isolation','E69 — 剩余回退：provider、启动与工具隔离'),'','![CLI latency controls](figures/cli-latency.png)','',
      tr(f"Historical +{a['full_cli_ms_delta']:.3f}ms: provider +{a['provider_ms_delta']:.3f}, tools +{a['tool_ms_delta']:.3f}, parent Popen +{a['popen_call_ms_delta']:.3f}, other +{a['outside_provider_tools_popen_ms_delta']:.3f}ms. Missing HTTP/main boundaries cannot be reconstructed.",f"旧+{a['full_cli_ms_delta']:.3f}ms：provider +{a['provider_ms_delta']:.3f}、工具 +{a['tool_ms_delta']:.3f}、父Popen +{a['popen_call_ms_delta']:.3f}、其余 +{a['outside_provider_tools_popen_ms_delta']:.3f}ms。缺失的HTTP／main边界不能事后重建。"),'',
      tr('144 diagnostics separate resolver/socket/send/receive, lifecycle and child body/EOF;72 preliminary and8 smoke tasks remain separate. JSON allocator is unchanged. Thread/process fixtures and no-child read controls prevent attributing every provider spike to tool strategy. Clock domains and nested spans remain separate.','144正式诊断拆地址解析／socket／收发、CLI生命周期和子进程正文／EOF；另存72初测与8smoke。JSON分配不变。线程／独立进程fixture及无子进程读取控制避免把provider波动全归到工具策略；时钟域与相交跨度不混加。'),'','| '+tr('Run/task','轮次／任务')+' | '+tr('New-old event full ms (min,max)','新−旧event完整ms（最小,最大）')+' | '+tr('Provider ms','provider ms')+' | '+tr('A/A full ms (min,max)','A/A完整ms（最小,最大）')+' |','| --- | ---: | ---: | ---: |']
    for r in d['candidate_summary']:
        aa=next(x for x in d['aa_summary'] if (x['run'],x['case'])==(r['run'],r['case']));v=r['full_cli_ms_delta'];p=r['provider_ms_delta'];q=aa['full_cli_ms_delta']
        result.append(f"| {r['run']+1}/{r['case']} | {v['median']:+.3f} ({v['min']:+.3f}, {v['max']:+.3f}) | {p['median']:+.3f} | {q['median']:+.3f} ({q['min']:+.3f}, {q['max']:+.3f}) |")
    result += ['',tr(f"All176 fresh tasks pass. Candidate regressions {d['candidate_regressions']}/36; identical-binary A/A regressions {d['aa_regressions']}/36. All pairs, cold/warmup rows and failures are retained. Numeric127/8 connects avoid name lookup; localhost fallback, resolved-address checks and all permissions remain. No claim that a sub-ms saving removes historical40.914ms tails.",f"176新任务全部通过。候选回退{d['candidate_regressions']}/36；相同二进制A/A回退{d['aa_regressions']}/36。全部配对、冷启动／预热行和失败保留。数字127/8直接连接省去名称解析，localhost回落、解析后地址复核及原权限保持；亚毫秒成本减少不代表旧40.914ms尾延迟已清除。"),'',
      tr('Candidate rejected for default: all-sample paired full CLI median +0.2395ms (20/36 slower), despite provider -0.2635ms (34/36 faster). Default HTTP restored byte-for-byte to E68; explicit --numeric rebuild only.36 separate observer-control tasks retain measurement overhead and noise.','候选未进入默认：完整任务逐对中位+0.2395ms（20/36回退），尽管provider中位−0.2635ms（34/36更快）。默认HTTP已逐字节恢复E68；仅显式--numeric重建实验候选。另存36同负载观察器对照，观测开销与波动不扣成免费收益。'),'',
      tr('Normal/full SAN each pass50-case JSON,181 assertions and40 actual CLI safety cases; numeric/localhost wire checks and non-loopback denials added. Full final default regression passes. Synthetic loopback only; no real cloud/local model, Native inference or Windows test.','普通／完整SAN各通过50案例JSON、181断言和40真实CLI安全案例；新增数字／localhost逐字节协议及非回环拒绝，最终默认完整回归通过。仅合成回环，无真实云／本地模型、Native推理或Windows实测。'),'','[Contract](../design/json-backends-v1.md) · [E69 evidence](../evidence/cli-latency-20261113.json) · [fresh](data/cli-latency-fresh.csv) · [candidate pairs](data/cli-latency-candidate-pairs.csv) · [A/A](data/cli-latency-aa-pairs.csv) · [stages](data/cli-latency-stages.csv).','']
    return result

def json_latency_report(e,zh):
    tr=lambda en,cn:cn if zh else en
    d=e['E68'];a=d['original_outlier']
    def micro(case,arm):return next(r['wall_us']['median'] for r in d['micro_summary'] if (r['stage'],r['case'],r['arm'])==('allocator_quiet',case,arm))
    return ['## '+tr('E68 — 101ms attribution: startup, allocation and EOF waiting','E68 — 101ms归因：启动、分配与EOF回收等待'),'',
      tr(f"Historical E67 run0/segment/block7 is +{a['full_cli_ms_delta']:.3f}ms: tools +{a['tool_ms_delta']:.3f}ms (test.run +77.727ms, files -1.094ms), provider +{a['provider_ms_delta']:.3f}ms, residual +{a['outside_provider_and_tools_ms_delta']:.3f}ms. The enclosing segment is not added again. That record has no allocator/launch/EOF boundaries; the exact historical system event remains unknown.",
         f"旧E67第1轮segment/block7多{a['full_cli_ms_delta']:.3f}ms：工具+{a['tool_ms_delta']:.3f}ms（test.run +77.727、文件−1.094），provider +{a['provider_ms_delta']:.3f}，残差+{a['outside_provider_and_tools_ms_delta']:.3f}ms。segment包含工具，不重复相加。旧记录缺少分配／启动／EOF边界，无法完整还原该次系统事件。"),'',
      '![JSON latency attribution](figures/json-latency.png)','',
      tr('90 matched diagnostic tasks compare ordinary secure yyjson against instrumented heap/poll,pool/poll,heap/event,pool/event. A further45 tasks reuse the warmed payload inode. Same command/output/canonical requests, original permissions, no model. Lifecycle CLOCK_MONOTONIC aligns with the parent; child witness and TestRunTrace use MONOTONIC_RAW. Those clock domains are never subtracted across each other.',
         '90次同负载诊断比较普通secure yyjson与插桩heap/poll、pool/poll、heap/event、pool/event；另45次复用预热payload inode。命令／输出／规范请求相同，权限不变、无模型。生命周期MONOTONIC与父进程对齐，子见证／TestRunTrace为MONOTONIC_RAW，两时钟不跨域相减。'),'',
      table(tr(['Reused tiny /7 evaluation blocks','EOF wait ms: median [min,max]','Spawn call median ms','Launch to main median ms','Body median us'],['复用tiny／7评价块','EOF等待ms：中位[最小,最大]','spawn调用中位ms','启动到main中位ms','body中位us']),[
        [r['arm'],fmt(r['eof_wait_ms'],precision=3),f"{r['spawn_ms']['median']:.3f}",f"{r['launch_to_main_ms']['median']:.3f}",f"{r['body_ms']['median']*1000:.3f}"] for r in d['diagnostic_summary'] if r['stage']=='reused_payload' and r['arm']!='plain']),'',
      tr('Heap and pool both show roughly11ms EOF polling; the existing exit-event/bounded1ms race path cuts this to0–1.1ms. Adopt only that ordinary non-tail wait change. Actual waitpid still confirms exit, failures retain old polling, deadlines/kill/cleanup/output/once-only behavior stay. JSON allocation remains standard heap; no1MiB pool in default.',
         'heap与pool均显示约11ms EOF轮询，复用已有退出事件／有界1ms竞态路径降至0–1.1ms。本轮只采纳普通非tail回收改变；仍由真正waitpid确认退出，失败回退原poll，超时／杀组／清理／输出／只执行一次保持。默认JSON仍为heap，不引入1MiB池。'),'',
      table(tr(['Diagnostic payload','First arm?','Launch-to-main ms: median [min,max]','Body median us','n'],['诊断payload','每块首策略？','启动到main ms：中位[最小,最大]','body中位us','n']),[
        [r['stage'],r['first_in_block'],fmt(r['launch_to_main_ms'],precision=3),f"{r['body_ms']['median']*1000:.3f}",r['launch_to_main_ms']['n']] for r in d['cold_summary']]),'',
      tr('A newly copied executable can spend about300ms before main, with only microseconds in its body. It systematically hits the first arm. Old cold rows remain; reused-inode controls remove that confound from fresh warm-file comparisons. Loader/signature/cache/IPC/scheduling inside the launch gap are not individually attributed. This new fixture finding does not retrospectively explain the original printf-only101ms.',
         '新复制程序可在main前耗约300ms，body仅微秒，且集中在首策略。冷样本全保留，复用inode把该混杂从新暖文件对照分开；启动间隙内loader／签名／缓存／IPC／调度未再逐一归因。它是新诊断任务发现，不能倒推解释原printf的101ms。'),'',
      table(tr(['No-tool same-frame replay /us','Plain control','Quiet heap','Quiet pool'],['无工具同框架重放／us','普通控制','关闭分配跟踪heap','关闭分配跟踪pool']),[[case,*[f'{micro(case,arm):.3f}' for arm in ['plain','heap_quiet','pool_quiet']]] for case in ['one_call','eight_calls','metadata48k']]),'',
      tr('528 micro blocks retain both counter-enabled and quiet controls,2 warmups/9 evaluation means x200 operations. Per-allocation clocks/maps explain much of the first heap/pool gap. Quiet variants keep document/release clocks in both arms; their difference is sub-microsecond here and does not support allocator work as the main101ms cause. Quantized zero fields are not zero cost. Pool libc counts exclude arena storage;1MiB call-scoped frame remains an experimental cost.',
         '528 micro块保留带分配计数和quiet控制，2预热／9评价均值×200次。逐分配时钟／映射解释了首轮heap/pool差的很大部分；quiet两侧仍保留document／release时钟，本组差为亚微秒，不支持分配是101ms主因。量化为0不代表无成本，pool的libc计数不含arena存储，1MiB调用栈框架仍是实验成本。'),'',
      table(tr(['New uninstrumented task','Event-poll full ms: median [min,max]','test.run paired median ms','Regressions'],['新未插桩任务','event−poll完整ms：中位[最小,最大]','test.run逐对中位ms','回退']),[
        [f"run{r['run']+1} /{r['case']}",fmt(r['full_cli_ms_delta'],precision=3),f"{r['test_ms_delta']['median']:.3f}",f"{r['slower']}/9"] for r in d['fresh_summary']]),'',
      tr('88 tasks pass: two runs of NEW511-record file hash/line-scan tasks x2 warmup+9 evaluation pairs. Every CLI/private sandbox is new; executable/input inode/path are reused within each run/task, so this measures warm application files, not cold startup. Exact results, original file bytes, PREFIX/SUFFIX and request bodies match.27/36 evaluation pairs faster,9 regressions, worst +40.914ms retained. Reducing one wait does not remove arbitrary startup/tool/provider tails.',
         '88任务全通过：新511条记录文件hash／行扫描，两轮各2预热＋9评价对。每次CLI／私有沙箱新建，同轮任务复用可执行文件／输入inode及路径，所以测暖应用文件，不是冷启动。精确结果、原文件字节、PREFIX/SUFFIX和请求正文一致；36评价对27快／9回退，最差+40.914ms保留。减少一段等待不等于消除启动／工具／provider长尾。'),'',
      tr('Default/full sanitizer JSON50/50,181 assertions and40 CLI safety cases/build pass; full default regression and additional default non-tail EOF-before-exit/exit7/once/small-buffer/timeout/30-exit-loop tests pass under ASan/UBSan too. Native/Windows/model inference not rerun. Initial allocator-macro build and wrong-object diagnostic linkage failures, cold smoke and all negative pairs remain.',
         '默认／完整SAN的JSON50/50、181断言、各40CLI安全案例通过；完整默认回归及新增默认非tail EOF早于退出／exit7／只执行一次／小容量／超时／30退出循环也通过SAN。Native／Windows／模型未复测。初始malloc宏编译、诊断链接选错对象、冷smoke及所有负对保留。'),'',
      tr('simdjson remains an optional E66 experiment. Both libraries can handle multiple fields after one parse; yyjson provides a DOM that can be jointly traversed, while On-Demand consumes values as iterators. Fusing business checks is an adapter choice, not a guarantee of one physical scan. On-Demand does not fully validate unconsumed values by default; cxf must still validate unknown fields and publish only after complete admission. See [yyjson API](https://github.com/ibireme/yyjson/blob/0.13.0/doc/API.md) and [simdjson basics](https://github.com/simdjson/simdjson/blob/v5.1.1/doc/basics.md).',
         'simdjson保留为E66可选实验。两库都能一次解析后处理多个字段：yyjson的DOM可联合遍历，On-Demand按迭代器消费值；合并业务检查由适配器决定，不保证一次物理扫描。On-Demand默认不完整校验未消费值，cxf仍须检查未知字段，完整准入后才发布。见[yyjson API](https://github.com/ibireme/yyjson/blob/0.13.0/doc/API.md)和[simdjson说明](https://github.com/simdjson/simdjson/blob/v5.1.1/doc/basics.md)。'),'',
      tr('[Contract](../design/json-backends-v1.md) · [wait lifecycle](../design/test-sandbox-v1.md) · [E68 evidence](../evidence/json-latency-20261113.json) · [fresh tasks](data/json-latency-fresh.csv) · [all pairs](data/json-latency-pairs.csv) · [diagnostics](data/json-latency-diagnostics.csv) · [stage fields](data/json-latency-stages.csv) · [micro](data/json-latency-micro.csv). Old68 evidence/46 figure pairs remain byte-identical; no cross-stage gain stacking or push.',
         '[契约](../design/json-backends-v1.md) · [回收生命周期](../design/test-sandbox-v1.md) · [E68证据](../evidence/json-latency-20261113.json) · [新任务](data/json-latency-fresh.csv) · [全部配对](data/json-latency-pairs.csv) · [诊断](data/json-latency-diagnostics.csv) · [阶段字段](data/json-latency-stages.csv) · [micro](data/json-latency-micro.csv)。旧68证据／46组图原字节不改，不跨阶段叠加收益，本轮未推送。'),'']


def default_json_report(e,zh):
    tr=lambda en,cn:cn if zh else en
    d=e['E67']
    def micro(case,mode):return next(r['wall_us'] for r in d['micro_summary'] if (r['case'],r['mode'])==(case,mode))
    return ['## '+tr('E67 — Default pure-C yyjson: validation and measured costs','E67 — 默认纯C yyjson：完整校验与实测成本'),'',
      tr('Default HTTP action parsing now uses pinned MIT yyjson0.13.0, compiled as C with no simdjson/C++ runtime. Complete JSON/UTF-8/escapes/trailing/depth checks include unselected fields. Every call and nested argument must validate and fit before any output is changed or published. Temporary root/argument DOMs are freed before return; no static parser pool or permissive fallback. Existing file/network/egress/permission controls remain.',
         '默认HTTP动作解析已接入固定MIT yyjson0.13.0，纯C编译，不引入simdjson／C++运行时。整份JSON／UTF-8／转义／尾随数据／深度包含未选字段；所有调用和嵌套参数及总容量均成功后才修改／发布输出。临时根／参数DOM在返回前释放，无静态池、无宽松回退，文件／网络／外发与权限边界保持。'),'',
      tr('Normal and full ASan/UBSan: default50/50 versus historical control27/50; all shorter prefixes of4 fixtures rejected by default, failure output unchanged and same-process recovery passes.181 assertions per build include all4 single-call and18 eight-call OOM points.40 actual CLI safety cases per build cover11 malformed-response -> next-good-task REPL recoveries,13 segments,4 edits and12 data-policy cases. Full make test passes;3 transport modes reject full-capacity/truncated input even if buffered JSON is complete.',
         '普通及完整ASan/UBSan：默认50/50，对照旧版27/50；4输入所有较短前缀均被默认拒绝，失败缓冲不变、同进程恢复通过。各181断言含单调用4与8调用18个OOM分配点。各40真实CLI安全案例：11非法响应→下一正常任务REPL恢复、13段、4编辑、12数据策略；完整make test通过，3种传输模式均拒绝容量填满／truncated，即使已有完整JSON。'),'',
      '![Default yyjson](figures/yyjson-default.png)','',
      table(tr(['Same response','Old pure-C median wall us','Default yyjson median wall us','Paired delta us [min,max]','Current slower'],['同一响应','旧纯C墙钟中位us','默认yyjson墙钟中位us','逐对差us [最小,最大]','新版更慢']),[
        [r['case'],f"{micro(r['case'],'before')['median']:.3f}",f"{micro(r['case'],'current')['median']:.3f}",f"{r['delta_us']['median']:+.3f} [{r['delta_us']['min']:+.3f},{r['delta_us']['max']:+.3f}]",f"{r['slower']}/15"] for r in d['micro_paired_summary']]),'',
      tr('272 rows =8 shapes x2 arms x17 blocks x200 operations;2 warmup blocks and15 evaluation block means, rotated order, O2 without allocation diagnostics. Full validation differs from the permissive old baseline. Small-input regressions and sub-microsecond timer/framework limits remain; no universal or cross-shape aggregate speedup.',
         '272行＝8形状×2后端×17block×200次；2预热、15评价块均值，轮换顺序，O2且不插分配计数。新完整校验与旧宽松基线语义不同；小输入回退和亚微秒框架／时钟限制保留，不作普适或跨形状累加提速。'),'',
      table(tr(['Default allocation /shape','Requested temporary peak B','Live B after return'],['默认分配／形状','请求的临时峰值B','返回后live B']),[[r['case'],r['peak_bytes'],r['live_bytes']] for r in d['diagnostics'] if r['mode']=='current']),'',
      tr('Old parser has no parser heap. New8-call peak4,934B retains argument DOM views until atomic commit, not a permanent context copy.48KB metadata peak176,977B is transient. Requested-allocation diagnostics are separate builds; after-call heap samples miss that transient DOM. Whole-process RSS includes core, executable, fixtures, output stack and initial validation. No model/KV allocation or zero-copy claim.',
         '旧解析器没有解析堆；新8调用峰值4,934B是为原子提交暂留参数DOM视图，不是永久上下文副本。48KB metadata峰值176,977B为临时分配；诊断独立构建，调用后堆采样会漏掉瞬时DOM。整进程RSS包含核心、程序、fixture、输出栈和初次校验，不是模型／KV分配，也不称零复制。'),'',
      table(tr(['Actual CLI RSS (separate tasks)','Old median B','Current median B'],['实际CLI RSS（独立任务）','旧版中位B','新版中位B']),[
        [case,*[int(next(r['process_max_rss_bytes']['median'] for r in d['cli_memory_summary'] if (r['case'],r['mode'])==(case,mode))) for mode in ['before','current']]] for case in ['read','segment','read48k']]),'',
      tr('18 independent system-time RSS tasks (3 repeats/arm/task), not E2E timing samples. Debug-stripped executable264,856 ->455,336B (+190,480B); both link only the system C runtime. File bytes, VM text segment sizes and RSS are different. Default make vendors only exact yyjson source/header/MIT license/UPSTREAM metadata; no network or C++ build dependency.',
         '18次独立system-time RSS任务（每后端／任务3次），不进入端到端计时。去调试信息程序264,856→455,336B（+190,480B），均只链接系统C运行时；文件、VM text段和RSS分开。默认make仅纳入精确yyjson源码／头／MIT许可／UPSTREAM元数据，无联网或C++构建依赖。'),'',
      table(tr(['Run /real task','Full CLI paired delta ms: median [min,max]','Current slower'],['轮次／真实任务','完整CLI逐对差ms：中位[最小,最大]','新版更慢']),[
        [f"{r['run']+1} /{r['case']}",f"{r['full_cli_ms_delta']['median']:+.3f} [{r['full_cli_ms_delta']['min']:+.3f},{r['full_cli_ms_delta']['max']:+.3f}]",f"{r['slower']}/9"] for r in d['cli_summary']]),'',
      tr('132 actual tasks pass: two complete runs of3 reads, append/test.run/append and3 reads with48KB unselected UTF-8 metadata. Same workspace inode/version and byte-identical request bodies within every pair;2 warmup +9 evaluation pairs/cell. Start-to-exit excludes fixture/server setup/shutdown. API/provider/tool spans overlap; these loopback results are not cloud-model waiting. +101.195ms segment regression and every negative pair remain; no stable causal end-to-end gain.',
         '132实际任务全通过：两整轮3读取、append/test.run/append，以及带48KB未选中文metadata的3读取。每对同workspace inode／版本、请求正文逐字节相同，每格2预热＋9评价对；启动至退出排除桩准备／关停。API／provider／工具跨度相交，回环不能冒充云模型等待。保留+101.195ms段回退及所有负对，未证明稳定因果端到端收益。'),'',
      tr('[Contract/reproduction](../design/json-backends-v1.md) · [E67 evidence](../evidence/yyjson-default-20261113.json) · [all timing](data/yyjson-default-timing.csv) · [pairs](data/yyjson-default-pairs.csv) · [correctness](data/yyjson-default-correctness.csv) · [allocation](data/yyjson-default-diagnostics.csv) · [memory](data/yyjson-default-memory.csv) · [CLI](data/yyjson-default-cli.csv) · [CLI RSS](data/yyjson-default-cli-memory.csv). Prior67 evidence/45 figures unchanged. Native build entries include new C dependencies but no model/Native/Windows/MSVC/WSL or SSE acceptance. Raw-text data API validates outer JSON/message integrity but does not dispatch/admit inner tools; auxiliary text still rejects control channels.',
         '[契约与复现](../design/json-backends-v1.md) · [E67证据](../evidence/yyjson-default-20261113.json) · [全部计时](data/yyjson-default-timing.csv) · [配对](data/yyjson-default-pairs.csv) · [正确性](data/yyjson-default-correctness.csv) · [分配](data/yyjson-default-diagnostics.csv) · [内存](data/yyjson-default-memory.csv) · [CLI](data/yyjson-default-cli.csv) · [CLI RSS](data/yyjson-default-cli-memory.csv)。旧67证据／45图不改。Native构建入口已补C依赖，但未跑模型／Native／Windows/MSVC/WSL或SSE验收。原始文本数据API校验外层JSON／消息完整性，不准入／执行内层工具；辅助文本仍拒绝控制通道。'),'']


def json_report(e,zh):
    tr=lambda en,cn:cn if zh else en
    d=e['E66'];backends=['legacy','simdjson','yyjson']
    def micro(case,b,life='steady'):
        return next(r['wall_us']['median'] for r in d['micro_summary'] if (r['case'],r['backend'],r['layout'],r['lifecycle'])==(case,b,'tight',life))
    return ['## '+tr('E66 — JSON backends: correctness and actual costs','E66 — JSON后端：正确性与实际开销'),'',
      tr('Historical comparison before E67 default migration; its default-unchanged statements and recommendations describe that stage. E67 above measures the actual pure-C default separately.',
         'E67默认迁移之前的历史对照；下述“默认未替换”及建议均为E66阶段状态，上方E67另测真正纯C默认构建。'),'',
      tr('Compared the frozen C decoder, simdjson5.1.1 On-Demand through a C ABI, and yyjson0.13.0. Schema projection, action construction and counters are C; no Go runtime or HPC/AGPL source copied. These are optional experiment binaries; the default parser is unchanged. No local/cloud model was called.',
         '对照冻结的原C解析器、经C ABI的simdjson5.1.1 On-Demand与yyjson0.13.0。协议投影、动作生成和计量用C，无Go运行时、未复制HPC／AGPL源码。仅实验二进制可选，默认解析器未替换；没有调用本地或云模型。'),'',
      tr('Independent strict oracle: legacy27/50, each candidate50/50 in both normal and full ASan/UBSan builds. Legacy admits22 invalid responses and rejects one valid escaped-key equivalent; accepts4 truncated suffixes per each of4 fixtures. Both candidates validate before publishing actions, preserve input, recover on the same owner after errors, and reject partial output capacity. Finite cases are not a proof of all JSON equivalence.',
         '独立严格oracle：普通与完整ASan/UBSan均为原C27/50、两个候选各50/50。原C接受22个非法响应、拒绝1个合法转义键等价输入；4种全切片输入各接受4个截断前缀。候选完整校验后才发布动作，保持输入不变、同owner错误后可恢复、小输出容量不发布部分结果；有限案例不能证明任意JSON等价。'),'',
      tr('All original segment/edit/data-policy suites pass. The expanded run contains99 normal and63 sanitizer cases, including2 failing legacy protocol-gate cases in each run: malformed metadata before or after choices still triggers an authorized append. Candidates reject before effects. Permissions and OS sandbox were not widened. This pre-existing default-parser validation gap remains open pending migration.',
         '原串行段／编辑／数据策略套件均通过（含新增协议项，普通99案例、SAN63案例）。其中另列的原C协议门禁各有2个失败：choices前或后的metadata非法仍触发授权目录内追加；候选均执行前拒绝。没有扩大权限或OS沙箱，默认解析器的既有完整性缺口仍待迁移修复。'),'',
      '![JSON backends](figures/json-backends.png)','',
      table(tr(['Tight input / wall us','Legacy steady','simdjson steady','yyjson steady','simdjson cold','yyjson cold'],['tight输入／墙钟us','原C复用','simdjson复用','yyjson复用','simdjson新建','yyjson新建']),[
        [case,*[f'{micro(case,b):.3f}' for b in backends],*[f'{micro(case,b,"cold"):.3f}' for b in backends[1:]]]
        for case in ['text_ascii','text_utf8','one_call','escaped_call','eight_calls','segment_three','metadata8k','metadata48k']]),'',
      tr('1056 main blocks:8 shapes x3 arms x2 layouts x2 lifecycles x11 blocks,200 operations each;2 warmups,9 evaluation block means. Backend order rotates. Cold legacy is stateless and has no artificial owner allocation. Another2112 preliminary rows retain the initial owner-biased control and a corrected run overlapping short correctness subprocesses at its start; neither contributes to main summaries. Sub-microsecond differences are near harness/timer limits. No aggregate speedup across unlike shapes.',
         '1056主block：8形状×3后端×2布局×2生命周期×11block，每块200次；2预热、9评价块均值，后端轮换。原C无状态，cold不人为分配owner。另2112初测行保留首轮owner混杂和启动时短正确性子进程重叠的一轮，均不进主汇总。亚微秒差异接近框架／时钟限制，不跨异质形状汇总提速。'),'',
      table(tr(['Tight /8 calls','Argument parses','Detach parses','C materialization B','Padding copy B','Legacy decoded B','Legacy memmove B'],['tight／8调用','参数解析','解除借用解析','C实体化B','padding复制B','原解码写B','原memmove B']),[
        [r['backend_name'],r['argument_parses'],r['detach_parses'],r['c_copy_bytes'],r['padding_copy_bytes'],r['legacy_decoded_bytes'],r['legacy_move_bytes']]
        for r in d['diagnostics'] if r['case']=='eight_calls' and r['layout']=='tight']),'',
      tr('Argument decoding16 ->8, but simdjson adds9 tiny empty-document parses to detach borrowed pointers. Counters are source-level operations, not total parser passes or physical memory traffic. Library internal copies remain unknown. Actual CLI has no readable-capacity contract, so simdjson must copy tight input; padded-root tests remove only the root copy, not nested arguments. No end-to-end zero-copy claim.',
         '参数解码16→8，但simdjson增加9次微小空文档解析以解除借用指针。计数为源码操作，不是总解析遍数或物理内存流量；库内复制未知。实际CLI缺少可读capacity契约，simdjson必须复制tight输入；padded只消除根复制，嵌套参数仍复制，不宣称全链路零复制。'),'',
      table(tr(['48KB UTF-8 metadata / tight','Tracked requested peak B','After-call heap delta B','Process max RSS B'],['48KB中文metadata／tight','可追踪请求峰值B','调用后进程堆增量B','进程最大RSS B']),[
        [b,next(r['tracked_peak_bytes'] for r in d['diagnostics'] if (r['case'],r['layout'],r['backend_name'])==('metadata48k','tight',b)),
         *[f"{next(r[k]['median'] for r in d['memory_summary'] if (r['case'],r['layout'],r['backend'])==('metadata48k','tight',b)):,.0f}" for k in ['retained_delta_bytes','process_max_rss_bytes']]] for b in backends]),'',
      tr('Tracked peak includes152B of experiment owner; legacy parser itself has no parser heap. simdjson C++ internal allocation is excluded from tracked counters but appears in process-heap snapshots. yyjson frees DOM inside the call, so after-call sampling misses its transient allocation. RSS includes executable/harness/fixture/oracle and the initial correctness parse; these metrics cannot be merged.',
         '可追踪峰值含152B实验owner，原C本身没有解析器堆。simdjson的C++内部内存不进可追踪计数，但会反映在进程堆快照；yyjson在调用内释放DOM，调用后采样漏掉其瞬时分配。RSS包含程序／框架／fixture／oracle及首轮正确性检查，三类指标不能混用。'),'',
      tr('All three experiment CLIs and the micro driver link both candidate libraries/C++ runtime to isolate parser paths. Their RSS is not the production pure-C executable footprint. These controls do not measure packaging/startup costs of introducing C++ dependencies into the default build; dependency overhead is not zero by inference.',
         '三个实验CLI及微基准均共同链接两库／C++运行时，以隔离解析路径；其RSS不是生产纯C程序体积。本对照未度量默认构建引入C++依赖的包体／启动成本，不能推断依赖开销为零。'),'',
      table(tr(['Run /actual task','Candidate','CLI paired delta ms: median [min,max]','Slower'],['轮次／真实任务','候选','完整CLI逐对差ms：中位[最小,最大]','更慢']),[
        [f"{r['run']+1} /{r['case']}",r['backend'],f"{r['full_cli_ms_delta']['median']:+.3f} [{r['full_cli_ms_delta']['min']:+.3f},{r['full_cli_ms_delta']['max']:+.3f}]",f"{r['slower']}/5"] for r in d['cli_summary']]),'',
      tr('84 actual CLI tasks, two complete runs:3 reads or append/test.run/append. Within each block all request bodies match byte-for-byte; startup through exit timed, fixture setup/shutdown excluded. Provider/tool spans remain separate and overlap. All84 tasks pass. Millisecond-scale launch/tool/scheduler variability dominates microsecond parsing; retain the +149.531ms outlier and every regression. No stable causal end-to-end benefit established.',
         '两整轮共84真实CLI任务：3次读取，或append/test.run/append。每block各后端请求正文逐字节相同；计启动至退出，排除fixture准备／关停。provider与工具跨度单列且相交，84任务均通过。毫秒级启动／工具／调度波动掩盖微秒级解析差异，保留+149.531ms长尾及所有回退；未证明稳定因果端到端收益。'),'',
      tr('Recommendation: qualify pure-C yyjson first for protocol hardening; keep simdjson optional for larger response/reuse workloads. Neither default migration, streaming SSE parsing nor Windows/MSVC/WSL acceptance is delivered. [Contract/reproduction](../design/json-backends-v1.md) · [E66 evidence](../evidence/json-backends-20261113.json) · [all timing](data/json-timing.csv) · [pairs](data/json-pairs.csv) · [correctness](data/json-correctness.csv) · [copies](data/json-diagnostics.csv) · [memory](data/json-memory.csv) · [CLI](data/json-cli.csv). Prior66 evidence and44 figure pairs are byte-identical; historical engine/model results are unchanged.',
         '建议先用纯C yyjson做协议安全收口候选，simdjson保留大响应／复用场景可选路线。尚未迁移默认后端、实现流式SSE解析或验收Windows/MSVC/WSL。[契约与复现](../design/json-backends-v1.md) · [E66证据](../evidence/json-backends-20261113.json) · [全部计时](data/json-timing.csv) · [配对](data/json-pairs.csv) · [正确性](data/json-correctness.csv) · [复制](data/json-diagnostics.csv) · [内存](data/json-memory.csv) · [CLI](data/json-cli.csv)。旧66证据与44组图原字节不改，历史推理／模型成绩不变。'),'']


def segment_report(e,zh):
    def tr(a,b):return b if zh else a
    d=e['E65']
    lines=['## '+tr('E65 — Bounded serial segments and trusted recovery receipts','E65 — 有界串行段、可信回执与局部修订'),'',
      tr('Opt in with --segments. task.segment accepts1–8 serial steps, retains a confirmed prefix, stops dependent suffixes as notrun, and accepts only revisions beginning at the current committed count. The private4,144-byte C ledger stores metadata, not another result-body transcript. Unknown effects block. Default independent batches and OS/data restrictions remain unchanged.',
         '显式--segments开启task.segment：1–8步串行、保留确认成功前缀、失败后依赖后缀notrun，只允许从committed位置修订。C运行时私有账本固定4,144B，仅元数据、不另存结果正文；unknown停止。默认独立批次与文件／网络权限不变。'),'',
      tr('138 assertions pass normally and with ASan/UBSan;13 real-CLI cases pass in both builds, including lost post-effect delivery, duplicate revisions, semantic test failure, sensitive data, unavailable capabilities and direct-tool bypass. Three timing-attribution checks and default regressions pass. Local models were not called.',
         '138项断言通过普通／ASan/UBSan；两种构建各13项真实CLI验收，覆盖效果后回执丢失、重复修订、测试非零、敏感数据、未授权能力与直接工具绕过。3项计时归属检查和默认回归通过；未调用本地模型。'),'',
      '![Serial segment controls](figures/serial-segment.png)','',
      table(tr(['Matched local workload','Steps','Evaluation pairs','Added wall us/segment: median [min,max]','On slower'],['同负载本地工作','步数','评价配对','额外墙钟us/段：中位[最小,最大]','on更慢']),[[r['case'],r['steps'],r['pairs'],f"{r['extra_us']['median']:.3f} [{r['extra_us']['min']:.3f}, {r['extra_us']['max']:.3f}]",r['on_slower']] for r in d['overhead_summary']]),'',
      tr('153 O2 block records:2 warmup +15 evaluation pairs per cell,100 operations/block, alternating order. Includes fresh ledger reset, strict parsing, result hashing and bounded receipt formatting. Direct callback loops are the baseline. Fixed struct/stack capacities are not RSS; SAN/model/network time is excluded from this table.',
         '153条O2 block：每格2预热＋15评价配对，每block100次，顺序交替；包含新任务账本重置、解析、结果hash与有界回执。基线为相同callback直接循环。固定结构／栈容量不等于RSS；此表不含SAN／模型／网络时间。'),'',
      table(tr(['Live cloud task','rep','off/on strict','off/on API rounds','Full task on-off ms','API wait on-off ms'],['真实云任务','重复','off/on严格验收','off/on API轮数','整任务on-off ms','API等待on-off ms']),[[r['case'],r['rep'],f"{int(r['off_passed'])}/{int(r['on_passed'])}",f"{r['off_rounds']}/{r['on_rounds']}",f"{r['task_ms_delta']:+.3f}",f"{r['api_ms_delta']:+.3f}"] for r in d['pairs']]),'',
      tr('deepseek-v4-flash-0731:12 tasks /97 upstream API rounds; strict on6/6,off0/6. Five off failures retain expected labels/value but miss required final LF; one lost-receipt off run dispatches append9 times, never tests and reaches the upstream-call cap. Repair on observes actual exit1 then0; two direct-tool bypass attempts are denied. All on tasks dispatch PREFIX/SUFFIX only once each. Different structured arguments, prompts, round counts and pass outcomes confound timing and quality: these are finite capability observations, not a general success rate or causal speedup.',
         'deepseek-v4-flash-0731共12任务／97上游API轮：严格on6/6、off0/6。5次off标签／数值分项基本正确但缺规定末尾LF；另一次丢回执off追加派发9次、没运行测试并到上游调用上限。修复on均实际exit1→0，两次直接工具绕过尝试被拒；on各任务PREFIX/SUFFIX仅各派发一次。结构化参数、提示、轮数和成功结果均不同，不能把有限样本写成通用通过率或因果提速。'),'',
      tr('Correctly scoped cloud segment coordination totals0.023–1.103ms/task, including trace formatting/scheduling. An initial collector subtracted raw diagnostic reads too and produced negative residuals; original fields remain beside replay-corrected values. API/provider/relay/segment/tool spans overlap and must not be added. Lost delivery is tested with a compiled test-only hook, not process-crash recovery.',
         '按段内实际派发归属后，云任务累计协调0.023–1.103ms，含trace格式化／调度。初采集误扣段外诊断读取而出现负残差，原字段与原trace重放修正值并存。API／provider／relay／段／工具跨度相交，不相加。丢交付用测试编译开关注入，不是进程崩溃恢复。'),'',
      tr('[Contract](../design/action-granularity-v1.md) · [E65 evidence](../evidence/serial-segment-20261102.json) · [all overhead blocks](data/segment-overhead.csv) · [tasks](data/segment-tasks.csv) · [97 API rounds](data/segment-rounds.csv) · [all paired outcomes](data/segment-pairs.csv). No durable restart, unknown-effect reconciliation, arbitrary script-PC resume or Windows/Native acceptance. Prior65 evidence files and43 figure pairs are unchanged; inference benchmarks remain historical.',
         '[契约](../design/action-granularity-v1.md) · [E65证据](../evidence/serial-segment-20261102.json) · [全部开销block](data/segment-overhead.csv) · [任务](data/segment-tasks.csv) · [97轮API](data/segment-rounds.csv) · [全部配对](data/segment-pairs.csv)。未交付持久重启、unknown核对、任意脚本行号恢复或Windows／Native验收。旧65证据和43组图不改，推理成绩仍为历史版本。'),'']
    return lines

def action_report(e,zh):
    def tr(a,b):return b if zh else a
    d=e['E64']
    lines=['## '+tr('E64 — Action granularity and failure-recovery capability audit','E64 — 动作粒度与失败后续做能力审计'),'',
      tr('Historical E64 runtime (before E65) was unchanged from3d5822e. A response can dispatch1–8 admitted calls; the default single-tool limit is a prompt policy. Results/errors resume the same task. There is no runtime N_max option, dependent serial pipeline with failure short-circuit, notrun receipt, REWIND, durable prefix ledger or automatic resume inside a script.',
         '历史E64运行时（E65之前）与3d5822e一致。一轮可派发1–8条准入动作，默认单工具是提示策略；结果／错误回到原任务。尚无运行时N_max、带失败短路的依赖串行段链、notrun回执、REWIND、持久前缀账本或脚本内部自动恢复。'),'',
      table(tr(['Scripted real CLI mechanism','Expected observation','Check'],['脚本决策的实际CLI机制','预期观察','验收']),[[r['case'],f"PREFIX={r['prefix_count']}, SUFFIX={r['suffix_count']}, failure_seq2={r['failure_seq_2_reported']}",'PASS' if r['mechanism_check_passed'] else 'FAIL'] for r in d['mechanism_cases']]),'',
      tr('Six normal and six ASan/UBSan mechanism cases pass. A failed middle action does not stop its suffix; unknown capability or9 actions reject the whole batch before effects. A scripted model can repair only the remaining item. Re-running an opaque script repeats PREFIX twice; a deliberately checkpointed script keeps it once. These are mechanism witnesses, not model-quality successes.',
         '普通和ASan/UBSan各6组机制探测通过。中间动作失败不阻止同批后缀；未知能力或9动作在副作用前整批拒绝。脚本决策可只修剩余项；不透明脚本重跑使PREFIX出现两次，显式checkpoint才保持一次。这是机制证据，不是模型能力通过率。'),'',
      table(tr(['Actual model task','rep','API calls','Returned batch sizes','Test exits','Strict task','Diagnostic'],['真实模型任务','重复','API次数','实际返回批大小','测试exit','严格整任务','分项诊断']),[[t['case'],t['rep'],t['api_calls'],str(t['batch_sizes']),str(t['test_exits']),'PASS' if t['passed'] else 'FAIL',('independent math PASS; LF/prefix-byte contract FAIL' if t['case']=='c_repair' else 'text correct; final LF missing' if t['case'] in ('single_files','batch_files') else 'PREFIX repeated; audit overwrite requested' if t['audit_rewrite_requested'] else 'PREFIX repeated')] for t in d['tasks']]),'',
      tr('Requested model deepseek-v4-flash-0731 performs8 real tasks /46 API rounds. All8 fail the frozen strict full-task oracle; retain the zero rather than relax success criteria. Independent batches actually contain3 calls and need2 API rounds versus4 in single mode; this small prompt/strategy observation is not a causal speed benchmark. All four file tasks write correct labels but omit required final LF. Both C repairs pass independent alternate arithmetic cases after a real failing test, with one PREFIX append request each, but also omit required log newlines.',
         '请求模型deepseek-v4-flash-0731共8真实任务／46轮API。冻结的严格整任务验收为0/8，不放宽成功条件。独立批实际一次3调用、2轮API，单工具为4轮；这是小样本提示／策略观察，不是因果速度跑分。四个文件任务标签正确但漏末尾LF；两次C修复均先复现失败、再通过独立替代算例，各只请求追加一次PREFIX，但日志同样漏了规定换行。'),'',
      tr('Both script repairs run successful-prefix work again before fixing the suffix. One later asks to overwrite audit.log; its final PREFIX/SUFFIX count looks repaired while the model-boundary observations retain the earlier duplication. Final PASS or final bytes alone do not establish failure-local recovery. A separate one-request diagnostic returns fs.append arguments without final LF before client parsing; explicit-LF scripted CLI controls preserve it. No claim that UTF-8 transport ate newlines.',
         '两次脚本修复均先重做成功前缀；一次随后请求覆盖audit.log。最终PREFIX／SUFFIX计数看似修好，但模型边界观测保留了先前重复，最终PASS或最终字节不能证明局部恢复。另补1次原始响应诊断，客户端解析前fs.append参数就无末尾LF；明确带LF的CLI控制保持LF。不能归因于UTF-8吞换行。'),'',
      tr('The initial collector wrongly read response batches from normalized historical messages, which split calls individually. Published sizes replay original returned CALL blocks from private traces; original collector values remain separately labeled and the future collector is fixed. Initial outer-loopback denial and fixture deployment mistake are retained. There are no new runtime/Native performance rows or figures; prior64 evidence and43 figure pairs are unchanged.',
         '初采集器误用已逐条展开的历史消息统计返回批大小；公开值改按私有trace中的原始CALL块重放，原误读值另列保留，未来采集器已修正。首次外层回环拒绝和夹具工具挂载误读均保留。没有新增运行时／Native性能主记录或图；此前64证据和43组图原字节不变。'),'',
      tr('[Current contract and next boundaries](../design/action-granularity-v1.md) · [all task outcomes](data/action-granularity-tasks.csv) · [mechanism cases](data/action-granularity-mechanisms.csv) · [all46 API rounds](data/action-granularity-rounds.csv). Pi was inspected through its [official loop](https://github.com/earendil-works/pi/blob/main/packages/agent/src/agent-loop.ts) and [bash implementation](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/src/core/tools/bash.ts), not run as a comparator.8 synthetic tasks /2 repeats are not general coding accuracy, tail latency, Windows or arbitrary-script safety evidence. Keys, endpoints, configs and raw requests/logs stay private.',
         '[现行契约与下一步边界](../design/action-granularity-v1.md) · [全部任务](data/action-granularity-tasks.csv) · [机制案例](data/action-granularity-mechanisms.csv) · [46轮API](data/action-granularity-rounds.csv)。Pi只查阅[官方loop](https://github.com/earendil-works/pi/blob/main/packages/agent/src/agent-loop.ts)与[bash实现](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/src/core/tools/bash.ts)，未安装对照。8合成任务／每格2次不是通用编程准确率、尾延迟、Windows或任意脚本安全证据。key、端点、配置和原始请求／日志不公开。'),'']
    lines += [tr('Research reference: [13 primary-source groups and recovery pitfalls](../research/action-recovery-20261102.md). Reading/reasoning only; no additional implementation, model calls or performance experiments.', '研究参考：[13组原始来源与恢复踩坑](../research/action-recovery-20261102.md)。仅阅读／设计分析，不新增实现、模型调用或性能实验。'),'']
    return lines


def cloud_report(e,zh):
    def tr(a,b):return b if zh else a
    a,b=e['E62'],e['E63']
    def fmt(v):return f"{v['median']:.3f} [{v['min']:.3f},{v['max']:.3f}]"
    lines=['## '+tr('E62/E63 — Cloud UTF-8 requests, usage and separated waiting','E62/E63 — 云请求UTF-8、逐轮usage与等待分层'),'',
        tr('Default read-only prompts no longer contain full-file writing guidance; create/write deployments retain it. The trusted test relay now sends compact UTF-8 JSON; C already emitted UTF-8.The requested model is deepseek-v4-flash-0731.20 real read-only CLI tasks produce50 successful API rounds, with identical requested tool sequences and unchanged source files.48 valid capability combinations and16 existing mutually exclusive combinations,16 mocked forwarding/error paths and real traced tools pass under normal and ASan/UBSan CLI builds; the full default regression passes.',
           '默认只读system已删除整文件写入提醒，仅create／write保留；可信测试relay改为紧凑UTF-8 JSON，C原本就发送UTF-8。请求模型为deepseek-v4-flash-0731；20个真实只读CLI任务、50轮API全部通过，工具顺序符合要求且文件未改。48个合法权限组合、16个既有互斥拒绝组合、16条mock转发／失败路径及真实工具计时通过普通和ASan/UBSan；完整默认回归通过。'),'',
        table(tr(['Paired task (after-before)','Extra task ms [min,max]','Extra API wait ms [min,max]','After slower','Upstream bytes/task before -> after'],['逐对任务（改后−改前）','完整任务额外ms [最小,最大]','API等待额外ms [最小,最大]','改后更慢','每任务上游字节 改前→后']),
              [[r['case'],fmt(r['task_ms_delta']),fmt(r['api_wait_ms_delta']),f"{r['after_slower']}/{r['pairs']}",str(next(m['upstream_request_bytes'] for m in a['mode_summary'] if m['case']==r['case'] and m['mode']=='before'))+' → '+str(next(m['upstream_request_bytes'] for m in a['mode_summary'] if m['case']==r['case'] and m['mode']=='after'))] for r in a['summary']]),'',
        '![Cloud request measurements](figures/cloud-request.png)','',
        tr('One warmup plus four evaluated pairs per task, reversing order per block. Every matched round reports18 fewer prompt tokens after scoped prompt cleanup. Encoding-only replay parses to exactly the same JSON object and does not establish token savings. All8 evaluation pairs remain:4 are slower after. No stable end-to-end acceleration. The large listed-before block1 includes8.531s and7.709s upstream waits; local relay work stays below1ms for each. Network versus provider queue/compute remains unresolved. Generated outputs and completion token counts vary despite temperature=0.',
           '每任务1预热对＋4评价对、逐block倒序。匹配轮次的输入均减少18token，来自限定范围的提示清理；仅换编码的回放解析对象相同，不构成token节省证据。8个评价配对全部保留，4个改后更慢，没有稳定端到端加速。listed改前block1有8.531s和7.709s上游等待，两轮本地relay均不到1ms；网络与服务端排队／计算仍无法拆分。即使temperature=0，生成文本与输出token仍变化。'),'',
        table(tr(['Evaluation workload','API wait/task median ms','C tool exec/policy median ms','Relay local/task median ms','C protocol/loopback residual median ms','Prompt/output tokens summed','Reported cached / prompt'],['评价负载','每任务API等待中位ms','C工具执行／外层策略中位ms','每任务relay本地中位ms','C协议／回环残差中位ms','输入／输出token总和','返回cached／prompt']),
              [[r['case']+'/'+r['mode'],f"{r['api_wait_ms']['median']:.3f}",f"{r['tool_exec_ms']['median']:.3f} / {r['tool_policy_ms']['median']:.3f}",f"{r['relay_local_ms']['median']:.3f}",f"{r['client_residual_ms']['median']:.3f}",f"{r['prompt_tokens_sum']} / {r['completion_tokens_sum']}",f"{r['cached_tokens_sum']} / {r['prompt_tokens_sum']} ({r['reported_cached_fraction']:.1%})"] for r in a['mode_summary']]),'',
        tr('All50 rounds return prompt/completion/total tokens and prompt_tokens_details.cached_tokens, without usage inconsistencies. Dedicated prompt_cache_hit_tokens and prompt_cache_miss_tokens are absent in all50 rounds and remain null. Reported cache fractions vary by workload/mode; no cache-hit improvement is established. Remote caches cannot be cleared/forced cold by this runner. Gateway alias does not verify backend weights or cache implementation.',
           '50轮都返回输入／输出／总token和prompt_tokens_details.cached_tokens，未见usage矛盾。专用prompt_cache_hit_tokens和prompt_cache_miss_tokens在50轮中均缺失，保留null。返回缓存比例随任务／模式变化，没有提高命中率的结论；runner不能清理远端缓存或保证冷启动，网关别名不证明后端权重或缓存实现。'),'',
        table(tr(['Prompt','Serializer','First-request body bytes','Serialize us/op median [min,max]'],['提示','序列化','首轮JSON正文字节','序列化每次us中位 [最小,最大]']),[[r['prompt'],r['encoding'],r['request_bytes'],fmt(r['serialize_us'])] for r in b['summary']]),'',
        tr('E63 isolates60 serialization blocks (1000 operations each, first block warm per cell). Initial request2513→1840B:82B from whitespace,510B from Unicode escaping at the old prompt,81B from the prompt change at UTF-8. UTF-8 serialization wall time is slightly higher in this local replay; preserve it as a negative, not an API latency claim. Request sizes exclude headers/TCP/TLS. Full provider spans overlap relay/API waits and must not be added; their difference is a protocol/local-transfer residual. Tool exec includes internal file policy; outer checks are separate. Task timer excludes relay shutdown. Nonstreaming response-header time is not TTFT. Upstream follows the explicitly selected HTTP profile, without a TLS claim.',
           'E63拆出60条序列化block（每条1000次、每格首条预热）。首轮2513→1840B：去空白82B、旧提示取消Unicode转义510B、UTF-8下提示变化81B。此本机回放UTF-8的序列化墙钟略增，保留负结果，不作API延迟结论。字节不含头／TCP／TLS；provider覆盖relay／API，不能相加，差值只是协议／本机搬运残差。工具exec含内部文件策略，外层检查另列；任务计时不含relay关闭。非流式响应头时间不是TTFT，所选上游HTTP无TLS承诺。'),'',
        tr('[Contract and reproduction](../design/hybrid-v1.md#e62-cloud-reproduction) · [all rounds](data/cloud-rounds.csv) · [tasks](data/cloud-tasks.csv) · [tool events](data/cloud-tools.csv) · [signed pairs](data/cloud-pairs.csv) · [serialization blocks](data/cloud-serialization.csv). Prior62 evidence files and42 figure pairs are unchanged; Native inference and Windows performance were not remeasured. Keys, endpoints, profiles and private traces are excluded.',
           '[契约与复现](../design/hybrid-v1.md#e62-cloud-reproduction) · [全部轮次](data/cloud-rounds.csv) · [任务](data/cloud-tasks.csv) · [工具事件](data/cloud-tools.csv) · [正负配对](data/cloud-pairs.csv) · [序列化block](data/cloud-serialization.csv)。旧62证据和42组图不改；未复测Native推理或Windows性能。key、端点、配置与私有trace不公开。'),'']
    return lines


def edit_report(e,zh):
    def tr(a,b):return b if zh else a
    a,b,c=e['E59'],e['E60'],e['E61']
    def delta(case,size):return next(r for r in a['paired_summary'] if r['case']==case and r['file_bytes']==size)
    def fmt(v):return f"{v['median']:.3f} [{v['min']:.3f},{v['max']:.3f}]"
    lines=['## '+tr('E59–E61 — Versioned multiline edits, real cloud tasks and measured safety cost','E59–E61 — 版本化多行编辑、真实云端任务与安全成本'),'',
        tr('fs.read now includes an opaque descriptor-metadata version. WRITE-only fs.edit replaces one unique exact multiline block in an existing64KiB-or-smaller text file. Stale/busy/changed versions return conflict; no automatic overwrite or retry. Advisory locks coordinate this tool, while final stat/rename remains a race against noncooperating writers. Pre-commit failures preserve the original and clean private temporary files under stable directory permissions.',
           'fs.read现在返回实际fd元数据的版本；仅WRITE部署公开fs.edit，在最多64KiB的已有文本文件中替换一个唯一精确多行块。过期／忙／变化返回冲突，不自动覆盖或重试。建议锁协调本工具并发；对不遵守锁的外部程序，最终stat／rename仍有竞态。提交前失败保留原文件，目录权限稳定时清理私有临时文件。'),'',
        tr('34 deterministic state/security/failure cases under ASan/UBSan,4 actual CLI suites, the full default regression,14,357-token Native and8 fork/template cases pass. Test-only fault hooks are absent from production builds. A first CLI fixture response-envelope mistake is retained. File/root/content/network permissions were not widened.',
           '34项状态／安全／失败测试通过ASan/UBSan，4组实际CLI、完整默认回归、14,357-token Native及8项分叉／模板兼容通过。故障钩子只进入测试构建，生产无运行时开关；首次CLI桩封装错误保留。没有放宽文件／根／内容／网络权限。'),'',
        table(tr(['Overhead per operation, us','1KiB','16KiB','64KiB'],['每操作额外us','1KiB','16KiB','64KiB']),[[case,*[fmt(delta(case,size)['overhead_us']) for size in [1024,16384,65536]]] for case in ['read','single','multi','workflow','same']]),'',
        '![Versioned editing costs](figures/versioned-edit.png)','',
        tr('Positive overhead is slower.363 serial unsanitized block records,2 warmup+9 evaluation blocks, alternating variants; each row is a mean of8 operations (64 for reads). Old basic code comes from public commit ad5ac5a; policy and filesystem baseline code are identical. Handler reset/input preparation/oracles are outside the timer; workflow includes actual read and patch framing. Large whole-file controls call the C handler and exceed the CLI1KiB argument limit: these are not usable large-file agent writes. All signs and ranges are retained; n=9 block ranges are not confidence intervals or p95/p99.',
           '额外值为正表示变慢。363条独占无SAN的block记录，2预热＋9评价、轮换顺序；每条是8次操作均值（读取64次）。旧basic代码来自公开ad5ac5a，策略和filesystem基线源码相同。handler计时不含重置／输入准备／字节oracle；workflow包含真实读取和patch组装。大文件整写控制调用C handler，超过CLI的1KiB参数上限，不能当成可用的大文件Agent写入。所有正负对保留；9个block的范围不是置信区间或p95／p99。'),'',
        tr('The large added cost is consistent with full text admission work. E61 retains153 independent records:64KiB one-scan medians are2.910/3.154/7.306ms for0/1/16 registered synthetic secrets. fstat+version formatting is0.426–0.457us, lock+unlock0.461–0.488us. Same-content returns scan once; successful edits scan original and assembled output. These isolated medians are not additive exact task attribution. Read overhead has mixed signs; no speedup claim. Version metadata adds79–83 receipt bytes in these fixtures, not measured model tokens or RSS.',
           '较大开销与完整正文准入工作一致。E61另存153条独立诊断：64KiB单次扫描在登记0／1／16个合成秘密时中位2.910／3.154／7.306ms；fstat＋版本格式化0.426–0.457us，锁＋解锁0.461–0.488us。同内容返回扫描一次，成功编辑扫描原文及完整结果。这些独立中位不能相加当成精确任务归因。读取正负混合，不宣称提速；本夹具版本元数据增加79–83回执字节，不是模型token或RSS实测。'),'',
        table(tr(['Real cloud task','Result','API calls','Observed tools'],['真实云端任务','结果','API次数','实际工具']),[[t['case'],'PASS' if t['passed'] else 'FAIL',t['api_calls'],' → '.join(t['tool_calls'])] for t in b['tasks']]),'',
        tr('E60 uses the explicitly selected deepseek-v4-flash-0731 model profile through a loopback test relay, thinking disabled. All3 synthetic actual-agent tasks passed independent exact-source checks: requested multiline fix, conflict/re-read/retry preserving an external comment, and read-only refusal. Model choices are real; only the external writer is injected. Requested gateway alias does not verify remote weights/hardware. These3 tasks are not general coding accuracy;11.159/13.207/5.601s include cloud/network/relay and are excluded from tool-overhead results. The chosen upstream is HTTP with no TLS claim. No endpoint, credential, private config or raw trace is published.',
           'E60使用用户明确选择的deepseek-v4-flash-0731模型配置，经回环测试转发器、关闭thinking。3个真实Agent合成任务均通过最终源码逐字节核对：指定多行修改、冲突后重读再改且保留外部注释、只读拒绝。模型决策真实，仅外部写者由夹具注入；请求网关别名不证明远端权重／硬件。3例不是通用编程准确率；11.159／13.207／5.601s包含云端／网络／转发，排除在工具开销之外。用户选定上游为HTTP，无TLS承诺；不公开端点、凭据、私有配置或原始trace。'),'',
        tr('[Contract](../design/versioned-edit-v1.md), [E59](../evidence/versioned-edit-overhead-20261102.json), [E60](../evidence/versioned-edit-cloud-20261102.json), [E61](../evidence/versioned-edit-cost-probe-20261102.json), [all handler samples](data/versioned-edit-samples.csv), [paired costs](data/versioned-edit-paired.csv), [independent probes](data/versioned-edit-probes.csv), [model outcomes](data/versioned-edit-model-tasks.csv). Prior59 evidence files and41 figure pairs are byte-identical; historical inference data remains tied to its original source.',
           '[契约](../design/versioned-edit-v1.md)、[E59](../evidence/versioned-edit-overhead-20261102.json)、[E60](../evidence/versioned-edit-cloud-20261102.json)、[E61](../evidence/versioned-edit-cost-probe-20261102.json)、[全部handler样本](data/versioned-edit-samples.csv)、[配对成本](data/versioned-edit-paired.csv)、[独立探针](data/versioned-edit-probes.csv)、[模型结果](data/versioned-edit-model-tasks.csv)。旧59份证据和41组图原字节保持；历史推理数据仍绑定原测量源码。'),'']
    return lines


def thread_sweep_report(data, tr):
    groups = thread_sweep.groups(data)
    cells = {(r['transport'],r['policy'],r['threads']): r for r in groups}
    paths, policies, counts = thread_sweep.PATHS, thread_sweep.POLICIES, thread_sweep.THREADS
    matrix = []
    wins = collections.Counter()
    peak_rows = [thread_sweep.task_stats(r) for r in thread_sweep.peak_block(data)]
    peak_case = peak_rows[0]
    decode_sums = ' / '.join(f"{max(r['decode_sum_on_p95_ns'] for r in groups if r['threads'] == n)/1e6:.1f}"
                             for n in counts)
    for path in paths:
        for policy in policies:
            arms = [cells[path,policy,n] for n in counts]
            for metric in ('complete_off_p95_ns', 'peak_decode_on_p95_ns'):
                best = min(r[metric] for r in arms)
                wins.update((metric,r['threads']) for r in arms if r[metric] == best)
            matrix.append([path, policy, *(f"{r['complete_off_p95_ns']/1e9:.2f}" for r in arms),
                           *(f"{r['peak_decode_on_p95_ns']/1e6:.1f}" for r in arms)])
    summary = []
    for n in counts:
        arms = [r for r in groups if r['threads'] == n]
        formal = [r for r in data['rows'] if r['case'] and r['threads'] == n]
        summary.append([n, wins['complete_off_p95_ns',n], wins['peak_decode_on_p95_ns',n],
                        f"{max(r['complete_off_p95_ns'] for r in arms)/1e9:.2f}",
                        f"{max(r['observer_tail_off_p95_ns'] for r in arms)/1e6:.1f}",
                        f"{max(r['peak_decode_on_p95_ns'] for r in arms)/1e6:.1f}",
                        str(sum(r['faster_than_4'] for r in arms))+'/72' if n != 4 else '—',
                        f"{sum(r['matched'] for r in formal)}/{len(formal)}"])
    return [
        '## '+tr('E82 · Reviewer CPU thread counts','E82 · 审查端 CPU 线程数'), '',
        tr('On an Apple M5 with 16 GiB, A generated 512 tokens on Metal with four host threads. B reviewed a 556-token prompt and generated 32 tokens on CPU. Only B’s thread count varied, applying to both prefill and decode. All trials used the E81 executable and Qwen3-0.6B Q8_0. Each cell has 12 measured on/off pairs plus one warmup pair. Every thread order occurred twice per condition. The probe ran first in half of the measured pairs. Host background load was uncontrolled.',
           '本机为 Apple M5、16 GiB。A 固定 Metal 和 4 个宿主线程，生成 512 token。B 在 CPU 上接收 556 个提示 token，生成 32 token。唯一改变的设置是 B 的线程数，同时作用于预填充和解码。所有试次沿用 E81 二进制和 Qwen3-0.6B Q8_0。每格 12 对正式任务，另有一对预热。每种线程排列轮到两次，各格正式配对恰有一半先开探针。本机后台负载未做控制。'), '',
        table([tr('Path','传输'),tr('Policy','策略'),tr('Task 1T (s)','整任务 1 线程 (s)'),tr('Task 2T (s)','整任务 2 线程 (s)'),
               tr('Task 4T (s)','整任务 4 线程 (s)'),tr('Decode 1T (ms)','decode 1 线程 (ms)'),
               tr('Decode 2T (ms)','decode 2 线程 (ms)'),tr('Decode 4T (ms)','decode 4 线程 (ms)')], matrix), '',
        tr('The first three numeric columns are untraced whole-task p95. The last three are traced p95 of each task’s slowest llama_decode for tokens 2–32. With 12 trials nearest-rank p95 is the largest observation in each cell. The two metrics can select different tasks. Startup and TLS handshake are outside the task clock.',
           '前三个数值列是关探针的整任务 p95。后三列是在开探针时逐任务取第 2–32 个 token 的最长 llama_decode，再跨任务取 p95。每格 12 次，最近秩 p95 即该格最大值。两类 p95 可来自不同任务。模型启动和 TLS 握手在任务计时之外。'), '',
        table([tr('Threads','线程'),tr('Lowest task p95 / 6','整任务最低场景数 / 6'),tr('Lowest decode p95 / 6','decode 最低场景数 / 6'),
               tr('Worst task p95 (s)','最差场景整任务 p95 (s)'),tr('Worst untraced tail p95 (ms)','最差场景关探针尾段 p95 (ms)'),
               tr('Worst decode p95 (ms)','最差场景 decode p95 (ms)'),
               tr('Faster than paired 4T, probe off','关探针配对快于 4 线程'),tr('E81 identity, measured','正式任务与 E81 一致')], summary), '',
        tr('For this Mac and workload, use two reviewer threads when selecting one setting across all six conditions. Two and four threads each led whole-task p95 in three conditions. Four threads finished sooner in 57 of 72 head-to-head trials against two, but its slowest condition reached 11.64 s. At two threads the slowest condition reached 10.48 s, and five conditions had the lowest single-step decode peak. The exception was fixed prefill over a pipe, where one thread had the lowest decode peak and two had the lowest whole-task p95.',
           '这台 Mac 跑这组负载时，六个场景共用一档可先选 2 线程。2 和 4 线程各在三个场景取得最低整任务 p95。逐组配对，4 线程有 57/72 次更快，但它的最差场景达到 11.64 秒。2 线程的最差场景为 10.48 秒，并在五个场景取得最低单步 decode 峰值。例外是管道固定预填充，1 线程的 decode 峰值最低，2 线程的整任务 p95 最低。'), '',
        tr(f"Summing decode time for tokens 2–32 in each traced task gives worst-condition task-sum p95 values of {decode_sums} ms at 1 / 2 / 4 threads. The group CSV also gives the ordinary per-token p95 and the probe-off handoff time for each condition.",
           f"若先对每个开启探针的任务累加第 2–32 步 decode，再比较最差场景的任务累计 p95，1／2／4 线程分别为 {decode_sums} ms。分组 CSV 另列各场景所有单步的 p95 和关探针的交接时间。"), '',
        '![E82 untraced task p95 and traced reviewer decode peaks](figures/pipeline-threads.png)', '',
        tr(f"The bottom panel aligns all three thread counts in block {peak_case['case']}, {peak_case['transport']} / {peak_case['policy']}, selected because it contains the longest individual measured decode. The table partitions each run’s own slowest decode. Owner CPU can include spinning. Off-CPU includes preemption and blocking.",
           f"图底部对齐第 {peak_case['case']} 组 {peak_case['transport']} / {peak_case['policy']} 的全部三个线程档。这一组选自正式样本中耗时最长的一步 decode。下表分别拆开各档在该组中自己最慢的一步。主线程 CPU 可含自旋，离 CPU 时间可含抢占和阻塞。"), '',
        table([tr('B threads','B 线程'), tr('Token index','token 位置'), 'decode (ms)',
               tr('Owner CPU (ms)','主线程 CPU (ms)'), tr('Owner off CPU (ms)','主线程离 CPU (ms)')], [
            [r['threads'], r['peak_token'], *(f"{r[k]/1e6:.2f}" for k in
                ('peak_decode_ns','peak_decode_owner_ns','peak_decode_offcpu_ns'))] for r in peak_rows]), '',
        tr('[Protocol and replay](../design/distributed-control-v1.md#e82-审查线程数) · [Evidence](../evidence/pipeline-threads-20261125.json) · [Groups and paired differences](data/pipeline-threads-groups.csv) · [Tasks](data/pipeline-threads-tasks.csv) · [Individual tokens](data/pipeline-threads-steps.csv) · [Functional checks](../validation/pipeline-threads-20261125.json)',
           '[口径与复跑](../design/distributed-control-v1.md#e82-审查线程数) · [原始证据](../evidence/pipeline-threads-20261125.json) · [分组与配对差](data/pipeline-threads-groups.csv) · [逐任务](data/pipeline-threads-tasks.csv) · [逐 token 明细](data/pipeline-threads-steps.csv) · [功能验收](../validation/pipeline-threads-20261125.json)'), '']


def token_tail_report(e, tr):
    rows = [r for r in e['E81']['rows'] if r['case'] and r['trace']]
    groups = token_tail.summaries(e['E81'])
    pooled = collections.Counter()
    for row in rows:
        pooled.update(token_tail.attributed(row))
    historical = {(r['transport'], r['policy']): r for r in e['E80']['summary'] if r['profile'] == 'live-long'}
    worst = max(rows, key=lambda r: token_tail.attributed(r)['native_tail_ns'])
    steps = list(token_tail.native_steps(worst))[1:]
    index, longest = max(enumerate(steps, 2), key=lambda item: item[1]['wall_ns'])
    tail_ms = token_tail.attributed(worst)['native_tail_ns']/1e6
    scan_share = 100*pooled['scan_ns']/pooled['native_tail_ns']
    reference_arm = [r for r in rows if (r['transport'], r['policy']) == (worst['transport'], worst['policy'])]
    by_tail = sorted(reference_arm, key=lambda r: token_tail.attributed(r)['native_tail_ns'])
    middle = by_tail[(len(by_tail)-1)//2]
    center, extreme = token_tail.attributed(middle), token_tail.attributed(worst)
    whole_scan_share = 100 * pooled['scan_ns'] / sum(r['complete_ns'] for r in rows)
    cpu_equivalents = pooled['process_cpu_ns'] / pooled['wall_ns']
    samples = sum(pooled[k] for k in token_tail.STATES)
    return [
        '## ' + tr('E81 · Time after the reviewer’s first token', 'E81 · 审查首 token 之后的时间'), '',
        tr('A generated the same 512 tokens on Metal. B reviewed 556 input tokens and emitted the same 32 token IDs on four CPU threads. Each pair uses the same path and policy, with the token probe off and on. Startup and TLS setup precede the task clock. Each arm has 12 measured tasks, so nearest-rank p95 is its maximum.',
           'A 在 Metal 生成相同的 512 token。四线程 CPU 上的 B 接收 556 个提示 token，三种策略、两条传输和诊断开／关的全部输出与 E80 的 32 个 token ID 一致。同一路径和策略逐对开关探针。模型启动和 TLS 握手在计时前完成。每臂 12 次，最近秩 p95 取该臂最大值。'), '',
        table([tr('Path','传输'), tr('Policy','策略'), tr('Whole E80 (s)','E80 整任务 (s)'),
               tr('Whole off (s)','整任务关 (s)'), tr('Whole on (s)','整任务开 (s)'),
               tr('Tail off (ms)','首 token 后关 (ms)'), tr('Tail on (ms)','首 token 后开 (ms)'),
               tr('Paired on − off p50 (ms)','整任务配对开减关 p50 (ms)')], [
            [r['transport'], r['policy'], f"{historical[r['transport'], r['policy']]['complete_p95_ns']/1e9:.2f}",
             f"{r['complete_off_p95_ns']/1e9:.2f}", f"{r['complete_on_p95_ns']/1e9:.2f}",
             f"{r['tail_off_p95_ns']/1e6:.1f}", f"{r['tail_on_p95_ns']/1e6:.1f}",
             f"{r['paired_probe_delta_ns']/1e6:+.1f}"] for r in groups]), '',
        tr('The first five timing columns show observer p95. For the partition below, sum B’s native wall time from token 1 flush to done flush across 72 traced tasks. Each interval ends at the next emitted token. Finish overhead is included in the host column.',
           '前五个时间列为观察端 p95。下表按 72 个开启探针的正式任务累加 B 端从首 token 刷出到完成刷出的墙钟，再求占比。逐 token 区间止于当前 token 刷出，收尾计入宿主余量。'), '',
        table([tr('Decode owner CPU','decode 内主线程 CPU'), tr('Decode owner off CPU','decode 内主线程离 CPU'),
               tr('Explicit sync','显式同步'), tr('Logits access','取 logits'), tr('Vocabulary scan','全词表扫描'),
               tr('Host and finish','宿主及收尾')], [[f"{100*pooled[k]/pooled['native_tail_ns']:.3f}%" for k in token_tail.STAGES]]), '',
        tr(f"The longest traced native tail was {tail_ms:.1f} ms ({worst['transport']}, {worst['policy']}, block {worst['case']}). Its longest interval ended at token {index}: {longest['wall_ns']/1e6:.1f} ms, including {longest['decode_ns']/1e6:.1f} ms in decode and {longest['scan_ns']/1e6:.3f} ms scanning logits. The pooled scan share was {scan_share:.2f}%.",
           f"最长的已观测原生尾段为 {tail_ms:.1f} ms（{worst['transport']}、{worst['policy']}、第 {worst['case']} 组）。该任务最慢的一步止于第 {index} 个 token，耗时 {longest['wall_ns']/1e6:.1f} ms，其中 decode {longest['decode_ns']/1e6:.1f} ms、扫描 {longest['scan_ns']/1e6:.3f} ms。全组扫描占比 {scan_share:.2f}%。"), '',
        table([tr('Same arm, ms','同臂实测，毫秒'), tr('Tail','尾段'), tr('Decode owner CPU','decode 主线程 CPU'),
               tr('Decode off CPU','decode 离 CPU'), tr('Sync + logits','同步及取 logits'),
               tr('Scan','扫描'), tr('Host','宿主')], [
            [name, *(f'{v/1e6:.2f}' for v in (t['native_tail_ns'], t['decode_owner_ns'], t['decode_offcpu_ns'],
                                               t['sync_ns']+t['logits_ns'], t['scan_ns'], t['other_ns']))]
            for name, t in [(tr('6th of 12','第 6 顺位'), center), (tr('Slowest','最慢'), extreme)]]), '',
        tr(f"Scans for tokens 2–32 account for {whole_scan_share:.3f}% of pooled end-to-end wall time in traced tasks. This bounds savings from eliminating that specific work if all other timings stay fixed.",
           f"第 2–32 个 token 的词表扫描占开启探针的整任务累计墙钟 {whole_scan_share:.3f}%。在其余阶段耗时固定的条件下，这是消除该段扫描所能节省的整任务时间上限。"), '',
        tr(f"B accumulated {cpu_equivalents:.2f} process CPU seconds per second of inter-token wall time. In the slowest tail’s longest token interval, B consumed {longest['process_cpu_ns']/1e6:.1f} ms of process CPU; its owner consumed {longest['decode_owner_ns']/1e6:.1f} ms inside decode. These CPU times overlap across threads.",
           f"逐 token 区间内，B 每经过 1 秒墙钟累计消耗 {cpu_equivalents:.2f} 秒进程 CPU。在最慢尾段的最长 token 区间内，B 消耗了 {longest['process_cpu_ns']/1e6:.1f} ms 进程 CPU，其中主线程在 decode 内的 CPU 时间为 {longest['decode_owner_ns']/1e6:.1f} ms。各线程的 CPU 时间可并行发生。"), '',
        tr(f"Owner-thread samples during post-first token intervals: {samples} total; {pooled['waiting_samples']} waiting, {pooled['barrier_samples']} in a named ggml barrier, {pooled['running_other_samples']} other running/runnable, {pooled['unknown_samples']} unknown. Sampling is nominally every millisecond. Off-CPU wall time includes being descheduled and sleeping. Thread states and PC samples are supplementary; worker activity and inlined waits cannot be isolated from these counts. Logits access includes its internal synchronize. Process CPU may exceed wall time.",
           f"首 token 后的逐 token 区间取得 {samples} 个主线程样本，其中等待态 {pooled['waiting_samples']}、命中具名 ggml 屏障 {pooled['barrier_samples']}、其余运行／可运行态 {pooled['running_other_samples']}、未知 {pooled['unknown_samples']}。目标采样间隔 1 ms。主线程离 CPU 估算包含未获调度及阻塞，状态与指令位置采样作为辅助证据；工作线程和内联自旋仍无法细分。取 logits 包含其内部同步，进程 CPU 可因并行大于墙钟。"), '',
        '![E81 reviewer tail stage shares and per-token intervals](figures/pipeline-token-tail.png)', '',
        tr('E81 identified decode as the largest contributor to the tail increase. E82 above tests reviewer thread counts against untraced task p95 on the same workload. Vocabulary scanning had a small share here. E80’s 18.75-second post-first-token interval did not recur in E81 and its original cause remains open.',
           'E81 的长尾增量主要发生在 decode 内，全词表扫描占比较小。上方 E82 已在相同负载下对照 B 的 CPU 线程数，以关探针的整任务 p95 验收。E80 的 18.75 秒尾段在 E81 未重现，原样本的具体原因仍待验证。'), '',
        tr('[Method and replay](../design/distributed-control-v1.md#e81-逐-token-归因) · [Raw evidence](../evidence/pipeline-token-tail-20261125.json) · [Arm summaries](data/pipeline-token-tail-groups.csv) · [Each task](data/pipeline-token-tail-tasks.csv) · [Every token](data/pipeline-token-tail-steps.csv) · [Functional checks](../validation/pipeline-token-tail-20261125.json)',
           '[测量与复跑](../design/distributed-control-v1.md#e81-逐-token-归因) · [原始记录](../evidence/pipeline-token-tail-20261125.json) · [分组汇总](data/pipeline-token-tail-groups.csv) · [逐任务](data/pipeline-token-tail-tasks.csv) · [逐 token 明细](data/pipeline-token-tail-steps.csv) · [功能验收](../validation/pipeline-token-tail-20261125.json)'), '']


FORM_METRICS = ('list_dispatched','waited_for_listing','full_path_read','exact_answer','passed')
FORM_LABELS = {'xlam_native':('Native instructions','原生说明'), 'natural':('Natural language','自然语言'),
               'pseudo':('Pseudocode','伪代码'), 'natural_example':('Natural + example','自然语言＋示例'),
               'pseudo_example':('Pseudocode + example','伪代码＋示例')}


def prompt_form_groups(data):
    for mode in data['models']:
        for arm in FORM_LABELS:
            if arm=='xlam_native' and mode!='xLAM 1B':
                continue
            yield mode,arm,[r for r in data['rows'] if (r['mode'],r['arm'])==(mode,arm)]


def answer_contains_value(data, row):
    return data['fixtures'][row['fixture']-1][0] in row['answer']


def prompt_forms_report(data, tr):
    counts = [[mode,tr(*FORM_LABELS[arm]),*[f"{sum(r[k] for r in group)}/{len(group)}" for k in FORM_METRICS],
               f"{sum(answer_contains_value(data,r) for r in group)}/{len(group)}"]
              for mode,arm,group in prompt_form_groups(data)]
    return [
        '## '+tr('E90 · Native tool instructions and prompt forms','E90 · 原生工具说明与四种提示写法'), '',
        tr('36 fresh tasks on Apple M5. xLAM used its full embedded tool instructions throughout. Qwen retained its native tool wrapper. The four candidates share the same procedure. Both example arms add the same unrelated docs/guide.md example.',
           'Apple M5 上共 36 题次。xLAM 五组都保留 GGUF 的完整工具说明，Qwen 四组都保留原有工具格式。两种写法表达相同操作，加例组共用 docs/guide.md 的一次调用与回执示范。'), '',
        table([tr('Model','模型'),tr('Prompt','提示'),tr('Dispatched list','主动列目录'),
               tr('Waited before read','等回执再读'),tr('Read full path','读对完整路径'),
               tr('Exact final value','最终精确答对'),tr('Strict pass','严格整题通过'),tr('Value in reply','正文含正确值')],counts),'',
        tr('Each row covers two explicit-step and two goal-only tasks. Dispatched lists include attempts on the wrong directory. Waiting requires an attempted read after seeing the target listing and no earlier read. A correct path requires a successful host read. Exact answers contain only the target value. Strict passes also require the ordered tool receipts.',
           '每行含两道给步骤题、两道只给目标题。主动列目录统计宿主实际派发，包括列错目录。等回执要求先看到目标目录回执再尝试读取，提前读过或始终没有读都不计。读对路径要求实际读取成功。精确答对要求最终正文只有目标值，严格通过还要求回执顺序正确。'), '',
        tr('The native xLAM baseline listed the target in 4/4, waited in 4/4, and then tried bare filenames. Search exposed the values, and all four replies included extra text. Under natural language, its two successful target reads followed grep in the goal-only tasks, with or without the example. Under pseudocode it read the full path after the listing on the first explicit-step fixture, with or without the example. None of the 36 final replies consisted solely of the expected value.',
           'xLAM 原生说明组四次都列对目录并等到回执，随后都只用文件名读取。搜索找到了值，四次回答均附带说明。自然语言组两次读对路径都出现在只给目标的题中，模型先 grep 再读取；有无示例均如此。伪代码组在第一份给步骤的夹具上能按目录回执读对路径，加例后也是同一题。36 次中没有一次只答目标值。'), '',
        '![Successful target reads and exact values by user prompt](figures/directory-prompt-forms.png)', '',
        tr('[Per-turn evidence and exact prompts](../evidence/directory-prompt-forms-20261126.json) · [Per-task CSV](data/directory-prompt-forms.csv) · [Replay and Pi source comparison](METHODOLOGY.md#e90)',
           '[逐轮证据与提示原文](../evidence/directory-prompt-forms-20261126.json) · [逐题 CSV](data/directory-prompt-forms.csv) · [复跑与 Pi 源码对照](METHODOLOGY.md#e90)'), '',
    ]


def pi_baseline_groups(data, forms):
    baseline = []
    for r in forms['rows']:
        if r['arm']=='xlam_native':
            baseline.append(dict(r,contains_value=answer_contains_value(forms,r)))
    return [('Pi 0.85.1 (E91)',data['rows']),('cxf (E90)',baseline)]


def pi_turn_rows(data, forms):
    for host,rows in pi_baseline_groups(data,forms):
        for r in rows:
            for i,t in enumerate(r['turns'],1):
                actions = json.dumps(t['actions'],ensure_ascii=False,sort_keys=True)
                if host.startswith('Pi'):
                    receipts = json.dumps(t['input_receipts'],ensure_ascii=False)
                    outcome = t['stream_error']['message'] if t['stream_error'] else t['stop']
                else:
                    receipts = json.dumps({k:t[k] for k in ('listing_in_input','target_value_in_input')})
                    outcome = 'final' if t['final'] else 'tool'
                yield dict(host=host,case=r['case'],fixture=r['fixture'],turn=i,
                           receipts_in_request=receipts,actions=actions,outcome=outcome,
                           final_reply=r['answer'] if i==len(r['turns']) else '')


PATH_HINT_STAGES = ('waited_for_listing','full_path_read','contains_value','exact_answer')
SELECTION_STAGES = ('selected_file','full_path_read','contains_value','exact_answer')


def directory_stage_table(data,tr,candidate):
    selection = data['experiment']=='E95'
    control = ('real_tool_example',tr('E94 single-file example','E94 单文件示例')) if selection else ('xlam_native',tr('Native instructions','原生说明'))
    stages = SELECTION_STAGES if selection else PATH_HINT_STAGES
    first = tr('First selected target','首次选对文件') if selection else tr('Waited before read','等目录回执再读')
    summary = []
    for arm,label in [control,candidate]:
        group = [r for r in data['rows'] if r['arm']==arm]
        summary.append([label,*[f"{sum(r[k] for r in group)}/{len(group)}" for k in stages]])
    return table([tr('Prompt','提示'),first,tr('Successful target read','读对完整路径'),
               tr('Value in final reply','正文含正确值'),tr('Value only','只答正确值')],summary)


SKILL_STAGES=('source_read','disk_ok','readback','exact_answer','passed')


def teacher_skill_report(data,tr):
    groups=[]
    for arm,label in [('no_skill',tr('Without skill','无技能')),('skill',tr('With skill','有技能'))]:
        rows=[r for r in data['rows'] if r['arm']==arm]
        groups.append([label,*[f'{sum(r[k] for r in rows)}/{len(rows)}' for k in SKILL_STAGES]])
    return ['## '+tr('E97 · Learning one workflow from DeepSeek Flash','E97 · 从 DeepSeek Flash 示范中学习一个工作流'),'',
        tr('DeepSeek Flash used the actual cxf tools to read brief.md, write the extracted value to label.txt and read it back. Four cloud calls completed the task; a fifth drafted the skill. The draft encoded arguments twice and included an empty call before the answer. Before local testing, we kept its procedure and rendered the three observed calls, receipts and final reply in xLAM’s native syntax.',
           'DeepSeek Flash 用真实 cxf 工具读 brief.md，把提取的值写入 label.txt，再回读核对。四次云端请求完成任务，第五次根据回执写出技能。草稿把参数编码了两层，并在最终答案前加了空调用。测试前保留教师写的步骤，用已验证的三次调用、回执和最终回复重排为 xLAM 原生格式。'),'',
        tr('Four held-out file pairs on the E96 Mac, including its original copy task and one nested path. Both arms received all 11 tools and the same cxf + E95 instructions. Each task started with a fresh xLAM process and directory. The experiment host appended the frozen skill body only in the skill arm.',
           '四组与教师示范不同的文件和值，包括 E96 原题及一组子目录路径。每题在同一台 Mac 上分别启动两个独立的 xLAM 进程和工作区。两组都使用 11 个工具及 cxf＋E95 提示，有技能组由宿主额外注入冻结的技能正文。'),'',
        table([tr('Condition','条件'),tr('Read source','读到源文件'),tr('Exact disk state','目标字节和磁盘状态正确'),tr('Read back','实际回读'),
               tr('Value only','只答正确值'),tr('Strict pass','严格整题通过')],groups),'',
        tr('With the skill, note.txt and ticket.txt completed the full sequence. For memo.md and jobs/input.txt, xLAM wrote the right bytes and returned the right value immediately after the write receipt. Both missed the required destination read. The counts cover one run per condition on a single workflow. Skill selection was explicit.',
           '加技能后，note.txt 和 ticket.txt 两题走完了完整流程。memo.md 和 jobs/input.txt 两题都写入了正确字节，也只答了正确值，但收到写入回执后就作答，缺少目标文件的回读。每种条件每题一次，测到的是显式加载这份技能后的表现。'),'',
        '![Observed stages with and without the skill](figures/xlam-teacher-skill.png)','',
        tr('[Frozen skill](../skills/copy-verified-value/SKILL.md) · [Per-task CSV](data/xlam-teacher-skill.csv) · [Teacher and student receipts](../evidence/xlam-teacher-skill-20261126.json) · [Replay](METHODOLOGY.md#e97)',
           '[技能原文](../skills/copy-verified-value/SKILL.md) · [逐题 CSV](data/xlam-teacher-skill.csv) · [教师与学生调用回执](../evidence/xlam-teacher-skill-20261126.json) · [复跑方法](METHODOLOGY.md#e97)'), '']


def probe_stages(row):
    name=row['case']
    requested=any(c['tool'].replace('.','_')==name for turn in row['requested'] for c in turn)
    dispatched=any(a['tool'].replace('.','_')==name for a in row['dispatched'])
    return requested,dispatched,row['behavior'] and row['state_ok'],row['passed']


def full_agent_report(data,tr):
    rows=data['rows']
    names=set().union(*data['profiles'].values())
    directory=[]
    for profile,arm,label in [('read','e95',tr('3 tools · E95','3 项工具 · E95')),
                              ('combined','e95',tr('11 tools · E95','11 项工具 · E95')),
                              ('combined','cxf',tr('11 tools · cxf','11 项工具 · cxf')),
                              ('combined','both',tr('11 tools · cxf + E95','11 项工具 · cxf＋E95'))]:
        group=[r for r in rows if r['case'] in ('list_read','goal_only') and (r['profile'],r['arm'])==(profile,arm)]
        assert len(group)==4
        directory.append([label,*[f"{sum(r[k] for r in group)}/4" for k in SELECTION_STAGES]])
    probes=[]
    workflows=[]
    for arm,label in [('cxf','cxf'),('both','cxf + E95')]:
        group=[r for r in rows if r['case'] in names and r['arm']==arm]
        assert len(group)==13
        probes.append([label,*[f"{sum(col)}/13" for col in zip(*(probe_stages(r) for r in group))]])
        for key,task in [('copy_verify',tr('Read, create, reread','读取、创建、回读')),('repair_verify',tr('Repair and check','按说明修复并检查')),('plain',tr('Plain arithmetic','无工具算术'))]:
            r,=[r for r in rows if (r['arm'],r['case'])==(arm,key)]
            workflows.append([label,task,tr('Pass','通过') if r['behavior'] and r['state_ok'] else tr('Fail','失败'),
                              tr('Pass','通过') if r['passed'] else tr('Fail','失败')])
    requests=sum(r['model_calls'] for r in rows)
    return ['## '+tr('E96 · Full cxf tools and deployment prompts','E96 · 完整 cxf 工具与部署提示'), '',
        tr(f'Apple M5, xLAM-2-1B-fc-r Q3_K_L. Across 48 fresh tasks the agent made {requests} primary requests. The ordinary write profile exposed 11 tools, serial segments exposed 12, and the create profile supplied fs_write_new. Each model request was checked against the actual deployment’s /tools.',
           f'Apple M5 上用 xLAM-2-1B-fc-r Q3_K_L 跑了 48 个独立题次，主模型共收到 {requests} 次请求。常规读写组合公开 11 项，串行段模式公开 12 项，单独的新建配置补测 fs_write_new。逐轮核对了部署实际的 /tools。'), '',
        tr('On the four E95 directory tasks, the cxf arm uses the system prompt emitted by agentctl. E95 uses the model’s tool-format instructions with the selection example. The combined arm includes both, using the same tool schemas and real receipts. The launcher’s local chat preset is a separate configuration.',
           '四道目录题沿用 E95。cxf 组直接使用 agentctl 根据挂载生成的 system；E95 组使用模型原生格式说明和筛选示例；叠加组同时带上这两份提示。三组的普通组合使用相同工具声明和真实回执。TUI 本地聊天预设另有自己的提示。'), '',
        table([tr('Profile and prompt','配置与提示'),tr('First choice','首次选对'),tr('Target read','读到目标'),tr('Value in reply','正文含值'),tr('Value only','只答值')],directory),'',
        tr('Named tool tasks','逐工具点名题'), '',
        table([tr('Prompt','提示'),tr('Named tool in response','返回了指定工具名'),tr('Host dispatched it','宿主实际派发'),
               tr('Receipt and state correct','回执与状态达标'),tr('Strict pass','严格整题通过')],probes),'',
        tr('A named tool can appear with invalid arguments. Host dispatch can return an error. Correct operation requires the requested effect, a delivered receipt and the expected filesystem and peer state. A strict pass additionally requires the exact requested final text.',
           '模型可能选对工具名却给错参数，实际派发也可能返回错误。操作达标要求回执、文件及对端状态符合题意；严格通过还要求最终回复精确符合题目。'), '',
        '![Per-tool selection, dispatch, effect and strict completion](figures/xlam-full-agent.png)','',
        table([tr('Prompt','提示'),tr('Workflow','任务'),tr('Behavior and state','操作与状态'),tr('Strict pass','严格整题通过')],workflows),'',
        tr('All 13 tools passed their fixed-call wiring controls. The real cxf.command launcher separately completed a named read, switched back to the native window and unloaded xLAM. [TUI acceptance](../validation/full-agent-tui-20261126.json)',
           '固定调用验收中，13 个工具的执行、回执和状态均通过。另用真实 cxf.command 入口完成点名读取、切回 Native 窗口与卸载 xLAM。[TUI 验收](../validation/full-agent-tui-20261126.json)'), '',
        tr('The model sometimes supplied a second JSON field or an object where cxf expects a single args string. In the create-only task the cxf arm answered OK after passing a literal backslash-n in the filename. The expected file was absent. These cases count as failures.',
           '观测到的错误包括多传 JSON 字段、用对象代替唯一的 args 字符串，以及把换行写成字面的反斜杠和 n。新建用例中，cxf 组回复 OK，却把后者写进了文件名，目标文件没有生成。'), '',
        tr('Captured cxf prompt for the 11-tool profile','常规 11 工具组合实际发出的 cxf 提示词'), '',
        '> '+data['systems']['combined'],'',
        tr('[Per-task CSV](data/xlam-full-agent.csv) · [Prompts, calls, receipts and state](../evidence/xlam-full-agent-20261126.json) · [Replay](METHODOLOGY.md#e96) · [Scripted host controls](../validation/full-tool-wiring-20261126.json) · [Standard regressions](../validation/full-agent-mac-20261126.json)',
           '[逐题 CSV](data/xlam-full-agent.csv) · [提示、调用、回执与状态](../evidence/xlam-full-agent-20261126.json) · [复跑方法](METHODOLOGY.md#e96) · [固定调用验收](../validation/full-tool-wiring-20261126.json) · [标准功能回归](../validation/full-agent-mac-20261126.json)'),'']


def selection_report(data,tr):
    count = data['verified_renders']
    return ['## '+tr('E95 · Selecting a file by extension','E95 · 按扩展名选文件'), '',
        tr(f'On Apple M5, the same xLAM-2-1B-fc-r Q3_K_L ran all four tasks with both examples. The new example adds a request for the .md file and a second entry, archive.csv, before guide.md. All {count} model inputs passed the template replay check.',
           f'在 Apple M5 上，同一个 xLAM-2-1B-fc-r Q3_K_L 用两种示例各跑四道原题。新示例增加了读取 .md 的要求，在 guide.md 前列出 archive.csv。全部 {count} 次模型输入都通过了逐轮模板核对。'), '',
        '```text',data['example'],'```','',
        directory_stage_table(data,tr,('extension_example',tr('Extension example','扩展名筛选示例'))),'',
        tr('Only the two goal-only tasks offered a choice. The E94 control first read inbox/archive.csv in both. Given the new example, the model listed inbox, then read inbox/north-582.txt or inbox/south-316.txt as its first choice. Each read succeeded and its receipt supplied the answer. The two single-file tasks succeeded through the same steps with either example. All four candidate replies added prose, leaving zero exact-value replies.',
           '只给目标的两题才需要从多个文件中选择。E94 对照两题首次都读了 `inbox/archive.csv`。换成筛选示例后，模型列出 inbox，首次读取分别选了 `inbox/north-582.txt` 和 `inbox/south-316.txt`，两次均成功并根据回执答出了值。两道只有一个条目的题，在两组里都能读对。新示例四次回复都附带解释，只答值仍为零。'), '',
        tr('File selection scores the basename of the first read after seeing the listing, even if the parent directory was omitted. A full-path read requires a successful read of the target. The example and the two multi-entry tasks share the same first-listed decoy. These fixtures cannot distinguish extension matching from skipping the first entry or avoiding archive.csv.',
           '首次选对按第一次派发读取时是否已看到目录回执、所选文件名是否正确计分，漏掉父目录也可得这一分；读对路径另要求成功读取目标。示例和两道多文件题都把同名干扰项放在首位，因此还无法区分按扩展名筛选、跳过首项和避开 archive.csv 这几种解释。'), '',
        tr('The fresh E94 control reproduced all four stage scores on every task. Its second goal-only reply differed from the archive: it said that south-316.txt did not exist, where the archived run ended without a reply. The first choice in both runs was archive.csv.',
           'E94 对照复跑的四题分项得分均与历史轨迹一致。第二道只给目标的题有一处差异：复跑称 south-316.txt 不存在，历史最终正文为空；两次首次都选了 archive.csv。'), '',
        '![First file choice and final answers by task type](figures/xlam-file-selection.png)', '',
        tr('[First read and scores by task](data/xlam-file-selection.csv) · [Per-turn evidence](../evidence/xlam-file-selection-20261126.json) · [Replay](METHODOLOGY.md#e95)',
           '[逐题首选与得分](data/xlam-file-selection.csv) · [逐轮证据](../evidence/xlam-file-selection-20261126.json) · [复跑与判据](METHODOLOGY.md#e95)'), '']


def tool_example_report(data,tr):
    count = data['verified_renders']
    return ['## '+tr('E94 · Real calls in the xLAM example','E94 · xLAM 原生提示中的真实调用示例'), '',
        tr(f'On Apple M5, each of the four E93 tasks ran with both prompts. Replaying all {count} model inputs through the embedded template verified the example was the only changed text. The native control reproduced E93’s actions and final replies on all four tasks.',
           f'在 Apple M5 上，两组各跑 E93 四题。逐轮回放了全部 {count} 次模型输入，核实渲染后的唯一差异是原生提示中的占位示例。基线四题的工具动作和最终正文均复现 E93。'), '',
        '```text', data['example'], '```', '',
        directory_stage_table(data,tr,('real_tool_example',tr('Real tool example','真实调用示例'))), '',
        tr('Both step-by-step tasks now read the correct file, using inbox/north-582.txt or inbox/south-316.txt, and answered with the value in a sentence. With only a goal, both tasks first read inbox/archive.csv, then tried the target filename without its parent directory. Both ended with an empty final reply. The native control found the values via fs_grep on all four tasks. Strict end-to-end passes were 0/4 in each arm.',
           '写明步骤的两题都读到了目标文件，分别使用 `inbox/north-582.txt` 和 `inbox/south-316.txt`，最终都用一个完整句子给出值。只给目标时，两题都先读了干扰文件 `inbox/archive.csv`，之后读取目标时又漏掉父目录，最终正文都为空。原生基线四题都通过 `fs_grep` 找到了正确值。两组严格整题通过均为 0/4。'), '',
        '![Directory reads and final answers for both prompts](figures/xlam-tool-example.png)', '',
        tr('[Task results](data/xlam-tool-example.csv) · [Tool calls and replies](../evidence/xlam-tool-example-20261126.json) · [Replay](METHODOLOGY.md#e94)',
           '[逐题数据](data/xlam-tool-example.csv) · [逐轮调用与回复](../evidence/xlam-tool-example-20261126.json) · [复跑与口径](METHODOLOGY.md#e94)'), '']


def path_hint_report(data,tr):
    return ['## '+tr('E93 · One path-use sentence for xLAM','E93 · xLAM 的一句路径用法'), '',
        tr('Eight fresh tasks on Mac. On all four fixtures/tasks, the native control reproduced the E90 tool actions and final text. The other arm appended one sentence after the same native tool instructions.',
           'Mac 上成对重跑四题，共八个题次。原生组四题的工具动作和最终正文均复现 E90。候选组只在同一份原生工具说明后追加以下一句。'), '',
        '> '+data['addition'],'',
        directory_stage_table(data,tr,('path_hint',tr('Native + path sentence','原生说明＋路径用法'))),'',
        tr('With steps, both hint tasks listed the directory. One read attempted `f north-582.txt`, copying the entry-type marker; the other tried `south-316.txt`. Both omitted the parent directory. On both goal-only tasks the hint arm skipped listing and reading and searched for ANSWER. One selected OBSOLETE from archive.csv; the other included the target value with extra prose.',
           '给步骤的两题都列了目录。加提示后，一题把条目类型标记也抄进了读取参数 `f north-582.txt`，另一题传了 `south-316.txt`，两题都漏了父目录。只给目标的两题都跳过列目录和读文件，直接搜索 ANSWER，其中一题选中了 archive.csv 的干扰值 OBSOLETE，另一题在解释中给出了正确值。'), '',
        tr('Waiting requires a read attempt after the target listing has entered the model input and no earlier read. A full-path read requires a successful host read of the real file. The last two columns score final text independently of those events. Both arms had zero strict end-to-end passes.',
           '等回执要求首次尝试读取时模型已看到目标目录回执；没有尝试读取也记零。读对路径要求宿主成功读取真实目标文件。正文两列独立评分，严格整题通过两组均为 0/4。'), '',
        '![Four paired directory tasks by user prompt](figures/xlam-path-hint.png)', '',
        tr('[Results by task](data/xlam-path-hint.csv) · [Tool arguments and replies](../evidence/xlam-path-hint-20261126.json) · [Replay](METHODOLOGY.md#e93)',
           '[逐题数据](data/xlam-path-hint.csv) · [工具参数与最终回复](../evidence/xlam-path-hint-20261126.json) · [复跑与口径](METHODOLOGY.md#e93)'), '']


def peg_report(data,tr):
    rows = [[tr('Steps','给步骤') if r['case']=='list_read' else tr('Goal only','只给目标'),r['fixture'],
             r['turn'],'`'+r['raw_completion']+'`',r['arms']['stream']['error']['code'],r['arms']['nonstream']['http']]
            for r in data['rows']]
    return ['## '+tr('E92 · Raw xLAM output at the Pi parser failure','E92 · Pi 失败轮的 xLAM 原始输出'), '',
        tr('All four archived E91 failures reproduced on the same Mac. For every request, SSE and non-streamed chat logged byte-identical generated text at the rejecting parser. An independent raw generation from the rendered prompt matched and ended at EOS within budget.',
           'E91 四个失败轮次在同一台 Mac 复现。每题在流式与非流式的 PEG 报错日志里取得的生成文本逐字节相同，使用同一渲染提示独立生成也得到相同文本，并在预算内遇到结束符。'), '',
        table([tr('Task','题型'),tr('Fixture','样本'),tr('Failed turn','失败轮次'),tr('Raw model output','模型原始输出'),
               tr('SSE error (HTTP 200)','SSE 内错误（HTTP 200）'),tr('Non-stream HTTP','非流式 HTTP')],rows),'',
        tr('The steps tasks produced valid JSON with an undeclared tool name ls and a top-level dir field. Pi exposes bash with an arguments object containing command. The goal-only errors occurred after the failed read receipt, when xLAM generated an empty array. This parser requires a tool entry inside the brackets; the array has neither an action nor an answer.',
           '给步骤的两题生成了合法 JSON，但把 shell 命令 ls 写成工具名，把 dir 写在调用对象顶层。Pi 公开的 bash 需要 arguments 对象和 command 字段。只给目标的两题在读错文件的回执之后输出空数组。该版本 PEG 在方括号内要求至少一项工具调用，空数组同时缺少动作和最终答案。'), '',
        tr('With the identical rendered prompt and generated PEG, the pinned library accepted a valid bash call and a plain-text response. It rejected an unknown tool with the right envelope, a published tool with flat parameters, and the empty array. These offline controls execute no tools. The four replays diagnose errors, not success rates for alternative prompts.',
           '核对渲染提示和 PEG 规则完全一致后，固定版本解析库接受了合法 bash 调用及普通文本，分别拒绝了仅工具名错误、仅参数封装错误和空数组三个对照。离线对照只解析文本。此次回放没有测量替换提示词的收益。'), '',
        '![Raw outputs and the two delivery modes](figures/pi-peg-replay.png)', '',
        tr('[Raw outputs and parser controls](../evidence/pi-peg-replay-20261126.json) · [Paired requests](data/pi-peg-replay.csv) · [Method and replay](METHODOLOGY.md#e92)',
           '[原始输出与解析对照](../evidence/pi-peg-replay-20261126.json) · [逐轮配对](data/pi-peg-replay.csv) · [复跑与判据](METHODOLOGY.md#e92)'), '']


def pi_directory_report(data,forms,tr):
    keys = ('list_dispatched','waited_for_listing','full_path_read','contains_value','exact_answer','passed')
    counts = [[host,*[f"{sum(r[k] for r in group)}/{len(group)}" for k in keys]]
              for host,group in pi_baseline_groups(data,forms)]
    return ['## '+tr('E91 · Pi and cxf with the same xLAM','E91 · Pi 与 cxf 使用同一 xLAM'), '',
        tr('Four fresh Pi CLI tasks used the same GGUF, server build and E90 fixtures. The cxf row is the archived native-instructions baseline.',
           'Pi 默认 CLI 在 Mac 上新跑四题。模型文件、服务端构建和四道题与 E90 一致。cxf 行引用 E90 已归档的原生工具说明基线。'), '',
        table([tr('Host','宿主'),tr('Listed target directory','列目标目录'),tr('Waited before reading','等目录回执再读'),
               tr('Read target file','读对完整路径'),tr('Value in reply','正文含正确值'),tr('Value only','只答正确值'),
               tr('Strict pass','严格整题通过')],counts),'',
        tr('Both explicit-step Pi tasks ended on turn 1. The HTTP response had status 200, then the SSE stream returned a peg-native format error (code 500). No tool ran. In both goal-only tasks, turn 1 executed read("inbox/unique.txt") and returned ENOENT. Pi sent the error back under the same call ID on turn 2, which ended with the same stream error. None of the four produced a final reply.',
           'Pi 的两道给步骤题都在第 1 轮结束：HTTP 状态为 200，SSE 内返回 peg-native 格式错误（代码 500），宿主未执行工具。两道只给目标题的第 1 轮都调用 read("inbox/unique.txt")，收到 ENOENT。第 2 轮的请求带回相同调用 ID 的失败回执，随后遇到同样的流内错误。四题均未生成最终正文。'), '',
        tr('In all four cxf controls, fs.list returned the basename. A subsequent read omitted inbox/. The first verified full path and the value appeared in fs.grep output. No target read succeeded. A separate directed SSE control drove real Pi bash, read and both receipts end to end. It is excluded from the model scores.',
           'cxf 四次都从 fs.list 得到文件名，随后读取时漏掉 inbox/。完整路径和答案一起出现在 fs.grep 回执中，四题都没有成功读到目标文件。独立的固定 SSE 对照让真实 Pi 成功执行 bash 列目录和 read 读文件，并核对了两次回执；该项只验收接线。'), '',
        '![Directory task stages for Pi and cxf](figures/pi-xlam-directory.png)', '',
        tr('[Compared turns](data/pi-xlam-directory-turns.csv) · [Pi events and cxf search receipts](../evidence/pi-xlam-directory-20261126.json) · [Method and reproduction](METHODOLOGY.md#e91)',
           '[两宿主逐轮明细](data/pi-xlam-directory-turns.csv) · [Pi 事件和 cxf 搜索回执](../evidence/pi-xlam-directory-20261126.json) · [复跑与判据](METHODOLOGY.md#e91)'), '']


def directory_prompt_report(data, tr):
    rows = []
    for mode, arm in product(data['models'], data['system_prompts']):
        group = [r for r in data['rows'] if (r['mode'],r['arm']) == (mode,arm)]
        counts = (sum(r['tool_dispatched'] for r in group), sum(r['directory']['listed'] for r in group),
                  sum(r['directory']['premature_read'] for r in group),
                  sum(r['directory']['selected_after_receipt'] for r in group), sum(r['passed'] for r in group))
        rows.append([mode, tr('Original','原提示') if arm=='original' else tr('Wait for receipt','等回执提示'),
                     *[f'{n}/{len(group)}' for n in counts]])
    return [
        '## ' + tr('E89 · Directory tasks with two system prompts','E89 · 目录任务系统提示对照'), '',
        tr('On Mac, each E88 deployment ran four directory tasks with each system prompt, using fresh processes. The added instructions were identical across models. A dispatch requires a real host tool event.',
           '两款 E88 模型各用原提示和新提示重跑四道目录题，每次使用新进程。两款模型收到同一段追加说明，宿主实际执行过工具才计入派发。'), '',
        tr('Text appended to the original system prompt','追加到原系统提示的原文'), '',
        '> ' + data['system_prompts']['receipt'][len(data['system_prompts']['original']):], '',
        table([tr('Model','模型'),tr('System prompt','系统提示'),tr('Dispatched','实际派发'),tr('Saw listing','收到目录回执'),
               tr('Read early','过早尝试读取'),tr('Read target after listing','回执后读对路径'),tr('Strict pass','整题通过')],rows), '',
        tr('With steps in the user prompt, both models used the listed basename under the new prompt but omitted inbox/ in both fixtures. All those reads failed. xLAM then searched for ANSWER and returned one exact value. For the goal-only prompts, neither model dispatched a tool with the new instructions.',
           '用户给出步骤时，两款模型在新提示下都从目录回执抄对了文件名，读取时都漏了父目录 inbox/。这四题的目标读取均失败。xLAM 随后搜索 ANSWER，有一题精确答对了值。只给目标的两题里，两款模型在新提示下都没有实际派发工具。'), '',
        '![System prompt comparison by directory task](figures/directory-system-prompts.png)', '',
        tr('[Per-turn actions and exact replies](../evidence/directory-system-prompts-20261126.json) · [Per-task CSV](data/directory-system-prompts.csv) · [Scoring and replay](METHODOLOGY.md#e89)',
           '[逐轮动作与最终答复](../evidence/directory-system-prompts-20261126.json) · [逐题 CSV](data/directory-system-prompts.csv) · [判据与复跑](METHODOLOGY.md#e89)'), '',
    ]


def xlam_tool_report(data, tr):
    scores, peaks = [], []
    for mode in data['models']:
        all_rows = [r for r in data['rows'] if r['mode'] == mode]
        tasks = [r for r in all_rows if r['case'] != 'arithmetic']
        unnamed = [r for r in tasks if r['case'] != 'named_read']
        directories = [r for r in tasks if 'directory' in r]
        scores.append([mode, *[f'{sum(r[k] for r in group)}/{len(group)}'
                               for group in (tasks, unnamed) for k in ('tool_dispatched','passed')],
                       f"{sum(r['directory']['waited_and_answered'] for r in directories)}/{len(directories)}"])
        processes = [('llama-server',''), ('agentctl','http_agent_')] if mode == 'xLAM 1B' else [('agentctl-native','')]
        for proc, prefix in processes:
            peaks.append([mode, proc, *[f'{max(r[prefix+k] for r in all_rows)/1e6:.1f}'
                                        for k in ('max_rss_bytes','peak_footprint_bytes')]])
    return [
        '## ' + tr('E88 · xLAM 1B and Qwen Tool on Mac','E88 · Mac 上的 xLAM 1B 与 Qwen Tool'), '',
        tr('Each deployment ran all seven E87 prompts on both fixtures. Counts below exclude arithmetic. Each task counts at most once for dispatch, including failed tools.',
           '两款模型各跑 E87 的七道题、每题两份夹具。下表剔除算术对照。每个任务只要实际派发过工具就计一次，派发后工具出错也计入。'), '',
        table([tr('Model','模型'),tr('Dispatched','有派发'),tr('Completed','整题通过'),
               tr('Unnamed: dispatched','未点名有派发'),tr('Unnamed: completed','未点名整题通过'),
               tr('Waited, read and answered','等回执、读对并答对')], scores), '',
        tr('xLAM completed both named and both implicit reads of a known path. Replaying the first directory fixture returned an undeclared ls call with explicit steps and an empty array with the goal alone. Both were rejected before dispatch. Qwen listed both filenames with explicit steps, but also guessed .txt in the same turn.',
           'xLAM 通过了四次已知路径读取。第一份目录夹具单独复查时，给步骤生成了未声明的 ls，只给目标生成了空数组，宿主均为零派发。Qwen 在给步骤的两题里列出了文件名，同时在同轮猜读 .txt。'), '',
        '![Directory receipt, target read and exact answer](figures/xlam-server-discovery.png)', '',
        table([tr('Model','模型'),tr('Process','进程'),'Max RSS (MB)','Peak footprint (MB)'], peaks), '',
        tr('Peaks include loading and all 14 fresh runs per deployment. The HTTP client and inference server were measured separately. RSS and physical footprint overlap. These paths also differ in template, model and quantization.',
           '内存取每款模型 14 次新进程的最大值，含加载和失败题次，单位为十进制 MB。HTTP 客户端与推理服务分别计量，两种峰值不可相加。模型、量化、模板和后端均有差异。'), '',
        '[Evidence](../evidence/xlam-server-tool-20261126.json) · [Per-task CSV](data/xlam-server-tasks.csv) · [TUI and wire checks](../validation/tui-xlam-server-20261126.json) · [Replay](METHODOLOGY.md#e88)', '',
    ]


def original_tool_report(data, tr):
    counts = []
    for mode, model in data['models'].items():
        rows = [r for r in data['rows'] if r['mode'] == mode]
        tasks = [r for r in rows if r['case'] != 'arithmetic']
        unnamed = [r for r in tasks if r['case'] != 'named_read']
        counts.append([mode, *[f'{sum(r[key] for r in group)}/{len(group)}'
                              for group in (tasks, unnamed) for key in ('tool_dispatched', 'passed')],
                       f"{model['bytes']/1e6:.1f}", *[f'{max(r[k] for r in rows)/1e6:.1f}'
                           for k in ('max_rss_bytes', 'peak_footprint_bytes')]])
    return [
        '## ' + tr('E87 · Original and Tool Qwen3-1.7B', 'E87 · 原版与 Tool 版 Qwen3-1.7B'), '',
        tr('Each shipping Q3_K_M completed the same 14 attempts on Apple M5. A further 14 ran the original tensor payload with the Tool chat template. Counts below exclude the two arithmetic controls. A dispatch counts once per task, including failed calls. E86 receipt and answer checks determine completion.',
           '两款发布的 Q3_K_M 在 Apple M5 上各重跑 14 题次，另用原版权重配 Tool 模板复跑 14 题次。下表的任务计数排除两次算术对照。一次任务实际派发至少一个工具就计一次调用，包括派发后出错的情况。整题通过沿用 E86 的回执及答案判据。'), '',
        table([tr('Model','模型'), tr('Dispatched','有派发'),tr('Passed','整题通过'),
               tr('Unnamed: dispatched','未点名工具时有派发'),tr('Unnamed: passed','未点名工具时通过'),
               'GGUF (MB)', 'Max RSS (MB)', 'Peak footprint (MB)'], counts), '',
        tr('With explicit steps, both models listed the directory and tried a read in that same first turn. Original guessed `inbox/.txt` and Tool guessed `.txt`. Neither used the actual filename after the receipt. With only the goal, Original made no call and Tool tried the path `.txt` twice per fixture. Original passed both named reads. Tool completed one implicit read. All 14 pass/fail outcomes for Original repeated with the Tool template.',
           '给出步骤时，原版和 Tool 都在第一轮同时列目录和猜路径，分别读了 `inbox/.txt` 和 `.txt`。看到文件名后，两者都未读取实际文件。只给目标时，原版没有派发工具，Tool 在每份夹具上都尝试两次读取 `.txt`。原版通过了两次点名读取，Tool 通过了一次未点名的已知路径读取。原版换用 Tool 模板后，14 次通过或失败的结果逐项相同。'), '',
        '![Directory receipt, subsequent target read and verified answer](figures/qwen-original-discovery.png)', '',
        tr('The memory columns are maxima across 14 fresh processes per variant, including arithmetic. RSS and physical footprint overlap. Different publishers supplied the two quantizations. [Evidence by turn](../evidence/qwen-original-tool-20261126.json) · [Per-task results](data/qwen-original-tasks.csv) · [Replay](METHODOLOGY.md#e87) · [TUI acceptance](../validation/tui-qwen-original-20261126.json)',
           '内存取每档 14 个独立进程的最大实测值，含算术对照，以十进制 MB 计。RSS 与 physical footprint 有重叠。两份量化来自不同发布者。[分轮回执](../evidence/qwen-original-tool-20261126.json) · [逐题结果](data/qwen-original-tasks.csv) · [复跑](METHODOLOGY.md#e87) · [TUI 验收](../validation/tui-qwen-original-20261126.json)'), '',
    ]


def content_review_report(data,tr):
    cells={(r['case'],r['model'],r['arm']):r for r in data['rows']}
    assert len(cells)==8 and all(r['finish']=='stop' for r in cells.values())
    matrix=[]
    for model in ('Mac-1.7B','Windows-27B'):
        for arm,label in [('original',tr('Original','原提示')),('quantity',tr('Added sentence','加一句'))]:
            results=[cells[case,model,arm]['assessment']['passed'] for case in ('E107','E108')]
            matrix.append([model,label,*[tr('Pass','通过') if ok else tr('Miss','漏报') for ok in results],f'{sum(results)}/2'])
    return ['## '+tr('E109 · Reviewing two fixed warehouse handovers','E109 · 两份固定交接记录的内容复盘'),'',
            table([tr('Reviewer','审查模型'),tr('Instruction','提示'),'E107','E108',tr('Correct','整题答对')],matrix),'',
            tr('Changing models turned a miss into a correct review in all four matched comparisons. Adding the sentence changed none of the four pass/fail outcomes. The small model listed four crates on E108 and compared 48 cups with a tally for two. Bonsai connected the per-crate count with the two-crate tally under both prompts.',
               '固定提示换模型，4/4 个配对由漏报变为答对。固定模型加一句，0/4 个配对改变整题判定。小模型在 E108 上列出了四箱各 12 杯，却拿四箱的 48 杯与两箱的清点数比较。Bonsai 两种提示下都把每箱 12 杯和两箱报 30 杯联系起来。'),'',
            tr('[Frozen input, eight verbatim replies and assessments](data/warehouse-review-answers.md) · [Method](METHODOLOGY.md#e109)',
               '[固定原文、八份完整答复与判读](data/warehouse-review-answers.md) · [判据与复跑方法](METHODOLOGY.md#e109)'),'']


def warehouse_answers(data):
    lines=['# E109 仓库交接审查原文与答复','',
           '引用块保留本次实测文字。两款模型在每份材料上收到相同的用户消息，使用各自的聊天模板。','',
           '## 提示词','', '原提示将下列开头、仓库正文和结尾按原样拼接。','',
           '```text',data['original_prefix']+'{仓库正文}'+data['suffix'],'```','',
           '第二组仅在 `<DRAFT>` 的前一行加入“'+data['added_sentence']+'”。','']
    for case,body in data['bodies'].items():
        lines.extend(['## '+case+' 原文','',*['> '+line for line in body.splitlines()],''])
        for row in data['rows']:
            if row['case']!=case:continue
            grade=row['assessment']
            lines.extend(['### '+row['model']+' · '+('原提示' if row['arm']=='original' else '加一句'),'',
                          *['> '+line for line in row['answer'].splitlines()],'',
                          ('**通过。** ' if grade['passed'] else '**漏报。** ')+grade['rationale'],''])
    return '\n'.join(lines)


def reclaim_report(data, previous, tr):
    from reclaim_report import metrics
    rows=metrics(data)
    assert data['baseline_sha256']==previous['native_sha256'] and data['model_sha256']==previous['model_sha256']
    assert data['e115_sha256']==sha(ROOT/'docs/evidence/gateway-kv-budget-20261129.json')
    return ['## '+tr('E116 · Preserve the stable prefix under KV pressure','E116 · 共享 KV 压力下保留稳定前缀'),'',
            table([tr('Reclaim','回收方式'),tr('KV freed','回收 KV'),tr('Prefix kept','保留前缀'),
                   tr('Final prompt evaluated','甲提交时实算'),tr('Tasks/s','吞吐（笔/秒）'),tr('Task p95 (ms)','整任务 p95（ms）'),
                   tr('Peak native MiB','Native 峰值（MiB）')],
                  [[tr('Whole','整段') if r['mode']=='whole' else tr('Tail','尾部'),r['freed'],r['kept'],r['evaluated'],
                    f"{r['rate']:.3f}",f"{r['p95']:.1f}",f"{r['peak']:.1f}"] for r in rows]),'',
            '![Final prompt evaluation after reclamation](figures/gateway-tail-reclaim.png)','',
            tr('20 measured pressure pairs per policy, plus warmups. All prompt digests and output IDs match isolated runs. The footprint includes both reviews in the same resident process.',
               '每组正式 20 对长草稿，预热另计。所有提示摘要和输出 token 均与独立运行一致；峰值覆盖同一个常驻审查进程中的两笔任务。'),'',
            tr('[Timing, failure cases and reproduction](METHODOLOGY.md#e116)','[计时口径、断流隔离与复跑](METHODOLOGY.md#e116)'),'']


def gateway_budget_report(data, original, previous, tr):
    from gateway_concurrent_report import summarize
    rows=summarize(data,original,(('per-slot',2),('shared',2)))
    assert data['e114_sha256']==sha(ROOT/'docs/evidence/gateway-concurrent-review-20261129.json')
    assert data['e114_binary_sha256']==previous['native_sha256']
    assert data['e111_sha256']==sha(ROOT/'docs/evidence/gateway-live-lengths-20261129.json')
    buffers=data['historical_buffers']
    profiles=[buffers['1'],buffers['2']]
    for mode in ('per-slot','shared'):
        matches=[p['buffers'] for p in data['phases'] if p['mode']==mode]
        assert all(b==matches[0] for b in matches)
        profiles.append(matches[0])
    titles=[tr('E114 serial','E114 单槽'),tr('E114 dual','E114 双槽'),tr('E115 per-slot','E115 各自预留'),tr('E115 shared','E115 共享预算')]
    return ['## '+tr('E115 · One KV budget for two reviews','E115 · 两笔审查共享总 KV 预算'),'',
            table([tr('Configuration','配置'),tr('KV cells','实际 KV 单元'), 'KV (MiB)',tr('Metal compute (MiB)','Metal 计算（MiB）'),
                   tr('CPU compute (MiB)','CPU 计算（MiB）'),tr('CPU output (MiB)','CPU 输出（MiB）')],
                  [[name,b['context_cells'],b['kv_mib'],b['metal_compute_mib'],b['cpu_compute_mib'],b['cpu_output_mib']] for name,b in zip(titles,profiles)]),'',
            tr('The E114 binary allocated another 224 MiB of KV and the same Metal compute buffer with two slots. E115 reserves a single pool for both sequences. The next table shows per-slot → shared budgets at the same concurrency.',
               '原 E114 二进制双槽比单槽多分配 224 MiB KV，Metal 计算缓冲大小相同。下表在相同双槽并发下比较各自预留 → 共享总预算。'),'',
            table([tr('Flash tokens','Flash token'),tr('Throughput (tasks/s)','吞吐（笔/秒）'),tr('Task p95 (ms)','整任务 p95（ms）'),
                   tr('Peak native footprint (MiB)','Native 峰值物理占用（MiB）')],
                  [[r['tokens']]+[f"{r['per-slot'][k]:.{d}f} → {r['shared'][k]:.{d}f}" for k,d in [('rate',3),('p95',1),('peak_mib',1)]] for r in rows]),'',
            '![Two-slot KV budget comparison](figures/gateway-kv-budget.png)','',
            tr('Every replay matched the E111 final tokens. Separate pressure and interrupted-stream cases checked isolated recovery.',
               '所有回放均逐 token 匹配 E111，另用超预算长草稿和中断流验收隔离与重建。'),'',
            tr('[Reproduction, limits and raw measurements](METHODOLOGY.md#e115)','[复跑、口径和逐笔数据](METHODOLOGY.md#e115)'),'']


def gateway_concurrent_report(data, original, tr):
    from gateway_concurrent_report import summarize
    rows=summarize(data,original)
    assert data['e111_sha256']==sha(ROOT/'docs/evidence/gateway-live-lengths-20261129.json')
    return ['## '+tr('E114 · Two concurrent reviews on one Mac model','E114 · Mac 单模型双会话并发审查'),'',
            tr('Each cell compares serial and dual-slot review, in that order. All 120 tasks matched the E111 reference tokens.',
               '每格依次为单槽串行和双槽并发。120 笔任务的最终 token 均与对应 E111 记录一致。'),'',
            table([tr('Flash tokens','Flash token'),tr('Throughput (tasks/s)','吞吐（笔/秒）'),
                   tr('Task p95 (ms)','整任务 p95（ms）'),tr('Peak native footprint (MiB)','Native 峰值物理占用（MiB）')],
                  [[r['tokens']]+[f"{r['serial'][k]:.{d}f} → {r['dual'][k]:.{d}f}" for k,d in [('rate',3),('p95',1),('peak_mib',1)]] for r in rows]),'',
            '![Throughput, task p95 and peak footprint](figures/gateway-concurrent-review.png)','',
            tr('The streams overlap while native evaluation uses one shared context. Each turn has an independent sequence. The measurements exclude startup and include the captured SSE intervals.',
               '两路收流重叠，共用的原生 context 按段计算，每笔使用独立 KV 序列。计时包括原始 SSE 间隔，从预热后的 CLI 启动开始。'),'',
            tr('[Measurement and interruption tests](METHODOLOGY.md#e114)','[计时口径与断流验收](METHODOLOGY.md#e114)'),'']


def gateway_resident_report(data, original, tr):
    from gateway_resident_report import summarize
    rows = summarize(data, original)
    assert rows==data['metrics']
    assert data['e111_sha256']==sha(ROOT/'docs/evidence/gateway-live-lengths-20261129.json')
    return ['## '+tr('E113 · Optional resident reviewer in the regular gateway','E113 · 常规网关可选常驻审查器'),'',
            tr('One preloaded Mac engine served 60 requests with fresh KV. Every final prompt digest, reply digest and output token matched its E111 reference.',
               '同一个 Mac 引擎加载一次，连续处理 60 笔，每笔新建 KV。所有最终提示摘要、答复摘要和输出 token 均与 E111 对应记录一致。'),'',
            table([tr('Flash tokens','Flash token'),tr('Pairs','配对数'),tr('Restart task p95 (ms)','重启整任务 p95（ms）'),
                   tr('Resident task p95 (ms)','常驻整任务 p95（ms）'),tr('Time saved (ms)','节省（ms）'),tr('Faster pairs','常驻更快对数')],
                  [[r['tokens'],r['n'],f"{r['restart']:.1f}",f"{r['resident']:.1f}",f"{r['saved']:.1f}",r['faster']] for r in rows]),'',
            '![Task p95 by Flash token count](figures/gateway-resident-review.png)','',
            tr(f"Resident bridge setup took {data['preload_ms']:.1f} ms before the first request. The upstream replay ran entirely on loopback.",
               f"常驻 bridge 首次准备耗时 {data['preload_ms']:.1f} ms，单列在首笔计时之外。上游帧全部在本机回放。"),'',
            tr('[Reproduce and check session isolation](METHODOLOGY.md#e113)','[复跑方法与断流隔离验收](METHODOLOGY.md#e113)'),'']


def gateway_tail_report(data,tr):
    from gateway_tail_report import summarize
    metrics=summarize(data)
    assert data['metrics']==metrics and data['cloud_requests']==0
    rows=[]
    for t in metrics['tasks']:
        rows.append([t['tokens'],t['n'],f"{t['restart']['task_ms']:.1f}",f"{t['resident']['task_ms']:.1f}",t['faster']])
    profiles=[]
    for r in metrics['profiles']:
        p=r['parts_ms']
        profiles.append([r['mode'],r['which'],r['block'],r['evaluated'],f"{r['total']:.2f}",
            *[f"{p[k]:.2f}" for k in ('owner_wait','suffix_decode','explicit_sync','first_select')],
            f"{r['total']-p['owner_wait']-p['suffix_decode']-p['explicit_sync']-p['first_select']:.2f}"])
    return ['## '+tr('E112 · Offline review tail and Mac reviewer lifetime','E112 · 离线终帧归因与 Mac 审查器常驻'),'',
            tr('The E111 322 ms observation mixed process-relative clocks. Original file journals put its true interval at approximately 56 ms. Replay uses one host clock, including the native engine.',
               'E111 原报 322 ms 混用了进程相对时钟。依据原机文件时序回溯，该笔实际间隔约 56 ms。此次回放在网关、控制器及 C 引擎使用同一宿主时钟。'),'',
            table([tr('Flash tokens','Flash token'),tr('Pairs','配对数'),tr('Restart task p95 (ms)','重启整任务 p95（ms）'),
                   tr('Resident task p95 (ms)','常驻整任务 p95（ms）'),tr('Resident faster (pairs)','常驻更快对数')],rows),'',
            table([tr('Lifetime','生命周期'),tr('Sample','诊断选样'),tr('Block','原 block'),tr('Tail tokens','末段 token'),
                   tr('Tail (ms)','终帧至首 token（ms）'),tr('Owner wait','等推理线程接手'),tr('Prompt decode','后缀 decode'),tr('Device sync','显式同步'),
                   tr('First selection','首 token 选择'),tr('Other','其余')],profiles),'',
            '![Offline review and first-token tail](figures/gateway-review-tail.png)','',
            tr('Probe-off task timing includes startup or use of an already-loaded engine. Every turn opens fresh KV. The diagnostic table partitions each individual replay in milliseconds. First-token logits come from the final prompt batch.',
               '整任务计时关闭探针，每次新建 KV 会话。诊断表的每一行以毫秒拆分同一笔回放，首 token 的 logits 来自最后一批提示求值。'),'',
            tr('[Correction, clocks and reproduction](METHODOLOGY.md#e112)','[原记录校正、计时与复跑](METHODOLOGY.md#e112)'),'']


def gateway_lengths_report(data,tr):
    from gateway_length_report import summaries
    groups=summaries(data)
    assert groups==data['length_summary']
    rows=[]
    for g in groups:
        for mode in ('wait-all','adaptive'):
            times=g[mode]
            rows.append([f"{g['low']}–{g['high']}" if g['low']!=g['high'] else str(g['low']),g['n'],mode,
                         *[f"{times[k]:.1f}" for k in ('first_ms','task_ms')]])
    return ['## '+tr('E111 · Live Flash review by actual output length','E111 · 真实 Flash 输出长度与本地审查延迟'),'',
            tr('Each live response drove Mac prefill immediately. Its authorized gateway frames and initial wait were replayed to the wait-all arm. Both arms launched a fresh CLI and reviewer.',
               'Flash 每次在线生成时，Mac 同时预填充。收齐组回放同一份网关正文帧，保留首帧前的等待。两臂均重新启动 CLI 和审查器。'),'',
            table([tr('Actual Flash tokens','Flash 实际输出 token'),tr('Pairs','配对数'),tr('Policy','策略'),
                   tr('First local token p95 (ms)','首 token p95（ms）'),
                   tr('Task p95 (ms)','整任务 p95（ms）')],rows),'',
            tr('E112 found that the E111 terminal timestamp used a different process clock origin. Terminal-to-first and early-prefill counts are withdrawn. Both columns above were timed entirely by the controller.',
               'E112 复核发现，E111 的网关终帧时间与控制器使用了不同进程的时钟零点。原终帧至首 token 和提前完成次数撤回；上表两列均在控制器内计时。'), '',
            '![Live Flash review p95 by output length](figures/gateway-live-lengths.png)','',
            tr(f"{len(data['failures'])} incomplete pairs across {data['online_requests']} live requests, including warmups. Incomplete operations were retained and never reissued.",
               f"含预热共 {data['online_requests']} 次在线请求，{len(data['failures'])} 对未完整确认，已单列且未重发。"),'',
            tr('[Scope, reproduction and raw samples](METHODOLOGY.md#e111)','[计时边界、复跑与逐笔数据](METHODOLOGY.md#e111)'),'']


def gateway_review_report(evidence,tr):
    data=evidence['E110']
    reference=evidence['E78']['live_observation']
    measures=[]
    by_policy={}
    for mode in ('wait-all','adaptive'):
        runs=[r for r in data['rows'] if r['mode']==mode]
        assert [r['pair'] for r in runs]==list(range(21))
        for r in runs:
            assert r['warmup']==(r['pair']==0)
            assert r['input_sha256']==reference['input_sha256'] and r['output_ids']==reference['output_ids']
            assert 0 <= r['after_end_ms'] <= r['first_ms'] <= r['task_ms']
            assert (r['early']>0)==(mode=='adaptive') and r['reused']+r['evaluated']==161
        group=runs[1:]
        by_policy[mode]=group
        assert all(r['reused']==(128 if mode=='adaptive' else 0) for r in group)
        measures.append([mode,*[f"{sorted(r[k] for r in group)[18]:.1f}" for k in ('first_ms','after_end_ms','task_ms')],
                         f"{sum(r['early']>0 for r in group)}/20"])
    wait,adaptive=by_policy['wait-all'],by_policy['adaptive']
    faster=sum(b['task_ms'] < a['task_ms'] for a,b in zip(wait,adaptive))
    return ['## '+tr('E110 · Gateway SSE in the ordinary agent','E110 · 普通 Agent 的网关 SSE 审查'),'',
            tr('Timed E78 capture through the CLI, loopback mTLS gateway and a fresh Mac Metal reviewer on each request. The first token is measured at the reviewer. The task ends at CLI exit.',
               '按 E78 原始时序经过普通 CLI、回环 mTLS 网关，每笔重新启动 Mac Metal 审查器。首 token 在审查器观测，整任务计至 CLI 退出。'),'',
            table([tr('Policy','策略'),tr('First token p95 (ms)','首 token p95（ms）'),
                   tr('Body end to first p95 (ms)','源端结束至首 token p95（ms）'),tr('Task p95 (ms)','整任务 p95（ms）'),
                   tr('Prefilled before source end','终帧前预填充')],measures),'',
            '![Gateway SSE latency](figures/agentctl-gateway-sse.png)','',
            tr(f'All adaptive runs reused 128 of 161 prompt tokens and evaluated 33 at commit. All 32 review IDs matched. Adaptive finished earlier in {faster} of 20 pairs.',
               f'自适应组每次复用 161 个提示 token 中的 128 个，最终再算 33 个，32 个审查 token 全部相同。20 对中有 {faster} 对整任务更快。'),'',
            tr('[Reproduction and limits](METHODOLOGY.md#e110)','[复跑方法与限制](METHODOLOGY.md#e110)'),'']


from resident_prefix_report import section as resident_prefix_section, summaries as resident_prefix_summaries


def metal_tail_section(data,tr):
    from metal_tail_report import summaries, comparisons
    stats=summaries(data)
    timing=[[g['run'],g['mode'],g['p95_id'],f"{g['p95_ms']:.1f}",f"{g['per_min']:.2f}",
             f"{g['correct']}/20",f"{g['matches']}/20"] for g in stats]
    fields=('sync','gpu','queued','delivery','return_wait','post_other')
    mechanism=[[g['mode']]+[f"{g[k+'_ms']:.2f}" for k in fields] for g in stats if g['run']=='probe']
    slow=sorted((x for x in comparisons(data) if x['run']=='probe' and x['sync_delta_ms']>0),
                key=lambda x:-x['sync_delta_ms'])
    details=[[x['sample_id']]+[f"{x[k+'_delta_ms']:+.2f}" for k in ('sync','gpu','queued','post_gpu','task')] for x in slow]
    return ['## '+tr('E125 · What the Mac waits for after the first token','E125 · 首 token 后的 Metal 同步在等什么'),'',
            tr('The stock run uses the original Mac binary. Only the diagnostic run records Metal commands and adds a timestamp-only completion handler.',
               '关探针用原 Mac 二进制；独立诊断轮记录 Metal 命令，并安装只记时间的完成回调。'),'',
            table([tr('Run','轮次'),tr('Arm','策略'),tr('p95 task','p95 样本'),tr('Task p95 ms','整任务 p95 ms'),
                   tr('Correct/min','正确/分钟'),tr('Correct','归因正确'),tr('Exact IDs','token 一致')],timing),'',
            tr('Median milliseconds per task, summed over 59 synchronization intervals. GPU and queued intervals are mutually exclusive. Delivery and return are observed host-side intervals.',
               '每笔先累计 59 次同步，再取逐笔中位数，单位 ms。GPU 执行覆盖与单纯排队互斥。通知交付与等待返回是可观测的主机区间。'),'',
            table([tr('Arm','策略'),tr('Sync','总同步'),tr('GPU execution','GPU 执行覆盖'),tr('Queue only','单纯排队'),
                  tr('Notification delivery','完成通知交付'),tr('After handler in wait','回调后等返回'),tr('Other post-GPU','GPU 完成后其他')],mechanism),'',
            tr('All tasks whose synchronization time increased, stream minus known (ms).',
               '所有同步变慢的样本，按同步增量排序。各列为 stream 减 known，单位 ms。'),'',
            table([tr('Task','样本'),tr('Sync','同步'),tr('GPU overlap','GPU 执行覆盖'),tr('Queue only','单纯排队'),
                   tr('After GPU','GPU 完成后'),tr('Whole task','整任务')],details),'',
            '![Per-token Metal timeline](figures/metal-tail.png)','',
            tr('[Method and raw timeline](METHODOLOGY.md#e125) · [Paired metrics](data/metal-tail.csv) · [Every token](data/metal-tail-tokens.csv)',
               '[口径、原始时间线与复跑](METHODOLOGY.md#e125) · [逐笔对照](data/metal-tail.csv) · [逐 token 分项](data/metal-tail-tokens.csv)'),'']


def impact_tail_section(data,tr):
    from impact_tail_report import per_sample, summaries
    lines=[]
    for g in summaries(data):
        lines.append([g['run'],g['mode'],g['p95_id'],f"{g['task_p95_ms']:.1f}",f"{g['per_min']:.2f}",
                      f"{g['matching']}/20",g['extra_evaluations']])
    historical=[r for r in per_sample(data) if r['run']=='e123' and r['task_ms']>0]
    fields=('terminal_ms','to_first_ms','after_first_ms','task_ms')
    mechanisms=[]
    for mode in ('known','stream'):
        traces=[r['probe'][mode]['profile'] for r in data['rows']]
        mechanisms.append([mode,f"{statistics.median(t['draft_lock_wait_ms'] for t in traces):.1f}",
            f"{max(t['lock_wait_ms'] for t in traces):.3f}",
            *[f"{statistics.median(t[field] for t in traces):.1f}" for field in
              ('final_prefill_ms','tail_decode_ms','tail_sync_ms','tail_sync_cpu_ms')]])
    return ['## '+tr('E124 · Dual-session latency attribution','E124 · 双会话 147-token 档尾延迟归因'),'',
            tr('The same 10 two-request waves were replayed offline. Stock timings use the original binary. The separate probe measures shared engine lock contention, final prompt evaluation and generation after the first token.',
               '同批 10 对并发请求按原时序离线回放。stock 使用原二进制，probe 单独记录共享引擎锁、最终提示计算和首 token 后的生成。'),'',
            table([tr('Run','轮次'),tr('Arm','策略'),tr('p95 sample','p95 样本'),tr('Task p95 ms','整任务 p95 ms'),
                   tr('Correct/min','正确任务/分钟'),tr('Exact token matches','token 一致'),tr('Redundant prompt evaluations','提示重复求值 token')],lines),'',
            tr('Original slower tasks. All differences are stream minus known, in milliseconds.',
               '原始记录中流式变慢的各笔。各时间列均为 stream 减 known，单位 ms。'),'',
            table([tr('Sample','样本'),tr('Through terminal','到终帧'),tr('Terminal to first','终帧到首 token'),
                   tr('First to completion','首 token 到完成'),tr('Total','总差')],[[r['sample_id']]+[f"{r[k]:+.1f}" for k in fields] for r in historical]),'',
            tr('Both stock repeats improved p95. In E123 the 135 ms regression came from one task reaching its first token about 102 ms earlier and then taking 237 ms longer. The instrumented repeat isolated one slower stream task: 155 ms more in explicit device synchronization, with no repeated prompt evaluations.',
               '两次原二进制复测的 p95 都缩短。E123 决定 p95 的那笔提早约 102 ms 发出首 token，后段却多花 237 ms。探针轮唯一变慢的流式样本在显式设备同步内多花 155 ms，提示重复求值为零。'),'',
            tr('Instrumented replay in milliseconds. Draft waiting is summed per task. Final lock wait is the maximum. The other columns are task medians.',
               '探针回放，单位 ms。草稿等待先按笔累加再取中位数，最终等锁取最大值，其余各列取逐笔中位数。'),'',
            table([tr('Arm','策略'),tr('Draft lock wait','草稿等锁'),tr('Max final lock wait','最终等锁最大值'),
                   tr('Final prefill','最终预填'),tr('Post-first decode calls','首 token 后 decode 耗时'),
                   tr('Post-first device sync','首 token 后同步耗时'),tr('CPU in sync','同步内线程 CPU')],mechanisms),'',
            '![Paired historical latency breakdown](figures/impact-tail.png)','',
            tr('[Method and findings](METHODOLOGY.md#e124) · [Every paired breakdown](data/impact-tail.csv)',
               '[复跑、结论与限制](METHODOLOGY.md#e124) · [逐笔分解 CSV](data/impact-tail.csv)'),'']


def impact_bands_report(data,tr):
    from impact_band_report import aggregate
    groups = aggregate(data)
    values, paired = [], []
    for g in groups:
        usage = str(g['windows_min']) if g['windows_min']==g['windows_max'] else f"{g['windows_min']}–{g['windows_max']}"
        values.append([g['width'],usage,g['mode'],f"{g['first_ms']:.0f}",f"{g['task_ms']:.0f}",
                       f"{g['windows_correct']}/{g['count']}",f"{g['mac_correct']}/{g['count']}",g['mac_at_limit'],f"{g['correct_min']:.2f}",
                       f"{g['log_kv']:g} / {g['other_kv']:g} / {g['new_kv']:g}"])
        if g['mode']=='stream':
            known = next(k for k in groups if k['mode']=='known' and k['width']==g['width'] and k['band']==g['band'])
            paired.append([g['width'],usage,f"{g['incremental_ms']:.0f}",f"{known['task_ms']-g['task_ms']:.0f}",
                           f"{g['incremental_wins']}/{g['count']}",f"{g['token_matches']}/{g['count']}"])
    return ['## '+tr('E123 · Incremental value of prefilling Windows text','E123 · 提前计算 Windows 新正文的净收益'),'',
            tr('Each confirmed Windows explanation was timed at its original concurrency and replayed three times on the Mac. Known preloads only the frozen material and releases the Windows text at the terminal. Stream also feeds each Windows delta as it arrives.',
               'Windows 在对应并发下实时生成每份解释，Mac 按原节奏对同一份解释做三次审查。known 提前计算固定材料，终帧时交付 Windows 正文；stream 还将逐帧收到的新正文交给 Mac 预填充。'),'',
            table([tr('Sessions','并发'),tr('Windows tokens','Windows token'),tr('Arm','策略'),tr('First p95 ms','首 token p95 ms'),
                   tr('Task p95 ms','整任务 p95 ms'),tr('Windows correct','Windows 归因正确'),tr('Mac correct','Mac 归因正确'),
                   tr('At 96 tokens','达 96 token 上限'),tr('Correct/min','正确/分钟'),tr('Early KV: stdout / other known / Windows','提前 KV 中位数（日志／其他已有／新正文）')],values),'',
            table([tr('Sessions','并发'),tr('Windows tokens','Windows token'),tr('Median paired saving ms','已有组减流式组逐对中位数 ms'),
                   tr('Task p95 reduction ms','整任务 p95 缩短 ms'),tr('Stream faster','流式更快'),tr('Three-way token matches','三组 token 一致')],paired),'',
            tr('At 79 Windows tokens the extra 64 prefilled Mac tokens all belonged to the known tail. At 147 tokens with two sessions, 12/20 tasks finished sooner but task p95 rose by 135 ms. Every 372-token summary reached the 96-token Mac cap after giving the correct cause and ended mid-sentence.',
               '79-token 档多算的 64 个 Mac token 全来自已知尾部。双路 147-token 档有 12/20 笔更快，整任务 p95 却增加 135 ms。372-token 档的 Mac 摘要均在说清故障原因后达到 96-token 上限，末句没有写完。'),'',
            '![Windows text prefill by length](figures/impact-bands.png)','',
            tr('[Method, scope and reproduction](METHODOLOGY.md#e123)','[计时范围、限制与复跑](METHODOLOGY.md#e123)'),'']


def impact_pairs_report(data,tr):
    from impact_pair_report import summarize
    groups=summarize(data)
    values=[]
    def ranged(v):
        return f"{v[1]:g} [{v[0]}–{v[2]}]"
    for g in sorted(groups,key=lambda g:(g['width'],g['mode']=='adaptive')):
        early=g['early']
        values.append([g['width'],g['mode'],f"{g['first']:.0f}",f"{g['task']:.0f}",f"{g['good']}/20",
                       f"{g['correct_min']:.2f}",ranged(early['log']),ranged(early['other_known']),ranged(early['windows'])])
    pairs=[[g['width'],g['token_matches'],g['wins'],g['over370'],f"{g['median_saved']:.1f}",f"{g['jitter_ms']:.1f}"]
           for g in groups if g['mode']=='adaptive']
    return ['## '+tr('E122 · Repeated Windows to Mac streaming review','E122 · Windows → Mac 流式审查的单／双会话复测'),'',
            tr('Each Windows answer was generated live once, then replayed locally with identical text and source timing. Each paired run uses fresh KV sessions. Correct throughput requires the upstream diagnosis and downstream summary to explain the boundary change.',
               'Windows 每份解释只实时生成一次，随后在 Mac 按同一正文与到达时序回放。每笔使用独立 KV 会话。正确吞吐要求 Windows 诊断和 Mac 摘要都说对相等边界的变化。'),'',
            table([tr('Sessions','并发'),tr('Policy','策略'),tr('First p95 ms','首 token p95 ms'),tr('Task p95 ms','整任务 p95 ms'),
                   tr('Both correct','两级均正确'),tr('Correct/min','正确/分钟'),tr('Early log KV','提前日志 KV'),
                   tr('Other known KV','其他已知 KV'),tr('New Windows KV','Windows 新增 KV')],values),'',
            tr('KV columns are medians [minimum–maximum] of Mac token evaluations confirmed before the Windows terminal. The raw tool stdout is separated from the template, receipt, patch and instructions.',
               'KV 列为 Windows 终帧前 Mac 已确认求值的 token 数，中位数 [最小–最大]。原测试标准输出与模板、回执、补丁及提问分列。'),'',
            tr('Each Windows explanation was 248 bytes. The next adaptive snapshot required 256 new bytes, so all 448 tokens evaluated before the terminal came from material already on the Mac.',
               '每份 Windows 解释都是 248 字节，下一次自适应快照需要 256 个新增字节。这次每笔终帧前算好的 448 个 token 全来自 Mac 已有的材料。'),'',
            table([tr('Sessions','并发'),tr('Matching output IDs','输出 token 一致对数'),tr('Stream faster','流式更快对数'),
                   tr('Saved ≥370 ms','节省 ≥370 ms 对数'),tr('Median paired saving ms','逐对节省中位数 ms'),
                   tr('Worst replay jitter ms','最大回放偏差 ms')],pairs),'',
            '![Paired Windows to Mac latency and throughput](figures/impact-pairs.png)','',
            tr('[Measurement and reproduction](METHODOLOGY.md#e122)','[验收口径、限制与复跑](METHODOLOGY.md#e122)'),'']


def impact_windows_report(data,tr):
    pair=data['pair']
    assert pair['adaptive']['ids']==pair['wait_all']['ids'] and pair['same_prompt']
    cases=[[n,c['planner']['plan']['suite'],c['exit'],f"{c['windows']['request_ms']:.0f}",
            c['windows']['tokens'],c['windows']['answer']] for n,c in data['cases'].items()]
    timing=[[mode,pair[mode]['before_done'],pair[mode]['reused'],f"{pair[mode]['first_ms']:.0f}",
             f"{pair[mode]['task_ms']:.0f}"] for mode in ('wait_all','adaptive')]
    return ['## '+tr('E121 · Live Flash planning, Mac execution and Windows diagnosis','E121 · Flash 在线规划、Mac 执行、Windows 27B 诊断'),'',
            tr('Two fresh gateway requests selected the deployed suites. The Mac ran 576 checks for each. The SSH-attached Windows model received the same full-log task as E120 with the same 96-token cap.',
               'Flash 经持钥网关在线规划两次。Mac 按计划各跑 576 项检查。Windows 27B 经 SSH 转发接收与 E120 相同的完整日志问题，输出同样限 96 token。'),'',
            table([tr('Case','用例'),tr('Suite','选中套件'),tr('Host exit','宿主退出码'),tr('Windows round trip (ms)','Windows 往返 ms'),
                   tr('Tokens','输出 token'),tr('Bonsai answer','Bonsai 原答复')],cases),'',
            tr('One separate Windows request saw the confirmed failure row and patch. While its diagnosis streamed back, the Mac model prefetched the prompt, including its existing log. A wait-all run then replayed those same deltas and offsets locally. The timer begins with the downstream review and excludes model startup, cloud planning and the sandbox suites.',
               '另对失败行和补丁发起一笔独立诊断。Windows 边生成，Mac 边预填充已有日志与返回正文。收齐组按同一份输出及时序在 Mac 回放。下表从审查开始计时，不含模型启动、云规划和沙箱执行。'),'',
            table([tr('Mac mode','Mac 策略'),tr('Confirmed before Windows end','Windows 终帧前求值'),
                   tr('KV reused','提交复用'),tr('First token (ms)','首 token ms'),tr('Completion (ms)','整段 ms')],timing),'',
            tr('Both local outputs matched token for token. Observations cover one pair. [Reproduction and scopes](METHODOLOGY.md#e121)',
               '两组本机输出逐 token 一致。此项为单对观测。[方法和边界](METHODOLOGY.md#e121)'),'']


def impact_long_report(data,tr):
    from impact_long_report import summarize
    groups=summarize(data)
    values=[]
    for g in groups:
        cond={'whole':tr('Full log','完整日志'),'excerpt':tr('+ assertion excerpt','附失败行'),
              'question':tr('Host question + patch','按状态提问＋补丁')}[g['condition']]
        values.append([cond,g['width'],g['policy'],f"{g['assertions']}/{g['n']}",f"{g['correct']}/{g['n']}",
             f"{g['early']:g} [{g['early_min']}–{g['early_max']}]", f"{g['reused']:g}", f"{g['first_ms']:.0f}",
             f"{g['task_ms']:.0f}",f"{g['assertions_min']:.2f}",f"{g['correct_min']:.2f}",f"{g['within_min']:.2f}"])
    cases=data['cases']
    records=[[name,c['tool']['exit'],f"{c['tool']['end_ns']/1e9:.3f}",
              c['live']['answer'],c['excerpt_reference']['answer'],c['question_reference']['answer'].replace('\n',' ')] for name,c in cases.items()]
    return ['## '+tr('E120 · Diagnosing sustained local test output','E120 · 持续输出测试的失败诊断'),'',
            tr('Reused the two E119 Flash plans. Each sandboxed suite tested 576 inputs and logged 24 batches without inserted delays. The inventory policy changed from >=12 to >12; at 12 the assertion expected ACCEPT and got REJECT. A validated host receipt determines the test status.',
               '沿用 E119 两份 Flash 计划。每套沙箱测试检查 576 个输入，每 24 项记录一次进度，日志间隔来自实际执行。库存阈值由大于等于 12 改为大于 12，恰好 12 时应接受却被拒绝。测试通过或失败取宿主的已确认回执。'),'',
            table([tr('Case','用例'),tr('Host exit','宿主退出码'),tr('Log duration (s)','日志时长（秒）'),
                   tr('Full-log answer','完整日志答复'),tr('Answer with excerpt','附失败行答复'),tr('Host question + patch','状态提问及补丁答复')],records),'',
            tr('The second condition retains the full stream and appends the observed failing rows after confirmation. The third condition adds the tested patch and asks a question tailored to the confirmed exit, with up to 96 output tokens. Correct throughput requires a correct diagnosis. Latency includes the original planning delay and model output; all formal arms replay the same two timed logs.',
               '第二组在完整日志后附上从已确认回执中提取的失败断言。第三组在提交时按已确认状态提问，失败时给出实际补丁，允许最多 96 个输出 token。正确吞吐要求模型给出对应诊断。延迟含原规划等待和本机生成。各组均回放同两份日志及其实际时间偏移。'),'',
            table([tr('Input','模型输入'),tr('Sessions','并发'),tr('Policy','策略'),tr('Assertion correct','断言正确'),tr('Full task','整题正确'),
                   tr('Early KV median [range]','提前 KV 中位数 [范围]'),tr('Reuse median','提交复用中位数'),
                   tr('First p95 ms','首 token p95 ms'),tr('Task p95 ms','整任务 p95 ms'),
                   tr('Assertions/min','断言正确/分钟'),tr('Full tasks/min','整题正确/分钟'),tr('Full tasks within 5 s/min','5 秒内整题正确/分钟')],values),'',
            tr('The question-and-patch arms identified the failing assertion but described the old comparison incorrectly and reached 96 output tokens. Full-task passes came from the successful suite. All 240 output sequences matched their corresponding references.',
               '按状态提问组准确指出了库存失败断言，但把旧比较符说错，并达到 96 token 上限。整题通过来自结账用例。240 笔最终输出 token 均与各自参考一致。'),'',
            '![Sustained test review](figures/impact-long.png)','',
            tr('Separate untimed local explanation, given the confirmed failure row and before/after patch (96-token cap):',
               '单独向本机模型提供宿主确认的失败行和修改前后代码，允许最多 96 个输出 token。以下是该笔原答复，未计入上表。'),'',
            '> '+data['untimed_explanation']['records'][0]['answer'].replace('\n',' '),'',
            tr('[Measurement, limits and reproduction](METHODOLOGY.md#e120)','[验收、限制与复跑](METHODOLOGY.md#e120)'),'']


def impact_review_report(data,tr):
    from impact_review_report import summarize
    groups=summarize(data)
    values=[[g['width'],g['policy'],f"{g['correct']}/{g['n']}",f"{g['first_ms']:.0f}",f"{g['task_ms']:.0f}",
             f"{g['local_ms']:.0f}",f"{g['within_min']:.1f}",f"{g['reused']:g}",g['extra']] for g in groups]
    return ['## '+tr('E119 · Cloud planning, local test execution and review','E119 · 云端规划、本地测试与审查'),'',
            tr('Flash selected both relevant suites in two calls (442 provider tokens). Each sandboxed suite ran 33 checks. The Mac reviewer answered PASS on both logs, including the inventory regression at exactly 12 units.',
               'Flash 两次规划均选对套件，合计 442 个供应商 token。本机每套执行 33 项检查。库存恰好为 12 的检查失败，Mac 审查器对两份日志都回答了 PASS。'),'',
            tr('20 timed replays per configuration, two unique tasks. Cloud delays and tool event offsets were replayed, with real local inference. The rate counts correct answers within 5 s per measured wall-clock minute.',
               '每组 20 笔定时回放，来自两个独立任务。复用已测云端等待和日志到达时序，逐笔执行本机推理。目标内吞吐按测量总墙钟计算，仅计 5 秒内答对的任务。'),'',
            table([tr('Sessions','会话'),tr('Policy','策略'),tr('Correct','整题通过'),tr('First p95 ms','首 token p95 ms'),
                   tr('Task p95 ms','整任务 p95 ms'),tr('Local phase p95 ms','扣规划等待 p95 ms'),
                   tr('Correct/min within 5 s','目标内正确/分钟'),tr('Median reused KV','复用 KV 中位数'),
                   tr('Max extra tokens','最多额外计算 token')],values),'',
            '![Cloud planning and local review](figures/impact-review.png)','',
            tr('[Method and reproduction](METHODOLOGY.md#e119)','[方法与复跑](METHODOLOGY.md#e119)'),'']


def bonsai_lengths_report(data,tr):
    from bonsai_length_report import summarize
    groups=summarize(data)
    assert [g['n'] for g in groups]==[20,20,20,19] and len(data['failures'])==1
    header=[tr('Bonsai tokens','Bonsai 输出 token'),tr('Pairs','对数'),tr('Mac prompt','Mac 提示'),
            tr('KV before end (median [range])','终帧前 KV 中位数 [范围]'),tr('KV reused','提交复用'),
            tr('First token p95 (ms)','首 token p95（ms）'),tr('Task p95 (ms)','整任务 p95（ms）'),
            tr('Task p95 saved (ms)','整任务 p95 节省（ms）'),tr('Pairs saving ≥1 s','逐对节省 ≥1 秒')]
    def latency(g,k):
        return f"{g['wait-all'][k]:.0f} → {g['stable'][k]:.0f}"
    values=[[f"{g['low']}–{g['high']}" if g['low']!=g['high'] else str(g['low']),g['n'],f"{g['prompt']:g}",
             f"{g['early_kv']:g} [{g['early_range'][0]}–{g['early_range'][1]}]",f"{g['reused']:g}",
             latency(g,'first_ms'),latency(g,'task_ms'),f"{g['task_saved']:.1f}",f"{g['over_second']}/{g['n']}"] for g in groups]
    return ['## '+tr('E118 · Cross-host review by output length','E118 · Windows → Mac 实时流水线的长度对照'),'',
            tr('Wait-all replay → live prefill. Each replay uses the exact source text, offsets and terminal time. The Mac prompt includes the review instructions; tokenizers differ across hosts.',
               '各延迟列为收齐回放 → 实时预填充。每对复用同一份源端正文、分块、发送偏移和终帧时间。Mac 提示包含审查模板，两端各用自己的分词器。'),'',
            tr('At 1,002 tokens one live request timed out during Mac sleep. Windows confirmed 70 frames; the Mac received 24. Timing covers the 19 confirmed pairs; the unconfirmed request was never resubmitted.',
               '1002 token 档有一笔在 Mac 休眠期间中断。Windows 确认 70 版，Mac 收到 24 版。时延统计覆盖 19 个确认对，中断的原操作保留 unknown。'),'',
            table(header,values),'','![Live review p95 and KV by actual length](figures/bonsai-lan-lengths.png)','',
            tr('[Paired data and reproduction](METHODOLOGY.md#e118)','[逐对数据、计时与复跑](METHODOLOGY.md#e118)'),'']


def bonsai_review_report(data,tr):
    rows=data['rows']
    measures=[]
    for mode in ('wait-all','stable'):
        group=[r for r in rows if r['mode']==mode and not r['warmup']]
        assert [r['pair'] for r in group]==list(range(1,21))
        measures.append([mode,*[f"{sorted(r[k] for r in group)[18]:.1f}" for k in ('first_ms','after_end_ms','task_ms')],
                         f"{sum(r['early']>0 for r in group)}/20"])
    for i in range(0,len(rows),2):
        live,replay=rows[i:i+2]
        assert live['ids']==replay['ids'] and all(live[k]==replay[k] for k in ('input_sha256','body_sha256','source_end_ms'))
    repeat = data['experiment']=='E117'
    title = tr('E117 · Windows to Mac live pipeline rerun','E117 · Windows 到 Mac 实时流水线复测') if repeat else tr('E108 · Live Bonsai to Mac review in the TUI','E108 · TUI 双机实时生成与审查')
    figure = 'bonsai-lan-repeat' if repeat else 'bonsai-live-review'
    summary = ['## '+title,'',
            tr('Bonsai generated the warehouse handover once per pair. The Windows worker replayed each confirmed body at the original source cadence. Mac used a two-thread CPU reviewer. One warmup pair was excluded.',
               '每对只请求 Bonsai 生成一次。Mac 实时审查后，Windows 按原节奏回放已确认的正文，Mac 收齐再算。审查模型使用两个 CPU 线程，排除一对预热。'),'',
            table([tr('Policy','策略'),tr('First token p95 (ms)','起点至首 token p95 (ms)'),
                   tr('End to first p95 (ms)','收齐至首 token p95 (ms)'),tr('Task p95 (ms)','整任务 p95 (ms)'),
                   tr('Early prefill','提前完成有效预填充')],measures),'',
            f'![Matched live and replay review latency](figures/{figure}.png)','']
    if repeat:
        assert data['views_verified']==43 and all(r['lease_failures']==0 for r in rows)
        pairs = [(live, replay) for live, replay in zip(rows[::2], rows[1::2]) if not live['warmup']]
        assert all(live['mode']=='stable' and replay['mode']=='wait-all' and live['pair']==replay['pair']
                   and replay['early']==replay['reused']==0 for live, replay in pairs)
        faster = sum(live['task_ms'] < replay['task_ms'] for live, replay in pairs)
        return summary+[tr(f'The live arm finished earlier in {faster} of 20 pairs. All review output token IDs matched within each pair.',
                           f'逐对比较，实时组有 {faster}/20 对更早完成，20 对的审查输出 token 均完全一致。'),'',
                        tr('[Paired results and scope](METHODOLOGY.md#e117)','[配对结果、复跑与边界](METHODOLOGY.md#e117)'),'']
    return summary+[tr('Mac had both twelve-cup statements at version 26 and the thirty-cup tally at version 62. The next submitted draft was version 69. The final 27-token review said 36 versus 30 even with a 256-token budget. On the older E107 body the extended review stopped at 61 tokens and compared crates per day instead of cups per crate.',
               '到第 26 版，Mac 已收到前两箱各装 12 个杯子；第 62 版收到“两箱 30 个”，第 69 版把包含这句的前缀交给引擎。最终回答在第 27 个 token 自然结束，误报 36 对 30。上限改为 256 后答复相同。E107 原文延长至 61 个 token 仍在讨论每天能处理多少箱。'),'',
            tr('[Versioned example and extended answers](../evidence/bonsai-live-review-20261129.json) · [Quality, timing and reproduction](METHODOLOGY.md#e108)',
               '[逐版正文和延长后的答复](../evidence/bonsai-live-review-20261129.json) · [内容判断、计时与复跑](METHODOLOGY.md#e108)'),'']


def lan_review_report(data,tr):
    rows = data['rows']
    assert len({(r['input_sha256'],tuple(r['ids']),r['body_sha256']) for r in rows}) == 1
    assert all(r['lease_failures'] == 0 and r['renewal_ms'] for r in rows)
    values = []
    for mode in ('wait-all','stable'):
        group = [r for r in rows if not r['warmup'] and r['mode'] == mode]
        assert sorted(r['pair'] for r in group) == list(range(1,21))
        assert all(r['early'] > 0 if mode == 'stable' else r['early'] == 0 for r in group)
        values.append([mode, *[f"{sorted(r[k] for r in group)[18]:.1f}" for k in ('first_ms','after_end_ms','task_ms')],
                       str(sum(len(r['renewal_ms']) for r in group))])
    return ['## '+tr('E107 · Two-host stable-prefix replay','E107 · 双机稳定前缀正文回放'),'',
            tr('Windows replays one warehouse handover. A ready Mac CPU model reviews it on two direct mTLS connections, one for text and one for control. Each arm has 20 measured runs.',
               'Windows 回放同一份仓库交接正文，Mac 常驻 CPU 模型审查。正文与控制各走一条直连 mTLS，每组 20 笔正式任务。'),'',
            table([tr('Policy','策略'),tr('First token p95 (ms)','起点至首 token p95 (ms)'),
                   tr('End to first p95 (ms)','收齐至首 token p95 (ms)'),tr('Task p95 (ms)','整任务 p95 (ms)'),
                   tr('Renewals during body','正文期间成功续租')],values),'',
            '![Two-host replay latency](figures/lan-review.png)','',
            tr('The input digest and every output token matched. The 32-token review missed the 24-versus-30 cup discrepancy in both arms. The private journals retain per-version views. Original-ID queries after two injected disconnects recovered source status; neither started a second delivery or final inference.',
               '两组最终输入摘要和全部输出 token 一致。两组的 32-token 审查都漏掉了两箱应有 24 个杯子、清点却报 30 个的矛盾。双端逐版原文保存在私有验收目录。两种断线均按原 ID 查源端回执，未重新传正文或提交推理。'),'',
            tr('[Samples and faults](../evidence/lan-review-20261129.json) · [Method](METHODOLOGY.md#e107)',
               '[逐次数据及故障结果](../evidence/lan-review-20261129.json) · [复跑与复盘](METHODOLOGY.md#e107)'),'']


def resident_report(data,tr):
    def stats(values):
        assert len(values)==20
        return statistics.median(values),sorted(values)[18]
    rows=data['rows']
    assert len(rows)==63 and len({(r['mode'],r['pair']) for r in rows})==63
    labels={'reuse':tr('SSH, per-request process','复用 SSH，逐笔启动'),
            'tunnel':tr('Tunnel, resident','SSH 隧道，常驻'),
            'direct':tr('Direct mTLS, resident','直连 mTLS，常驻')}
    main=[]
    for mode,name in labels.items():
        arm=[r for r in rows if r['mode']==mode and not r['warmup']]
        med,p95=stats([r['task_ms']/1000 for r in arm])
        sync,tail=stats([r['sync_ms'] for r in arm])
        main.append([name,f'{med:.3f}',f'{p95:.3f}',f'{sync:.1f}',f'{tail:.1f}'])
    pressure=[]
    for mode in ('tunnel','direct'):
        for busy in (False,True):
            sample=[r for r in data['load']['rows'] if r['mode']==mode and r['busy']==busy]
            _,receipt=stats([r['receipt_ms'] for r in sample])
            _,renew=stats([r['renewal_ms'] for r in sample])
            assert all(r['body_bytes']>0 for r in sample) if busy else all(r['body_bytes']==0 for r in sample)
            pressure.append([labels[mode],tr('text stream','传正文') if busy else tr('idle','空载'),
                             f'{receipt:.1f}',f'{renew:.1f}'])
    return ['## '+tr('E106 · Resident Windows checkpoint worker','E106 · Windows 常驻检查点 worker'),'',
            tr('Same Windows deployment and ready Mac TUI; only checkpoint sync changes. Each arm has 20 measured tasks.',
               '三组共用 Windows 汇总部署与模型。每组 20 笔正式任务，只改变检查点同步。'),'',
            table([tr('Path','路径'),tr('Median (s)','整任务中位数（秒）'),'p95 (s)',
                   tr('Sync median (ms)','同步中位数（毫秒）'),tr('Sync p95 (ms)','同步 p95（毫秒）')],main),'',
            '![Ready task and checkpoint p95](figures/resident-checkpoint.png)','',
            tr('Warm control connection, 20 receipt/renewal pairs per cell. Text uses a separate mTLS socket on the same route.',
               '热控制连接上每格 20 轮查账和续租，同路径另一条 mTLS 连接并行传送合成正文。'),'',
            table([tr('Path','路径'),tr('Load','负载'),tr('Receipt p95 (ms)','查账 p95（毫秒）'),
                   tr('Renewal p95 (ms)','续租 p95（毫秒）')],pressure),'',
            tr('[Samples](../evidence/resident-checkpoint-20261129.json) · [Fault acceptance](../validation/resident-checkpoint-20261129.json) · [Method](METHODOLOGY.md#e106)',
               '[逐笔数据](../evidence/resident-checkpoint-20261129.json) · [故障验收](../validation/resident-checkpoint-20261129.json) · [复跑口径](METHODOLOGY.md#e106)'),'']


def checkpoint_transport_report(data,previous,tr):
    rows=data['rows']
    clean=[r for r in rows if r['kind']=='timing' and not r['warmup']]
    labels={'off':tr('Standby off','关闭备用'),'on':tr('Standby, new SSH','备用，独立 SSH'),
            'reuse':tr('Standby, reused SSH','备用，复用 SSH')}
    tasks=[]
    p95={}
    for mode,label in labels.items():
        values=sorted(r['task_ms']/1000 for r in clean if r['mode']==mode)
        assert len(values)==20
        p95[mode]=values[18]
        tasks.append([label,f'{statistics.median(values):.3f}',f'{values[18]:.3f}'])
    probes=[r for r in rows if r['kind']=='diagnostic' and not r['warmup']]
    phases=[
        (tr('SSH launch to authentication / mux hello','SSH 启动至认证／复用握手'),('ssh_ready',)),
        (tr('SSH channel and remote worker startup','SSH 通道和 Windows worker 启动'),('worker_startup',)),
        (tr('Request transit (est.)','请求传送（估计）'),('outbound_est',)),
        (tr('Witness, parsing and validation','见证写入、解析与校验'),('witness','validate')),
        (tr('Checkpoint ledger (including commit and close)','检查点落账（含提交和关闭）'),('db_open','db_update','commit_close')),
        (tr('Commit and close, within preceding row','其中提交和关闭'),('commit_close',)),
        (tr('Prepare acknowledgement','回执准备'),('ack_prepare',)),
        (tr('Receipt to Mac (est.)','回执到达 Mac（估计）'),('return_est',)),
        (tr('Receipt to SSH exit','收到回执至 SSH 退出'),('exit',))]
    phases.append((tr('Full sync excluding calibration','整趟同步（扣除探针校时）'),
                   tuple(k for k in probes[0]['segments_ns'] if k!='calibration')))
    breakdown=[]
    for label,keys in phases:
        times=[]
        for mode in ('on','reuse'):
            v=[sum(r['segments_ns'][k] for k in keys)/1e6 for r in probes if r['mode']==mode]
            assert len(v)==4
            times.append(f'{statistics.median(v):.3f}')
        breakdown.append([label,*times])
    bound=max(r['clock_error_ns'] for r in probes)/1e6
    prior={m:sorted(r['task_ms']/1000 for r in previous['rows'] if r['mode']==m and r['phase']=='evaluation')[18]
           for m in ('on','off')}
    old_gap=prior['on']-prior['off']
    new_gap=p95['on']-p95['off']
    change=p95['reuse']-p95['on']
    return ['## '+tr('E105 · Checkpoint transport','E105 · 检查点连接与回执'), '',
        tr('One task sent from an active Mac window to Windows Bonsai 27B, with local Mac analysis. Each arm has 20 interleaved evaluation tasks. Only the checkpoint sync reuses the existing model SSH master.',
           '从已就绪的 Mac 窗口发题，Windows Bonsai 27B 选工具，Mac 分析，再由 Windows 汇总。每组 20 笔正式任务交错运行，复用组只把检查点同步迁到该窗口已有的模型 SSH 主连接。'),'',
        table([tr('Path','路径'),tr('Median (s)','整任务中位数（秒）'),'p95 (s)'],tasks),'',
        tr(f'E104 standby overhead was {old_gap:+.3f} s at p95. In this run, standby with a new SSH connection was {new_gap:+.3f} s versus off. Reusing only the checkpoint connection changed p95 by {change:+.3f} s versus new SSH.',
           f'E104 的备用开关 p95 差为 {old_gap:+.3f} 秒。本轮独立 SSH 的备用组相对关闭组为 {new_gap:+.3f} 秒，仅复用检查点连接后相对独立 SSH 为 {change:+.3f} 秒。'),'',
        '![End-to-end latency and sync phases](figures/checkpoint-transport.png)','',
        tr('Separate diagnostic tasks, four per transport. Values below are stage medians in ms.',
           '分段探针另跑，每种路径 4 笔正式诊断，表内为各阶段中位数，单位为毫秒。'),'',
        table([tr('Phase','阶段'),tr('New SSH','独立 SSH'),tr('Reuse','复用')],breakdown),'',
        tr('SSH reuse removed most of the per-request authentication wait. Starting the remote command and getting its ready marker remained the largest measured segment. These probes do not separate Windows process creation from channel and Python startup.',
           '复用省掉了大部分逐次认证等待。两条路径上最大的分段都是从连接就绪到远端 worker 发回就绪标记；该段包含 SSH 会话通道、Windows 命令和 Python 启动，内部占比仍待测。'),'',

        tr(f'Maximum one-way clock uncertainty was ±{bound:.3f} ms across evaluated probes. The final row is calculated per sync before taking the median.',
           f'正式诊断中单向时间估计的最大校时误差为 ±{bound:.3f} 毫秒。最后一行先逐笔求和，再取中位数。'),'',
        tr('[Raw evidence](../evidence/checkpoint-transport-20261128.json) · [Faults](../validation/checkpoint-transport-20261128.json) · [Method](METHODOLOGY.md#e105)',
           '[原始数据](../evidence/checkpoint-transport-20261128.json) · [双机故障验收](../validation/checkpoint-transport-20261128.json) · [复跑方法](METHODOLOGY.md#e105)'),'']


def lease_report(data,tr):
    modes=('off','on')
    rows=data['rows']
    assert len({(r['mode'],r['pair']) for r in rows})==42
    for mode in modes:
        assert sorted(r['pair'] for r in rows if r['mode']==mode)==list(range(21))
    assert all(r['phase']==('warmup' if r['pair']==0 else 'evaluation') for r in rows)
    assert sum(r['heartbeats'] for r in rows if r['phase']=='evaluation')==0
    body=[]
    for mode in modes:
        values=sorted(r['task_ms'] for r in rows if r['mode']==mode and r['phase']=='evaluation')
        assert len(values)==20 and values[0]>0
        body.append([mode,20,f'{statistics.median(values)/1000:.3f}',f'{values[18]/1000:.3f}'])
    return ['## '+tr('E104 · Windows standby lease','E104 · Windows 单笔汇总租约'),'',
        tr('Ready Mac TUI to confirmed final receipt. Standby on includes checkpoint sync and a live Windows candidate. One warm-up per arm is excluded.',
           '从已就绪的 Mac 窗口提交原话，到显示最终确认回执。开启组含检查点同步和一个运行中的 Windows 备用进程，每组排除一次预热。'),'',
        table([tr('Standby','备用'),tr('Tasks','任务'),tr('Median (s)','中位数（秒）'),'p95 (s)'],body),'',
        '![Whole task latency](figures/summary-lease.png)','',
        tr('The Windows witness recorded zero periodic heartbeats in the 20 normal standby runs. The delay includes checkpoint synchronization and standby observation. The fault run separately exercised renewal and expiry.',
           '开启备用的 20 笔正常任务中，Windows 见证记录到 0 次周期心跳。整任务差值包含检查点同步和备用观察开销。续租与到期由独立故障用例验证。'),'',

        tr('[Timings and limits](../evidence/summary-lease-20261128.json) · [Fault acceptance](../validation/bonsai-summary-lease-20261128.json) · [Method](METHODOLOGY.md#e104)',
           '[逐笔耗时与限制](../evidence/summary-lease-20261128.json) · [故障验收](../validation/bonsai-summary-lease-20261128.json) · [复跑方法](METHODOLOGY.md#e104)'),'']


def affinity_loop_report(data,tr):
    stats=data['summary']
    labels={'shared':tr('Same evidence','两人看相同证据'),'masked':tr('Partial, then shared','首轮分看，再共享')}
    body=[]
    for arm,s in stats.items():
        n=s['novelty']
        body.append([labels[arm],f"{s['first']['parent_correct']}/10",f"{s['final']['parent_correct']}/10",
                     s['first']['confirmed_facts'],s['final']['confirmed_facts'],n['first_unique'],n['never_in_other'],
                     f"{s['output_per_case']:.1f}"])
    return ['## '+tr('E103 · Anonymous sessions and open forecasts','E103 · 匿名会话续接与开放预测'),'',
            tr('Two Flash agents quoted the previous message or returned an empty parent for a new task. They predicted future events freely, exchanged their drafts and revised before unblinding. Cases held back three outcomes each. No menu of predictions or session IDs appeared in the requests.',
               '两个 Flash Agent 通过引用历史原话判断续接，另开任务用空引用。每人自由预测两项后续事件。交换首答与可公开线索后修订，锁定两组回答再揭盲。每题预留三项事实，发给模型的消息没有会话标识或预测选项。'),'',
            table([tr('Policy','策略'),tr('Initial origin','首轮归属'),tr('Final origin','最终归属'),tr('Initial facts / 30','首轮命中事实 / 30'),
                   tr('Final facts / 30','修订命中事实 / 30'),tr('Initially exclusive','首轮独有'),tr('Other never named','对方两轮均未提'),tr('Output tokens / case','平均输出 token/题')],body),'',
            '![Session attribution and unique held-out event coverage](figures/affinity-loop.png)','',
            tr('The primary blind reviewer credited the masked pair alone with forecasting receipt of 96 labels. Both arms calculated an order of 96. A second blind Flash reviewer treated the order as forecasting the delivery too. The masked pair also predicted the away-goal tiebreaker first; the shared pair caught up in revision. Neither exclusive event survived both reviewers as a persistent masked-only finding.',
               '主盲评把“到货九十六枚标签”记为遮蔽组两轮独有；两组都算出订货九十六枚。第二盲评将订货也算作预见到货，这项独有随之消失。遮蔽组还先说出了同分以客场进球定序，全共享组在修订时补上。两次盲评未共同确认同一项贯穿两轮的遮蔽组独有事实。'),'',
            tr('Five true continuations and five new tasks. One pair had identical visible inputs but opposite origins; a text-only rule cannot separate both reliably. The primary audit scored all 118 distinct phrasings. The independent judge returned 15 missing labels in one malformed case and 36 blanks elsewhere; its sensitivity analysis is incomplete.',
               '五题续接、五题新开。其中一对可见文字相同、真实来源相反，单靠正文无法稳定分开。主盲评覆盖 118 个去重表述；复评分的一题返回数量错误，整题 15 条弃评，另有 36 个空标签，复评只作敏感性检查。'),'',
            tr('[Paired results](data/affinity-loop.csv) · [Forecasts, held-out records and both audits](../evidence/affinity-loop-20261127.json) · [Reproduction](METHODOLOGY.md#e103)',
               '[逐题对照](data/affinity-loop.csv) · [预测原文、后续记录和两份评分](../evidence/affinity-loop-20261127.json) · [复跑方法](METHODOLOGY.md#e103)'),'']


def shared_evidence_report(data,tr):
    groups=data['summary']
    labels={'solo':tr('Solo, all evidence','单人全证据'),'shared':tr('Pair, all evidence','双人全证据'),
            'masked':tr('Pair, masked then shared','双人先遮后共享'),'reveal_only':tr('Reveal without peer note','仅揭开证据')}
    rows=[]
    for arm,label_text in labels.items():
        g=groups[arm]
        ratios=['—','—'] if arm=='solo' else [f"{g['repaired']}/{g['both_wrong']}",f"{g['spoiled']}/{g['had_right']}"]
        rows.append([label_text,f"{g['passed']}/{g['n']}",*ratios,f"{g['output_mean']:.1f}",f"{g['p95_s']:.2f}"])
    return ['## '+tr('E102 · Cloud agents with shared or masked evidence','E102 · 云端多 Agent 共享与遮蔽证据'),'',
            tr('Eight paired synthetic selection and diagnosis tasks on DeepSeek Flash. Each policy had a total output cap of 512 tokens per task. Two analysts submitted simultaneous independent drafts, then reviewed the full evidence. The final speaker was selected before seeing any outputs.',
               'DeepSeek Flash 做八道可验算的仓位选择和故障诊断题。每种策略每题总输出上限 512 token。双人同时提交初判，第二轮各自核对全量资料，最终代表预先轮换。'),'',
            table([tr('Policy','策略'),tr('Strict pass','严格答对'),tr('Repaired / both initially wrong','改对 / 首轮两人都错'),
                   tr('Failed / either initially right','定稿失败 / 首轮有人答对'),tr('Output tokens/task','平均输出 token/题'),
                   tr('Task p95 (s)','整题 p95 秒')],rows),'',
            '![Per-task outcomes and truncated replies](figures/shared-evidence.png)','',
            tr('Masked sharing and evidence-only reveal used the same first-round drafts. One ledger case changed from failure to success with peer notes; one diagnosis case changed from success to a truncated reply. Two masked final-speaker replies reached the token cap; one already contained the right choice. Ignoring the incomplete JSON raises that arm to 6/8. Each p95 is the maximum of eight observations. Ground truth grades the option; the brief notes have no independent quality score.',
               '遮蔽组和仅揭证据组使用同一对初判。加入同伴意见后，一道仓位题由错变对，一道诊断题由对变成截断。遮蔽组有两份代表定稿达到长度上限，其中一份已经写对选项；只读可见选项则为 6/8。每档 p95 是八次中的最大值。评分核对选项，简短依据的质量未单独打分。'),'',
            tr('[Per-task results](data/shared-evidence.csv) · [Archived measurements](../evidence/shared-evidence-20261127.json) · [Method](METHODOLOGY.md#e102)',
               '[逐题结果](data/shared-evidence.csv) · [实测记录](../evidence/shared-evidence-20261127.json) · [复跑口径](METHODOLOGY.md#e102)'),'']


def bonsai_switch_report(data,tr):
    choice=data['selected_slots']
    rows=[[c['slots'],str(c['zero_cache_returns'])+'/'+str(c['n']),f"{c['mean_computed']:.1f}",f"{c['mean_old']:.1f}",f"{c['p95_ms']:.0f}",
           *[f'{c[k]/2**30:.3f}' for k in ('ws_bytes','shared_bytes','dedicated_bytes')]] for c in data['cells']]
    occupancy='/'.join(str(c['max_host_slots_used']) for c in data['cells'])
    zero,_,eight=data['cells']
    cost=zero['mean_old']-eight['mean_old']
    saved=(eight['ws_bytes']-zero['ws_bytes'])/2**30
    return ['## '+tr('E101 · Bonsai long-session switching','E101 · Bonsai 长会话切换'),'',
            tr('Four conversations shared one long system prompt. Each kept its own private ledger and growing history. Each slot count had two fresh starts and 40 returns.',
               '四个会话共用长系统提示，各自保留私有账册和逐轮追加的对话。每档独立启动两次，共测 40 次切回。'),'',
            table([tr('Host slots','主机槽'),tr('No cache / returns','完整重算 / 切回'),tr('Prefill / return','每次预填充 token'),
                   tr('Extra vs contiguous','比连续续聊多算 token'),tr('TTFT p95 (ms)','首 token p95 毫秒'),
                   tr('WS (GiB)','工作集 GiB'),tr('Shared GPU (GiB)','共享 GPU GiB'),tr('Dedicated GPU (GiB)','专用显存 GiB')],rows),'',
            '![Switch latency, extra prefill and working set](figures/bonsai-switch.png)','',
            tr(f'The selection rule chose {choice} host slots at zero host KV. TTFT runs from the Windows loopback HTTP request to the first nonempty SSE content. Extra prefill is the paired difference for identical requests. Memory is sampled after the switches and before the contiguous controls. The working set and shared GPU counters can overlap.',
               f'按预先登记的口径，零 host KV 时选 {choice} 槽。延迟从 Windows 回环发出请求计至首个非空 SSE 正文。额外重算取完全相同请求与连续续聊的预填充差值。内存取切换完成、连续对照开始前的两次进程读数均值。工作集与共享 GPU 内存可能重叠。'),'',
            tr(f'For 0/4/8 configured slots, peak host slot occupancy at the sampled return boundaries was {occupancy}. Moving from eight slots to zero added {cost:.1f} computed tokens per return on average and freed {saved:.3f} GiB of working set.',
               f'配置 0/4/8 槽时，逐次切回结束后观测到的主机槽位占用最大值分别为 {occupancy}。从 8 槽降到 0 槽，每次切回平均多算 {cost:.1f} 个 token，工作集减少 {saved:.3f} GiB。'),'',
            tr('[Per-return pairs](data/bonsai-switch-returns.csv) · [Process peaks and individual requests](../evidence/bonsai-switch-20261126.json) · [Reproduction](METHODOLOGY.md#e101)',
               '[逐次切回对照](data/bonsai-switch-returns.csv) · [进程峰值与逐请求记录](../evidence/bonsai-switch-20261126.json) · [复跑方法](METHODOLOGY.md#e101)'),'']


def bonsai_host_states_report(data,tr):
    def avg(slots,key):
        return statistics.mean(r[key] for r in data['rows'] if r['slots']==slots)/2**30
    table_rows=[]
    for slots in (8,4,0):
        r=next(r for r in data['rows'] if r['slots']==slots)
        size=r['pinned_state_log_size'] or tr('No pin line','无锁页分配行')
        table_rows.append([slots,size,*[f'{avg(slots,k):.3f}' for k in ('peak_ws_bytes','after_ws_bytes','shared_bytes','dedicated_bytes')]])
    a=data['weight_inspection']
    scanned=sum(a['scanned_by_type_bytes'].values())/2**20
    images=a['resident_by_type_bytes'].get('image',0)/2**20
    skipped=sum(a['resident_by_type_bytes'].get(k,0) for k in ('private','mapped'))/2**20-scanned
    hits=len(a['matched_tensor_ids'])
    views=a['workflow']['after']['weight_file_views']
    ws=avg(8,'peak_ws_bytes')-avg(0,'peak_ws_bytes')
    end_ws=avg(8,'after_ws_bytes')-avg(0,'after_ws_bytes')
    shared=avg(8,'shared_bytes')-avg(0,'shared_bytes')
    load_peaks=sum(r['first_sample_at_peak'] is not None and r['first_sample_at_peak'][1]=='load' for r in data['rows'] if r['slots']==0)
    return ['## '+tr('E100 · Bonsai host checkpoint slots','E100 · Bonsai 主机检查点槽位'),'',
            tr('With host KV fixed at zero, only the host checkpoint count changed. All six fresh engines completed the E98 edit, window switch and test, with one write and one test each. Rows average two launches. GPU columns are process counters after the test.',
               'host KV 固定为零，只改主机检查点数。六次独立启动均跑通 E98 的改文件、切窗和续轮测试，每次只写一次、测试一次。每档为两次启动均值，GPU 两列取测试后的进程读数。'),'',
            table([tr('Host slots','主机槽位'),tr('Pinned state pool (engine log)','锁页状态池（引擎日志）'),tr('Peak WS (GiB)','工作集峰值 GiB'),tr('Final WS (GiB)','测试后工作集 GiB'),tr('Shared GPU (GiB)','共享 GPU GiB'),tr('Dedicated GPU (GiB)','专用显存 GiB')],table_rows),'',
            tr(f'From eight slots to zero, the post-test working set fell by {end_ws:.3f} GiB and process shared GPU usage by {shared:.3f} GiB. These counters may overlap. The lifetime working-set peak dropped by {ws:.3f} GiB. In {load_peaks}/2 zero-slot runs it was already reached during loading. The device checkpoint and active inference state remained enabled.',
               f'从 8 槽降到 0 槽，测试后工作集减少 {end_ws:.3f} GiB，进程共享 GPU 内存减少 {shared:.3f} GiB，两项可能覆盖相同主存页。工作集全程峰值减少 {ws:.3f} GiB，零槽有 {load_peaks}/2 次在加载时就已达到峰值。设备侧检查点和正在推理的状态仍然启用。'),'',
            '![Host checkpoint slots and residual working set](figures/bonsai-host-states.png)','',
            tr(f'In a separate zero-slot run after the two turns, the model had {views} named weight-file views. The observer compared {scanned:,.1f} MiB of readable resident private/mapped memory with distinctive {a["marker_bytes"]}-byte segments from {a["sampled_tensors"]} of {a["tensors"]} tensor objects. Matches covered {hits} sampled objects. Transformed data, other offsets, inaccessible pages, system file cache and the bytes of GPU allocations remain outside this comparison.',
               f'另起一个零槽进程，完成两轮后观察到 {views} 个指向权重文件的映射。对工作集中可读的私有页与映射页共 {scanned:,.1f} MiB 做逐字节查找，在 {a["tensors"]} 个张量对象里选出 {a["sampled_tensors"]} 个有可区分的 {a["marker_bytes"]} 字节片段，命中 {hits} 个对象的片段。转换后的权重、未抽取的位置、未读页、系统文件缓存和 GPU 分配的具体内容仍待核实。'),'',
            tr(f'The snapshot also contained {images:.1f} MiB of executable images and libraries. A further {skipped:.1f} MiB of private/mapped pages fell outside the readable scan. [Each run and its receipts](../evidence/bonsai-host-states-20261126.json) · [Reproduction and scope](METHODOLOGY.md#e100).',
               f'同一快照中，程序和动态库映像占 {images:.1f} MiB，另外 {skipped:.1f} MiB 的私有页或映射页处于比对范围以外。[逐次计数与回执](../evidence/bonsai-host-states-20261126.json) · [复跑方法与比对范围](METHODOLOGY.md#e100)。'),'']


def bonsai_host_kv_report(data,tr):
    rows=data['rows']
    gib=2**30
    def avg(budget,key):
        return statistics.mean(r[key] for r in rows if r['host_kv_mib']==budget)/gib
    shared=avg(1024,'after_shared_bytes')-avg(0,'after_shared_bytes')
    ws=avg(1024,'peak_ws_bytes')-avg(0,'peak_ws_bytes')
    gap=max(r['wddm_max_observation_gap_us'] for r in rows)/1000
    nvml=max(r['nvml_max_observation_gap_us'] for r in rows)/1000
    old_interval=min(r['wddm_samples_in_e98_gap'] for r in rows)
    peaks=[r['wddm_peak_bytes']/gib for r in rows]
    reference=next(r for r in rows if r['host_kv_mib']==1024)
    ref_low=reference['wddm_min_bytes_in_e98_gap']/gib
    ref_high=reference['wddm_max_bytes_in_e98_gap']/gib
    answers=[flag for w in data['workflows'] for flag in w['e98_answers_and_function_calls_equal']]
    state=rows[0]['engine_host_state']
    return ['## '+tr('E99 · Bonsai host KV budget','E99 · Bonsai 的 host KV 预算'), '',
            tr(f'Six fresh engines ran the same two E98 tool turns, first in ascending and then descending budget order. Each wrote once and tested once. {sum(answers)}/{len(answers)} model responses also matched E98 exactly on answer text and function calls. Results below are means of the two launches at each setting.',
               f'六次独立启动均完成 E98 的两轮任务，每次写一次、测试一次。逐条比对模型回包，正文和函数调用与 E98 完全一致的有 {sum(answers)}/{len(answers)} 条。预算先递增再递减，表中每档为两次启动的均值。'), '',
            table([tr('Budget (MiB)','预算（MiB）'),tr('Peak working set','工作集峰值'),tr('Working set after test','测试后工作集'),
                   tr('WDDM shared after test','测试后共享 GPU 内存'),tr('WDDM dedicated after test','测试后专用显存')],
                  [[b,*[f'{avg(b,k):.3f} GiB' for k in ('peak_ws_bytes','after_ws_bytes','after_shared_bytes','after_dedicated_bytes')]]
                   for b in (0,512,1024)]),'',
            tr(f'The 1024-minus-0 MiB change was {ws:.3f} GiB in peak working set and {shared:.3f} GiB in WDDM shared usage. NInfer reported a separate {state} pinned state pool even with 0 B of host KV. Working set and WDDM shared usage can count the same pages; these deltas cannot be added. The byte contents of the remaining allocations were not inspected.',
               f'从 0 调到 1024 MiB，进程工作集峰值增加 {ws:.3f} GiB，WDDM 共享 GPU 内存增加 {shared:.3f} GiB。即使 host KV 为 0 B，引擎日志仍报告独立的 {state} 锁页状态池。工作集和共享 GPU 内存可能计入同一批页，两项差值不能相加。剩余分配的逐页内容未核实。'),'',
            tr(f'The sampled whole-card WDDM dedicated peaks during loading ranged from {min(peaks):.3f} to {max(peaks):.3f} GiB. In the first 1024 MiB run (right-hand chart), readings inside the shaded E98 elapsed-time interval ranged from {ref_low:.3f} to {ref_high:.3f} GiB.',
               f'加载期间，六次采到的整卡 WDDM 专用显存峰值为 {min(peaks):.3f}–{max(peaks):.3f} GiB。右图为第一次 1024 MiB 加载，同 E98 空档对齐的阴影区间内，读数为 {ref_low:.3f}–{ref_high:.3f} GiB。'),'',
            '![Host KV budget and independent GPU load trace](figures/bonsai-host-kv.png)','',
            tr(f'Across all loads, the longest conservative measurement gaps were {gap:.1f} ms (WDDM) and {nvml:.1f} ms (NVML). Each run has at least {old_interval} WDDM readings at the elapsed times missing from E98. [Raw samples and allocation logs](../evidence/bonsai-host-kv-20261126.json) · [Paired deltas](data/bonsai-host-kv-deltas.csv) · [Reproduction](METHODOLOGY.md#e99).',
               f'六次加载中，按驱动调用起止计算的最大观测间隔为 WDDM {gap:.1f} ms、NVML {nvml:.1f} ms。按启动后时间对齐，E98 缺失的 5.83 秒区间在每次新运行中都有至少 {old_interval} 个 WDDM 读数。[原始样本与分配记录](../evidence/bonsai-host-kv-20261126.json) · [逐组差值](data/bonsai-host-kv-deltas.csv) · [复跑](METHODOLOGY.md#e99)。'),'']


def report(e, catalog, zh=False):
    def tr(en, cn): return cn if zh else en
    def stat(eid, key, **f): return stats(e, eid, key, **f)
    def cell(eid, key, scale=1, precision=1, **f): return fmt(stat(eid, key, **f), scale, precision)
    def kresult(batch,base,mode,key):
        return next(r[key] for r in e['E20']['prediction_summary'] if r['batch_tokens']==batch and r['base']==base and r['mode']==mode)
    total=sum(c['raw_records'] for c in catalog);raw_files=sum(bool(c['raw_records']) for c in catalog)
    mpi = e['E71']
    capacity = mpi['capacity']
    lines = ['# '+tr('cxf × llama.cpp — benchmark results', 'cxf × llama.cpp — 测试成果汇总'), '',
        tr('[中文](README.zh-CN.md) · [Adaptation inventory](../adaptation-status.md) · [Methodology](METHODOLOGY.md) · [All metrics](data/metrics.csv) · [Raw records](data/raw-records.jsonl) · [Acceptance matrix](data/validation.csv)',
           '[English](README.md) · [当前适配](../adaptation-status.md) · [测试方法](METHODOLOGY.md) · [全部指标](data/metrics.csv) · [原始记录](data/raw-records.jsonl) · [验收矩阵](data/validation.csv)'), '',
        tr('E71 — Local MPI with one controller, one Native inference rank and one read-only tool rank.',
           'E71 单机 MPI，由一个控制 rank、一个 Native 推理 rank 和一个只读工具 rank 组成。'),
        tr(f'At p95 ≤ 2 s and peak inference RSS ≤ 2 GiB, the largest accepted bursts in the tested grid were {capacity["cold"]} cold, {capacity["reuse"]} resident and {capacity["shared"]} shared-prefix tasks.',
           f'完整任务 p95 ≤ 2 秒、推理 rank 峰值 RSS ≤ 2 GiB 时，实测最大合格批次为冷会话 {capacity["cold"]}、原会话复用 {capacity["reuse"]}、共享前缀 {capacity["shared"]}。'),
        '', '![E71 local MPI p95 and capacity gate](figures/mpi-local-capacity.png)', '',
        tr('The [capacity table](data/mpi-local-capacity.csv) includes every tested load and failed gate. [Contract](../design/distributed-control-v1.md) and [raw evidence](../evidence/mpi-local-capacity-20261124.json).',
           '[容量表](data/mpi-local-capacity.csv)保留全部并发档和失败项。[契约](../design/distributed-control-v1.md)及[原始证据](../evidence/mpi-local-capacity-20261124.json)。'), '',
        tr('Single-host ULFM passed 12 regular and four sanitizer cases. The survivors resumed confirmed histories and withheld unknown tool operations. Inference loss rebuilt two distinct sessions with exact canonical and greedy tokens. [Fault acceptance](../validation/mpi-ulfm-20261124.json).',
           '单机 ULFM 通过 12 次普通及 4 次 sanitizer 故障运行。存活 rank 从已确认历史续跑，未知工具操作暂停。推理掉线后重建的两个会话与掉线前的规范和 greedy token 一致。[故障验收](../validation/mpi-ulfm-20261124.json)。'), '',
        tr('A macOS controller completed 11 functional cases against a local Linux arm64 file worker. Native Qwen3 used a real remote read receipt. Linux x86-64 passed the packaged build and read probe. [Worker acceptance](../validation/linux-worker-rpc-20261124.json).',
           'macOS 控制器到本机 Linux arm64 文件 worker 通过 11 项功能验收，Native Qwen3 使用实际远端读取回执。Linux x86-64 通过源码包构建与读取探针。[Worker 验收](../validation/linux-worker-rpc-20261124.json)。'), '',
        tr('The inference gateway held one provider credential for two keyless controllers. The hosted Linux mock received two authorized requests and zero from a same-CA but unapproved certificate. DeepSeek Flash smoke results are recorded per platform. [Gateway setup](../inference-gateway.md) and [acceptance](../validation/inference-gateway-20261124.json).',
           '持钥网关为两台无供应商 key 的控制器转发请求。托管 Linux 模拟上游收到两条授权请求，同 CA 未授权证书的上游计数为零。DeepSeek Flash 冒烟结果按平台记录。[网关部署](../inference-gateway.md)及[验收](../validation/inference-gateway-20261124.json)。'), '',
        tr('The one-command launcher passed on Windows 10 with WSL2. WSL2 then joined the Tailnet independently and reached the Linux mock gateway using end-to-end mTLS, with the earlier SSH relay closed. The node identity survived a restart. [Direct acceptance](../validation/wsl2-tailnet-direct-20261124.json) and [earlier relay acceptance](../validation/wsl2-inference-gateway-20261124.json).',
           'Windows 10 的 WSL2 一键启动通过。WSL2 随后独立加入 Tailnet，关闭原 SSH 中继后通过端到端 mTLS 连接 Linux 模拟网关，节点身份经重启保留。[直连验收](../validation/wsl2-tailnet-direct-20261124.json)及[首轮中继验收](../validation/wsl2-inference-gateway-20261124.json)。'), '',
        tr('On a shared LAN, Windows WSL2 used plain TCP with mTLS to the Mac gateway. All three connections came from the Windows LAN address, and only the approved request reached the mock. [LAN acceptance](../validation/mac-windows-lan-mtls-20261124.json).',
           '在同一局域网内，Windows WSL2 通过 TCP+mTLS 连接 Mac 网关。Mac 见证三次连接均来自 Windows 的局域网地址，只有授权请求进入模拟上游。[局域网验收](../validation/mac-windows-lan-mtls-20261124.json)。'), '',
        tr('Mac agentctl used existing LAN SSH to reach a native Windows llama-server bound to loopback. The Windows Nemotron 4B model returned the expected answer in one synthetic text turn. [Windows model smoke test](../validation/mac-windows-llama-20261124.json).',
           'Mac agentctl 经现有局域网 SSH 接入 Windows 回环上的 llama-server。Windows 的 Nemotron 4B 在一次合成文本调用中返回预期答案。[Windows 模型冒烟验收](../validation/mac-windows-llama-20261124.json)。'), '',
        '## ' + tr('E72 · Linux worker TLS connection reuse', 'E72 · Linux worker 的 TLS 连接复用'), '',
        tr('Compare fresh handshakes and a reused mTLS socket under the same serial real read and durable receipt workload on Debian arm64 loopback.',
           'Debian arm64 回环对照逐次握手和 TLS 连接复用，两组均串行执行真实文件读取与持久化回执。'), '',
        table([tr('Mode','模式'), tr('Operations','操作数'), 'p50 (ms)', 'p95 (ms)', tr('Handshakes','握手次数')], [
            [mode, row['completed'], f"{row['p50_ns']/1e6:.2f}", f"{row['p95_ns']/1e6:.2f}", row['handshakes']]
            for mode, row in e['E72']['summary'].items()]), '',
        '![E72 TLS connection reuse p50 and p95](figures/linux-worker-tls.png)', '',
        tr(f"All 800 measured calls returned identical receipts. Reuse was slower in {e['E72']['slower_reuse_pairs']} of 400 matched positions. The separate DNS-switch fixture confirmed the same operation with a receipt-only frame. Physical network and model latency remain outside E72. [Raw samples](../evidence/linux-worker-tls-20261124.json) and [functional acceptance](../validation/linux-worker-reconnect-20261124.json).",
           f"800 次计时调用的回执字节一致，400 个对应位置中有 {e['E72']['slower_reuse_pairs']} 个复用更慢。另用换 IP 夹具验证按原操作 ID 只读查账。实机网络及模型耗时另测。[原始样本](../evidence/linux-worker-tls-20261124.json)及[功能验收](../validation/linux-worker-reconnect-20261124.json)。"), '',
        tr('In the two-host TUI, the Windows Bonsai 27B selected a real inventory filename from two listed documents. The Mac Native model analyzed the same 131 bytes and reported an eight-box shortfall. [One model case and receipt checks](../validation/bonsai-node-window-20261128.json).',
           '双机 TUI 中，Windows Bonsai 27B 从两个实际文件名中选中库存报告。Mac Native 模型分析同一份 131 字节原文，答出缺口为 8 箱。[单个模型用例与回执核对](../validation/bonsai-node-window-20261128.json)。'), '',
        tr('After two LAN fault injections, lookup recovered the committed Windows read and left the interrupted Mac analysis unknown. Each task read once. The Mac generated zero and one reply respectively. [Original IDs and execution counts](../validation/bonsai-node-disconnect-20261128.json).',
           '双机断线后按原 ID 查回已提交的 Windows 读取，Mac 未落账的分析仍为未知。每个任务各读一次，Mac 分别生成零次和一次回复。[原操作 ID 与查账前后计数](../validation/bonsai-node-disconnect-20261128.json)。'), '',
        tr('Two additional LAN tasks used a Windows standby for the dispatched summary. Concurrent Windows processes assumed epoch 2 from the synced checkpoint. A committed answer was recovered and a pre-commit interruption stayed unknown. The returning Mac received a fence on the original checkpoint in both runs. [Controller takeover](../validation/bonsai-controller-standby-20261128.json).',
           '另两笔局域网任务启用 Windows 备用控制器。并发进程从同步检查点进入世代 2，已提交组取回答复，提交前中断组保留未知。两组中 Mac 返回后都收到旧世代拒绝。[控制器接管](../validation/bonsai-controller-standby-20261128.json)。'), '',
        tr('Across nine online tasks, each file read, Mac analysis and Windows final generation ran once. If only Windows had committed, the reopened window first showed unknown offline, then recovered the answer with one automatic ID query on reconnect. Its next offline boot showed one history entry. If Mac had already committed, startup could restore the answer locally. After Windows exited before commit, Mac recorded an authoritative unknown on reconnect. The next online boot issued zero automatic lookups. One manual lookup returned unknown, and both histories stayed empty. In a separate run the original worker later committed. One manual lookup then recovered its answer, and the next offline history held one entry. [Delayed commit](../validation/bonsai-windows-late-commit-20261128.json) · [Durable observation](../validation/bonsai-persist-peer-unknown-20261128.json) · [Earlier per-boot lookup](../validation/bonsai-auto-reconnect-both-unknown-20261128.json) · [Auto reconnect](../validation/bonsai-mac-auto-reconnect-summary-20261128.json) · [Local startup](../validation/bonsai-mac-auto-offline-display-20261128.json) · [Manual lookup](../validation/bonsai-mac-summary-precommit-20261128.json) · [Lost reply](../validation/bonsai-online-summary-20261128.json) · [Windows before commit](../validation/bonsai-online-precommit-20261128.json).',
           '九组在线任务各读文件、在 Mac 分析、由 Windows 汇总一次。仅 Windows 已提交时，原窗口离线重启先显示未知，重连后一次自动 ID 查询取回答复，再次离线启动后历史一条。若 Mac 已提交，启动时可从本地恢复。Windows 提交前退出时，Mac 在重连后记下对端返回的未知。再次联网启动自动查询为零，手动按原 ID 查一次仍为未知，两次历史均无最终答复。另一次原 worker 延迟提交，手动查回已确认答复，离线重启历史一条。[延迟提交](../validation/bonsai-windows-late-commit-20261128.json) · [持久观察记录](../validation/bonsai-persist-peer-unknown-20261128.json) · [旧版逐次启动查账](../validation/bonsai-auto-reconnect-both-unknown-20261128.json) · [重连自动查账](../validation/bonsai-mac-auto-reconnect-summary-20261128.json) · [离线启动恢复](../validation/bonsai-mac-auto-offline-display-20261128.json) · [手动查账](../validation/bonsai-mac-summary-precommit-20261128.json) · [回复丢失](../validation/bonsai-online-summary-20261128.json) · [Windows 提交前](../validation/bonsai-online-precommit-20261128.json)。'), '',
        tr('On Mac loopback mTLS, a restarted controller recovered a worker’s committed file creation by ID or delivery path. Interrupting the worker before its final commit left the outcome unknown. Neither case repeated the write. [Operation receipt checks](../validation/worker-operation-receipts-20261128.json).',
           'Mac 回环 mTLS 实测中，重启控制器可按 ID 或交付路径找回 worker 的创建回执。worker 发布后、最终记账前中断的结果保持未知，两种情况均未重复写。[操作回执验收](../validation/worker-operation-receipts-20261128.json)。'), '',
        tr('A persistent manifest recorded 10,706 individual removals on Mac. Allocated disk space in the build tree fell by 4.231 GiB. All 10,070 directories were preserved. [Receipts and independent verification](../validation/file-manifest-cleanup-20261128.json).',
           'Mac 持久清单记录了 10,706 个逐文件删除回执。build 的已分配空间减少 4.231 GiB，全部 10,070 个目录保留。[执行回执与独立复核](../validation/file-manifest-cleanup-20261128.json)。'), '',
        tr('A clean Open MPI build passed three-rank and ULFM checks. The follow-up dry run distinguishes self-repairing Makefile placeholders from header dependency data. [MPI rebuild and file review](../validation/mpi-depfiles-dry-run-20261128.json).',
           '独立重建的 Open MPI 通过三 rank 与 ULFM 验收。后续 dry-run 逐文件区分 Make 可自行补回的占位文件和增量编译所需的头文件依赖。[MPI 重建与逐文件核查](../validation/mpi-depfiles-dry-run-20261128.json)。'), '',
        tr('The old MPI placeholder cleanup released 7.875 MiB. The approved 21,677-file cleanup in the rebuild workspace released a further 292.09 MiB. Its remaining 626.29 MiB retain the original directory protection. [Earlier inventory](../validation/mpi-placeholder-cleanup-20261128.json) · [Per-file cleanup verification](../validation/mpi-priority-cleanup-20261128.json).',
           '旧 MPI 占位文件已释放 7.875 MiB。重建目录随后按清单清理 21,677 个文件，释放 292.09 MiB。剩余 626.29 MiB 继续受整树保留登记保护。[原始盘点](../validation/mpi-placeholder-cleanup-20261128.json) · [逐文件清理复核](../validation/mpi-priority-cleanup-20261128.json)。'), '',
        tr('The Mac disk inventory separated open worker files and configured engine dependencies from historical directories with unknown ownership. A killed cache reader left the other reader’s reference intact. [Read-only inventory and crash recovery](../validation/file-ownership-20261128.json).',
           'Mac 只读盘点分别列出仍打开的 worker 文件、已配置的引擎依赖和归属不明的历史目录。强制结束一个缓存使用者后，另一个使用者的引用仍有效。[盘点与异常退出验收](../validation/file-ownership-20261128.json)。'), '',
        tr('Windows Bonsai 2 27B completed 8/13 synthetic tasks through the default cxf Agent window. [Coding, clarification, ledger and design review](../research/bonsai-agent-tasks-20261127.md) · [Tool receipts and file states](../validation/bonsai-agent-tasks-20261127.json).',
           'Windows 的 Bonsai 2 27B 用默认 cxf Agent 窗口严格通过 8/13 份夹具。[代码、澄清、账本及开放评审](../research/bonsai-agent-tasks-20261127.md) · [回执与磁盘状态](../validation/bonsai-agent-tasks-20261127.json)。'), '',
        tr('Windows Bonsai 2 27B and Flash exchanged design and review roles in two completed workshops. UI-TARS 7B stopped during review. [Matched inputs and transfer case](../research/session-affinity-hybrid-20261127.md) · [32 model replies](../research/session-affinity-hybrid-dialogue-20261127.md).',
           'Windows Bonsai 2 27B 与 Flash 交换提案、评审角色，两条讨论完成。UI-TARS 7B 在复议轮停下。[同视图与跨业务迁移](../research/session-affinity-hybrid-20261127.md) · [32 条新回执](../research/session-affinity-hybrid-dialogue-20261127.md)。'), '',
        tr('Bilateral reveal: [two Flash design reviews](../research/session-affinity-two-way-20261127.md) and [round-by-round views](../research/session-affinity-two-way-transcript-20261127.md) on a shared initial proposal.',
           '同一份甲提案的双向遮蔽与全共享对照。[方案修订](../research/session-affinity-two-way-20261127.md) · [每轮可见内容和发言](../research/session-affinity-two-way-transcript-20261127.md)。'), '',
        tr('Design discussion: two DeepSeek Flash agents revised anonymous session-affinity rules after exchanging counterexamples. [Compared proposals](../research/session-affinity-design-20261127.md) · [Complete dialogue (Chinese)](../research/session-affinity-dialogue-20261127.md).',
           '两名 DeepSeek Flash Agent 交换反例后修改了无会话 ID 的亲和方案。[两组方案与适用边界](../research/session-affinity-design-20261127.md) · [完整讨论原话](../research/session-affinity-dialogue-20261127.md)。'), '',
        *resident_prefix_section(e['E126'],tr),
        *metal_tail_section(e['E125'],tr),
        *impact_tail_section(e['E124'],tr),
        *impact_bands_report(e['E123'],tr),
        *impact_pairs_report(e['E122'],tr),
        *impact_windows_report(e['E121'],tr),
        *impact_long_report(e['E120'],tr),
        *impact_review_report(e['E119'],tr),
        *bonsai_lengths_report(e['E118'],tr),
        *bonsai_review_report(e['E117'],tr),
        *reclaim_report(e['E116'],e['E115'],tr),
        *gateway_budget_report(e['E115'],e['E111'],e['E114'],tr),
        *gateway_concurrent_report(e['E114'],e['E111'],tr),
        *gateway_resident_report(e['E113'],e['E111'],tr),
        *gateway_tail_report(e['E112'],tr),
        *gateway_lengths_report(e['E111'],tr),
        *gateway_review_report(e,tr),
        *content_review_report(e['E109'],tr),
        *bonsai_review_report(e['E108'],tr),
        *lan_review_report(e['E107'],tr),
        *resident_report(e['E106'],tr),
        *checkpoint_transport_report(e['E105'],e['E104'],tr),
        *lease_report(e['E104'],tr),
        *affinity_loop_report(e['E103'],tr),
        *shared_evidence_report(e['E102'],tr),
        *bonsai_switch_report(e['E101'],tr),
        *bonsai_host_states_report(e['E100'],tr),
        *bonsai_host_kv_report(e['E99'],tr),
        '## ' + tr('E98 · Bonsai 27B across two tool turns','E98 · Bonsai 27B 跨轮改文件与测试'), '',
        tr('One file edit on the Mac, one switch to a text-only window, then one test after returning. Windows Bonsai requested the edit once and received both real receipts. The second window received only its own prompt. [Five model requests and receipts](../validation/bonsai-window-tools-20261126.json).',
           'Mac 首轮写入 4 字节，切到只收文本的窗口并返回后，Bonsai 只请求一次测试，宿主返回退出码 0 和 TESTED_BLUE。另一窗口只收到自己的问题。[五次模型请求与回执](../validation/bonsai-window-tools-20261126.json)'), '',
        table([tr('Phase','阶段'),tr('Process working set, sampled max (GiB)','进程工作集采样峰值（GiB）'),tr('Whole-card VRAM, sampled max (GiB)','整卡显存采样峰值（GiB）')],
              [[tr(en,zh),f"{e['E98']['phases'][k]['max_working_set_bytes']/2**30:.2f}",f"{e['E98']['phases'][k]['max_device_used_bytes']/2**30:.2f}"]
               for k,en,zh in [('load','Load','加载'),('turn1','Edit','修改'),('turn2','Test','测试')]]), '',
        '![Windows Bonsai load and tool-turn memory](figures/bonsai-window-memory.png)', '',
        tr('After both turns WDDM attributed 8.22 GiB dedicated and 2.21 GiB shared to NInfer. The lifetime process working-set peak was 3.48 GiB. Device sampling had a 5.83 s gap during load. Unloading restored both whole-card counters to their own baselines. [Raw samples and limits](../evidence/bonsai-window-memory-20261126.json) · [Reproduction](METHODOLOGY.md#e98).',
           '两轮后 WDDM 计入 NInfer 的专用显存为 8.22 GiB，共享 GPU 内存为 2.21 GiB。进程工作集的系统高水位为 3.48 GiB。加载期最长采样间隙为 5.83 秒。卸载后两个整卡计数各自回到基线。[原始采样与边界](../evidence/bonsai-window-memory-20261126.json) · [复跑](METHODOLOGY.md#e98)'), '',
        '## ' + tr('Window tool receipts and Windows residency', '同窗工具续接与 Windows 驻留'), '',
        tr('On Mac the local xLAM window wrote four bytes to answer.txt. Asked to test the file from the previous turn, it ran the configured command once and received exit 0. Two earlier prompt variants failed. Separate regression checks cover isolation after switching windows, rejected repeated writes, and recovery from a provider error after committing the write. [Turn-by-turn evidence](../validation/window-tool-history-20261126.json).',
           'Mac 本机 xLAM 首轮写入 answer.txt 的四个字节，次轮收到“给刚才改的文件跑测试”后只运行一次测试，退出码为 0。两个早期提示版本未完成。独立回归覆盖切窗隔离、重复写入拦截及写后模型报错的恢复。[逐轮证据](../validation/window-tool-history-20261126.json)'), '',
        tr('Bonsai 2 27B ran alone on Windows. After the reply, the process working set was 3.44 GiB for a 7.13 GiB weight file, dedicated GPU memory was 8.22 GiB and WDDM shared GPU memory was 2.21 GiB. E99 subsequently measured the host KV contribution and sampled loading separately. The contents of individual pages remain unverified. [Counters before and after inference](../validation/bonsai-single-residency-20261126.json).',
           'Windows 单独加载 Bonsai 2 27B。权重文件 7.13 GiB，首答后进程工作集 3.44 GiB、专用显存 8.22 GiB、WDDM 共享 GPU 内存 2.21 GiB。E99 随后测量了 host KV 对这些计数的影响，并独立采样加载期显存，部分权重是否重复仍待逐页核实。[推理前后采样](../validation/bonsai-single-residency-20261126.json)'), '',
        *teacher_skill_report(e['E97'],tr),
        *full_agent_report(e['E96'],tr),
        *selection_report(e['E95'], tr),
        *tool_example_report(e['E94'], tr),
        *path_hint_report(e['E93'], tr),
        *peg_report(e['E92'], tr),
        *pi_directory_report(e['E91'], e['E90'], tr),
        *prompt_forms_report(e['E90'], tr),
        *directory_prompt_report(e['E89'], tr),
        *xlam_tool_report(e['E88'], tr),
        *original_tool_report(e['E87'], tr),
        '## ' + tr('E86 · Qwen3 Tool directory discovery', 'E86 · Qwen3 Tool 自主查找文件'), '',
        tr('On Apple M5, both models ran the six E85 cases again and one goal-only case with a decoy. Two synthetic fixtures per case. The 1.7B model listed the correct filename twice when given the steps. In both runs it also requested the literal path `.txt` in that first batch, before seeing the listing. With only the goal, it tried `.txt` twice per fixture and never listed the directory.',
           '两款 Q3_K_M 在 Apple M5 上重跑 E85 六题，再各做一道带干扰文件、只给目标的题。每题两份样本。给出步骤时，1.7B 两次都列到了正确文件名，但在看到目录回执前就在同一批次尝试读取字面路径 `.txt`。只给目标时，它在每份样本中都尝试两次读取 `.txt`，两份均未列目录。'), '',
        '![Directory and read receipts and exact answers](figures/qwen-tool-discovery.png)', '',
        table([tr('Completed tasks', '整题通过'), *e['E86']['models']], [
            [tr(en, cn), *[f"{sum(r['passed'] for r in e['E86']['rows'] if r['case'] == case and r['mode'] == mode)}/2"
                           for mode in e['E86']['models']]]
            for case, en, cn in [('arithmetic','Arithmetic','算术'), ('named_read','Named read','点名读取'),
                                 ('implicit_read','Implicit read','隐式读取'), ('list_read','List then read','列后读取'),
                                 ('linked_read','Follow reference','跟随文件线索'), ('read_create','Read then create','读后新建'),
                                 ('goal_only','Goal only with decoy','只给目标，有干扰文件')]]), '',
        table([tr('Model', '模型'), 'GGUF (MB)', tr('Max RSS range (MB)', '最大 RSS 范围（MB）'),
                  tr('Peak footprint range (MB)', '峰值 physical footprint 范围（MB）')], [
            [mode, f"{model['bytes']/1e6:.1f}", *[
                '–'.join(f'{fn(r[key] for r in e["E86"]["rows"] if r["mode"] == mode)/1e6:.1f}' for fn in (min,max))
                for key in ('max_rss_bytes','peak_footprint_bytes')]] for mode, model in e['E86']['models'].items()]), '',
        tr('Each range spans 14 fresh Native processes with short prompts and 4,096-token capacity. RSS and physical footprint overlap. In the one successful implicit read the answer included the value with an `ANSWER=` prefix, which meets the E85 content criterion. [Actions and bytes](../evidence/qwen-tool-agent-tasks-20261126.json) · [Replay](METHODOLOGY.md#e86) · [TUI check](../validation/tui-tool-model-20261126.json)',
           '每档 14 个独立 Native 进程，短提示、4096-token 容量，内存按十进制 MB。RSS 与 physical footprint 有重叠。1.7B 唯一通过的隐式读取回复带 `ANSWER=`，符合 E85 的含值判据。[逐题动作与字节数](../evidence/qwen-tool-agent-tasks-20261126.json) · [复跑](METHODOLOGY.md#e86) · [TUI 验收](../validation/tui-tool-model-20261126.json)'), '',
        '## ' + tr('E85 · Qwen3 0.6B tool tasks', 'E85 · Qwen3 0.6B 工具调用'), '',
        tr('Q3 and Q8 each read two unseen values when the prompt named fs.read. Neither completed the other eight tool tasks, including reading an indirectly named file and creating a file from a receipt. With the Q8 template and the same Q3 tensor bytes, the pass/fail outcomes repeated.',
           '明确指定 fs.read 时，Q3 和 Q8 都能读出两份文件中事先未知的值。其余八次工具任务均未完成，包括按文件指针继续读取、根据回执新建文件。Q3 使用 Q8 模板复跑，逐项通过与失败相同。'), '',
        '![Tool task outcomes for three Qwen3 0.6B builds](figures/qwen-06b-agent-tools.png)', '',
        table([tr('Build','版本'),tr('File (MB)','文件 (MB)'),tr('Peak RSS range (MB)','RSS 峰值范围 (MB)'),
               tr('Peak footprint range (MB)','物理占用峰值范围 (MB)')], [
            [mode, f"{e['E85']['models'][mode]['bytes']/1e6:.1f}", *[
                '–'.join(f'{fn(r[key] for r in e["E85"]["rows"] if r["mode"] == mode)/1e6:.1f}' for fn in (min,max))
                for key in ('max_rss_bytes','peak_footprint_bytes')]] for mode in e['E85']['models']]), '',
        tr('Fresh process for each attempt, 4,096-token capacity and short prompts. Apple memory counters overlap. [Prompts, outcomes and bytes](../evidence/qwen-06b-agent-tools-20261126.json) · [Replay](METHODOLOGY.md#e85)',
           '每次启动独立进程，配置 4096-token 容量并使用短提示。两种 macOS 内存指标有重叠。[逐题回复、调用与字节数](../evidence/qwen-06b-agent-tools-20261126.json) · [复跑](METHODOLOGY.md#e85)'), '',
        '## ' + tr('E84 · Mac Metal weight backing', 'E84 · Mac Metal 权重是否重复驻留'), '',
        tr('With Qwen3 0.6B, auto selected mmap. All 310 source tensors pointed into the GGUF at the expected offsets. Input embeddings and output shared an address. Ordinary reads gave the tied matrix a second 157.65 MiB range. All nine runs agreed on eight greedy tokens.',
           'Qwen3 0.6B 默认选择 mmap。310 个权重张量的地址均落在对应的 GGUF 文件偏移上，输入嵌入与输出投影共用地址。普通读取为这组权重多占一个 157.65 MiB 的地址区间。九次运行的八个生成 token 均一致。'), '',
        '![Mac Metal tensor payload and additional tied weight storage](figures/mac-weight-backing.png)', '',
        tr('The figure measures live weight ranges. The [raw samples](../evidence/mac-weight-backing-20261126.json) separately report process RSS and physical footprint. [Replay and boundaries](../llama-context-v1.md#mac-metal-权重验收)',
           '图中按活跃张量地址计量权重。进程 RSS 和物理占用在[原始样本](../evidence/mac-weight-backing-20261126.json)中单列。[复跑与边界](../llama-context-v1.md#mac-metal-权重验收)'), '',
        '## ' + tr('E83 · Windows 7B model memory', 'E83 · Windows 7B 模型内存'), '',
        tr('Mac cxf reached the same Windows llama.cpp CUDA service in two sequential runs. Each run used UI-TARS 7B Q8_0, 16 GPU layers and a 2,048-token context. Both returned 42. The chart shows one after-reply sample per load mode.',
           'Mac cxf 经局域网调用 Windows llama.cpp，两个加载方式顺序运行。两轮均使用 UI-TARS 7B Q8_0、16 层 GPU 配置和 2048-token 上下文，均答出 42。图中每种方式取首答后的一个样本。'), '',
        '![Windows 7B working set, resident GGUF mapping and GPU counters](figures/windows-model-memory.png)', '',
        tr('Disabling mmap reduced the measured process working set. Private commit and WDDM shared GPU usage increased. The file-backed pages are included in the working set; the counters cannot be added. [Raw bytes, flags and limits](../evidence/windows-model-memory-20261125.json)',
           '关闭 mmap 后，进程驻留内存降低，私有提交量和 WDDM 共享 GPU 内存读数上升。GGUF 驻留映射已包含在进程工作集中，各列有重叠。[原始字节数、复跑参数与边界](../evidence/windows-model-memory-20261125.json)'), '',
        tr('In a separate three-window TUI check, the Mac attached to two existing Windows services. Both server identities and dedicated GPU counters were stable across three samples. [Per-window recall and residency](../validation/tui-attached-windows-20261126.json)',
           '另一次三窗验收中，Mac 直接复用两个 Windows 服务。打开前、三窗就绪和退出后三次采样的服务进程及专用显存均相同。[各窗口对话与驻留数据](../validation/tui-attached-windows-20261126.json)'), '',
        *thread_sweep_report(e['E82'], tr),
        *token_tail_report(e, tr),
        '## ' + tr('E80 · Two local inference processes', 'E80 · 同机双推理进程流水线'), '',
        tr('Two C draftctl processes with independent KV ran on the same Mac. A generated real text using Metal and B reviewed it on the CPU. Each block rotated three prefill policies over a direct stdin pipe and authenticated TCP loopback. The TLS handshake was measured separately. A burst profile buffered the same A output before delivery.',
           '同一台 Mac 运行两个 C draftctl 进程，各自持有 KV。A 用 Metal 真实生成，B 用 CPU 审查。每组轮换三种预填充策略与两种传输，即标准输入直连和 TCP 回环 mTLS。握手单列。突发用例使用同一 A 输出，积攒后集中送达。'), '',
        table([tr('Path', '传输'), tr('Policy', '策略'), 'n', tr('A finishes p95 (ms)', 'A 生成结束 p95 (ms)'),
               tr('Handoff p95 (ms)', 'A 结束到 B 首 token p95 (ms)'),
               tr('Complete p95 (ms)', '整条任务完成 p95 (ms)'),
               tr('Frame p95 (µs)', '送达单帧 p95 (µs)'),
               tr('Median reused KV', 'KV 复用中位数')], [
            (row['transport'], row['policy'], row['samples'], f"{row['source_done_p95_ns']/1e6:.1f}",
             f"{row['handoff_p95_ns']/1e6:.1f}", f"{row['complete_p95_ns']/1e6:.1f}",
             f"{row['frame_p95_p95_ns']/1e3:.1f}", f"{row['reused_p50']:g}")
            for row in e['E80']['summary'] if row['profile'] == 'live-long']), '',
        '![E80 local inference pipeline and handoff latency](figures/local-agent-pipeline.png)', '',
        tr('Direct pipe, 512 generated A tokens, 556 B prompt tokens, 32 B output tokens. Each column gives the median in ms over 12 measured tasks.',
           '直连管道中，A 生成 512 token，B 的最终提示为 556 token，B 生成 32 token。下表各列分别取 12 个正式样本的中位数，单位为毫秒。'), '',
        table([tr('Policy', '策略'), tr('A request to A done', 'A 请求至结束'),
               tr('A done to B first', 'A 结束至 B 首 token'), tr('B first to completion', 'B 首 token 至完成'),
               tr('Whole task', '整任务'), tr('B draft prefill', 'B 草稿预填充合计'),
               tr('B commit prefill', 'B 提交时预填充')], pipeline_stage_medians(e['E80'])), '',
        tr('The first three intervals partition each task. Medians are calculated separately. The last two columns time native session updates and prefill within those intervals. Draft work may continue past A’s completion. Time for tokenization, queueing and individual kernels was not isolated.',
           '前三段在每个样本内恰好组成整任务，各列中位数不具有可加性。最后两列为区间内部的原生会话更新和预填充时间，草稿计算可能持续到 A 结束之后。分词、排队和各算子的耗时尚待单独测量。'), '',
        tr('The table shows 512 generated A tokens. Frame delay is p95 over each task’s frame p95. All six arms matched final prompt and generated token IDs. n=12 and n=6 use the observed maximum for p95. Both workers share the host’s system resources. [Reproduction](../design/distributed-control-v1.md#同机基线), [functional checks](../validation/local-agent-pipeline-20261125.json), [raw data](../evidence/local-agent-pipeline-20261125.json) and [all profiles CSV](data/local-agent-pipeline.csv).',
           '表为 A 实际生成 512 token 的边生成边送档。单帧送达先求每次任务的 p95，再对任务取 p95。六臂的最终提示及生成 token 一致。12 次和 6 次的最近秩 p95 均取该组最大值。两进程共享主机资源。[复跑](../design/distributed-control-v1.md#同机基线)、[功能验收](../validation/local-agent-pipeline-20261125.json)、[原始数据](../evidence/local-agent-pipeline-20261125.json)及[全部用例 CSV](data/local-agent-pipeline.csv)。'), '',
        '## ' + tr('E79 · Adaptive SSE prefill and prompt length', 'E79 · 自适应 SSE 预填充与提示长度'), '',
        tr('The same Mac Metal model ran wait-all, fixed prefill and adaptive prefill on the three E78 sources. There were 20 measured triples per source. The additional length sweep used a 45 ms synthetic line cadence and 12 triples per size. All matched final prompt digests and generated token IDs.',
           '同一 Mac Metal 模型在 E78 三类输入源上轮换收齐、固定和自适应三种策略，每源 20 组有效三路对照。长度扫描固定合成行间隔 45 ms，每档 12 组。三组最终提示及生成 token 均一致。'), '',
        table([tr('Source', '输入'), tr('Policy', '策略'), tr('Prompt tokens', '提示 token'),
               tr('End to first p95 (ms)', 'SSE 结束到首 token p95 (ms)'), tr('Total first p95 (ms)', '起点到首 token p95 (ms)'),
               tr('Review done p95 (ms)', '审查结束 p95 (ms)'), tr('Early drafts', '曾提前提交的样本')], [
            (row['profile'], row['mode'], f"{row['prompt_tokens_p50']:g}", f"{row['after_end_p95_ns']/1e6:.1f}",
             f"{row['first_token_p95_ns']/1e6:.1f}", f"{row['review_done_p95_ns']/1e6:.1f}",
             f"{row['prefills_before_barrier']}/{row['samples']}") for row in e['E79']['summary']
            if not row['profile'].startswith('lines-')]), '',
        '![E79 p95 by final prompt size for the three SSE policies](figures/adaptive-sse-review.png)', '',
        tr('The plot shows measured final prompt tokens. With 12 samples, nearest-rank p95 is the maximum per size and policy. The original DeepSeek trace was replayed from storage. [Method](../design/hybrid-v1.md#云端正文流与本地审查), [functional validation](../validation/adaptive-sse-review-20261125.json), [raw data](../evidence/adaptive-sse-review-20261125.json) and [size CSV](data/adaptive-sse-review.csv).',
           '图的横轴是实测最终提示 token。长度档每组 12 个样本，最近秩 p95 取该组最大值。本轮回放 E78 已保存的 DeepSeek 时序。[方法](../design/hybrid-v1.md#云端正文流与本地审查)、[功能验收](../validation/adaptive-sse-review-20261125.json)、[原始数据](../evidence/adaptive-sse-review-20261125.json)及[长度 CSV](data/adaptive-sse-review.csv)。'), '',
        '## ' + tr('E78 · DeepSeek stream and local review', 'E78 · DeepSeek 流式生成与本地审查'), '',
        tr('An actual DeepSeek Flash response was sent live into C draftctl and then captured for matched replay. The three profiles are paced fixture, burst fixture and real DeepSeek trace replay, each with 20 pairs. Both modes generated the same final token IDs in each pair.',
           '真实 DeepSeek Flash 响应现场送入 C draftctl，同时记录到达节奏供配对回放。匀速、突发和真实 DeepSeek 回放三组各 20 对，两路的最终生成 token 在每对中逐项一致。'), '',
        table([tr('Source', '输入源'), tr('Handoff', '交接'), 'n', tr('End to first p95 (ms)', 'SSE 结束到首 token p95 (ms)'),
               tr('Total first p95 (ms)', '起点到首 token p95 (ms)'), tr('Review done p95 (ms)', '审查完成 p95 (ms)'),
               tr('Median reused KV', '复用 KV 中位数')], [
            (row['profile'], row['mode'], row['samples'], f"{row['after_end_p95_ns']/1e6:.1f}",
             f"{row['first_token_p95_ns']/1e6:.1f}", f"{row['review_done_p95_ns']/1e6:.1f}",
             f"{row['reused_p50_tokens']:g}") for row in e['E78']['summary']]), '',
        '![E78 time after the SSE terminal frame to first local token](figures/cloud-draft-review.png)', '',
        tr('The live run is one observation. Replay holds the complete source constant and uses the same local Metal model in both arms. Burst output can leave no window to overlap. [Protocol and reproduction](../design/hybrid-v1.md#云端正文流与本地审查), [functional validation](../validation/cloud-draft-review-20261125.json) and [raw records](../evidence/cloud-draft-review-20261125.json).',
           '现场记录只有一次。回放固定完整上游时序，两路使用相同的本地 Metal 模型。突发输出可能没有可重叠的时间窗。[契约与复跑](../design/hybrid-v1.md#云端正文流与本地审查)、[功能验收](../validation/cloud-draft-review-20261125.json)及[原始记录](../evidence/cloud-draft-review-20261125.json)。'), '',

        tr('The C draftctl worker ran the same 120 E76 edit inputs independently on CPU and Metal. Each of three modes used the same 64-token alignment and disabled Flash Attention. The synthetic Enter timing includes the local request and response pipes. The warm draft is prefilled before timing.',
           'C draftctl 在 CPU 和 Metal 上分别运行 E76 的 120 个编辑输入。三种模式统一 64 token 对齐，关闭 Flash Attention。模拟回车计时包含本机请求和响应管道，复用组在计时前计算基稿。'), '',
        table([tr('Backend', '后端'), tr('Edit', '编辑'), tr('Mode', '模式'), 'n', 'p95 (ms)',
               tr('Retained KV', '保留 KV'), tr('Invalidated', '改稿作废'), tr('Alignment replay', '对齐重算'),
               tr('Evaluated', '提交后实算')], [
            (row['backend'], row['profile'], row['mode'], row['samples'], f"{row['first_p95_ns'] / 1e6:.1f}",
             f"{row['reused']:g}", f"{row['discarded']:g}", f"{row['replayed']:g}", f"{row['evaluated']:g}")
            for row in e['E77']['summary']]), '',
        '![E77 native commit-to-first-token on Mac CPU and Metal](figures/native-draft-edits.png)', '',
        tr(f"All 120 three-way comparisons matched prompt digests and token IDs within each backend. CPU and Metal differed on {len(e['E77']['token_differences']['cpu_vs_metal'])} greedy outputs despite matching input digests. [Reproduction](../design/draft-prefill-v1.md), [staged prefill verification](../validation/native-draft-prefill-stages-20261125.json), [raw records](../evidence/native-draft-edits-20261125.json) and [CSV](data/native-draft-edits.csv).",
           f"每个后端的 120 组三路对照均逐项匹配最终提示摘要和生成 token。CPU 与 Metal 的输入摘要相同，其中 {len(e['E77']['token_differences']['cpu_vs_metal'])} 个输入的 greedy 输出不同。[复跑](../design/draft-prefill-v1.md)、[分阶段预填充验收](../validation/native-draft-prefill-stages-20261125.json)、[原始记录](../evidence/native-draft-edits-20261125.json)及[CSV](data/native-draft-edits.csv)。"), '',
        '## ' + tr('E76 · Indexed edits on the local model', 'E76 · 本机下标增删改与 KV 复用'), '',
        tr('The earlier macOS Python prototype with Qwen3 0.6B compared cold commits with commits against the same prefilled draft, using either full text or indexed edits. All 120 triples matched the final prompt digest and entire greedy token sequence. TTFT excludes the initial draft prefill. Current request sizes are encoded JSON-line bytes. No network was involved.',
           '此前 macOS 上的 Python 原型使用 Qwen3 0.6B 对比冷提交、复用同一基稿后发全文、复用基稿后发下标增删改。120 个三组的最终提示摘要与全部 greedy token 一致。首 token 计时排除基稿预填充。请求大小按 JSON 行编码，没有网络传输。'), '',
        table([tr('Edit', '编辑'), tr('Mode', '模式'), 'n', 'p95 (ms)', tr('Request bytes', '请求字节'),
               tr('Retained KV', '保留 KV'), tr('Discarded', '作废'), tr('Replayed', '对齐重算')], [
            (row['profile'], row['mode'], row['samples'], f"{row['first_p95_ns'] / 1e6:.1f}",
             row['median_wire_bytes'], row['reused'], row['discarded'], row['replayed'])
            for row in e['E76']['summary']]), '',
        '![E76 retained and invalidated KV positions](figures/local-draft-edits.png)', '',
        tr('Within each workload, both reuse modes evaluated the same number of tokens. Appending can still change a preceding BPE token. A change near the head lost the whole reusable aligned prefix. [Protocol and reproduction](../design/draft-prefill-v1.md), [functional acceptance](../validation/local-draft-edits-20261125.json) and [raw records](../evidence/local-draft-edits-20261125.json).',
           '同一用例下，全文与下标补丁两种复用方式实际计算的 token 数相同。尾部追加仍可能改变前一个 BPE token。开头修改则失去可复用的完整块。[契约与复跑](../design/draft-prefill-v1.md)、[功能验收](../validation/local-draft-edits-20261125.json)及[原始记录](../evidence/local-draft-edits-20261125.json)。'), '',
        '## ' + tr('E75 · Stable draft prefixes over LAN', 'E75 · 局域网草稿稳定前缀'), '',
        tr('The same 48 E74 prompts ran on native Windows Qwen3 0.6B with one LAN mTLS connection per triple. Cold, whole-draft and stable-prefix modes share 64-token forward-pass boundaries. An earlier variable-block trial produced different greedy tokens and is retained as a negative result. The 650 ms idle timer did not fire in the timed 0/400/800 ms replay.',
           '沿用 E74 的 48 个提示和 Windows 原生 Qwen3 0.6B，每个三组样本共用同一条局域网 mTLS 连接。冷算、整稿及稳定前缀按相同的 64 token 对齐分块。另保留可变分块导致 greedy token 分歧的失败样本。正式 0／400／800 ms 节奏未触发 650 ms 停顿。'), '',
        table([tr('Edit position', '改稿位置'), tr('Mode', '模式'), 'n', 'p50 (ms)', 'p95 (ms)',
               tr('Discarded', '改稿作废'), tr('Replayed', '对齐重算'), tr('Evaluated', '实际预填充')], [
            (row['profile'], row['mode'], row['samples'], f"{row['first_p50_ns'] / 1e6:.1f}",
             f"{row['first_p95_ns'] / 1e6:.1f}", row['discarded_tokens'], row['replayed_tokens'],
             row['evaluated_tokens']) for row in e['E75']['summary']]), '',
        '![E75 p95 time from submit to first token by edit and policy](figures/lan-draft-stable-prefix.png)', '',
        tr(f"All 48 current triples matched input digests and output token IDs. All input digests also matched E74, with {len(e['E75']['reference']['historical_output_differences'])} historical output differences after the batch change. Counts in the table sum tokens over measured runs. [Protocol](../design/draft-prefill-v1.md), [functional acceptance](../validation/lan-draft-stable-prefix-20261125.json), [raw records and paired results](../evidence/lan-draft-stable-prefix-20261125.json) and [summary CSV](data/lan-draft-stable-prefix.csv).",
           f"本轮 48 个三组对照的提示摘要与生成 token ID 全部一致。提示摘要也均与 E74 一致，分块变化后有 {len(e['E75']['reference']['historical_output_differences'])} 个输入的生成与 E74 历史输出不同。表中计数为正式样本 token 总数。[契约](../design/draft-prefill-v1.md)、[功能验收](../validation/lan-draft-stable-prefix-20261125.json)、[原始及配对数据](../evidence/lan-draft-stable-prefix-20261125.json)和[汇总 CSV](data/lan-draft-stable-prefix.csv)。"), '',
        '## ' + tr('E74 · Editable draft prefill over LAN', 'E74 · 局域网可编辑草稿预填充'), '',
        tr('Native Windows ran Qwen3 0.6B Q8_0 on four CPU threads. Each pair used one direct TLS connection, with Windows initiating TCP and Mac sending drafts and commits. A LAN timeout interrupted the first batch. Fresh cases after reconnect completed the sample. All 48 measured pairs matched both prompt and output token IDs.',
           'Windows 原生运行 Qwen3 0.6B Q8_0（CPU 4 线程）。每个配对复用同一条局域网 TLS 连接，Windows 发起 TCP，Mac 发草稿和提交。第一批局域网超时，重连后用新编号补足样本。48 个正式配对的提示和生成 token ID 全部一致。'), '',
        table([tr('Edit position', '改稿位置'), tr('Mode', '模式'), 'n', 'p50 (ms)', 'p95 (ms)',
               tr('Discarded tokens', '作废 token'), tr('Evaluated tokens', '实际预填充 token')], [
            (row['profile'], row['mode'], row['samples'], f"{row['first_p50_ns'] / 1e6:.1f}", f"{row['first_p95_ns'] / 1e6:.1f}",
             row['discarded_tokens'], row['evaluated_tokens']) for row in e['E74']['summary']]), '',
        '![E74 time from submission to first token](figures/lan-draft-prefill.png)', '',
        tr('The test sends two draft versions at 0 and 400 ms, then commits at 800 ms. TTFT includes queued draft work. Discarded tokens count old suffix positions removed across all measured samples. [Protocol and reproduction](../design/draft-prefill-v1.md), [functional validation](../validation/lan-draft-prefill-20261125.json), [raw samples](../evidence/lan-draft-prefill-20261125.json), and [summary CSV](data/lan-draft-prefill.csv).',
           '草稿在 0 和 400 ms 到达发送点，800 ms 提交。回车到首 token 包含排队中的草稿计算。作废量累计正式样本被删掉的旧后缀位置。[契约和复跑](../design/draft-prefill-v1.md)、[功能验收](../validation/lan-draft-prefill-20261125.json)、[原始样本](../evidence/lan-draft-prefill-20261125.json)及[汇总表](data/lan-draft-prefill.csv)。'), '',
        '## ' + tr('E73 · Two-host Tailscale failover', 'E73 · Tailscale 双机换址查账'), '',
        tr('Mac to hosted Linux over mTLS. Each operation ran once. After the committed reply was dropped, the controller recovered the same ID with a receipt-only frame on the second private endpoint. [Acceptance](../validation/linux-worker-tailnet-20261124.json).',
           'Mac 到托管 Linux 的 mTLS 读取通过。模拟回执丢失后，控制器从第二个私网端点按原 ID 只读查账，每个操作只执行一次。[功能验收](../validation/linux-worker-tailnet-20261124.json)。'), '',
        table([tr('Mode','模式'), tr('Timed runs','计时数'), tr('End-to-end median (s)','端到端中位数（秒）'),
               tr('After detecting loss median (s)','发现丢回执后中位数（秒）')], [
            [mode, row['samples'], f"{row['total_median_ns']/1e9:.2f}", f"{row['post_loss_median_ns']/1e9:.2f}"]
            for mode, row in e['E73']['summary'].items()]), '',
        '![E73 two-host failover samples and medians](figures/linux-worker-failover.png)', '',
        tr('Reusing the original connection saved the handshake before the fault. A warm standby listener gave mixed paired results. The earlier 7.33 s trial has no phase trace. Resolver switching was simulated in the controller. Three measured runs per mode support descriptive medians. [Runbook and timing analysis](../linux-worker.md#tailscale-双机复跑), [raw samples](../evidence/linux-worker-failover-latency-20261124.json) and [summary CSV](data/linux-worker-failover.csv).',
           '复用原连接省去故障前的握手。提前启动备用监听的配对结果有快有慢。此前 7.33 秒那轮没有分段计时。地址切换在控制器进程内模拟。每组 3 个计时样本只报中位数。[复跑和耗时分析](../linux-worker.md#tailscale-双机复跑)、[原始样本](../evidence/linux-worker-failover-latency-20261124.json)及[汇总表](data/linux-worker-failover.csv)。'), '',
        tr('The 2026-11-19 model dispatch fix admits whole batches against the effective public catalog. The 10 HTTP CLI cases passed on normal and ASan/UBSan builds, along with the default suite and Native compatibility. The macOS review reran 445 data policy checks, 561 sandbox checks, 12 data policy suites and 15 Seatbelt suites. [Dispatch validation](../validation/public-tool-dispatch-20261119.json) and [original security review](../validation/security-boundary-20261119.json).',
           '2026-11-19 模型派发按实际公开清单整批准入。普通及 ASan/UBSan 各 10 个 HTTP CLI 用例、默认和 Native 兼容回归通过。macOS 安全复核重跑 445 项数据策略、561 项隔离检查、12 组数据策略和 15 组 Seatbelt 用例。[派发验收](../validation/public-tool-dispatch-20261119.json)和[原安全审计](../validation/security-boundary-20261119.json)。'), '',
        tr('The Linux kernel backend passed 13 suites in an arm64 Linux VM under root, an unprivileged delegation and targeted ASan/UBSan. The x86-64 Linux compile and macOS default suite passed. Whole-CLI Linux UBSan exposed a pre-existing AgentStore alignment issue. WSL2, native Windows and gVisor remain planned. [Linux acceptance](../validation/linux-test-sandbox-20261119.json) and [isolation contract](../design/test-sandbox-portability.md).',
           'Linux 内核后端在 arm64 Linux VM 通过 root、普通用户委派及定向 ASan/UBSan 各 13 项。x86-64 Linux 编译及 macOS 默认回归通过。全 CLI 的 Linux UBSan 报告既有 AgentStore 对齐问题。WSL2、原生 Windows、gVisor 仍处规划阶段。[Linux 验收](../validation/linux-test-sandbox-20261119.json)及[隔离契约](../design/test-sandbox-portability.md)。'), '',
        tr('The unified handbook covers 13 tools across 12 /tools deployment profiles. The maintenance protocol records update and review dates and a nonblocking read-time reminder after more than 10 days. [Tool handbook](../tools-manual.md) and [maintenance protocol](MAINTENANCE.md).',
           '统一手册与 12 种部署配置的 13 个工具清单核对。维护协议分别记录更新和核查日期，读取时超过 10 天提醒。[工具手册](../tools-manual.md)及[维护协议](MAINTENANCE.md)。'), '',
        tr('2026-11-16 functional supplement: portable HTTP tool names retain legacy-call compatibility; Native definitions stay canonical.84 normal/SAN assertions,12 CLI cases per build, Native14K and default regression pass. Deferred loading is contract-only. See [D-NAME](../design/tool-names-v1.md) and the [functional receipt](../validation/tool-names-20261116.json). No new performance experiment, row or figure; historical results keep their measured revisions.',
           '2026-11-16 功能补充：HTTP可移植名称保留旧调用兼容，Native清单仍为内部ID。普通／SAN各84断言、各12CLI、Native14K及默认回归通过。按需加载仅契约，见[D-NAME](../design/tool-names-v1.md)与[功能验收记录](../validation/tool-names-20261116.json)。不增加性能实验、主记录或图表；历史结果仍绑定实测源码。'), '',
        tr('Publication: E64–E70 are local changes, not pushed in this round. Requested model deepseek-v4-flash-0731 is public; real endpoints, credentials, local configuration and private logs are excluded. Historical inference measurements remain tied to their measured source.',
           '发布范围：当前E64–E70在本地，本轮未推送。保留请求模型deepseek-v4-flash-0731，实际端点、凭据、本地配置和私有日志排除；历史推理测量仍绑定原源码。'), '',
        tr('Snapshot: 2026-11-13. E70 isolates before-main costs; grouping helps short tasks but fails the new C++ gate and remains experimental. E69 isolates provider/startup/tool variance and rejects the numeric-lookup candidate after mixed end-to-end results. E68 separates startup/allocation/EOF waits and validates ordinary secure exit-event reuse on new tasks; all cold and negative results remain. E67 is the pure-C yyjson migration, E66 the prior three-backend comparison. No model called in these rounds; earlier inference/model results remain historical.',
           '归档日期：2026-11-13。E70隔离main前启动，分组改善短任务但新C++仍回退，默认保持。E69拆分provider／启动／工具波动，数字地址小优化候选未过端到端门槛，保留默认E68。E68拆分启动／分配／EOF等待，并用新任务验证普通受限命令退出事件复用，保留冷启动与全部负对；E67为纯C yyjson迁移，E66为此前三后端对照。这些轮次均没有调用模型，旧推理／模型成绩仍为历史版本。'), '',
        tr('The observed gains are in avoiding repeated frontend work, sharing canonical prefixes, and overlapping local work with input arrival. They are workload-dependent. Whole-process memory, autonomous coding quality, and Windows/CUDA performance have not been shown to improve.',
           '已经观测到的收益集中在减少前端重复工作、共享规范前缀，以及把本地工作与输入到达重叠执行。收益依赖场景；尚未证明整体进程内存、自主编程能力或 Windows/CUDA 性能改善。'), '',
        *launch_stages_report(e,zh),
        *cli_latency_report(e,zh),
        *json_latency_report(e,zh),
        *default_json_report(e,zh),
        *json_report(e,zh),
        '## '+tr('E58 — Read-only self-prediction: functional preparation','E58 — 只读自预测：功能准备与异机交接'),'',
        tr('An experimental host now forks the actual evaluated prefix in the same KV pool, generates one bounded tool-call probe with the same model, starts only fs.read early, then accepts only an exact official call with matching epoch and a fresh policy/file-version check. Otherwise it discards the candidate and performs the official read. All engine operations remain on one owner; the probe pauses main decode. Default agentctl is unchanged.',
           '实验宿主已复用同KV池的实际前缀分叉，用同模型生成有界工具探针，只提前执行fs.read；正式调用、任务epoch和当前权限／文件版本均一致才采纳，否则丢弃并正常读取。所有引擎调用仍由一个owner串行驱动，probe会暂停主解码；默认agentctl未接入。'),'',
        tr('24 model-free security/state cases and8 Native cases (six KV/template and two injected flows) pass under ASan/UBSan; the existing14,357-token Native regression also passes. Initial JSON-stream compilation, thinking-header guard and outer-sandbox Metal/loopback failures are retained separately. No new performance rows or charts: larger-model hit rate, complete-task gains and WSL2/CUDA acceptance await the target machine. Existing58 evidence files and41 figure pairs are unchanged.',
           '24项无模型状态／安全测试、8项Native验收（6项KV／模板及2项注入流程）及原14,357-token Native回归通过ASan/UBSan。开发期JSON流编译、thinking尾部假设与外层沙箱Metal／回环失败单独保留。没有新增性能记录或图表；更大模型命中率、完整任务收益与WSL2/CUDA留待目标机器验收。旧58份证据和41组图不改。'),'',
        tr('[Contract](../design/self-speculation-v1.md), [target-machine handoff](../self-speculation-handoff.md) and [functional evidence](../evidence/self-speculation-20261102.json). The runner preserves all warmups, failed tasks, output-mismatch pairs and regressions, reports explicit rate denominators, probe cost and all-task versus complete/equal-task timings separately.0.6B compatibility does not establish self-prediction quality.',
           '[契约](../design/self-speculation-v1.md)、[异机交接](../self-speculation-handoff.md)和[功能证据](../evidence/self-speculation-20261102.json)。准备好的runner保留全部预热、失败、输出不一致和回退配对，明确命中率分母，并分别展示probe成本、全部任务与完整且输出一致任务的耗时。0.6B兼容验收不代表自预测质量。'),'',
        *segment_report(e,zh),
        *action_report(e,zh),
        *cloud_report(e,zh),
        *edit_report(e,zh),
        *cpp_report(e,zh),
        *cc_report(e,zh),
        '## '+tr('E53 — Host-protection baseline and original overhead', 'E53 — 宿主保护基线与原开销'), '',
        tr('Additional review found that both broad and narrowed Seatbelt sysctl rules still exposed an unrestricted parent startup environment. E53 sets a sticky CS_RESTRICT flag on cxf itself, checks the SIP gate, and verifies effective environment omission with a trusted child before enabling restricted commands. CLI does this before configuration/model initialization; direct hosts can initialize early too. No system setting or other application is changed. Only the probe read has a1000ms poll bound; fork/reaping are not a hard deadline. Explicit off in a fresh process is the leaking positive control.',
           '额外审查发现宽泛及收窄的Seatbelt sysctl规则都仍可读取未保护父环境。E53只为cxf自身设置粘性CS_RESTRICT、检查SIP门，并用可信子进程验证环境确实被省略后再启用命令。CLI在读配置／加载模型前完成，直接宿主也可提前初始化。不改系统设置或其他应用；1000ms只是探针读回poll上限，不是fork／回收硬deadline。新进程显式off保留为可见合成标记的正对照。'), '',
        table(tr(['Complete CLI workload','Off / on median ms','Paired extra ms [min,max]','On slower'],['完整CLI负载','关闭／开启中位ms','逐对额外ms [最小,最大]','开启更慢']),[[r['case'],f"{r['off_wall_median_ms']:.3f} / {r['on_wall_median_ms']:.3f}",f"{r['wall_ms_overhead']['median']:.3f} [{r['wall_ms_overhead']['min']:.3f},{r['wall_ms_overhead']['max']:.3f}]",f"{r['on_slower']}/{r['pairs']}"] for r in e['E53']['summary'] if r['kind']=='cli_timing']), '',
        '![Final test.run isolation cost](figures/test-sandbox-final.svg)', '',
        tr('Same workload, new independent experiment:230 rows,44 warmups and93 evaluation pairs. CLI runs in a fresh process and includes host protection; API evaluation is steady state after warmups, where the sticky host flag remains common to later off/on calls. API cold warmup rows are retained. Standard cc regresses2467.548ms paired median,2534.841ms worst; paired inner-command growth median2453.219ms and outside-inner growth median21.003ms are not additive. CLT cost median3.565ms has only4/7 slower pairs, so it is not a guaranteed fixed cost or a proven improvement over E52. Exact cache/IPC effects and cold initialization after a model is already loaded are not isolated.',
           '同工作量、独立新实验：230条记录、44条预热、93组评价配对。CLI每任务新进程，包含宿主保护；API评价是预热后稳态，粘性宿主标记对随后off/on都保持，冷启动预热行仍保留。标准cc逐对中位多2467.548ms、最差2534.841ms；命令内部差值中位2453.219ms、外层差值中位21.003ms，不可相加。CLT中位多3.565ms，只有4/7更慢，不能称固定成本或证明比E52更快。缓存／IPC以及模型已加载后才初始化的冷开销未独立测量。'), '',
        tr('Final acceptance:542 C checks,12 OS-security suites (including effective parent-environment tests), prior12 policy and8 foundation suites under sanitizers,14,357-token Native,16 Stream and72 output cases. The73,880-byte job capacity remains common to both modes; host verification additionally uses at most256KiB transient heap and a trusted fork once per process, not a measured RSS/KV figure. Other same-UID processes are not protected by this flag, argv remains visible, and this is not a VM or universal DLP. Keys must not be supplied as command-line literals. Linux/Windows remain unsupported with default refusal. Previous53 evidence files and38 figure pairs stay unchanged.',
           '最终验收：542项C检查、12组OS安全（含有效父环境对照）、原12组策略／8组基础SAN套件，以及14,357-token Native、16项Stream、72项输出通过。73,880字节任务容量仍为两模式共有；宿主验证另用最多256KiB临时堆和每进程一次可信fork，不是实测RSS/KV。该标记不保护其他同UID进程，argv仍可见，不能把key写进命令行，也不属于VM或通用DLP。Linux/Windows仍无后端、默认拒绝。旧53份证据与38组图保持原字节。'), '',
        tr('All final [samples](data/test-sandbox-host-samples.csv), [pairs](data/test-sandbox-host-pairs.csv), [summary](data/test-sandbox-host-summary.csv), [contract](../design/test-sandbox-v1.md) and [E53 evidence](../evidence/test-sandbox-host-20261101.json). E52 remains below as pre-fix evidence; do not attribute cross-stage timing differences to the security fix.',
           '最终[样本](data/test-sandbox-host-samples.csv)、[配对](data/test-sandbox-host-pairs.csv)、[汇总](data/test-sandbox-host-summary.csv)、[契约](../design/test-sandbox-v1.md)和[E53证据](../evidence/test-sandbox-host-20261101.json)。以下E52是修复前记录，不按跨阶段差值推导修复的性能收益。'), '',
        '## '+tr('E52 — Pre-fix OS isolation and overhead (superseded by E53)', 'E52 — 修复前OS隔离与开销（已由E53取代）'), '',
        tr('Default: workspace content read-only, fresh private temporary writes, and network denied for the command and descendants. Explicit read/write directory and full-network grants are independent; protected names/config/trace remain blocked. Existing file descriptors are closed. Unsupported platforms or preflight/setup failures do not fall back to unrestricted execution. Current backend is macOS Seatbelt; Linux/Windows are pending. Explicit isolation off is the unrestricted compatibility control.',
           '默认工作区正文只读、独立私有临时目录可写、命令及后代禁网。读／写目录和完整联网由启动者独立授权，敏感名称／配置／trace仍拒绝；关闭已有fd。后端不支持或准备／初始化失败不降级到无限制。当前仅macOS Seatbelt，Linux/Windows待做；显式off是取消OS隔离的兼容对照。'), '',
        table(tr(['Complete CLI workload','Off / on median ms','Paired extra ms [min,max]','On slower'],['完整CLI负载','关闭／开启中位ms','逐对额外ms [最小,最大]','开启更慢']),[[r['case'],f"{r['off_wall_median_ms']:.3f} / {r['on_wall_median_ms']:.3f}",f"{r['wall_ms_overhead']['median']:.3f} [{r['wall_ms_overhead']['min']:.3f},{r['wall_ms_overhead']['max']:.3f}]",f"{r['on_slower']}/{r['pairs']}"] for r in e['E52']['summary'] if r['kind']=='cli_timing']), '',
        '![test.run isolation overhead](figures/test-sandbox-overhead.svg)', '',
        tr('Timing is serial and unsanitized:176 command-API rows (8/256 extra fixture files) and54 actual CLI rows, including44 warmups and93 evaluation pairs. CLI uses two scripted HTTP model responses; no inference or real cloud. Positive overhead means isolation is slower. The standard Xcode cc CLI regresses2591.134ms in paired median and5524.787ms worst; paired inner-command growth median2561.604ms, outside-inner growth median17.541ms. These medians are not additive. Warnings show restricted cache/service behavior, but cache versus IPC causes are not isolated. The separate explicit CLT command is measured as a different workload, not silently substituted in production.',
           '计时独占、无SAN：176条命令API记录（8／256个额外语料文件）及54条真实CLI记录，含44条预热和93组评价配对。CLI用两次脚本HTTP模型响应，无推理或真实云端。额外开销为开启−关闭，正值表示更慢。标准Xcode cc完整CLI逐对中位多2591.134ms、最差5524.787ms；命令内部增加的逐对中位2561.604ms，外层差值中位17.541ms，不可直接相加。受限缓存／服务诊断可见，但缓存和IPC成因未独立证明。显式CLT命令作为另一负载实测，没有在生产中偷偷替换编译器。'), '',
        tr('The C job object has a fixed73,880-byte stack capacity in both current off/on paths; this is not added RSS, child peak memory or physical KV. Scanned entries and populated profile bytes are in raw records; files=8/256 counts extra fixtures, not total workspace entries. Time outside the inner command includes setup, sandbox process/application, polling and cleanup; it is not pure Seatbelt compilation time. All API cells and negative pairs are in [samples](data/test-sandbox-samples.csv), [pairs](data/test-sandbox-pairs.csv) and [summary](data/test-sandbox-summary.csv).',
           'C任务结构固定栈容量73,880字节，当前off/on都分配，不能称新增RSS、子进程峰值或物理KV。实际扫描entries及profile实填字节在原始记录；files=8/256是额外语料数，不是工作区全部项。命令外差值包含准备、隔离进程／规则加载、轮询与清理，不等同纯Seatbelt编译。全部API分组与负对见[样本](data/test-sandbox-samples.csv)、[配对](data/test-sandbox-pairs.csv)和[汇总](data/test-sandbox-summary.csv)。'), '',
        tr('Acceptance:542 C checks,11 OS-security suites, prior12 data-policy and8 foundation suites under ASan/UBSan; Native14,357-token,16 Stream and72 output checks. The localhost-only network candidate admitted a non-loopback local interface and was removed: only deny/allow ship. Initial Stream equality failed on timestamped Xcode output; the deterministic fixture explicitly uses CLT while retaining token/fresh-greedy checks. Both failures are retained. Runtime/benchmark code matches the timing archive; the later Stream test-command change is separately identified. Six prior native warnings remain, upstream libraries are not instrumented. This is not a VM or arbitrary-secret DLP; explicit off/inherited secrets/full network grant still require trusted deployment. See [D-EXEC](../design/test-sandbox-v1.md) and [E52 evidence](../evidence/test-sandbox-20261101.json).',
           '验收：542项C检查、11组OS安全套件、原12组数据策略与8组基础套件在ASan/UBSan下通过；Native14,357-token、16项Stream、72项输出通过。候选localhost网络规则放行本机非回环接口，已撤下，只发布deny/allow。首次Stream全文比较受Xcode时间戳输出影响失败，确定性夹具显式用CLT并保留token／fresh-greedy检查；两次失败均保留。运行时／计时程序与归档源码一致，之后的Stream测试命令变化单列。原有6条Native警告保留，上游库未插桩。这不是VM或任意秘密DLP，显式off／凭据继承／完整网络授权仍须可信部署。见[D-EXEC](../design/test-sandbox-v1.md)和[E52证据](../evidence/test-sandbox-20261101.json)。'), '',
        '## '+tr('E51 — Protected files and cloud egress: functional acceptance', 'E51 — 敏感文件与云端外发：功能验收'), '',
        tr('All eight file tools share protected-name, deployed config/trace, descriptor, symlink and hardlink checks. HTTP providers default to unknown scope and cloud egress is denied before connection. Operators explicitly select local/cloud and task/workspace egress; task mode cannot dispatch tools. Tool arguments/results, HTTP requests/responses and decoded model output reject known credentials and common secret patterns. Trace admission/capacity failures preserve existing files. Native prefill has the same content checks.',
           '8个文件工具共用敏感名称、实际配置／trace、目录fd与链接检查。HTTP默认UNKNOWN、云外发在连接前拒绝；启动者显式声明local/cloud及task/workspace，task不派发工具。工具参数／结果、HTTP请求／响应和解码动作拦截已知凭据与常见秘密模式；trace准入／容量失败保留原文件。Native预填充也检查内容。'), '',
        tr('445 policy checks and12 real HTTP/files/process suites pass under ASan/UBSan; the prior eight foundation suites, full default regression,14,357-token Native,16 Stream and72 output checks pass. Normal cloud-authorized read/edit/test and expected access/leak refusals are separate from model quality or performance. The initial added Native test used a stale checkpoint in an assertion; its failed log hash is retained and the corrected test passes. Six existing native harness compiler warnings remain; fixed upstream libraries are not instrumented.',
           '445项策略检查和12组真实HTTP／文件／进程套件在ASan/UBSan下通过；原8组基础套件、完整默认回归、14,357-token Native、16项Stream与72项输出检查通过。正常授权读—改—测与预期拒绝不计模型能力或性能。首次新增Native测试引用旧检查点导致断言失败，保留失败日志哈希，修正测试后通过；6条已有Native harness编译警告保留，固定上游库未插桩。'), '',
        tr('This is bounded admission and common-pattern detection, not universal DLP or an OS sandbox. test.run still has launcher file/network rights; unknown secrets and arbitrary encodings can escape detection. No real cloud calls, direct HTTPS, Windows/CUDA or new speed/memory result. Previous51 evidence files and37 figure pairs are byte-for-byte unchanged. See the [single policy contract](../design/data-policy-v1.md) and [E51 evidence](../evidence/agent-data-policy-20261101.json).',
           '这是有界准入与常见模式检查，不是通用DLP或OS沙箱；test.run仍有启动者文件／网络权限，任意未知秘密或编码可能漏检。未调用真实云端，直接HTTPS、Windows/CUDA与新速度／内存结果均未验收。旧51份证据与37组图逐字节保持。见[唯一策略契约](../design/data-policy-v1.md)和[E51证据](../evidence/agent-data-policy-20261101.json)。'), '',
        '## '+tr('E50 — Agent foundation: functional acceptance', 'E50 — Agent基础能力：功能验收'), '',
        tr('Added an opt-in guarded single-line editor, minimal child-process environment by default in the CLI, and a loopback-only llm.local text helper. Eight scripted two-provider HTTP suites pass under ASan/UBSan, alongside the default regression, edit/process sanitizers,14,357-token Native,16 Stream checks and72 tool-output cases. Helper responses are data, not actions; credentials and task quotas are separate. No new performance or real cloud/model-quality result.',
           '新增仅随写权限挂载的单行匹配编辑、CLI默认最小子进程环境，以及仅回环的llm.local文本辅助。8组双端点HTTP桩验收在ASan/UBSan下通过，默认回归、编辑／进程sanitizer、14,357-token Native、16项Stream和72项工具输出检查通过。辅助结果是数据，不是动作；认证和任务配额独立。没有新增性能或真实端云／模型质量结论。'), '',
        tr('Historical E50 limits (file/egress admission is added in E51): no OS sandbox, universal sensitive-file policy, atomic file CAS, direct HTTPS, automatic routing, cloud SSE or shared Native KV for the HTTP helper. Existing writer paths have not all migrated to descriptor-based traversal. Six pre-existing compiler warnings remain in the native harness; no sanitizer errors were observed. See the [tool contract](../basic-agent.md), [hybrid contract](../design/hybrid-v1.md) and [functional evidence](../evidence/agent-foundation-20261101.json).',
           'E50历史边界（文件／外发准入见E51）：当时尚无OS沙箱、统一敏感文件策略、文件原子CAS、直接HTTPS、自动路由、云SSE或HTTP辅助共享Native KV；旧写入路径尚未全部迁移为目录fd遍历。Native harness保留6条已有编译警告，未发现sanitizer错误。见[工具契约](../basic-agent.md)、[协同契约](../design/hybrid-v1.md)和[功能证据](../evidence/agent-foundation-20261101.json)。'), '',
        '## '+tr('Results at a glance', '关键结果'), '',
        table(tr(['Experiment','Matched comparison','Observed result','Scope'], ['实验','同组对照','观测结果','范围']), [
            ['E49', 'off → existing growth; paced tools', '104.276 / 67.290 ms paired task savings', tr('Seven pairs per fixture, all faster; scripted model actions, resident KV.', '两负载各7对且全快；脚本选动作，KV常驻。')],
            ['E49', 'growth → 1536-byte coarse trial', '54.667 / 3.009 ms paired task regressions', tr('Failed optimization; defaults unchanged. Full burst/marker negatives below.', '失败优化，默认不变；下文保留突发和marker负结果。')],
            ['E47', 'off → thread-only control', '1868.877 ms worst task regression', tr('No tool-window GPU prefill; tool/system variation remains unresolved.', '工具窗没有GPU预填充，工具／系统波动仍未解决。')],
            ['E09', 'normalized_json → jinja_values', '511.7 → 141.3 KiB temporary heap', tr('14,504 logical tokens; n=3. About 370 KiB absolute; RSS unchanged.', '14504 个逻辑 token，n=3；绝对量约370 KiB，RSS未下降。')],
            ['E07–09', '8 branches × 6,000-token prefix', '48,000 logical → 6,000 stored IDs', tr('Shared token pool; physical KV is a separate metric.', '共享token块池，物理KV另计。')],
            ['E46', 'batch capacity 1024 → 640', '597.50 → 373.44 MiB Metal compute reservation', tr('Default512 is298.75MiB; KV remains896MiB; speed can regress.', '默认512为298.75MiB；KV仍896MiB，速度可能回退。')],
        ]), '',
        tr('Paired task savings/regressions, worst pairs and allocation measurements are labeled separately above. Detailed tables retain every comparison and observed range. Whiskers are ranges, not confidence intervals. Gains from different experiments must not be added or multiplied.',
           '上表分别标明任务配对收益／回退、最差负对与分配测量；下文保留全部对照和观测范围。图中须线是范围，不是置信区间；不同阶段收益不能相加或连乘。'), '',
        '## '+tr('Environment and evidence coverage', '环境与证据范围'), '',
        table(tr(['Component','Recorded configuration'], ['组件','已记录配置']), [
            ['Host', 'Apple M5 · 16 GiB unified memory · macOS arm64 · Metal'],
            ['llama.cpp', '`b10938` · `f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93`'],
            ['Model', '`Qwen3-0.6B-Q8_0.gguf` · 654,302,880 file bytes'],
            ['Model SHA-256', '`710d7b1aa4e2ae03238a9e65e82f48cfa70edf501becae8979c35acf5830e1ed`'],
            ['Template SHA-256', '`57f1fd00f0013a2be96aa79b857391f27e23df5b5f847072b524c897e24d0361`'],
            ['Execution', '4 CPU threads · batch 512 · FP16 KV · warm runs'],
            ['KV allocation', 'E01–02: 3328 tokens / 364 MiB; E05–06, E10–11, E13–19: 8192 / 896 MiB; E07–09: 16384 / 1792 MiB'],
        ]), '',
        tr(f'{len(catalog)} evidence files are indexed below. {raw_files} contain {total} raw records, including metadata, correctness, file timelines and cost-estimation samples; this is **not {total} independent latency samples**. Functional, sanitized-summary and reported-only evidence remain separate. Source hashes identify the measured revisions.',
           f'下表索引 {len(catalog)} 份证据。其中 {raw_files} 份共含 {total} 条原始记录，包含元数据、正确性、文件时间线和耗时估算样本，**不等于 {total} 个独立延迟样本**。功能验收、脱敏摘要与仅文档读数分开。源码哈希对应各自实测版本。'), '',
        table(['ID', tr('Experiment','实验'), tr('Evidence class','证据等级'), tr('Records','记录数')],
              [[c['id'], f"[{c['title']}](../../{c['file'].removeprefix('docs/')})".replace('../../evidence/', '../evidence/'), c['evidence_level'], c['raw_records']] for c in catalog]), '',
        '## '+tr('E01–02 · direct API feasibility', 'E01–02 · 直接 API 可行性'), '',
        tr('E01 starts from the same 2,048-token warm prefix and appends 128 tokens six times. The fair comparison is against existing prefix reuse (`cached_scan`). The cold run deliberately recomputes all history and is an upper-bound control.',
           'E01 从相同的 2048-token 暖前缀出发，六次各追加 128 token。主要基线是已有前缀复用的 `cached_scan`。`cold` 故意重复计算全部历史，只是上界对照。'), '',
        table(['Mode', 'Frontend ms', 'Total ms', 'Tokenized', 'Evaluated', 'n'], [
            [mode, cell('E01','frontend_ms',kind='prefix',mode=mode), cell('E01','wall_ms',kind='prefix',mode=mode),
             int(stat('E01','tokenized_tokens',kind='prefix',mode=mode)['median']), int(stat('E01','evaluated_tokens',kind='prefix',mode=mode)['median']), 5]
            for mode in ['cold','cached_scan','explicit_delta']]), '',
        tr('A standalone scan of 2,688 token IDs took 0.649 µs per scan in a 20,000-iteration microbenchmark. Avoiding retokenization and materialization matters more than removing this scan at this scale. Max logit difference was zero in the recorded prefix/stream/fork/state controls; a changed-token negative control changed logits by 15.410506, and explicit rollback again matched a fresh run.',
           '独立微测中扫描 2688 个 token ID，20000 次循环的每次耗时为 0.649 µs。在这个尺度，避免重复分词与物化比省去扫描更重要。前缀／流式／分支／状态对照的最大 logit 差为 0；修改 token 的负对照产生 15.410506 差值，显式回退后重新匹配全新计算。'), '',
        table(['ID / gap', 'Mode', 'Local compute ms', 'After-input ms', 'Total ms', 'n'], [
            [f'{eid} / {gap} ms',mode,cell(eid,'compute_ms',kind='stream',gap_ms=gap,mode=mode),
             cell(eid,'post_input_ms',kind='stream',gap_ms=gap,mode=mode),cell(eid,'wall_ms',kind='stream',gap_ms=gap,mode=mode),5 if eid=='E01' else 3]
            for eid,gap in [('E01',0),('E01',20),('E02',200)] for mode in ['wait_all','coalesced_128','eager_32']]), '',
        tr('These runs replay already-tokenized arrivals: 512 new tokens in 32-token chunks. They do not include cloud transport, chat rendering, or generation. E02 has raw samples but no recorded benchmark source hash/snapshot. With no arrival gap, eager 32-token decoding is 2.24× slower than waiting. A longer source window can hide preparation, but cannot save more absolute work than the remaining critical path.',
           '这里回放的是已经分词的输入：512 个新 token，每段 32 个。不含云端传输、聊天模板或生成。E02 保留原始样本，但没有当时的源码哈希／快照。无输入间隔时，32-token 急切解码比等待慢 2.24 倍。较长输入窗口有利于隐藏准备工作，但绝对节省量仍受关键路径限制。'), '',
        table(['Operation', 'Time ms / bytes', 'n'], [
            ['Share 2048-token prefix (`seq_cp`)', cell('E01','fork_ms',precision=3,kind='branch'), 5],
            ['Recompute same prefix', cell('E01','recompute_prefix_ms',kind='branch'), 5],
            ['Shared prefix + 128-token suffix', cell('E01','fork_then_suffix_ms',kind='branch'), 5],
            ['Recompute full branch', cell('E01','recompute_full_ms',kind='branch'), 5],
            ['Export in-memory state', cell('E01','export_ms',kind='state'), 5],
            ['Restore in-memory state', cell('E01','restore_ms',kind='state'), 5],
            ['Serialized state size', '234,906,296 bytes (224.024 MiB)', 5],
        ]), '',
        tr('Prefix sharing uses llama.cpp’s existing same-pool sequence-copy API. In-memory state restore is a different experiment from E10 file restore. Removing a sequence did not shrink the preallocated 364 MiB KV buffer or measured RSS.',
           '前缀共享使用 llama.cpp 已有的同池序列复制 API。内存状态恢复与 E10 文件恢复是不同实验。删除序列没有缩小预分配的 364 MiB KV buffer，实测 RSS 也未下降。'), '',
        '## '+tr('E05–06 · chat frontend', 'E05–06 · 聊天前端'), '',
        tr('Each sample totals six tool-result appends. E05 conservatively replays three boundary tokens per round: 606 versus 588 evaluated tokens. Template rendering still sees the full transcript. E06 adds cached parsing/preparation of the verified template; it is a separate same-run comparison, not a cumulative speedup against E01.',
           '每个样本统计六轮工具结果追加。E05 每轮保守重算 3 个边界 token，所以 evaluated 为 606 对 588；模板仍完整渲染历史。E06 进一步缓存已验收模板的解析准备，它是独立的同组对照，不能和 E01 叠加计算。'), '',
        table(['ID', 'Prefix tokens', 'Mode', 'Frontend ms', 'Total ms', 'Tokenized / evaluated', 'n'], [
            [eid,int(stat(eid,'prefix_tokens',prefix_lines=prefix,mode=mode)['median']),mode,
             cell(eid,'front_ms',prefix_lines=prefix,mode=mode),cell(eid,'wall_ms',prefix_lines=prefix,mode=mode),
             f"{int(stat(eid,'tokenized',prefix_lines=prefix,mode=mode)['median'])} / {int(stat(eid,'evaluated',prefix_lines=prefix,mode=mode)['median'])}",5]
            for eid,modes in [('E05',['full_cached','native_checkpoint']),('E06',['full_cached_control_0','full_cached_control_1','native_checkpoint','native_prepare_cache'])]
            for prefix in [16,96] for mode in modes]), '',
        tr('E05 does not establish a stable overall speedup. E06’s 1,225-token case reduced frontend median by 80.7%, while total median fell 7.8% (376.843 → 347.468 ms) with overlapping observed ranges. This is warm preparation, not complete generation TTFT.',
           'E05 尚不能证明稳定的整体提速。E06 的 1225-token 档前端中位数下降 80.7%，总耗时中位数下降 7.8%（376.843→347.468 ms），观测范围仍重叠。这是暖态准备耗时，不是完整生成 TTFT。'), '',
        '## '+tr('E07–09 · context storage and temporary memory', 'E07–09 · 上下文存储与临时内存'), '',
        tr('Canonical token history is stored in one cxf block pool; branches reference shared prefixes. Raw source text, token IDs, and KV are distinct required representations. The whole pipeline is not a single physical copy. At 14,504 logical tokens, 14,511 IDs are physically retained (seven boundary-tail IDs), with 59,392 bytes of token capacity and 65,260 bytes of cxf allocations.',
           '规范 token 历史存于一个 cxf 块池，分支引用共享前缀。原始文本、token ID 与 KV 是不同的必要表示，不能宣称整条链路只有一份物理数据。14504 个逻辑 token 对应实际保存 14511 个 ID（含 7 个边界尾部 ID）、59392 字节 token 容量与 65260 字节 cxf 分配。'), '',
        table(['State', 'Logical token references', 'Stored IDs', 'Token capacity bytes', 'cxf bytes', 'New decode tokens'], [
            ['8 shared branches',48000,6000,24576,30444,0],
            ['Each appends 32 tokens',48256,6256,31744,37612,256],
            ['All sessions closed',0,0,0,0,'—'],
        ]), '',
        tr('The 48,000 references fit in a shared 16K pool; this is not a measured comparison against eight independent KV allocations. That 16K FP16 KV pool remains 1,792 MiB (112 KiB per configured token for this model). Token storage is small compared with KV.',
           '48000 个引用可放在共享的 16K 池中；没有实测八套独立 KV 分配作为对照。16K FP16 KV 池仍为 1792 MiB（该模型每个配置 token 为 112 KiB）。token 存储远小于 KV。'), '',
        '![Temporary heap and preparation trade-offs](figures/frontend-memory.svg)', '',
        tr('Temporary heap = max(0, sampled process malloc peak − heap before the prepare call). macOS 200 µs sampling plus stage probes can miss short peaks; n=3, warm repeated prepares. It excludes existing model/KV and is neither total request peak nor VRAM. Memory and timing trials are separate.',
           '临时堆 = max(0，prepare 调用中的采样进程 malloc 峰值 − 调用前堆)。macOS 以 200 µs 采样并插入阶段探针，可能漏掉短峰值；n=3、暖态重复准备。不含已存在的模型／KV，不是完整请求峰值或显存。内存与计时分开采样。'), '']
    for eid,modes,desc in [
        ('E07',['old_lifetimes','early_release'],tr('Release request/DOM/message temporaries earlier.', '提前释放请求／DOM／消息临时对象。')),
        ('E08',['request_json','direct_messages'],tr('Borrowed messages; baseline already has early release.', '借用消息；基线已经提前释放临时对象。')),
        ('E09',['normalized_json','jinja_values'],tr('Combined direct Jinja values, direct output collection, and bounded tokenizer scratch.', '直接 Jinja 值、直接输出收集、有界分词缓冲的组合改动。'))]:
        lines += ['### '+eid, '', desc, '',
            table(['Shape / size', 'Result', 'Mode', 'Extra heap KiB', 'Prepare wall ms', 'n'], [
                [f'{shape} / {size}', 'OK' if stat(eid,'rc',kind='memory',shape=shape,size=size,mode=mode)['median']==0 else 'FULL (expected rejection)',mode,
                 cell(eid,'heap_extra_bytes',scale=1024,kind='memory',shape=shape,size=size,mode=mode),
                 cell(eid,'wall_ms',kind='timing',shape=shape,size=size,mode=mode) if samples(e,eid,kind='timing',shape=shape,size=size,mode=mode) else 'not timed',3]
                for shape,size in sorted({(r['shape'],r['size']) for r in samples(e,eid,kind='memory')}) for mode in modes]), '']
    lines += [tr('Sizes for single_text are fixture word counts, not actual model tokens; tool_turns sizes count tool records. FULL rows are rejected inputs, never successful long-context acceptance. E08’s long-text heap worsened (304.6 → 321.9 KiB); E09’s 7.3K-token heap also worsened (67.1 → 84.0 KiB), and its 64K-word rejection uses 64 KiB more scratch. E09’s long-text prepare time was 34.581 → 35.085 ms, with no stable overall speedup. Whole RSS stayed around 2480 MiB: the 72.4% reduction concerns about 370 KiB of temporary heap only.',
        'single_text 的 size 是夹具单词数，不是实际模型 token 数；tool_turns 是工具记录条数。FULL 行是被拒绝输入，不能算成功长上下文验收。E08 长文本临时堆反而增加（304.6→321.9 KiB）；E09 的 7.3K-token 档也增加（67.1→84.0 KiB），64K-word 拒绝档多占 64 KiB 缓冲。E09 长文本准备耗时 34.581→35.085 ms，没有稳定的整体提速。整体 RSS 约 2480 MiB，72.4% 降幅仅涉及约 370 KiB 的临时堆。'), '',
        '## '+tr('E10 · earlier KV restore', 'E10 · 提前恢复 KV'), '',
        tr('Restore the same evicted prefix from a private sequence file either after assembly (`late_hint`) or concurrently with assembly / a controlled wait (`early_hint`). n=7 per mode. Same live engine, session, revision, and canonical token pool; snapshot token_count=0. OS file cache is warm; storage is not a cold-SSD benchmark.',
           '同一前缀被逻辑逐出后，从私有序列文件恢复。`late_hint` 在上下文装配后恢复；`early_hint` 与装配／受控等待重叠。每种模式 n=7；同一存活引擎、会话、修订号与 token 池，快照 token_count=0。OS 文件缓存暖态，不是冷 SSD 基准。'), '',
        table(['Words / new tools / history / window', 'Mode', 'Assembly ms', 'Actual overlap ms', 'After-submit prepare ms', 'After-submit first token ms', 'Total first token ms', 'n'], [
            [f'{w} / {r} / {h} / {gap} ms',mode,
             *[cell('E10',field,kind='timing',words=w,records=r,history_records=h,window_ms=gap,mode=mode)
               for field in ['assembly_ms','overlap_ms','post_submit_prepare_ms','post_submit_first_token_ms','total_first_token_ms']],7]
            for w,r,h,gap in [(4096,1,0,0),(1024,1,128,0),(1024,128,0,0),(4096,1,0,25),(4096,1,0,100),(4096,1,0,250)]
            for mode in ['late_hint','early_hint']]), '',
        tr('Short plain assembly (~0.26 ms) did not improve total latency (80.635 → 81.361 ms). Existing dense history improved median (135.265 → 125.488 ms), but only 5/7 pairs were faster and early max was 286.886 ms. Heavy new prefill worsened (2757.792 → 2858.619 ms). At the synthetic 100 ms window, actual overlap was 51.206 ms [45.734–58.911]. Total median differences also include variable restore durations; they are not pure overlap savings.',
           '普通装配约 0.26 ms，总延迟未改善（80.635→81.361 ms）。已有密集历史的中位数改善（135.265→125.488 ms），但只有 5/7 对更快，提前组最大值达 286.886 ms。大量新 prefill 的一组反而变慢（2757.792→2858.619 ms）。100 ms 人工窗口中，实际重叠为 51.206 ms [45.734–58.911]。两组恢复耗时本身有波动，总中位数差不能全部归因于重叠。'), '',
        tr('The 4,257-token snapshot is 465.66 MiB; observed saves cost 59.6–157.6 ms, excluded from restore-stage comparisons. No fsync, durable recovery, external snapshot import, physical KV-buffer shrinking, or automatic eviction prediction is claimed. Queue/ticket/snapshot limits and cancellation/stale-revision guards are tested.',
           '4257-token 快照为 465.66 MiB，观测保存成本为 59.6–157.6 ms，恢复阶段对照不含这部分。不宣称 fsync 持久化、崩溃恢复、外部快照导入、物理 KV buffer 缩容或自动逐出预测。队列／票据／快照上限和取消／过期修订保护已测试。'), '',
        '## '+tr('E11 · streaming input, prefill and file tools', 'E11 · 流式输入、预填充与文件工具'), '',
        '![Streaming preparation results](figures/stream-latency.svg)', '',
        tr('Six controlled cases × three modes × seven repeats = 126 timing samples, plus 63 file timelines and two status records. Source: 16 immutable semantic units + an end control, wire chunks ≤7 bytes. End arrives immediately after the last payload; there is no extra EOF gap. Initial 538-token context/model load are excluded. Each payload is a complete local user-message unit, not an arbitrary append into one message.',
           '6 个受控场景 × 3 种模式 × 7 次重复 = 126 个计时样本，另有 63 条文件时间线与 2 条状态记录。输入为 16 个不可变语义单元加结束帧，线缆分块不超过 7 字节。结束帧紧跟最后一段，无额外 EOF 间隔。模型加载与初始 538-token 上下文不计入。每段是独立、完整的本地 user-message 单元，不是随意追加进同一消息。'), '',
        tr('`wait_all`: wait for complete source/file callbacks, then prepare. `stream_coalesced`: prepare complete units with a 128-token minimum batch. `stream_eager`: flush smaller updates. All modes hold final event boundaries and input token counts equal. File case: three C-source chunks, file_end at sequence 4, then 12 text units; the deployment-fixed test command compiles and runs the complete file.',
           '`wait_all`：等完整输入／文件处理后再准备。`stream_coalesced`：完整单元按最小 128-token 批量预填充。`stream_eager`：更小更新即刷新。三种模式的最终事件边界与输入 token 数相同。文件场景先传三段 C 源码、序号 4 的 file_end，再传 12 段文本；部署时固定的测试命令编译并运行完整文件。'), '',
        table(['Scenario / gap', 'Mode', 'Total ready ms', 'After-input ready ms', 'Local prefill ms', 'Input decode calls', 'n'], [
            [f'{scenario} / {gap} ms',mode,
             cell('E11','total_ready_ms',kind='timing',scenario=scenario,gap_ms=gap,mode=mode),
             cell('E11','post_input_ready_ms',kind='timing',scenario=scenario,gap_ms=gap,mode=mode),
             cell('E11','prefill_ms',kind='timing',scenario=scenario,gap_ms=gap,mode=mode),
             cell('E11','input_decode_calls',kind='timing',scenario=scenario,gap_ms=gap,mode=mode),7]
            for scenario in ['text_prefill','complete_file_test'] for gap in [0,20,100]
            for mode in ['wait_all','stream_coalesced','stream_eager']]), '',
        tr('With a 100 ms gap, the file tool finished before input end in all seven streaming runs, and in none of the wait-all runs. At 20 ms it did not finish before end, but some execution was hidden. Coalesced mode was faster than wait-all in all seven pairs for text/file cases at 20/100 ms; seven pairs do not establish p95/p99 or operational stability. No-gap text did not improve. No-gap file timing is noisy, including a coalesced maximum of 1,300.267 ms.',
           '100 ms 间隔时，两种流式模式的七次文件工具均在输入结束前完成，wait_all 均未提前完成。20 ms 时工具尚未提前完成，但执行已部分重叠。文本／文件在 20／100 ms 档，合批模式均为 7/7 对更快；七对不能证明 p95/p99 或运行稳定性。无间隔纯文本未改善；无间隔文件波动很大，合批组最大值达 1300.267 ms。'), '',
        '![Latency versus execution trade-off](figures/stream-tradeoff.svg)', '',
        tr('For pure text at 100 ms, all modes evaluate 701 input tokens. Input decode calls rise 2 → 6 → 16; cumulative local prefill execution rises 158.956 → 259.494 → 396.539 ms while post-input wait falls 161.341 → 35.166 → 28.473 ms. The latency gain buys overlap with more small-batch execution; there is no FLOP/energy measurement. Some file/render wall times are large and variable; contention has not been profiled.',
           '纯文本 100 ms 档三种模式均计算 701 个输入 token。输入 decode 调用由 2→6→16，累计本地 prefill 执行由 158.956→259.494→396.539 ms，同时输入后等待降为 161.341→35.166→28.473 ms。延迟改善伴随更多小批次执行；未测 FLOP／能耗。部分文件／渲染墙钟时间很大且波动，尚未剖析争用原因。'), '',
        tr('“Ready” means full source + valid current-version receipts + assistant header have KV, before the final callback. The callback performs a test-only full-tokenization oracle and at most 16 preview tokens; first-token/output fields include that oracle overhead and are not summary-quality or full-generation benchmarks. All such fields remain available in the raw data and metrics CSV.',
           '“Ready” 指完整输入、当前有效版本收据和 assistant header 都已形成 KV，尚未进入最终回调。回调包含测试用全量分词 oracle 和最多 16-token 预览；first-token／output 字段含 oracle 开销，不是总结质量或完整生成基准。所有字段仍保留在原始数据与指标 CSV 中。'), '',
        '## '+tr('Correctness, capability and untested scope', '正确性、能力与未验证项'), '',
        table(['Category', 'Result', 'Evidence / scope'], [
            ['Native context/chat', 'PASS', 'E03–04, E07–11; full-token and greedy oracles, rollback, budgets, failure recovery'],
            ['Scripted tool executor', 'PASS', 'E04; read → compile FAIL → write → compile PASS → read; actions supplied by test'],
            ['KV worker / stream', 'PASS', 'E10–11; cancellation, stale versions, bounded queues, cleanup, file feedback before end'],
            ['CLI and default regression', 'PASS', 'E11; replay 6 cases, native 5 cases, make test; expected nonzero exits are intentional'],
            ['ASan / UBSan', 'PASS (partial instrumentation)', 'cxf/adapters instrumented; prebuilt llama/common/Metal libraries excluded'],
            ['Real model: one file read', 'PASS, n=1', 'E04; two calls, receipt-based answer'],
            ['Real model: instructed C repair', 'FAIL, n=1', 'E04; FORMAT at first action, zero tools dispatched'],
            ['Historical HTTP C repair', 'FAIL, two individual probes', 'E12; sanitized summaries; earlier protocol, no independently passing final program'],
            ['Windows/CUDA, live cloud SSE, automatic agentctl integration', 'NOT VALIDATED', 'Host/replay interfaces only; second machine acceptance pending'],
            ['Physical KV release, cold SSD, tail stability, general coding/summarization', 'NOT VALIDATED', 'Do not extrapolate the latency/temporary-heap results'],
        ]), '',
        tr('See [validation.csv](data/validation.csv) for individual gates. No global “pass percentage” combines model capability, expected rejection tests, and implementation correctness.',
           '逐项结果见 [validation.csv](data/validation.csv)。不把模型能力、预期拒绝测试和实现正确性合成一个“总通过率”。'), '',
        '## '+tr('E13 · calibrated service-time estimation','E13 · 本机耗时测算'), '',
        tr('A standalone 3,120-byte C estimator predicts warm-prefill service time using batch-call count, new tokens and attention-pair work proxies. The machine/runtime/model fingerprint chooses a profile; hardware names do not supply measured throughput. No inference or scheduling behavior changes.',
           '独立 C 估算器固定占 3120 字节，用批次调用数、新 token 和 attention-pair 工作量特征估计暖态 prefill。机型／运行时／模型指纹用于隔离 profile，不凭机型填写吞吐；未改变推理或调度行为。'), '',
        tr('63 calibration samples: prefixes 0/2048/6144 × new tokens 32/128/512 × 7. Evaluation uses 84 samples on different shapes: prefixes 0/1024/4096 × 16/64/256/768 × 7. The fixed token/s baseline uses all calibration samples. Frozen uses no evaluation labels; online predicts each row before observing it. Each tested shape is warmed outside timing; model load and prefix setup are excluded.',
           '63 条标定：前缀 0/2048/6144 × 新 token 32/128/512 × 7。84 条评价使用不同形状：前缀 0/1024/4096 × 16/64/256/768 × 7。固定 token/s 基线也使用全部标定数据；冻结模型不用评价标签；在线每条先预测再观察。各形状预热、模型加载和前缀建立不计入服务时间。'), '',
        '![Prediction error and online correction](figures/cost-estimation.svg)', '',
        table(['Mode','Group','n','MAE ms','WAPE %','MAPE %','Max abs error ms','Signed bias ms'],[
            [r['mode'],r['group'],r['samples'],f"{r['mae_ms']:.3f}",f"{r['wape_percent']:.2f}",f"{r['mape_percent']:.2f}",f"{r['max_abs_error_ms']:.3f}",f"{r['mean_signed_error_ms']:.3f}"]
            for r in e['E13']['prediction_summary']]), '',
        tr('MAE is mean absolute error; WAPE = sum absolute errors / sum actual times; MAPE averages per-sample relative errors. Positive signed bias means overestimated duration, which would make a deadline policy start earlier. Online correction is prequential learning, not an entirely untouched holdout. “Inside domain” is only a range check, not proof of accuracy; half the evaluation rows are outside the frozen token-size range.',
           'MAE 为平均绝对误差；WAPE=绝对误差总和/实际耗时总和；MAPE 为逐样本相对误差的平均。正 bias 表示耗时高估，用于提前量会更早启动。在线纠正会学习先前评价样本，属于先预测后学习；不是全程不接触评价数据。域内只按范围判断，不保证准确；评价中一半超出冻结模型的新 token 范围。'), '',
        table(['Prefix','New tokens','Actual ms median [min–max]','Fixed / frozen / online MAE ms','n'],[
            [p,n,cell('E13','wall_ms',scenario='evaluation',prefix_tokens=p,new_tokens=n),
             ' / '.join(f"{statistics.mean(r[m+'_abs_error_ms'] for r in samples(e,'E13',scenario='evaluation',prefix_tokens=p,new_tokens=n)):.2f}" for m in ['fixed','frozen','online']),7]
            for p in [0,1024,4096] for n in [16,64,256,768]]), '',
        tr('Estimator overhead, measured separately (10 batches; timings per call):','估算器开销单独测量（10 组，折算每次调用）：'), '',
        table(['Operation','µs median [min–max]'],[
            ['predict',cell('E13','predict_us',precision=4,kind='estimator_overhead')],
            ['observe/refit',cell('E13','observe_us',precision=4,kind='estimator_overhead')]]), '',
        tr('The model-structure formula gives 114,688 bytes (112 KiB) of FP16 KV payload per token: 28 layers × 8 KV heads × (128 K + 128 V) × 2 bytes. This is model-specific payload, not whole-process memory. The rolling window holds 64 numeric observations and does no heap allocation. Remaining maximum errors require explicit scheduling margins; lower prediction error is not measured inference speedup. Cold start, restore I/O, queue time, agent ETA, arbitrary-program complexity and Windows/CUDA remain unmeasured.',
           '模型结构公式给出每 token 114688 字节（112 KiB）的 FP16 KV payload：28 层×8 KV heads×(128 K+128 V)×2 字节。这是该模型的 payload，不是进程内存。窗口最多 64 条数值观测，无堆分配。仍有较大的最大误差，后续调度必须留余量；误差降低不等于已实测推理加速。冷启动、恢复 I/O、排队、Agent ETA、一般程序复杂度和 Windows/CUDA 均未测算。'), '',
        tr('Independent C unit tests, ASan/UBSan and default regression passed. Real-model checks cover canonical tokens, exact new-token/batch counts and 21 fresh-KV greedy shape comparisons. See [D-COST](../design/cost-estimator-v1.md); raw predictions and failures are preserved in E13.',
           '独立 C 单测、ASan/UBSan 与默认回归通过；真实模型核对 canonical token、准确新增 token／batch 数，以及 21 种形状的从头 KV greedy 结果。见 [D-COST](../design/cost-estimator-v1.md)，逐条预测与反例保留在 E13。'), '',
        '## '+tr('E14 · hardware Roofline estimation','E14 · 硬件 Roofline 公式对照'), '',
        tr('The standard GEMM 2MNK count and per-operation max(F/P, B/BW) Roofline are now implemented as an optional C estimator. The Qwen3 GGUF supplies actual matrix dimensions and Q8_0 bytes. New measurements use the same 63/84 calibration/evaluation grids as E13, with five predictions per measured job. E13 remains immutable; comparisons below are within E14 only.',
           '新增可选纯 C 估算器，采用标准 GEMM 的 2MNK 和逐算子 max(F/P, B/BW) Roofline；Qwen3 GGUF 提供实际矩阵尺寸及 Q8_0 字节。新测量沿用 E13 的 63/84 标定／评价网格，每个实测任务同时比较五种预测。E13 保持原样；下面只在 E14 内作比较。'), '',
        table(['Same GGML/Metal primitive','Effective rate','Samples'],[
            ['Q8_0 GEMM K1024 / N3072 / M512',f"{stat('E14','linear_flops_s',kind='hardware_profile')['median']/1e12:.3f} TFLOP/s",7],
            ['F16 GEMM K128 / N4096 / M512',f"{stat('E14','attention_flops_s',kind='hardware_profile')['median']/1e12:.3f} TFLOP/s",7],
            ['64 MiB copy (read + write)',f"{stat('E14','bandwidth_bytes_s',kind='hardware_profile')['median']/1e9:.3f} GB/s",7]]), '',
        tr('These are synchronized wall-clock microprobe rates after two warmups, not vendor peak specifications. GEMM FLOPs omit quantization instruction work. F16 GEMM is only an attention-throughput proxy; actual fused attention has different utilization and IO. Traffic assumes one KV pass per chunk; normalization, RoPE and activation work are omitted. This is not a verified physical latency lower bound. Sources: [GEMM](https://docs.nvidia.com/deeplearning/performance/dl-performance-matrix-multiplication/index.html), [Roofline](https://docs.nvidia.com/nsight-compute/ProfilingGuide/index.html#roofline-charts), [FlashAttention IO](https://arxiv.org/abs/2205.14135).',
           '有效速率来自两轮预热后的同步墙钟微测，不是厂商峰值。GEMM FLOPs 未计量化指令；F16 GEMM 仅代理 attention 吞吐，实际融合 kernel 的利用率和 IO 不同。访存假设每 chunk 一次 KV 读取，省略 norm、RoPE 和激活，因此不是已验证的物理耗时下界。来源：[GEMM](https://docs.nvidia.com/deeplearning/performance/dl-performance-matrix-multiplication/index.html)、[Roofline](https://docs.nvidia.com/nsight-compute/ProfilingGuide/index.html#roofline-charts)、[FlashAttention IO](https://arxiv.org/abs/2205.14135)。'), '',
        '![Raw and calibrated Roofline errors](figures/roofline-estimation.svg)', '',
        table(['Mode','Group','n','MAE ms','WAPE %','MAPE %','Max abs error ms','Signed bias ms'],[
            [r['mode'],r['group'],r['samples'],f"{r['mae_ms']:.3f}",f"{r['wape_percent']:.2f}",f"{r['mape_percent']:.2f}",f"{r['max_abs_error_ms']:.3f}",f"{r['mean_signed_error_ms']:.3f}"]
            for r in e['E14']['prediction_summary']]), '',
        tr('Raw Roofline is substantially worse: the current combination of rate and traffic/operator proxies does not transfer directly to inference; individual error sources have not been isolated. Calibration uses three nonnegative coefficients for linear time, attention time and decode calls, trained only on the same 63 labels as the original frozen three-parameter model. MAE 5.281 vs 5.526 ms is a small single-run difference, not evidence of a stable advantage. Original online prediction remains better at 3.931 ms, but learns prior evaluation labels. The raw negative result is retained; no held-out tuning or replacement run was used.',
           '原始 Roofline 明显更差，表明当前速率与流量／算子近似组合不能直接预测，尚未拆分各误差来源。校准用 linear 耗时、attention 耗时、decode 调用数三个非负系数，只使用与原三参数冻结模型相同的 63 条标签。MAE 5.281 对 5.526 ms 只是单次运行的小差异，不能说明有稳定优势。原在线预测仍更好，为 3.931 ms，但会学习先前评价标签。保留原公式的负结果，没有按评价数据调参或换轮次挑成绩。'), '',
        tr('One-chunk raw estimation overhead: ','单 chunk 原公式估算开销：')+cell('E14','estimate_us',precision=4,kind='roofline_overhead')+' µs; '+tr('10 batches of 5,000 calls. Calibrated prediction/refit overhead was not separately timed. Calibration state is 3,120 bytes per model; no heap or context copy. All 21 fresh-KV greedy shape checks, canonical tokens, exact token/batch counts, unit tests, ASan/UBSan and default regression passed. Scheduling is unchanged; lower prediction error is not inference speedup.',
           '10 组，每组 5000 次。校准预测／refit 的开销本轮未单独计时；每份校准状态 3120 字节，无堆分配或上下文副本。21 形状从头 KV greedy、规范 token、准确 token／batch 计数、单测、ASan/UBSan 和默认回归通过。未改变调度；预测误差降低不等于推理提速。'), '',
        '## '+tr('E15 · diagnosing and correcting the raw formula','E15 · 原公式偏差排查与修正'), '',
        tr('An independent Python recomputation matches all 147 E14 FLOP/byte/time records: no 2MNK arithmetic or unit-conversion defect was found. Source inspection of pinned Qwen3 shows a real work-model omission: the final layer selects requested output rows before its FFN. The new optional last_layer_ffn_tokens field uses 1 for this native path; zero retains legacy behavior and requires callers to recompile. No inference code or scheduling was changed.',
           '独立 Python 复算与 E14 的147条 FLOP／字节／时间记录一致，未发现 2MNK 算术或单位换算错误。固定版本 Qwen3 源码确认实际算量描述有缺口：最后一层在 FFN 前选择输出行。新增可选 last_layer_ffn_tokens，当前原生路径显式传1；零值保留旧口径，调用者需重编译。没有修改推理执行或调度。'), '',
        tr('Rate diagnosis uses dependent graphs of depths 1 and 16, distinct weight/KV buffers per stage, two warmups and seven retained synchronized wall times. Rate = extra work / extra median duration; overlapping depth ranges reject the probe. Q8/F16 matmuls alternate transposed dimensions. Attention now uses dense ggml_flash_attn_ext with actual head-interleaved strides, F32 Q/accumulation, FP16 KV, Hq16/Hkv8, dk=dv128, prefix2048/new512 and n_kv_max=0. A development probe incorrectly set a sparse hint; it was corrected before the formal run and remains excluded in the inventory.',
           '速率诊断采用深度1／16的依赖图，每级独立 weight／KV buffer，预热2次后保留7次同步墙钟时间。速率=增加工作量/中位耗时差，深度观测范围相交则拒绝探针。Q8／F16 矩阵乘法交替转置尺寸；attention 改用实际 head-interleaved stride、F32 Q／累积、FP16 KV、Hq16／Hkv8、dk=dv128、prefix2048／new512、n_kv_max=0 的 dense ggml_flash_attn_ext。首个开发探针误设 sparse 提示，正式运行前已修正，开发记录保留并排除。'), '',
        table(['Rate (decimal units)','Initial isolated wall rate','Repeated after graph probes','Dependent-graph slope'],[
            ['Q8 GEMM TFLOP/s',f"{stat('E15','linear_flops_s',kind='hardware_profile')['median']/1e12:.3f}",f"{stat('E15','linear_flops_s',kind='warm_hardware_profile')['median']/1e12:.3f}",f"{stat('E15','linear_flops_s',kind='graph_profile')['median']/1e12:.3f}"],
            ['F16 GEMM TFLOP/s',f"{stat('E15','attention_flops_s',kind='hardware_profile')['median']/1e12:.3f}",f"{stat('E15','attention_flops_s',kind='warm_hardware_profile')['median']/1e12:.3f}",f"{stat('E15','effective_rate',kind='graph_rate',mode='f16_chain')['median']/1e12:.3f}"],
            ['Copy read+write GB/s',f"{stat('E15','bandwidth_bytes_s',kind='hardware_profile')['median']/1e9:.3f}",f"{stat('E15','bandwidth_bytes_s',kind='warm_hardware_profile')['median']/1e9:.3f}",f"{stat('E15','bandwidth_bytes_s',kind='graph_profile')['median']/1e9:.3f}"]]), '',
        tr('Dense FlashAttention slope: ','Dense FlashAttention 斜率：')+f"{stat('E15','attention_flops_s',kind='graph_profile')['median']/1e12:.3f} TFLOP/s; "+tr('logical causal FLOPs per second, not physical peak throughput. Q8 depth1/depth16 medians are 0.514/5.203 ms: the slope implies 0.3126 ms/op and a 0.2014 ms graph intercept. Later repetition of the exact old probe is also much faster. These establish graph-size and order effects, but without GPU clock/temperature telemetry they do not establish throttling or any single frequency cause. The F16 and FlashAttention rates represent different kernels and cannot be interchanged.',
           '按逻辑 causal FLOPs 归一化，不是物理峰值。Q8深度1／16中位0.514／5.203ms，斜率给出0.3126ms/算子、截距0.2014ms/图；稍后重复完全相同的旧探针也明显更快。这证明图规模与测量顺序有影响，但没有GPU频率／温度遥测，不能指认为降频或某个单一频率原因。F16与FlashAttention是不同kernel，速率不可互换。'), '',
        '![Roofline diagnostic ablations](figures/roofline-diagnosis.svg)', '',
        table(['E15 mode (same 84 jobs)','MAE ms','WAPE %','Max abs error ms','Signed bias ms'],[
            [r['mode'],f"{r['mae_ms']:.3f}",f"{r['wape_percent']:.2f}",f"{r['max_abs_error_ms']:.3f}",f"{r['mean_signed_error_ms']:.3f}"]
            for r in e['E15']['prediction_summary'] if r['group']=='all']), '',
        tr('legacy remeasures the E14-style isolated rates; math_only changes final FFN work; bandwidth_only/linear_only/attention_only each replace just that rate; rate_only replaces all rates while retaining old work; corrected combines all changes. All variants share each measured job. The large error is mainly the compute-rate/operator mismatch, not bandwidth. Rate-only MAE is 13.845 ms; adding the semantically correct FFN count slightly worsens it to 14.220 ms, revealing compensating errors. Calibrated corrected uses only 63 calibration labels and the same three coefficients as before: 9.133 ms vs original frozen 10.117 ms, while original prequential online remains better at 6.434 ms. No held-out tuning or run selection; these are single-run differences, not stable speedups.',
           'legacy在本轮重测E14式孤立速率；math_only只修最后FFN算量；bandwidth_only／linear_only／attention_only各只替换一项速率；rate_only换全部速率但保留旧算量；corrected组合修正。全部共享每个实测任务。大偏差主要来自算力速率／算子错配，带宽不是主因。仅速率修正MAE13.845ms，加入语义正确的FFN算量后略变差至14.220ms，表明存在误差补偿。校准修正版仅用63条标定及原有三个系数，MAE9.133ms，原frozen为10.117ms，原先预测后学习online仍更好，为6.434ms。没有按评价集调参或挑运行；单轮差异不是稳定提速证明。'), '',
        table(['Corrected estimator overhead (per call)','µs median [min–max]'],[
            ['raw estimate',cell('E15','estimate_us',precision=4,kind='roofline_overhead')],
            ['calibrated predict',cell('E15','calibrated_predict_us',precision=4,kind='roofline_overhead')],
            ['calibrated observe/refit',cell('E15','calibrated_observe_us',precision=4,kind='roofline_overhead')]]), '',
        tr('C units, ASan/UBSan and default regression passed before timing; 21 fresh-KV greedy shape oracles, canonical tokens and exact token/batch checks passed. E15 contains 278 records, including 56 depth probes and 42 isolated probes. Real DRAM traffic, pure GPU timing and frequency are unmeasured; synthetic payloads, a single rate shape, small-batch vec kernels, padding, cache and omitted work remain limitations. Corrected raw max error is still 54.856 ms. E13/E14 are preserved at their measured source revisions; current hashes are E15. Lower prediction error is not faster model inference.',
           'C单测、ASan/UBSan和默认回归在计时前通过；21形状从头KV greedy、规范token和精确token／batch核对通过。E15共278条，含56条深度探针、42条孤立探针。真实DRAM流量、纯GPU时间和频率仍未测；合成数据、单一速率形状、小batch vec kernel、padding、缓存和省略算子仍是限制。修正原公式最大误差仍54.856ms。E13／E14保持当时版本，当前源码哈希看E15；预测误差降低不是模型推理提速。'), '',
        '## '+tr('E16–17 · batch/context residuals and fair online comparison','E16–17 · batch／上下文拆分与公平在线对照'), '',
        tr('The earlier frozen Roofline versus online empirical comparison used different information. Post-hoc numeric replay of E15 gives Roofline online MAE 5.641 ms versus frozen 9.133 and empirical online 6.434; this is historical replay, not new inference. E16/E17 now compare empirical, single-shape Roofline and shape-profile predictors under both frozen and identical prequential updates. Every online model gets the same previous labels and 64-slot window; each predicts before observing the current job.',
           '先纠正训练信息口径：此前冻结Roofline与原online使用的信息不同。E15事后数值回放中，Roofline online MAE为5.641ms，冻结为9.133、原online为6.434；这是历史回放，不是新推理。E16／E17现将经验、单形状Roofline和形状表均分冻结／公平在线版本；所有在线模型使用相同先前标签与64槽窗口，每条先预测再观察。'), '',
        tr('Each run measures batch limits 512 then 128 independently, 63 calibration and 147 evaluation jobs per limit (n=7 per cell), with 60 fresh-KV shape oracles. Batch here means tokens per native decode call, not concurrent requests. E16 evaluates prefixes 0/1024/4096 and new tokens 8/16/19/20/64/256/768. E17 uses new prefixes 512/3072/5120 and 12/18/24/48/192/384/640 after the E16 interpolation diagnosis. Both retain calibration prefixes 0/2048/6144 and sizes 32/128/512; full-job evaluation shapes do not overlap calibration.',
           '每轮独立测batch上限512后128，各63条标定、147条评价，每格7次，共60个从头KV形状oracle。这里batch指一次原生decode的token宽度，不是并发请求数。E16评价prefix0/1024/4096、新token8/16/19/20/64/256/768；E17在E16诊断后换用prefix512/3072/5120、新token12/18/24/48/192/384/640。两轮均保留标定prefix0/2048/6144及新token32/128/512，完整评价工作形状与标定不重叠。'), '',
        tr('Evidence for a kernel boundary: pinned Metal uses the FA vec path below 20 query tokens. E16 independent per-layer FA slopes at prefix2048 drop from 0.4678 ms (19 tokens) to 0.1978 ms (20). Full-model observations show the same discontinuity; a smooth token/pair formula cannot represent it. Route labels are source-inferred, not GPU counters. Q8 kernels also have a small-width path through 8 tokens.',
           'kernel边界有两组证据：固定Metal在query少于20时走FA vec路径；E16独立单层FA探针在prefix2048由19-token的0.4678ms降到20-token的0.1978ms。完整模型也出现同方向突变，平滑token／pair公式无法描述。路由标记来自源码推定，不是GPU计数器；Q8在宽度不超过8时也有小batch路径。'), '',
        table(['E16 batch cap','Prefix','19-token actual ms [min–max]','20-token actual ms [min–max]'],[
            [b,p,cell('E16','wall_ms',scenario='evaluation',batch_tokens=b,prefix_tokens=p,new_tokens=19,precision=3),cell('E16','wall_ms',scenario='evaluation',batch_tokens=b,prefix_tokens=p,new_tokens=20,precision=3)]
            for b in [512,128] for p in [0,1024,4096]]), '',
        '![Batch boundary and interpolation regression](figures/cost-shape-boundary.svg)', '',
        tr('The optional 960-byte table profiles six widths (8/16/19/20/128/512) and three contexts (0/2048/6144) before model labels, with 336 depth probes and 24 rate rows per run. It interpolates within kernel regimes and advances context per chunk. E16 interpolated inverse linear rate, then multiplied by token work: this artificially curves the time between knots. It helped narrow queries but badly overpredicted width64; the negative result is preserved. E17 instead interpolates normalized operator time width/rate, then converts back to rate. FA already interpolated time. New shape tests were fixed before the E17 run.',
           '可选表固定960字节，模型标签到来前测6个宽度（8/16/19/20/128/512）和3个context（0/2048/6144），每轮336条深度探针、24条速率记录；按kernel区间插值并逐chunk推进context。E16先插值linear倒速率，再乘token工作量，会人为弯曲节点间时间；小宽度改善，但width64明显高估，负结果保留。E17改为先插值归一化算子时间width/rate，再换回速率；FA原本就插值时间。新评价形状在E17运行前冻结。'), '',
        table(['Run','Batch cap','Mode','n','MAE ms','WAPE %','Max abs error ms','Signed bias ms'],[
            [eid,r['batch_tokens'],r['mode'],r['samples'],f"{r['mae_ms']:.3f}",f"{r['wape_percent']:.2f}",f"{r['max_abs_error_ms']:.3f}",f"{r['signed_bias_ms']:.3f}"]
            for eid in ['E16','E17'] for r in e[eid]['prediction_summary']]), '',
        '![New-shape validation](figures/cost-shape-v2.svg)', '',
        tr('E17 online shape MAE is 25.6% lower than empirical online at cap512 and 42.2% lower at cap128, within the same jobs and observation policy. Single-shape Roofline online also beats empirical online in this run. This is not a universal advantage: E16 shape online regressed, and E17 frozen shape calibration is worse than raw shape and single-shape frozen in both caps. Extra profiling and calibration transfer remain costs; the table alone does not solve runtime drift.',
           'E17在相同任务及观察口径下，形状online的MAE相对原online在cap512降低25.6%、cap128降低42.2%；本轮单形状Roofline online也优于原online。这不是普遍优势：E16形状online回退；E17冻结形状校准在两个cap都差于形状raw及单形状冻结。额外探测和校准迁移仍有成本，表本身不能解决运行漂移。'), '',
        tr('All 42 prefix × new-token × cap cells per run, including signed bias and actual median/min/max/MAD, are in [cost-shape-errors.csv](data/cost-shape-errors.csv). Whiskers/MAD describe variation, not confidence intervals. Context sensitivity, width-dependent kernel changes, chunk-count overhead, and frozen/online information explain different parts of the residual; resource contention is not identified without telemetry. Neither E17 gain nor cross-run differences are inference speedups.',
           '每轮全部42个prefix×new-token×cap单元的方向误差及实际中位／最小／最大／MAD见 [cost-shape-errors.csv](data/cost-shape-errors.csv)。须线／MAD描述波动，不是置信区间。上下文敏感性、宽度kernel切换、chunk次数开销及冻结／在线信息差异分别影响残差；缺少遥测仍不能指认争用。E17改善或跨轮差异均不是推理提速。'), '',
        table(['E17 cost','Recorded value'],[
            ['Shape-table construction',cell('E17','build_ms',kind='shape_table',precision=3)+' ms; '+tr('before inference labels','在推理标签之前')],
            ['Table + one numeric calibration', '960 + 3120 = 4080 bytes; '+tr('no text/token/KV copy','不复制原文／token／KV')],
            ['Shape predict µs / cap512',cell('E17','predict_us',kind='shape_overhead',batch_tokens=512,precision=4)],
            ['Shape observe/refit µs / cap512',cell('E17','observe_us',kind='shape_overhead',batch_tokens=512,precision=4)]]), '',
        tr('Related primary research: [Vidur](https://www.microsoft.com/en-us/research/wp-content/uploads/2024/05/vidur_mlsys24.pdf) separates token-level and context-sensitive operators and uses profiled shape models; [FlashAttention-2](https://arxiv.org/abs/2307.08691) explains how work partitioning and occupancy affect effective throughput; [IBM Roofline + regression](https://research.ibm.com/publications/predicting-llm-inference-latency-a-roofline-driven-ml-method) combines structural estimates with learned runtime overhead. These motivate the method; CUDA/cloud results do not establish Metal accuracy. No random-forest implementation was imported.',
           '相关一手研究：[Vidur](https://www.microsoft.com/en-us/research/wp-content/uploads/2024/05/vidur_mlsys24.pdf)分开token算子与上下文敏感算子并使用形状实测模型；[FlashAttention-2](https://arxiv.org/abs/2307.08691)解释工作划分／并行度如何影响有效吞吐；[IBM Roofline＋回归](https://research.ibm.com/publications/predicting-llm-inference-latency-a-roofline-driven-ml-method)组合结构估算与运行开销校准。这些支持方法选择，CUDA／云端结果不能证明Metal准确率；未引入随机森林实现。'), '',
        tr('Both 916-record runs retain all failures/regressions and passed C units, ASan/UBSan, default regression before timing and 60 shape oracles each. E16 wrapper lacked the re import after native success; metadata was recovered from unchanged raw records without rerunning inference, and measurement/processor hashes are separate. E17 completed directly. Current estimator hashes are E17; E16 source hashes describe its superseded interpolation. Default agent scheduling, Windows/CUDA, real cloud streaming and pure GPU/DRAM/clock/temperature profiling remain unvalidated.',
           '两轮各916条，保留失败／回退；C单测、ASan/UBSan、默认回归先于性能通过，各60形状oracle通过。E16 wrapper在native成功后缺re导入，从未改的raw恢复元数据，没有重跑推理，测量／processor哈希分列；E17直接完成。当前估算器哈希看E17，E16哈希对应已被修正的插值。默认Agent调度、Windows/CUDA、真实云流以及纯GPU／DRAM／频率／温度分析仍未验收。'), '',
        '## '+tr('E18–19 · why frozen calibration regresses','E18–19 · 冻结校准回退排查'), '',
        tr('The E17 development audit rules out insufficient optimizer iterations: exhaustive active-set NNLS and the recorded 128-pass fit differ by at most 6.6e-9 in coefficients, with matching training SSE. Before fitting, 512-token jobs account for 92.4% / 94.6% of raw squared residuals at caps512/128. Same-label weighted NNLS helps on E17, and a new three-feature residual basis helps more; these are development observations, not the new validation.',
           'E17开发审计先排除优化器迭代不足：穷举active-set NNLS与原128轮拟合的系数最大差不超过6.6e-9，训练SSE一致。拟合前raw残差的平方量中，512-token任务在cap512／128分别占92.4%／94.6%。E17同标签加权NNLS有所改善，新的三特征残差basis改善更多；这些只作开发分析，不能代替本轮新验证。'), '',
        tr('E19 fixes the policies before measuring unseen caps256/64, prefixes1280/3328/5376 and new tokens10/15/21/72/176/352/672. Both sparse and diverse coverage use exactly63 labels per cap and interleave in each prefix. Sparse is the old 3×3 grid; diverse uses nine points covering small/vec/dense paths. The shape table adds context7168 so all calibration chunks are covered. Clipped-control predictions use the same first three knots; evaluation chunks are all within6144, so raw evaluation features are exactly equal and only training coverage differs.',
           'E19在策略冻结后测试未测过的cap256／64、prefix1280/3328/5376、新token10/15/21/72/176/352/672。sparse／diverse各用63条标签，在每个prefix内交错采样；sparse保留旧3×3网格，diverse九个点覆盖small／vec／dense路径。形状表新增context7168，覆盖所有标定chunk；旧端点对照保留前三个节点。评价chunk均在6144以内，两种表的评价raw特征完全相同，差异仅来自标定表覆盖。'), '',
        tr('The new optional C residual model keeps the measured raw prior and fits calls, new_tokens/512 and raw_attention_ms/100. It uses signed coefficients, weight1/max(actual_ms,20), weighted-RMS feature normalization, ridge0.01 around zero residual, and clamps final duration to zero. Like the old model it has three parameters and64 numeric observations. The same-basis weighted NNLS controls are computed offline from training labels only, stored separately with raw-record references; they are not extra inference samples.',
           '新增可选C残差模型保留raw先验，拟合calls、new_tokens/512、raw_attention_ms/100；使用有符号系数、权重1/max(actual_ms,20)、加权RMS归一化、围绕零残差的ridge0.01，最终耗时截0。与旧模型同为3参数、64条数值观测。同basis的加权NNLS对照仅从标定标签离线计算，单列原始记录引用，不增加推理样本。'), '',
        table(['E19 batch cap','Mode','n','MAE ms','WAPE %','Max abs error ms','Signed bias ms'],[
            [r['batch_tokens'],r['mode'],r['samples'],f"{r['mae_ms']:.3f}",f"{r['wape_percent']:.2f}",f"{r['max_abs_error_ms']:.3f}",f"{r['signed_bias_ms']:.3f}"]
            for r in e['E19']['prediction_summary']]), '',
        '![Coverage and model controls](figures/frozen-calibration.svg)', '',
        tr('The cause is mixed. At cap256, broader equal-label coverage reduces legacy MAE5.331→4.486 ms; changing to the residual model with that coverage gives3.452 ms. Weighting alone does not consistently help. Table extension helps cap64 (4.728→2.678) but regresses at cap256 (4.399→5.331), revealing compensating errors. At cap64, raw2.183 ms remains better than every frozen calibration, including new residual/diverse2.645 ms. More coverage does not establish that three global correction coefficients generalize.',
           '原因是混合的。cap256下，等量扩覆盖使旧模型MAE5.331→4.486ms，在该覆盖上换残差模型为3.452ms；仅改权重没有一致收益。补表覆盖在cap64改善4.728→2.678，但cap256反而4.399→5.331，说明存在误差补偿。cap64的raw2.183ms仍优于全部冻结校准，包括新residual/diverse的2.645ms；补覆盖并不能保证三个全局修正系数泛化。'), '',
        tr('Training error also separates fitting from generalization: at cap64/sparse, raw training MAE1.792 ms drops to1.045 with residual fitting, yet held-out error grows from raw2.183 to2.664 ms. All training metrics are in [frozen-calibration-training.csv](data/frozen-calibration-training.csv), and all42 validation cells ×10 modes in [frozen-calibration-errors.csv](data/frozen-calibration-errors.csv). Frozen variants never use evaluation labels; online baselines do, after each prediction.',
           '训练误差进一步区分了拟合与泛化：cap64／sparse的raw训练MAE1.792ms，残差拟合降到1.045；但新形状误差从raw2.183升到2.664ms。全部训练指标见 [frozen-calibration-training.csv](data/frozen-calibration-training.csv)，42个验证单元×10种方案见 [frozen-calibration-errors.csv](data/frozen-calibration-errors.csv)。冻结方案不使用评价标签；online基线仅在每次预测之后学习。'), '',
        table(['Cap','Anchor prefix/new','Before calibration ms','After calibration ms','After evaluation ms'],[
            [b,f'{p}/{n}',cell('E19','wall_ms',scenario='anchor',batch_tokens=b,prefix_tokens=p,new_tokens=n,anchor_stage='before_calibration',precision=3),
             cell('E19','wall_ms',scenario='anchor',batch_tokens=b,prefix_tokens=p,new_tokens=n,anchor_stage='after_calibration',precision=3),
             cell('E19','wall_ms',scenario='anchor',batch_tokens=b,prefix_tokens=p,new_tokens=n,anchor_stage='after_evaluation',precision=3)]
            for b in [256,64] for p,n in [(0,32),(2048,17),(6144,512)]]), '',
        tr('Anchors are three repetitions per stage and excluded from all fitting. At cap256 the long anchor rises363.472→377.057 ms, while the narrow anchor is nearly unchanged; cap64 long-anchor change is smaller. Phase variation therefore exists and is workload-dependent, but without clock/temperature/DRAM/GPU timestamps it cannot identify a hardware cause. Coverage and model effects are not additive, and cross-cap runs are sequential.',
           '锚点每阶段3次，全部排除在拟合外。cap256长锚点363.472→377.057ms，而窄锚点基本不变；cap64长锚点变化较小。阶段波动确实存在且依赖工作量，但没有频率／温度／DRAM／GPU时间遥测，不能指认硬件原因。覆盖与模型效果不可相加，两种cap也是顺序运行。'), '',
        table(['E19 numeric cost','Value'],[
            ['Residual state + table','3632 + 960 = 4592 bytes; no heap/context copy'],
            ['Extended-table construction',cell('E19','build_ms',kind='shape_table',precision=3)+' ms'],
            ['Predict including shape lookup / cap256 µs',cell('E19','predict_us',kind='residual_overhead',batch_tokens=256,precision=4)],
            ['Residual observe/refit / cap256 µs',cell('E19','observe_us',kind='residual_overhead',batch_tokens=256,precision=4)]]), '',
        tr('Residual ridge uses the standard [L2-regularized least-squares structure](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.Ridge.html), implemented here in standalone C with a direct3×3 Cholesky solve, without scikit-learn. Analytic collinear/zero-column, signed correction, window/drift and invalid-state tests, ASan/UBSan and default regression passed before GPU measurement;78 fresh-KV workload shapes passed token/greedy/batch checks. Current source hashes are E19. E18 preserves all849 rows of the incomplete first run: cap256 finished, then cap64 was rejected because default prefill minimum128 exceeded batch64. E19 corrects only that test setting to min(128,batch); calibration strategy was not retuned or selected by accuracy. E19 has1162 native records plus294 separately referenced offline controls. No model-inference or default scheduler behavior changed.',
           '残差ridge采用标准 [L2正则最小二乘结构](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.Ridge.html)，以独立C的3×3 Cholesky直接求解，未引入scikit-learn。共线／零列手算、有符号修正、窗口／漂移与失败原子性单测、ASan/UBSan、默认回归在GPU前通过；78种fresh-KV工作形状的token／greedy／batch核对通过。当前源码哈希看E19。E18保留首次未完成运行的全部849条：cap256完成后，cap64因默认prefill阈值128超过batch64被拒绝；E19仅修测试设置为min(128,batch)，没有重调校准策略或按准确率选运行。E19为1162条native记录＋294条独立引用的离线对照；未改变模型推理或默认调度。'), '',
        '## '+tr('E20 · optional residual Kalman', 'E20 · 可选残差 Kalman'), '',
        tr('A new C layer tracks scalar residual bias with 40 bytes and no heap/context. Read-only prediction does not advance Q; only successful nonzero observation updates state, using the original unfiltered base. Profile changes require a separate/reset state. Fixed Q/R from steady-state initialization is mathematically identical to EWMA; both are checked rather than advertised as distinct accuracy gains.',
           '新C层以40B状态跟踪标量残差偏移，不存heap／上下文。predict只读，不推进Q；仅成功非零任务的observe更新，且必须使用原始未过滤base。profile变化必须独立／重置状态。固定Q/R、稳态初始化的Kalman与EWMA数学等价，本轮验证等价，不把它们宣传为两种独立增益。'), '',
        tr('Fresh native measurements use cap256/64, prefixes1792/3840/5504 and new tokens11/18/26/88/208/400/688. The existing sparse/diverse calibration and expanded microtable are retained. Noise parameters come only from nine diverse training groups: constant R is median within-group variance with a .25 ms² floor; scaled R is a nonnegative intercept + squared-duration fit. Q=.01R and the initialization were fixed before evaluation. All layers start with zero bias at evaluation, predict before observing each label, and use the same chronological past jobs within each base. This is numeric C replay of new measurements, not live-agent scheduling or extra independent inference samples.',
           '新测量用cap256/64、prefix1792/3840/5504及new11/18/26/88/208/400/688，沿用sparse/diverse标定和扩展微表。噪声参数仅由diverse九组标定估计：constant R为组内方差中位数、下限.25ms²；scaled R对截距＋耗时平方做非负拟合。Q=.01R和初值先于评价固定。各层从评价bias0开始，严格先预测后观测，在同一base内使用相同过去任务。这里是新实测的数值C回放，未接真实Agent调度，也不增加独立推理样本。'), '',
        table(['Cap','Base','Base MAE ms','EWMA = fixed MAE ms','Scaled R MAE ms','Base RMSE ms','Scaled RMSE ms','Base max ms','Scaled max ms'],[
            [b,base,*[f'{kresult(b,base,mode,key):.3f}' for mode,key in [('base','mae_ms'),('fixed','mae_ms'),('scaled','mae_ms'),('base','rmse_ms'),('scaled','rmse_ms'),('base','max_abs_error_ms'),('scaled','max_abs_error_ms')]]]
            for b in [256,64] for base in ['raw','residual_diverse','shape_online']]), '',
        '![Residual Kalman comparison](figures/kalman-cost.svg)', '',
        tr('On the current shape-online base, fixed/EWMA MAE improves3.173→3.073 ms at cap256 (3.2%) and1.975→1.922 ms at cap64 (2.7%): a small observed correction, not a broad accuracy breakthrough. Fixed/EWMA beats scaled R in five of six base/cap comparisons. At cap256/shape-online, scaled R slightly worsens maximum error9.582→9.778 ms; even fixed improves aggregate MAE while worsening10 of21 cell means at each cap. The workload order repeats each shape seven times, so these gains do not establish the effect on a real heterogeneous Agent sequence.',
           '在当前shape-online基线上，fixed／EWMA的MAE为cap256的3.173→3.073ms（3.2%）和cap64的1.975→1.922ms（2.7%），属于本轮小幅修正。fixed／EWMA在六组base/cap中的五组优于scaled R。cap256/shape-online的scaled R最大误差略恶化9.582→9.778ms；即便fixed平均改善，每个cap仍有10/21格的平均误差变差。测试按形状各连续重复七次，不能据此保证真实异构Agent任务序列同样收益。'), '',

        tr('All 24 comparisons, signed bias and cold first14 errors are in [kalman-summary.csv](data/kalman-summary.csv); all504 per-cell/mode rows are in [kalman-errors.csv](data/kalman-errors.csv). The882 indexed layer records in [kalman-replay.csv](data/kalman-replay.csv) reference294 original evaluation jobs. They are excluded from the1162 native-record count and from native-record totals. No Q/R was retuned on evaluation and negative results remain.',
           '全部24项对照、方向偏差和冷状态首14项误差见 [kalman-summary.csv](data/kalman-summary.csv)，504项逐格／方案误差见 [kalman-errors.csv](data/kalman-errors.csv)。[kalman-replay.csv](data/kalman-replay.csv) 的882条层记录索引引用294个原评价任务，不算进1162条native或原始记录总数。未用评价重调Q/R，负结果保留。'), '',
        tr('A Gaussian noise model does not itself guarantee smaller MAE. Standard Kalman optimality relies on the model/noise assumptions and concerns squared error; see [MathWorks estimation documentation](https://www.mathworks.com/help/fusion/ug/introduction-to-estimation-filters.html). The following normalized innovation diagnostics are descriptive. The nominal ±1.96sqrt(Pprior+R) interval is not a validated 95% guarantee; correlated workload residuals and model bias can invalidate it.',
           '引入Gaussian噪声模型本身不保证MAE降低。Kalman最优性依赖模型／噪声假设，针对平方误差，参见 [MathWorks估计文档](https://www.mathworks.com/help/fusion/ug/introduction-to-estimation-filters.html)。以下标准化innovation为描述性诊断；名义±1.96sqrt(Pprior+R)区间不代表已验证的95%保证，工作量残差相关和模型偏差都会破坏它。'), '',
        table(['Cap','Base','Filter','Coverage %','z SD','Skew','Excess kurtosis','Lag1'],[
            [r['batch_tokens'],r['base'],r['mode'],*[f'{r[key]:.3f}' for key in ['interval_coverage_percent','normalized_sd','skew','excess_kurtosis','lag1']]] for r in e['E20']['diagnostics']]), '',
        tr('Observed nominal coverage is only15.65–70.07%. Calibration group jitter omits cross-shape structural error, and normalized innovation SD is2.64–11.85 rather than1. Both constant-R estimates hit the .25ms² floor. The scaled fit is [1.9193,0] at cap256 (it becomes another constant-noise filter) and [0,5.5676] at cap64. This supports underestimated/misspecified covariance; low coverage alone does not prove non-Gaussian shape. Do not use this uncertainty as a readiness guarantee. Keep the layer optional and validate on real sequences before default integration.',
           '名义区间实测覆盖仅15.65–70.07%。标定组内抖动未覆盖跨形状的结构误差，标准化innovation SD为2.64–11.85而非1。两组constant R都触及.25ms²下限；scaled拟合cap256为[1.9193,0]，实际退化成另一固定噪声滤波，cap64为[0,5.5676]。这支持协方差低估／模型失配，覆盖率低本身不能证明分布形状非正态。不能把当前不确定度用于就绪保证；保持可选，默认接入前先验收真实任务序列。'), '',
        table(['Layer-only cost','Median [min–max]'],[
            ['C state bytes',40],['Predict µs',cell('E20','predict_us',kind='filter_overhead',precision=4)],
            ['Observe µs',cell('E20','observe_us',kind='filter_overhead',precision=4)]]), '',
        tr('Analytic Joseph/gain, EWMA equivalence, step, single-spike propagation and failure-atomicity tests, ASan/UBSan and full default regression passed before timing. All78 fresh-KV native shapes passed canonical token/greedy/batch oracles; C layer predictions/covariance/gain and calibration-only noise are independently replay-checked in Python. Current measured source hashes are E20; prior evidence remains immutable. Only optional estimator behavior changed, with no inference-kernel, default-scheduler or Windows/CUDA speed claim.',
           '手算Joseph/gain、EWMA等价、step、单尖峰传播及失败原子性测试、ASan/UBSan和完整默认回归先于计时通过。78种fresh-KV形状的规范token／greedy／batch oracle通过；C层预测／协方差／gain及仅标定噪声由Python独立回放核对。当前实测源码哈希看E20；旧证据保持不变。本轮只增加可选估算层，没有推理内核、默认调度或Windows/CUDA提速结论。'), '',
        '## '+tr('E21 · actual tool-window preparation', 'E21 · 真实工具窗口准备'), '',
        tr('Simple EWMA now controls an opt-in native CLI test.run wrapper and the same callable host module. Native borrows the worker-owned engine; every engine operation stays on one owner thread. The tool executes once with its original authorization, args and receipt. A checkpoint retains the verified pre-header canonical prefix. No second model/context or persistent transcript is created. This is a serial tool-window slice, not the full P0–P4 coordinator.',
           '简单EWMA已接到可选原生CLI的test.run包装和同一可调用宿主模块。Native借用worker拥有的engine，所有引擎操作仍在同一owner线程。工具按原权限／参数执行一次，使用真实收据；checkpoint保留已证明的generation-header之前规范前缀。不新建第二个模型／context或持久对话副本。这是串行工具窗口切片，不是完整P0–P4协调器。'), '',
        tr('The benchmark runs real fs.read and deployed C compiler/test processes. Each task has three measured calls; compilation tests fail, apply a real full-file correction, then pass twice. The same real receipts drive independent full-template/token and fresh-KV greedy references. Actions are deterministic to isolate scheduling from 0.6B decision quality. Native CLI smoke-probe results are separated from timing.',
           '性能组实际执行fs.read和部署的C编译／测试进程。每任务三次计时调用；编译测试先失败，实际写入完整修正后再通过两次。同一真实收据通过独立完整模板／token和fresh-KV greedy参考核对。动作确定性选择，用于隔离调度与0.6B决策能力；Native CLI的单次模型探测与计时分列。'), '',
        tr('Resident KV is the ordinary warm baseline. Recompute explicitly evicts KV but retains canonical tokens; restore actually saves a same-live-session private file, then evicts it. Both nonresident states compare after-tool, immediate and EWMA-timed preparation. Timed delay=max(0, tool_hat − prefix_tokens×prepare_ms_per_token_hat −5ms); alpha=.0951249. Initial estimates use the same three real calibration samples per operation/case, then each mode learns only its own past labels. Replicates rotate mode order. No artificial sleeps create performance windows.',
           'resident保留KV，是普通暖态基线；recompute显式逐出KV、保留规范token；restore实际保存同一存活会话的私有文件再逐出。两种非驻留状态分别比较工具后、立即、EWMA定时准备。定时延迟=max(0,工具预计耗时−prefix_tokens×准备ms/token估计−5ms)，alpha=.0951249。初值使用相同的三次真实标定样本，之后各方案只学习自己的过去标签；重复轮转方案顺序。性能窗口没有用sleep填充。'), '',
        table(['Case / history words','Mode','n tasks','Task ms [min–max]','After-tool wait sum ms','Tool sum ms','Save sum ms','Early-hold sum ms'],[
            [f"{scenario} / {words}",mode,7,*[cell('E21',field,kind='task_timing',phase='evaluation',scenario=scenario,words=words,mode=mode,precision=2) for field in ['task_ms','post_tool_sum_ms','tool_sum_ms','save_sum_ms','early_hold_sum_ms']]]
            for scenario in ['read','compile_test'] for words in [128,2048] for mode in ['resident','prefill_late','prefill_immediate','prefill_timed','restore_late','restore_immediate','restore_timed']]), '',
        '![Real tool window comparison](figures/tool-prepare.svg)', '',
        tr('Task time includes checkpoint/save/eviction, real tools, correction write, final rendering/suffix prefill and first greedy. Only model load, initial history preparation, calibration and independent oracle work are excluded; initial-history and oracle costs remain recorded. After-tool wait is summed over three calls; it is not the whole task. Full pairwise differences are in [tool-prepare-pairs.csv](data/tool-prepare-pairs.csv), complete tasks in [tool-prepare-tasks.csv](data/tool-prepare-tasks.csv), and the compact overview in [tool-prepare-summary.csv](data/tool-prepare-summary.csv). All931 native records include144 calibration records and784 evaluation records plus metadata/acceptance/closure; multiple metrics do not multiply tasks.',
           '任务耗时包含checkpoint／保存／逐出、真实工具、修正写入、最终渲染／后缀预填充及首greedy；仅排除模型加载、初始历史准备、标定及独立oracle工作，后两类成本仍记录。工具后等待为三次调用之和，不是完整任务耗时。全部逐对差异见 [tool-prepare-pairs.csv](data/tool-prepare-pairs.csv)，完整任务见 [tool-prepare-tasks.csv](data/tool-prepare-tasks.csv)，概览见 [tool-prepare-summary.csv](data/tool-prepare-summary.csv)。931条native含144条标定、784条评价及元数据／验收／关闭；多项指标不是额外独立任务。'), '',
        table(['Case / words','Compared with','Mode','Task saving median ms','Positive task pairs /7','Wait-sum saving median ms','Positive wait pairs /7'],[
            [f"{r['scenario']} / {r['words']}",r['baseline'],r['mode'],f"{r['task_ms']['median_saving_ms']:.3f}",r['task_ms']['positive_pairs'],f"{r['post_tool_sum_ms']['median_saving_ms']:.3f}",r['post_tool_sum_ms']['positive_pairs']]
            for r in e['E21']['paired_summary'] if r['mode'].endswith('_timed')]), '',
        tr('For long-history compiler tests, three-call after-tool wait medians fall from1759.905 to631.885ms with timed recomputation (64.1%) and242.040 to150.610ms with timed restore (37.8%). Complete task medians are3242.604→2091.362ms and2058.327→1878.756ms respectively; the always-resident baseline remains1582.892ms. Timed long restore has94.834ms median paired wait saving (7/7 positive), with214.356ms median paired task saving (7/7). Paired medians differ from subtracting unpaired medians.',
           '长历史编译测试中，三次调用的工具后等待中位合计：定时重算1759.905→631.885ms（64.1%），定时恢复242.040→150.610ms（37.8%）。完整任务分别3242.604→2091.362ms与2058.327→1878.756ms；一直驻留基线仍为1582.892ms。长历史定时恢复的逐对等待节省中位94.834ms（7/7为正）、任务节省214.356ms（7/7为正）；逐对中位数不等于两个独立中位数相减。'), '',
        tr('Timing is a latency/holding tradeoff: long-history immediate restore leaves119.848ms wait versus150.610ms timed, while timed cuts ready-prefix early holding from1077.405 to18.483ms across three calls. This measures completed-prefix idle time, not the full KV-cell occupancy integral or physical memory release. The short-history recomputation comparison also worsens complete task1555.155→1609.734ms when using timed instead of immediate. Fast reads have less than1ms total tool time and no material hidden wait; their complete-time differences are not evidence of useful overlap.',
           '定时存在等待／占位权衡：长历史立即恢复的剩余等待119.848ms，定时为150.610ms；但定时把三次PREFIX_READY后的提前空等从1077.405降至18.483ms。这只是完成前缀的空等时间，不是完整KV占用积分或物理内存释放。短历史重算从立即改定时还使完整任务1555.155→1609.734ms变慢。快速读取的工具总时不足1ms，没有实质隐藏窗口，其任务总时波动不能当作重叠收益。'), '',
        table(['Compiler history words','Restore mode','Total preparation sum ms','Native restore sum ms','Outside-native sum ms'],[
            [r['words'],r['mode'],*[f"{r[key+'_median']:.3f}" for key in ['prepare_sum_ms','native_restore_sum_ms','outside_native_sum_ms']]] for r in tool_restore_components(e['E21'])]), '',
        tr('Preparation includes owner queue/verification/finish/host coordination, not just native transfer+sync. Immediate restore has282–293ms outside the native restore call across three tools, versus under1ms for timed. Long-history native restore also grows124.116→299.346ms when immediate. The trial does not separately timestamp queue, fork suspension or wakeup costs, nor measure bandwidth/frequency, so this residual is unattributed coordination delay, not proof of slower disk or bus bandwidth. See [tool-prepare-restore-components.csv](data/tool-prepare-restore-components.csv).',
           'prepare包含owner排队／校验／finish／宿主协调，不只是native恢复和设备同步。立即恢复在native恢复调用之外的三轮合计约282–293ms，定时不足1ms；长历史native恢复本身也由124.116增至299.346ms。该轮未独立记录队列、fork暂停或唤醒成本，未测带宽／频率，因此这部分只能记为未归因协调等待，不能据此声称磁盘或总线带宽下降。详见 [tool-prepare-restore-components.csv](data/tool-prepare-restore-components.csv)。'), '',
        tr('The production0.6B CLI smoke probe exited normally but emitted bare tool JSON as prose: zero registered tool calls/process executions. This negative model result is retained. A separate compile-time deterministic Native-parser action harness traversed the actual CLI parser/registry/AgentStore and executed the authorized compiler command exactly once under ASan/UBSan; it validates routing without claiming autonomous model success.',
           '实际0.6B CLI探测虽正常退出，却把工具裸JSON当正文输出，注册工具与真实进程执行均为0；该负结果保留。另一编译期确定性Native动作测试经过实际CLI参数／注册表／AgentStore，在ASan/UBSan下使授权编译命令恰好执行一次，用于验证接线，不当作模型自主成功。'), '',
        tr('Fast reads, already resident KV, saving costs, contention and negative paired differences are retained. A timed policy can reduce early holding without improving latency. No claim of smaller physical KV buffers, cold SSD, PCIe speedup, Windows/CUDA, model cold start or general cloud integration follows. Tool results/suffix work remain after completion. Current measured source hashes are E21; historical performance remains tied to its original revision.',
           '快速读取、已驻留KV、保存成本、争用及逐对回退均保留。定时可能减少提前占位而不改善延迟；不据此宣称物理KV缩容、冷SSD／PCIe、Windows/CUDA、模型冷启动或通用云端接入。真实工具结果与后缀仍需在返回后处理。当前实测源码哈希看E21，旧性能仍对应各自历史版本。'), '',
        tr('Qualification covers borrowed-engine lifetime, timer/in-flight/ready cancellation, exact native tokens/greedy, environment-change rebuild, bounded keys, tool failure/capacity behavior, Native/14K/KV/Stream regression, ASan/UBSan and default tests. The native CLI exposes --tool-prepare late|immediate|timed and --tool-kv resident|recompute|restore with an explicit deployed test command. Unknown estimates start immediately; early tool completion wakes the timer. This opt-in does not replace the default HTTP path.',
           '验收覆盖借用engine生命周期、等待／运行中／就绪后取消、精确Native token／greedy、环境变化重建、key上限、工具失败／容量行为、Native／14K／KV／Stream回归、ASan/UBSan和默认测试。Native CLI通过--tool-prepare late|immediate|timed与--tool-kv resident|recompute|restore显式启用，并要求部署test command；未知估计立即启动，工具提前结束唤醒定时。此选项不替换默认HTTP路径。'), '',
        '## '+tr('E22 · restore timing attribution', 'E22 · 定时恢复等待归因'), '',
        tr('E22 adds observation only and keeps the old scheduling algorithm, margin5ms and alpha. Four read/compiler × short/long cases compare resident and restore late/immediate/timed, with the same calibration/past-label discipline. Parent fork start/end, preparer timer, worker admission/queue/verification/restore/finish/return, cleanup and final frontend/prefill now share the same Darwin raw monotonic clock. Tool trace does not call observers from the fork child or repeat commands.',
           'E22只增加观测，保留旧算法、5ms余量及alpha；read／compile×两档历史比较resident及restore late／立即／定时，标定与过去标签规则不变。父进程fork起止、准备线程timer、worker入队／校验／恢复／finish／返回、清理和最终前端／预填充统一到Darwin raw单调时钟。工具trace不在fork子进程回调，也不重跑命令。'), '',
        table(['E22 compiler words','Mode','n calls','Prefix wait mean ms','Post-prefix mean ms','Spawn mean ms','Before native mean ms','Native mean ms','Queue mean ms','Finish return mean ms'],[
            [r['words'],r['mode'],r['samples'],*[f"{r[k]['mean']:.3f}" for k in ['prefix_wait_ms','post_prefix_ms','spawn_ms','before_native_ms','native_ms','queue_ms','finish_return_ms']]]
            for r in e['E22']['stage_summary'] if r['scenario']=='compile_test']), '',
        tr('The immediate path spends about111/148ms before native restore at the two history sizes, while fork itself averages117/162ms; the intervals overlap. Queue and finish return are much smaller. This localizes the missing time to verification overlapping process creation, not purely disk transfer or finish notification. It does not identify an internal libc lock or prove an OS-wide mechanism. E21 did not record these boundaries, so its historical residual is not retrospectively relabelled.',
           '两档历史的立即恢复在native之前平均耗时约111／148ms，fork自身约117／162ms，区间重叠；queue和finish返回很小。缺失成本被定位到与进程创建重叠的校验阶段，不是纯读盘传输或完成通知。该观测没有直接识别libc内部锁或OS机制；E21未记录这些边界，不能事后把旧残差逐条改名归因。'), '',
        tr('For timed restore, mean prefix waiting is4.978/5.202ms per call. Old deadline anchoring averages only.006/.007ms off tool start, so a simple origin fix is not the principal mean cause in E22. The signed identity is ready−tool_end = (ETA_hat−actual_tool) + (actual_prepare−prepare_hat) − margin + dispatch_offset + clamp. Positive wait clips this value at zero; early and late errors can cancel in the mean. Moving the deadline earlier alone trades waiting for early holding.',
           '定时恢复的正prefix等待均值为每调用4.978／5.202ms；旧deadline锚点相对工具开始平均仅偏.006／.007ms，简单修正时间原点不是E22中的主要均值原因。逐条恒等式为ready−tool_end=(ETA估计−真实工具时长)+(真实准备−准备估计)−余量+派发偏移+clamp。正等待对这个值取max(0)，早／晚误差会在均值中互相抵消；仅整体提前会用更多提前占位交换等待。'), '',
        tr('All adjacent preparation stages sum exactly to total preparation. The old E21 audit is retrospective and references immutable original records; no extra inference samples. [restore-estimate-audit.csv](data/restore-estimate-audit.csv), [restore-stages.csv](data/restore-stages.csv) and [restore-stage-summary.csv](data/restore-stage-summary.csv) preserve signed errors, full stage partitions and mean/median/ranges. E22 has547 native records, not a revised E21 run.',
           '所有相邻准备阶段之和与总prepare逐条相等。旧E21审计为事后数值复算，引用不可变原记录，不增加推理样本。[restore-estimate-audit.csv](data/restore-estimate-audit.csv)、[restore-stages.csv](data/restore-stages.csv)及[restore-stage-summary.csv](data/restore-stage-summary.csv)保留signed误差、阶段分解和均值／中位／范围。E22是新547条native记录，不是重写E21。'), '',
        '## '+tr('E23 · spawn and parent-progress ETA', 'E23 · 进程启动与进度条件ETA'), '',
        tr('Two changes are tested independently on new320/1792-word histories and25,000,000-iteration real compiler/test fixtures. macOS26+ uses posix_spawn with the same deployed shell command, cwd, environment, stdio redirection and process-group timeout. Explicit fork remains a benchmark/deployment control; older macOS/Linux retain fork pending acceptance. The implementation follows the [Apple spawn manual](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/posix_spawn.2.html) and [public header](https://github.com/apple-oss-distributions/xnu/blob/main/libsyscall/wrappers/spawn/spawn.h). A failed launch does not retry via another backend.',
           '两项改动在新320／1792-word历史与25000000次循环的真实编译／测试上独立对照。macOS26+使用posix_spawn，保持部署shell命令、cwd、环境、标准IO重定向和进程组超时规则；显式fork保留作部署／测试对照，更旧macOS／Linux暂保留fork待验收。实现参考[Apple spawn手册](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/posix_spawn.2.html)及[公开头](https://github.com/apple-oss-distributions/xnu/blob/main/libsyscall/wrappers/spawn/spawn.h)。启动失败不切backend重跑。'), '',
        tr('The new progress policy observes only the parent spawn-return event, bound to the current execute epoch. It estimates end=observed_spawn_return + prior EWMA(after-spawn duration), and dispatches at max(spawn_return, estimated_end−prior_prepare−5ms). This conditions on an event already observed, not a future label. Alpha/margin remain fixed; same three complete calibration labels seed every policy of one backend. Unknown/no progress falls back to preparation after parent progress/tool return. Explicit --tool-prepare progress is available in the same Native CLI tool wrapper.',
           '新progress策略只使用父进程spawn返回事件，绑定当前execute epoch；预计结束=已观测spawn_return＋过去EWMA后段耗时，派发=max(spawn_return,预计结束−过去准备估计−5ms)。特征是已经发生的事件，不是未来标签；alpha／余量不变，同backend各策略共享相同三次完整标定标签。未知／无进度回退到收到父进度／工具返回后准备。原Native工具包装可显式--tool-prepare progress。'), '',
        table(['E23 case / words','Mode','n tasks','After-tool wait sum ms','Early-hold sum ms','Complete task ms'],[
            [f"{r['scenario']} / {r['words']}",r['mode'],r['samples'],*[f"{r[k]['median']:.3f}" for k in ['post_tool_sum_ms','early_hold_sum_ms','task_ms']]]
            for r in e['E23']['summary'] if r['kind']=='task_timing']), '',
        '![Restore diagnosis and tradeoffs](figures/restore-balance.svg)', '',
        table(['E23 compiler words','Baseline','Candidate','Wait saving median ms','Hold saving median ms','Both lower pairs /7','Task saving median ms'],[
            [r['words'],r['baseline'],r['mode'],f"{r['post_tool_sum_ms']['median_saving_ms']:.3f}",f"{r['early_hold_sum_ms']['median_saving_ms']:.3f}",r['both_wait_and_hold_lower_pairs'],f"{r['task_ms']['median_saving_ms']:.3f}"]
            for r in e['E23']['paired_summary'] if r['scenario']=='compile_test' and (r['baseline'],r['mode']) in [('restore_fork_timed','restore_fork_progress'),('restore_spawn_timed','restore_spawn_progress'),('restore_fork_timed','restore_spawn_progress'),('restore_spawn_immediate','restore_spawn_progress')]]), '',
        tr('The robust improvement is process launch/verification: compiler fork controls average175–388ms per launch across the measured policy/history cells, while spawn restore cells average0.6–0.9ms. In the long immediate comparison, before-native time drops260.299→0.227ms; old fork overlap is removed without changing the KV format or llama kernels. This does not turn every task-time fluctuation into a causal scheduler gain.',
           '明确改善在进程启动／校验干扰：编译工具各策略／历史单元的fork平均启动175–388ms，spawn恢复单元约0.6–0.9ms。长历史立即恢复对照的before-native由260.299降到0.227ms；在不改KV格式或llama内核的情况下消除了这类fork重叠停顿。不能因此把完整任务的所有波动都算作调度收益。'), '',
        tr('Progress ETA is not a stable joint win. Against spawn/timed, short/long history paired median wait savings are3.334/8.243ms over three calls; paired hold savings are−2.180/+0.089ms, and only2/7 and4/7 pairs lower both. Long-history paired task saving is−15.058ms: a regression. Unpaired wait medians there are155.645→146.870ms while hold medians grow9.481→23.805ms. These different medians are all retained; no aggregate is substituted to claim a Pareto improvement. Keep progress opt-in and the original timed default.',
           'progress ETA尚未稳定双赢：相对spawn/timed，短／长历史三轮等待的逐对节省中位3.334／8.243ms，提前空等逐对节省−2.180／+0.089ms，仅2/7与4/7对同时下降。长历史完整任务逐对节省−15.058ms，反而变慢；该组独立等待中位155.645→146.870ms，但空等中位9.481→23.805ms。不同统计口径全部保留，不替换成有利的聚合去宣称Pareto改进。progress保持显式可选，原timed默认保留。'), '',
        tr('Why the residual tradeoff remains: after-spawn tool duration still drifts. Mean final suffix prefill is roughly28–38ms per call in spawn compiler groups, and prefix waiting is clipped/variable; a better phase ETA does not eliminate these costs. Changing only a fixed safety margin would move the waiting/holding tradeoff. No E23 labels were used to retune the frozen5ms/alpha or choose a replacement default.',
           '剩余权衡来自spawn之后工具时长仍会漂移。spawn编译组的最终后缀prefill均值约28–38ms/调用，prefix等待又是截断且有波动的量，阶段ETA变好无法消除这些成本。只改固定余量会移动等待／占位权衡；本轮没有用E23标签重调冻结5ms／alpha或挑一个新默认策略。'), '',
        tr('Every negative pair is retained in [restore-control-pairs.csv](data/restore-control-pairs.csv). [restore-task-summary.csv](data/restore-task-summary.csv) lists complete task ranges; component and final frontend/prefill traces remain separate. Compare within this run only: different histories/workloads and machine drift prevent subtracting E21/E22 from E23 as an algorithm speedup. Neither ready-prefix idle time nor fewer file stalls implies physical KV allocation release or a Gaussian timing guarantee.',
           '全部负的逐对差异保留在[restore-control-pairs.csv](data/restore-control-pairs.csv)，[restore-task-summary.csv](data/restore-task-summary.csv)列完整任务范围，阶段及最终前端／预填充单列。只比较同轮对照：不同历史／工作量和机上漂移使E21／E22→E23跨轮差值不能称算法提速。就绪前缀空等变少或文件校验停顿减少，都不等于物理KV缩容或Gaussian准时保证。'), '',
        tr('Current progress/spawn code passed epoch/duplicate/time-bound/cancel tests, Native/14K/KV/Stream, default tools including process-group timeouts, ASan/UBSan, exact canonical/fresh-greedy oracles and deterministic actual CLI routing. E23 records979 native rows (192 calibration,784 evaluation,3 status); three measured tool calls per task plus a real correction write in compiler tasks. Actions remain scripted for timing, not a new0.6B autonomous capability claim. Historical evidence stays immutable; measured source hashes for this historical run are E23; E24 records the later implementation.',
           '当前progress／spawn代码通过epoch／重复／越界／取消、Native／14K／KV／Stream、含进程组超时的默认工具、ASan/UBSan、精确canonical／fresh-greedy和实际CLI确定性路由验收。E23为979条native（192标定、784评价、3状态），每任务三次计时工具调用，编译任务另有计入总时的真实修正写入。计时动作仍为脚本选择，不是新的0.6B自主能力结论；旧证据不变，本阶段实测源码哈希看E23，后续实现看E24。'), '',
        '## '+tr('E24 · complete task accounting and early cleanup', 'E24 · 完整任务归因与提前清理'), '',
        tr('The E23 long-history paired median regression of15.058ms belongs to rep1. Its additive decomposition is tool+8.354, pre-tool+8.207, post-tool−3.517, actual repair+.874 and bookkeeping+1.141ms. Save alone contributes+8.267ms within pre-tool. Components of this same pair add up; medians of separate components do not. All14 compiler pairs, source task/call indices and the immutable E23 hash are in [tool-taskcost-e23-audit.csv](data/tool-taskcost-e23-audit.csv). Both E23 controls already called the same progress API: a15ms direct callback penalty was not established.',
           'E23长历史逐对中位退化15.058ms对应rep1。可加拆分：工具+8.354、工具前+8.207、工具后−3.517、真实修正+.874、记账+1.141ms；其中保存+8.267ms属于工具前。必须在同一对上加总，不能加各项独立中位数。全部14对编译任务、原task/call索引与不变E23哈希见[tool-taskcost-e23-audit.csv](data/tool-taskcost-e23-audit.csv)。E23两组本来都调用同一progress API，尚无证据支持“回调直接花15ms”。'), '',
        tr('Frozen new validation:512/2304 history words, affine arithmetic repair at two inputs,18M rotate/xor iterations, actual compiler/tests and fast-read controls. Five modes rotate by replicate, seven three-call tasks each, identical three-task calibration per state, independent past-only EWMA. Alpha and5ms margin stay fixed. Callback entry/exit and thread creation/function entry are observed separately. Saving remains charged before every restore task call; its variability is not erased by subtracting it from the headline.',
           '冻结新验证：512/2304历史词、两个输入的乘法修复、1800万rotate/xor循环、实际编译测试及快速读控制。五策略按rep轮转，每组七个三次调用任务，同状态共用三任务标定、独立仅过去标签的EWMA；alpha／5ms不调。单列回调起止和线程创建／tool函数入口。每次恢复前的保存仍计完整成本，其波动不能从成绩中扣掉。'), '',
        table(['E24 case / words','Mode','n tasks','After-tool sum ms','Ready-prefix hold ms','Complete task ms'],[
            [f"{r['scenario']} / {r['words']}",r['mode'],r['samples'],f"{r['post_tool_sum_ms']['median']:.3f}",f"{r['early_hold_sum_ms']['median']:.3f}",f"{r['task_ms']['median']:.3f}"]
            for r in e['E24']['summary'] if r['kind']=='task_timing']), '',
        '![Task and callback cost controls](figures/tool-taskcost.svg)', '',
        table(['Compiler words','Baseline','Candidate','Task saving median [min,max] ms','Faster /7','Wait saving median ms','Both wait/hold lower /7'],[
            [r['words'],r['baseline'],r['mode'],f"{r['task_ms']['median_saving_ms']:.3f} [{r['task_ms']['min_saving_ms']:.3f}, {r['task_ms']['max_saving_ms']:.3f}]",r['task_ms']['positive_pairs'],f"{r['post_tool_sum_ms']['median_saving_ms']:.3f}",r['both_wait_and_hold_lower_pairs']]
            for r in e['E24']['paired_summary'] if r['scenario']=='compile_test']), '',
        table(['Compiler words','Mode','Callback mean / max ms','Thread creation mean ms','Drop exposed after tool mean ms'],[
            [r['words'],r['mode'],f"{r['callback_ms']['mean']:.6f} / {r['callback_ms']['max']:.6f}",f"{r['thread_create_ms']['mean']:.6f}",f"{r['exposed_drop_ms']['mean']:.3f}"]
            for r in e['E24']['stage_summary'] if r['scenario']=='compile_test']), '',
        tr('Direct restore-mode callbacks average2.0–2.8 microseconds, max6.458 microseconds; thread creation averages21–29 microseconds. These observed direct costs cannot explain15ms. Timed event/no-event task differences still span both signs despite identical scheduling, so serial wall-clock differences are not callback CPU cost. Early deletion reduces mean exposed cleanup2.308→.648ms (short) and4.004→3.346ms (long), but complete progress tasks regress by paired median313.434ms (short, faster1/7) and4.653ms (long, faster3/7). Long wait improves20.711ms with5/7 positive pairs; short wait worsens14.894ms. The short task median-regression pair contains350.203ms slower tools, partly offset by42.725ms less pre-tool work. Resource interference versus OS/cache/frequency drift is not fully identified; a2ms cleanup interval cannot establish the cause of a350ms tool change. The optimization is not promoted to default.',
           '恢复组直接回调均值2.0–2.8微秒、最大6.458微秒；线程创建均值21–29微秒，解释不了15ms。相同调度的timed有／无事件任务差值仍有正有负，串行墙钟差不是回调CPU成本。提前删除使暴露清理均值短2.308→.648ms、长4.004→3.346ms，但相对原progress完整任务逐对中位分别回退313.434ms（仅1/7更快）和4.653ms（3/7更快）；长等待改善20.711ms、5/7为正，短等待恶化14.894ms。短任务中位回退那一对包含工具慢350.203ms、工具前少42.725ms的部分抵消；间接争用与OS／缓存／频率漂移尚未完全分开，不能从2ms清理区间断言350ms工具变化的原因。优化不升为默认。'), '',
        tr('The optional early-release path deletes the private snapshot only after ticket finish has drained; prefix-ready remains the device-ready boundary. Cleanup joins before return, preserves cancellation rollback and tool-once semantics, and falls back to return cleanup on failure. It adds no extra thread. Select with --tool-snapshot-release early; default remains return, and default ETA remains timed. Early deletion can overlap the remaining tool, but cannot remove pre-tool saving or all tool-duration variation. The direct callback duration excludes any indirect resource contention; these seven pairs are not a causal decomposition of OS load or a tail guarantee.',
           '可选提前释放只在ticket finish排空后删除私有快照，prefix_ready仍表示设备就绪。返回前join清理，保留取消回滚、工具仅执行一次及失败时返回清理兜底，不新增线程。用--tool-snapshot-release early选择，默认仍return／timed。删除可与剩余工具重叠，但消除不了工具前保存或工具时长波动；直接回调耗时也不包含间接争用。七对不构成OS负载的完整因果拆分或尾部保证。'), '',
        tr('All new task additive identities, calibration and evaluation rows are in [tool-taskcost-accounting.csv](data/tool-taskcost-accounting.csv); every indexed task pair, including negatives, is in [tool-taskcost-pairs.csv](data/tool-taskcost-pairs.csv), with aggregate ranges in [restore-control-pairs.csv](data/restore-control-pairs.csv). E24 adds659 native records:72 calibration calls+24 tasks,420 evaluation calls+140 tasks,3 status rows. Twelve independent fresh-KV references check492 call rows. Sanitizers, cancellation before/during/after restore, tool exception, Native/14K/KV/Stream, default regression and actual CLI tool-once passed before timing. Exact current measured sources are archived privately; public evidence carries hashes. No cross-run speedup, autonomous-model or physical-memory-release claim.',
           '全部新任务恒等式、标定及评价见[tool-taskcost-accounting.csv](data/tool-taskcost-accounting.csv)，包括负结果的每对任务及源索引见[tool-taskcost-pairs.csv](data/tool-taskcost-pairs.csv)，汇总范围在[restore-control-pairs.csv](data/restore-control-pairs.csv)。E24新增659条native：72标定调用＋24任务、420评价调用＋140任务、3状态；12个独立fresh-KV参考核对492调用。计时前通过sanitizer、恢复前／中／后取消、工具异常、Native/14K/KV/Stream、默认回归及实际CLI工具一次执行。当前实测源码私有归档，公开仅哈希；不跨轮相减、不宣称模型能力或物理显存释放。'), '',
        '## '+tr('E25 · snapshot deletion and resource isolation', 'E25 · 快照删除与资源隔离'), '',
        tr('Snapshots are optional capacity-policy state. The normal resident path does no save/evict/restore; recompute can retain only canonical tokens. Current restore snapshots require the same live engine/session/revision and do not implement cold restart or shrinking of the preallocated KV buffer. Saving before every tool in the experimental restore path is charged; it is not universal Agent overhead. Do not evict usable resident KV merely to create a prewarming opportunity.',
           '快照属于可选容量策略。正常resident不做save/evict/restore；也可只保留canonical token后重算。当前恢复文件绑定同一live engine/session/revision，不支持冷重启，不缩小预分配KV buffer。实验restore每次工具前保存的成本全部收费，不是普通Agent的必需开销；不应主动逐出可用KV来制造预热机会。'), '',
        tr('E25 repeats the short512-word/18M repair workload with a trusted C driver splitting actual compiler and check execution. Five controls use ten complete tasks each in forward/reverse cyclic Latin order: each mode occupies every order position twice. Same calibration labels, independent past-only EWMA, fixed5ms/alpha. The unlink-hold control removes the directory entry but retains an owner-only fd and snapshot slot/budget until tool-end last close. [Apple unlink](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/unlink.2.html) defines this separation; it does not predict the size of the resulting performance effect.',
           'E25用可信C驱动器将短512词／1800万修复任务拆成真实编译与实际check运行。五控制各10完整任务，正反Latin轮换，每策略每个位置恰好2次；同标定、独立仅过去标签的EWMA，5ms／alpha不改。unlink-hold移除目录项但保留owner私有fd及原槽位／预算，工具结束才最后close。[Apple unlink](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/unlink.2.html)定义该隔离语义，不预先保证收益大小。'), '',
        table(['Mode','Task median ms','After-tool sum median ms','Compiler wall / CPU mean ms per call','Run wall / CPU mean ms per call'],[
            [r['mode'],f"{r['task_ms']['median']:.3f}",f"{r['post_tool_sum_ms']['median']:.3f}",
             f"{next(g for g in e['E25']['stage_summary'] if g['mode']==r['mode'])['compile_wall_ms']['mean']:.3f} / {next(g for g in e['E25']['stage_summary'] if g['mode']==r['mode'])['compile_cpu_ms']['mean']:.3f}",
             f"{next(g for g in e['E25']['stage_summary'] if g['mode']==r['mode'])['run_wall_ms']['mean']:.3f} / {next(g for g in e['E25']['stage_summary'] if g['mode']==r['mode'])['run_cpu_ms']['mean']:.3f}"]
            for r in e['E25']['summary'] if r['kind']=='task_timing']), '',
        '![Snapshot deletion isolation](figures/tool-isolate.svg)', '',
        table(['Baseline','Candidate','Task saving median [min,max] ms','Faster /10','Compiler wall saving median ms','Run wall saving median ms'],[
            [r['baseline'],r['mode'],f"{r['task_ms']['median_saving']:.3f} [{r['task_ms']['min_saving']:.3f}, {r['task_ms']['max_saving']:.3f}]",r['task_ms']['positive_pairs'],f"{r['compile_wall_ms_sum']['median_saving']:.3f}",f"{r['run_wall_ms_sum']['median_saving']:.3f}"] for r in e['E25']['paired_summary']]), '',
        tr('E25 does not reproduce a stable313ms early-delete penalty: early versus return has paired median task saving14.258ms, only5/10 faster, range−130.629 to176.366ms. Moving last close out of the tool (early→hold) gives only1.146ms median saving,5/10 faster. Full early deletion averages4.064ms wall and2.166ms parent-interval CPU; unlink while holding fd averages1.253ms wall/.117ms parent CPU, with1.795ms last-close wall after the tool. These are small direct differences, not a demonstrated hundred-ms mechanism. All modes, including resident, show check-launch/reaping wall284–313ms but child CPU10.6–11.1ms. Compression/swapin also occurs in resident; global pressure is not unique evidence against unlink. This motivates the separate main-entry trace in E26.',
           'E25未复现稳定313ms提前删除惩罚：early相对return任务逐对中位节省14.258ms、仅5/10更快，范围−130.629至176.366ms；将最后close移出工具（early→hold）仅中位节省1.146ms、5/10更快。完整提前删除均值4.064ms墙钟、父进程区间CPU2.166ms；保留fd的unlink为1.253ms／.117ms，工具后最后close墙钟1.795ms。直接差异较小，未证实数百ms机制。所有模式含resident均有check启动／回收墙钟284–313ms、child CPU10.6–11.1ms；驻留也出现全机压缩／swapin，不能专归因unlink，因此另做E26 main入口时间线。'), '',
        tr('Detailed resource samples, all negative task pairs and source indices are in [tool-isolate-resources.csv](data/tool-isolate-resources.csv), [tool-isolate-tasks.csv](data/tool-isolate-tasks.csv), [tool-isolate-pairs.csv](data/tool-isolate-pairs.csv) and [tool-isolate-pair-summary.csv](data/tool-isolate-pair-summary.csv). [wait4](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/wait4.2.html) includes waited child descendants. CPU may exceed wall for parallel compiler work; wall minus CPU is not IO time. [getrusage](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/getrusage.2.html) IO operation counts exclude cache-served activity; zeros cannot exclude filesystem CPU or cache contention. Mach global VM counters include other processes, and footprint gauges can decrease. Resource sampling and the driver are common diagnostic overhead, retained in task time, so no E24→E25 cross-run speedup is claimed.',
           '资源样本、全部负任务对及源索引见[tool-isolate-resources.csv](data/tool-isolate-resources.csv)、[tool-isolate-tasks.csv](data/tool-isolate-tasks.csv)、[tool-isolate-pairs.csv](data/tool-isolate-pairs.csv)及[tool-isolate-pair-summary.csv](data/tool-isolate-pair-summary.csv)。[wait4](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/wait4.2.html)包含已等待后代的资源；并发编译CPU可超过墙钟，墙钟减CPU不能当IO时间。[getrusage](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/getrusage.2.html)的IO操作数不包含缓存命中，0不能排除文件系统CPU／缓存争用。Mach全机VM计数含其他进程，footprint可下降。资源采样及驱动器属于各组共用诊断成本，计入任务，不宣称E24→E25跨轮提速。'), '',
        tr('E25 records227 native rows:18 calibration calls+6 tasks,150 evaluation calls+50 tasks,3 status. Three fresh-KV reference prompts validate168 calls. ASan/UBSan, retained-slot accounting, unlink-in-use/duplicate/stale restore refusal, waiting/inflight/ready cancellation, Native14K/KV/Stream, default regression and real CLI once pass before timing. Default resident capacity policy, timed ETA and return cleanup remain unchanged; hold-fd remains an explicit diagnostic. Exact measured source snapshot is private, hashes public. Old313.434ms result is retained, not replaced by this run.',
           'E25为227条native：18标定调用＋6任务、150评价调用＋50任务、3状态；3个fresh-KV参考核对168调用。计时前通过ASan/UBSan、保留槽位记账、占用／重复unlink／失效恢复拒绝、等待／运行／ready取消、Native14K/KV/Stream、默认回归及实际CLI一次验收。默认resident容量策略、timed ETA及返回清理不变，hold-fd保持显式诊断；精确实测源码私有归档、公开哈希。原313.434ms负结果保留，不被本轮替换。'), '',
        '## '+tr('E26 · executable first launch and incremental build', 'E26 · 程序首次启动与增量构建'), '',
        tr('E25 locates a large wall interval around check launch/reaping even in the resident control. E26 separately freezes new768-word/12M tasks, changes the repair to calc(x)=3*x−2 at two inputs, and records spawn return plus child main/compute-end. Each real test tool now runs the same binary twice with matching exit status; the repeated run is charged and its stdout suppressed. Initial test binary is removed per task. The incremental deployment recipe rebuilds after the actual repair and reuses only the unchanged third-call artifact; it never skips running tests or caches their result.',
           'E25在驻留控制也定位到check启动／回收的大段墙钟区间。E26另冻新768词／1200万任务，修复改为两个输入的calc(x)=3*x−2，记录spawn返回及child main／compute-end。每次真实工具都将同binary运行两次并验证退出一致，第二次stdout丢弃、成本照收；每任务开头删除旧binary。显式增量部署命令在实际修正后重建，只在第三次源未变化时复用artifact，从不跳过测试或缓存测试结果。'), '',
        table(['Rebuilt this call','Execution','n calls','Wall median ms','Spawn call median ms','Pre-main median ms','Compute median ms'],[
            [r['compiled_this_call'],r['execution'],r['samples'],f"{r[r['execution']+'_wall_ms']['median']:.3f}",f"{r[r['execution']+'_spawn_ms']['median']:.3f}",f"{r[r['execution']+'_pre_main_ms']['median']:.3f}",f"{r[r['execution']+'_compute_ms']['median']:.3f}"] for r in e['E26']['launch_summary']]), '',
        '![Executable launch and incremental build](figures/tool-launch.svg)', '',
        table(['Mode','Complete task median [min,max] ms','After-tool wait sum median ms'],[
            [r['mode'],f"{r['task_ms']['median']:.3f} [{r['task_ms']['min']:.3f}, {r['task_ms']['max']:.3f}]",f"{r['post_tool_sum_ms']['median']:.3f}"] for r in e['E26']['summary'] if r['kind']=='task_timing']), '',
        table(['Baseline','Candidate','Task saving median [min,max] ms','Faster /7','Compiler wall saving median ms','Run wall saving median ms'],[
            [r['baseline'],r['mode'],f"{r['task_ms']['median_saving']:.3f} [{r['task_ms']['min_saving']:.3f}, {r['task_ms']['max_saving']:.3f}]",r['task_ms']['positive_pairs'],f"{r['compile_wall_ms_sum']['median_saving']:.3f}",f"{r['run_wall_ms_sum']['median_saving']:.3f}"] for r in e['E26']['paired_summary']]), '',
        tr('New-artifact first-run pre-main median is278.015ms (spawn call.179ms); immediate same-artifact rerun pre-main is1.788ms. First-run wall287.626ms versus rerun10.066ms, with compute7.978/6.561ms. Reused third-call artifacts have pre-main1.149ms. A large common delay is therefore after process creation and before main on first execution, not inside the arithmetic or specific to KV cleanup. The explicit incremental recipe reduces paired complete task median327.722ms, range283.323–395.514ms,7/7 faster; all tests still run. This is a tool-workflow optimization, not llama speedup. Early cleanup still has negative pairs: E26 early versus return ranges−135.317 to366.685ms; hold versus early−210.271 to168.660ms. Keep runtime defaults unchanged.',
           '新artifact首次运行pre-main中位278.015ms（spawn调用.179ms），同artifact立即再运行pre-main为1.788ms；总运行墙钟287.626→10.066ms，计算7.978／6.561ms。复用的第三轮artifact pre-main为1.149ms。大段共同延迟因此定位在首次执行的进程创建后、main前，不在算术中，也不专属于KV清理。显式增量命令使完整任务逐对中位减少327.722ms，范围283.323–395.514ms、7/7更快，测试照常执行；这是工具流程优化，不是llama提速。清理仍有负对：E26 early相对return范围−135.317至366.685ms，hold相对early−210.271至168.660ms，默认策略保持不变。'), '',
        tr('Pre-main contains process creation and loader/platform work; spawn-call time is a contained observation and must not be added to it. Parent scheduling can resume after child main, so no universal spawn-return-before-main ordering is assumed. The new same-artifact paired trace can locate first-execution delay but does not prove Gatekeeper/AMFI/SSD or any specific kernel cause. E24 had no such child-entry timestamps, so its313ms pair remains unassigned at this finer boundary. Global resource noise observed in E25 is retained, not retrospectively filtered out.',
           'pre-main包含进程创建及loader／平台工作；spawn调用是其中的观测，不可再相加。父进程可能在child已进main后恢复调度，不假设所有样本spawn返回都早于main。同artifact配对可定位首次执行延迟，不能据此指定Gatekeeper／AMFI／SSD或某个内核原因。旧E24没有child入口时间戳，其313ms那对在这个更细边界仍无法追溯确定，全局资源噪声也不事后过滤。'), '',
        tr('All stages, calibrated and complete tasks, negative task pairs and launch strata remain in [tool-launch-stages.csv](data/tool-launch-stages.csv), [tool-launch-tasks.csv](data/tool-launch-tasks.csv), [tool-launch-pairs.csv](data/tool-launch-pairs.csv), [tool-launch-pair-summary.csv](data/tool-launch-pair-summary.csv) and [tool-launch-executions.csv](data/tool-launch-executions.csv). E26 adds167 native rows:18 calibration calls+6 tasks,105 evaluation calls+35 tasks,3 status. Three fresh-KV references check123 call rows. All246 actual check executions (including calibration) remain charged within their123 tools. Repeated checks add work, so compare controls within E26 only. Runtime capacity/ETA/cleanup defaults remain resident/timed/return; the incremental recipe is a benchmark/deployment choice, not automatic cxf command rewriting.',
           '完整阶段、标定／任务、负逐对及首次执行分层见[tool-launch-stages.csv](data/tool-launch-stages.csv)、[tool-launch-tasks.csv](data/tool-launch-tasks.csv)、[tool-launch-pairs.csv](data/tool-launch-pairs.csv)、[tool-launch-pair-summary.csv](data/tool-launch-pair-summary.csv)及[tool-launch-executions.csv](data/tool-launch-executions.csv)。E26新增167条native：18标定调用＋6任务、105评价调用＋35任务、3状态；3个fresh-KV参考核对123调用。含标定共246次实际check执行，全部计入123个工具成本。重复测试增加工作，只比较E26同轮对照。运行时默认仍resident／timed／return，增量命令是基准／部署选择，不是cxf自动改写命令。'), '',
        '## '+tr('E27 · normal resident multi-tool flow', 'E27 · 正常常驻多轮工具流程'), '',
        tr('Both controls retain KV throughout the active task. Six real calls read configuration, observe a failed validator, write the correction, pass validation, read back, and validate again. Native prepares the actual receipt and samples first greedy after every call. Compare direct original-tool execution with the existing resident coordinator; no artificial save, eviction, restore or recomputation baseline. Both use the same prebuilt validator and fixed command, with no compilation or incremental-build optimization during timing. Model/initial history and recorded fixture first-execution warmup are excluded. Scripted choices isolate execution from0.6B tool-decision quality.',
           '两个控制都在任务内持续保留KV。六次真实调用依次读配置、观察验证失败、写修正、验证通过、回读、再次验证；每轮真实收据经Native准备后取首greedy。原工具直接执行与现有resident协调包装比较，不造save／逐出／恢复或重算基线。两组使用同一预构建验证程序及固定命令，计时内无编译或增量构建优化。模型／初始历史及已记录的程序首次执行暖机单列排除，动作固定以隔离执行成本，不是0.6B自主能力评分。'), '',
        table(['History words','Mode','n tasks','Complete six-call task ms','After-tool wait sum ms','New evaluated tokens'],[
            [r['words'],r['mode'],r['samples'],f"{r['task_ms']['median']:.3f}",f"{r['post_tool_sum_ms']['median']:.3f}",r['evaluated_tokens']['median']] for r in e['E27']['summary'] if r['kind']=='task_timing']), '',
        '![Resident multi-tool flow](figures/resident-flow.svg)', '',
        table(['History words','Wrapper task saving median [min,max] ms','Faster /7','After-tool saving median ms','Evaluated-token difference'],[
            [r['words'],f"{r['task_ms']['median_saving']:.3f} [{r['task_ms']['min_saving']:.3f}, {r['task_ms']['max_saving']:.3f}]",r['task_ms']['positive_pairs'],f"{r['post_tool_sum_ms']['median_saving']:.3f}",r['evaluated_tokens']['median_saving']] for r in e['E27']['paired_summary']]), '',
        tr('No extra preparation is available while tools run without new input: stable history KV is already ready. Both modes evaluate397 new tokens across six calls and preserve the full canonical/fresh-greedy result. Short/long wrapper task saving is−14.293/+5.014ms, faster2/7 and4/7, with negative pairs in both cases. This is no stable extra latency benefit. Prefix reuse counters quantify shared work avoided, not a measured speedup against deliberately discarded KV. Raw task wall, five excluded post-token oracle intervals, common collector bookkeeping and fixed tool durations remain separate.',
           '工具执行期间若没有新输入，就没有额外准备可隐藏：稳定历史KV已经就绪。两模式六轮均只新增评估397 token，完整canonical／fresh-greedy一致。短／长包装任务逐对中位节省−14.293／+5.014ms，仅2/7／4/7更快，两档都有负对，不能证明稳定额外收益。前缀复用计数表示免做的工作量，不是对主动丢KV基线的实测提速；原任务墙钟、前五段首token后oracle排除值、共同collector记账及固定工具耗时分列。'), '',
        tr('Indexed calls/tasks/pairs are in [resident-flow-calls.csv](data/resident-flow-calls.csv), [resident-flow-tasks.csv](data/resident-flow-tasks.csv) and [resident-flow-pairs.csv](data/resident-flow-pairs.csv). E27 adds199 records:168 tool calls,28 complete tasks,3 status. Twelve independent fresh references validate all calls. Save/evict/restore/speculative preparation and private KV files are zero. ASan/UBSan, actual repair, Native14K, existing Stream and default regressions pass; no production API/default or build command changed.',
           '逐条调用／任务／对照见[resident-flow-calls.csv](data/resident-flow-calls.csv)、[resident-flow-tasks.csv](data/resident-flow-tasks.csv)及[resident-flow-pairs.csv](data/resident-flow-pairs.csv)。E27新增199记录：168次工具调用、28完整任务、3状态；12个独立fresh参考核对全部调用。save／逐出／恢复／推测准备和私有KV文件均为0。ASan/UBSan、实际修正、Native14K、既有Stream及默认回归通过，未改生产API／默认值或构建命令。'), '',
        '## '+tr('E28 · resident streaming from a real process', 'E28 · 真实进程源的常驻流式预填充'), '',
        tr('A real prebuilt process reads twelve immutable report units from a file, performs0/40M compute iterations per unit, and immediately flushes each completed NDJSON unit. Payload80/240 words and wait-all/coalesced/eager modes have identical content and CPU work within each case. There are no sleep/network gaps or free idle interval after the last payload. The model retains its1024-word initial history and all accepted-prefix KV. Task starts at producer launch; producer CPU/wall, input timing, first greedy and normal Stream close are charged. Full-token oracle work follows first greedy and is subtracted only from complete-task wall; independent fresh prefill occurs after normal close and is recorded separately.',
           '真实预构建进程从文件读12个不可变报告单元，每块实际执行0／4000万循环，完成后立即flush NDJSON；两档80／240词和wait_all／合批／急切三模式，在同场景内容及CPU工作完全相同。无sleep／人为网络gap，最后payload后无免费尾部空等。模型保留1024词初始历史和已接收前缀KV。从producer启动计完整任务，计入源CPU／墙钟、输入、首greedy及Stream正常关闭；完整分词oracle在首greedy后执行，仅从完成墙钟扣除，独立fresh预填充在正常close后单列记录。'), '',
        table(['Words / unit','CPU iterations / unit','Mode','n','After-input first median ms','Total first median ms','Complete incl. close median ms','Prefill execution median ms','Decode calls median'],[
            [r['words'],r['producer_iterations'],r['mode'],r['samples'],f"{r['post_input_first_ms']['median']:.3f}",f"{r['task_first_ms']['median']:.3f}",f"{r['task_complete_ms']['median']:.3f}",f"{r['prefill_ms']['median']:.3f}",r['input_decode_calls']['median']] for r in e['E28']['summary']]), '',
        '![Resident real-process streaming](figures/resident-stream.svg)', '',
        table(['Words / unit','CPU iterations','Baseline','Candidate','Complete task saving median [min,max] ms','Faster /7','After-input saving median ms','Prefill execution saving median ms'],[
            [r['words'],r['producer_iterations'],r['baseline'],r['mode'],f"{r['task_complete_ms']['median_saving']:.3f} [{r['task_complete_ms']['min_saving']:.3f}, {r['task_complete_ms']['max_saving']:.3f}]",r['task_complete_ms']['positive_pairs'],f"{r['post_input_first_ms']['median_saving']:.3f}",f"{r['prefill_ms']['median_saving']:.3f}"] for r in e['E28']['paired_summary']]), '',
        tr('CPU-paced complete-task paired savings are136.054/159.388ms at80 words for coalesced/eager, and213.587/234.151ms at240 words; all four comparisons are7/7 faster. Burst input has no stable gain: coalesced/eager paired savings are−3.167/−.975ms at80 words and−8.827/−4.210ms at240. At80-word paced input, coalesced prefill execution increases by71.886ms and producer wall by17.769ms in paired medians, yet complete task improves136.054ms: latency is reduced by overlapping paid work, not by cheaper inference. Do not add these separate medians to reconstruct a total. Digest text differs between0/40M source scenarios (1126/1222 input tokens at80 words,3046/3142 at240); only within-scenario mode comparisons are controlled, not cross-scenario subtraction.',
           'CPU持续产出场景的完整任务逐对节省：80词合批／急切136.054／159.388ms，240词213.587／234.151ms，四个对照均7/7更快。突发输入没有稳定收益：80词合批／急切节省−3.167／−.975ms，240词−8.827／−4.210ms。80词持续产出时，合批的预填充执行逐对中位增加71.886ms、producer墙钟增加17.769ms，完整任务仍快136.054ms；收益来自已计费工作的重叠，不是推理计算变便宜，且不能相加这些独立中位数反推总时。0／4000万源场景的digest正文不同（80词新增1126／1222 token、240词3046／3142），只做同场景模式对照，不跨场景相减。'), '',
        tr('Actual producer and arrival times are retained; overlap can slow the producer or increase small-batch execution. Lower after-input wait alone is not a task speedup. See [resident-stream-tasks.csv](data/resident-stream-tasks.csv), [resident-stream-pairs.csv](data/resident-stream-pairs.csv) and indexed [resident-stream-arrivals.csv](data/resident-stream-arrivals.csv), with [resident-summary.csv](data/resident-summary.csv) / [resident-pair-summary.csv](data/resident-pair-summary.csv) for full ranges. E28 has87 native records:84 complete streaming tasks and3 status. Arrival arrays expand only in derived CSV, not into new independent sample counts. All modes keep the same canonical tokens/greedy and evaluate only new input; no snapshot, forced eviction or build change is involved.',
           '保留真实producer与到达时间；重叠可能拖慢producer或增加小批次执行，输入后等待下降不能单独当任务提速。详见[resident-stream-tasks.csv](data/resident-stream-tasks.csv)、[resident-stream-pairs.csv](data/resident-stream-pairs.csv)及带索引的[resident-stream-arrivals.csv](data/resident-stream-arrivals.csv)，全范围在[resident-summary.csv](data/resident-summary.csv)／[resident-pair-summary.csv](data/resident-pair-summary.csv)。E28为87条native：84个完整流式任务＋3状态；arrival数组只在派生CSV展开，不虚增独立样本。各模式canonical／greedy相同，只评估新输入，不涉及snapshot、主动逐出或构建变更。'), '',
        tr('This is actual local-process semantic-unit streaming, not vendor cloud SSE, arbitrary token-fragment submission or automatic agentctl routing. Stream tools remain empty and its worker exclusive. A first sanitizer collector failed when its extra simultaneous fresh-reference KV exceeded shared8192 capacity after nine completed tasks. Failure artifacts are retained outside performance aggregates. The final oracle runs after normal stream close without changing workload/capacity; final stream collector ASan and unchanged Native/Stream regressions pass. Lazy GPU setup, machine drift, negative task pairs and additional execution remain visible; no E26 build savings or cross-experiment gains are added.',
           '这里是真实本地进程的完整语义块流水线，不是厂商云SSE、任意token片段提交或agentctl自动接线；Stream tools仍空、worker独占。首次sanitizer collector在9个完成任务后，因额外同时保留的fresh参考KV超过共享8192容量而失败，原失败保留且不进性能汇总。最终oracle移到正常stream close后，不改工作量／容量；最终collector ASan及未变Native/Stream回归通过。GPU惰性初始化、机器漂移、负任务对及额外执行都保留，不累加E26构建收益或跨实验收益。'), '',
        '## '+tr('E29 · actual agentctl tool-output prefill, resident KV', 'E29 · agentctl真实工具输出预填充，KV常驻'), '',
        tr('The output stream now passes through the actual native CLI REPL, capability registry, AgentStore and test.run executor. Both explicit off/on modes use identical body-first receipts with final status footers and identical trailing-LF admission. Default CLI receipts remain unchanged. A fixed Native-parser action sequence selects three real test calls then DONE; four actual Native prepare/first-greedy operations run per task. This measures integration and scheduling, not0.6B autonomous planning or full completion latency.',
           '输出流已经过实际Native CLI REPL、能力注册、AgentStore和test.run执行器。显式off/on使用完全相同的正文优先／最终状态尾收据及入站尾LF；默认CLI收据不变。固定Native-parser动作选择三次真实test.run再DONE，每任务执行四次实际Native准备／首greedy。这是接线和调度验收，不是0.6B自主规划或完整生成速度。'), '',
        table(['Words / line','CPU iterations / line','Mode','Tasks','Whole task ms [min,max]','Post-tool sum ms','Total prefill ms','Adopted KV tokens'],[
            [r['words'],r['producer_iterations'],r['mode'],r['samples'],f"{r['task_ms']['median']:.3f} [{r['task_ms']['min']:.3f},{r['task_ms']['max']:.3f}]",f"{r['post_tool_sum_ms']['median']:.3f}",f"{r['prefill_sum_ms']['median']:.3f}",r['adopted_tokens']['median']] for r in e['E29']['summary']]), '',
        '![Actual agentctl output integration](figures/tool-output-cli.svg)', '',
        table(['Words / line','CPU iterations / line','Task saving ms [min,max]','Faster /7','Post-tool saving ms','Extra prefill ms','Extra tool ms','Extra suffix-tokenization IDs'],[
            [r['words'],r['producer_iterations'],f"{r['task_ms']['median_saving']:.3f} [{r['task_ms']['min_saving']:.3f},{r['task_ms']['max_saving']:.3f}]",r['task_ms']['positive_pairs'],f"{r['post_tool_sum_ms']['median_saving']:.3f}",f"{-r['prefill_sum_ms']['median_saving']:.3f}",f"{-r['tool_sum_ms']['median_saving']:.3f}",-r['stream_tokenized_tokens']['median_saving']] for r in e['E29']['paired_summary']]), '',
        tr('Savings are paired off minus on, not differences between group medians. Raw wall, exact excluded post-token oracle cost, every warmup/evaluation task, phase timings and negative pairs remain archived.515 native rows contain64 tasks (8 warmup/56 evaluation),192 actual tool executions (168 evaluation),256 full-token oracles and3 status rows. Independent13-case sanitizer checks include fresh-KV greedy, Unicode/BPE tails, truncation, timeout, cancellation and execution-once. Native14K, original Stream and default C/HTTP regressions pass. The first CLI qualification failure (tool-only counter assumption and first-user LF invalidation) is retained separately; LF normalization precedes all performance tasks.',
           '节省为逐对off减on，不是两组中位数相减。保留原始wall、逐次排除的首token后oracle成本、全部预热／评价任务、阶段时序和负对。515条native包含64任务（8预热／56评价）、192次真实工具执行（168评价）、256次全文token oracle和3状态。独立13项sanitizer检查包含fresh-KV greedy、Unicode/BPE尾、截断、超时、取消及仅执行一次；Native14K、原Stream和默认C/HTTP回归通过。首次CLI验收失败（工具独占计数假设与首轮用户LF失效）单独保留；LF归一化早于全部性能任务。'), '',
        tr('There are no snapshots or forced eviction. Provisional output shares the current canonical session; latest-only4KiB queue and4KiB worker copy are bounded suffix scratch, not another full history. Full final template rendering and prefix verification still run. BPE may replay/discard tail tokens; first-token readiness and actual task savings must be assessed together with added small-batch work, join wait and producer contention.8192-token physical KV allocation remains896MiB. See [tasks](data/tool-output-tasks.csv), [pairs](data/tool-output-pairs.csv), [stages](data/tool-output-stages.csv), [summary](data/tool-output-summary.csv) and [paired summary](data/tool-output-pair-summary.csv). The separate production0.6B probe returned Native format error (rc7), executed zero tools and remains a capability failure. No build optimization, cloud SSE, Windows/CUDA or cross-experiment gains are included.',
           '没有快照或主动逐出。临时输出共享当前canonical session；latest-only4KiB队列和4KiB工作副本是有界后缀scratch，不是另一份完整历史。最终完整模板渲染／前缀检查仍执行；BPE可能重算／丢弃尾token。要把首token准备与实际任务收益、额外小批计算、join等待、producer争用一起看；8192 token物理KV仍896MiB。详见[任务](data/tool-output-tasks.csv)、[逐对](data/tool-output-pairs.csv)、[阶段](data/tool-output-stages.csv)、[汇总](data/tool-output-summary.csv)与[逐对汇总](data/tool-output-pair-summary.csv)。单独真实0.6B生产探测返回Native格式错误rc7、零工具执行，能力失败保留。不包含构建优化、云SSE、Windows/CUDA或跨实验叠加收益。'), '',
        '## '+tr('E30 · adaptive output observation gate', 'E30 · 输出观察窗与结束后停止预填充'), '',
        tr('A frozen10ms initial gate skips speculative work when the tool has already finished; queued tail work also stops after completion. New40/48-word,0/30M-iteration tasks;7 pairs each. Same real CLI and canonical/greedy checks as E29. Wrapper minus join includes owner messaging and setup, not pure thread cost. E29 burst frontend was1.632/3.037ms, non-join wrapper0.828/0.935ms, versus extra prefill46.853/12.951ms. These are phase measurements, not a causal small-batch/tokenizer/thread ablation.',
           '固定10ms首次观察窗：工具已结束则跳过推测，后续也不消费已结束工具的积压尾。新40/48词、0/3000万循环任务，各7对；真实CLI及canonical/greedy校验与E29一致。wrapper减join包含owner通信与准备，不是纯线程成本。E29突发前端1.632/3.037ms、非join包装0.828/0.935ms，额外prefill46.853/12.951ms；这是阶段测量，尚不是小批次／分词／线程的因果消融。'), '',
        table(['Words','Iterations','Task saving ms [min,max]','Faster /7','Extra prefill ms','Extra frontend ms'],[[r['words'],r['producer_iterations'],f"{r['task_ms']['median_saving']:.3f} [{r['task_ms']['min_saving']:.3f},{r['task_ms']['max_saving']:.3f}]",r['task_ms']['positive_pairs'],f"{-r['prefill_sum_ms']['median_saving']:.3f}",f"{-r['stream_front_ms']['median_saving']:.3f}"] for r in e['E30']['paired_summary']]), '',
        '![Adaptive output](figures/tool-output-adaptive.svg)', '',
        tr('All515 rows and negative pairs retained. The new workload differs from E29; no same-workload old-on comparison or isolated tokenization-only/thread-only control was measured. Do not infer a causal improvement magnitude from cross-experiment differences. See [E30 evidence](../evidence/tool-output-adaptive-20261031.json).',
           '全部515记录和负对保留。负载不同于E29，本轮没有同负载旧on或仅分词／仅线程隔离控制，不能用跨实验差值宣称因果改善幅度。见[E30证据](../evidence/tool-output-adaptive-20261031.json)。'), '',
        '## '+tr('E31/E32 · matched controls and output-growth gate', 'E31/E32 · 同负载隔离与输出增长门槛'), '',
        tr('E31 rotates off, E29 old, E30 on, thread/owner-only and tokenize-only on identical40/48-word workloads. E32 validates off/on/progress on new36/52-word workloads. Thread includes callbacks/queue/owner round trips; token adds only suffix construction and tokenizer without canonical/KV edits. Group differences include timing interactions; they are not additive pure-component costs.',
           'E31同40/48词负载轮换off、E29 old、E30 on、仅线程/owner和仅分词；E32换36/52词负载验证off/on/progress。thread含回调、队列和owner往返；token只增加局部后缀构造／分词，不改canonical/KV。组间差包含调度互动，不能相加为纯部件成本。'), '',
        table(['Experiment','Words','Iterations','Mode vs off','Task saving ms [min,max]','Faster /7','Extra prefill ms','Extra frontend ms'],[[eid,r['words'],r['producer_iterations'],r.get('mode','on'),f"{r['task_ms']['median_saving']:.3f} [{r['task_ms']['min_saving']:.3f},{r['task_ms']['max_saving']:.3f}]",r['task_ms']['positive_pairs'],f"{-r['prefill_sum_ms']['median_saving']:.3f}",f"{-r['stream_front_ms']['median_saving']:.3f}"] for eid in ['E31','E32'] for r in e[eid]['paired_summary']]), '',
        table(['Experiment','Words','Iterations','Baseline','Candidate','Task saving median [min,max] ms','Faster /7'],[[eid,r['words'],r['producer_iterations'],r['baseline'],r['mode'],f"{r['task_ms']['median_saving']:.3f} [{r['task_ms']['min_saving']:.3f},{r['task_ms']['max_saving']:.3f}]",r['task_ms']['positive_pairs']] for eid in ['E31','E32'] for r in e[eid]['contrasts']]), '',
        '![Matched controls](figures/tool-output-isolation.svg)', '',
        '![Growth gate](figures/tool-output-progress.svg)', '',
        tr('Progress: zero speculative updates in42 evaluated burst calls. Still not universally better than timer:36-word paced tasks regress32.246ms (2/7 faster),52-word burst regresses13.203ms. Worst burst versus off regresses30.462ms:23.740ms extra tool wall,5.691ms post-tool, zero streaming prefill/tokenization,0.391ms wrapper and0.058ms join. OS scheduling versus indirect contention is not separately traced. Keep progress optional; no stable tail-reduction claim.',
           '增长策略在42次评价突发调用中推测更新为零，但没有全面优于计时策略：36词持续组反慢32.246ms（2/7更快），52词突发反慢13.203ms。相对关闭最差突发仍慢30.462ms，其中工具墙钟增加23.740ms、工具后增加5.691ms，流式预填充与分词均为零，包装增加0.391ms、join增加0.058ms。未进一步分开系统调度与间接争用；策略保持显式可选，不宣称稳定尾延迟改善。'), '',
        tr('E30 worst pair:54.902ms slower, tool14.659ms plus post-tool41.046ms; extra prefill37.933ms and stream frontend0.918ms. Two burst tools started decode before their16ms completion, leaving113/132ms join waits. The10ms timer cannot distinguish late process reaping from ongoing output. Progress requires a later growing output observation at least10ms after first output, never timer expiry alone; final output cannot trigger speculation. All negatives, raw walls and oracle exclusions retained.',
           'E30最差对慢54.902ms，其中工具多14.659ms、工具后多41.046ms；额外prefill37.933ms、stream前端0.918ms。两次突发在约16ms完成前启动decode，留下113/132ms join等待。10ms计时器无法区分晚回收与持续输出。progress要求首输出后至少10ms再次观测到正文增长，单独超时和最终回调均不触发推测。负对、原始wall和oracle排除均保留。'), '',
        '## '+tr('E33–E35 · producer, process reaping and worker attribution', 'E33–E35 · 工具、进程回收与线程归因'), '',
        tr('E33 repeats36/52-word workloads with off/on/progress/thread controls. E34 freezes an optional macOS exit-event wait and validates new44/50-word workloads with all six original/event modes. EOF events change process waiting only; KV remains resident. Positive values below mean baseline minus candidate; every negative pair remains included.',
           'E33在36/52词同负载补off/on/progress/thread对照；E34冻结可选macOS退出事件等待，换44/50词新负载验证六组原版／事件版。事件模式只改进程等待，KV保持常驻。下表正值为baseline−candidate，所有负对保留。'), '',
        table(['Experiment','Words','Iterations','Baseline','Candidate','Task saving ms [min,max]','Faster /7','Tool saving ms','EOF wait saving ms'], [[eid,r['words'],r['producer_iterations'],r['baseline'],r['mode'],f"{r['task_ms']['median_saving']:.3f} [{r['task_ms']['min_saving']:.3f},{r['task_ms']['max_saving']:.3f}]",r['task_ms']['positive_pairs'],f"{r['tool_sum_ms']['median_saving']:.3f}",f"{r['eof_poll_ms']['median_saving']:.3f}"] for eid in ['E33','E34','E35'] for r in e[eid]['attribution']]), '',
        '![Process attribution](figures/tool-output-reap.svg)', '',
        '![Exit event validation](figures/tool-output-event.svg)', '',
        tr('E33 reproduces a30.529ms worst36-word burst regression:11.706ms extra tool wall,12.008ms extra EOF polling,14.309ms extra post-tool wait. The52-word worst44.648ms regression instead has8.741ms extra startup and34.043ms extra post-tool waiting, with essentially no polling difference. Growth performs no speculative updates in these burst cases. Thus polling explains a concrete portion, not every30ms-class regression.',
           'E33复现36词突发最差慢30.529ms：工具多11.706ms、EOF轮询多12.008ms、工具后多14.309ms。52词最差慢44.648ms却是启动多8.741ms、工具后多34.043ms，轮询差几乎为零。这些突发growth没有推测更新。轮询解释了具体一部分，不能解释所有30ms级回退。'), '',
        tr('The old36-word paced32.246ms growth regression does not repeat: E33 growth saves16.361ms versus timer. Producer wall saves6.135ms, CPU2.924ms and EOF wait changes only−0.030ms (separate medians are not additive). Worker queue/callback observations are much smaller than tens of milliseconds; they do not prove absence of indirect contention. No frequency/bandwidth/scheduler counters establish which hardware effect caused remaining variation. E32 has no such telemetry, so its exact historical pair cannot be retroactively resolved.',
           '旧36词持续组增长策略慢32.246ms未复现：E33相对定时快16.361ms，producer墙钟少6.135ms、CPU少2.924ms，EOF等待只多0.030ms（独立中位数不可相加）。观测到的worker排队／回调远小于几十毫秒，但不能据此排除间接争用。未采频率、带宽和OS调度计数器，不能进一步硬指认硬件原因。E32缺少该观测，旧单对无法追溯定论。'), '',
        tr('See [process stages](data/tool-output-process-stages.csv) and [all matched contrasts](data/tool-output-process-pairs.csv). Child-end precedes sidecar write/exit; after-producer time includes this overhead. eof_poll_ms retains its historical name but measures event waits in event modes. Native default remains unchanged; select on-event/progress-event explicitly in an idle REPL. off-event is the disabled-prefill executor control, used with prefill off.13 sanitizer unit cases per revision plus32/48 actual CLI tasks pass; process EOF/timeout/once checks and default C/HTTP/CLI regression pass. Native14K/full Stream checks remain historical E29 acceptance. No Windows/CUDA, cloud SSE, physical KV release or tail guarantee.',
           '明细见[进程阶段](data/tool-output-process-stages.csv)和[全部配对](data/tool-output-process-pairs.csv)。child-end在sidecar写入／退出前，后段包含观测IO；eof_poll_ms历史名称保留，在事件组表示实际事件等待。默认策略不变，空闲REPL显式选择on-event/progress-event；off-event须配合prefill off作为关闭推测的执行器控制。两版各13个sanitizer单元场景及32／48个真实CLI任务通过；EOF／超时／执行一次检查和默认C/HTTP/CLI回归通过。Native14K／完整Stream仍引用E29历史验收。不宣称Windows/CUDA、云SSE、物理KV释放或尾延迟保证。'), '',
        tr('E35:84 tool calls per mode show maximum EOF waits12.015ms (poll),12.013ms (off-event),12.006ms (growth-event),1.262ms (off-race) and1.263ms (growth-race). Paced executor-only off-race versus off task savings40.677/48.196ms are7/7 positive. Streaming versus the same corrected off-race executor saves152.085/138.815ms (7/7,6/7); burst savings−0.730/+7.770ms are not stable. Growth-race versus growth-event paced medians are−8.112/+6.640ms, not a universal improvement.',
           'E35每模式84次工具调用，EOF等待最大值分别为poll12.015ms、off-event12.013ms、growth-event12.006ms、off-race1.262ms、growth-race1.263ms。持续任务单独修正执行器off-race相对off快40.677／48.196ms，均7/7；流式相对相同修正的关闭组快152.085／138.815ms（7/7、6/7），突发−0.730／+7.770ms并不稳定。growth-race相对growth-event持续组为−8.112／+6.640ms，不是全面改善。'), '',
        tr('E35 worst burst off-race versus off still regresses144.433ms: post-tool115.438ms and cumulative prefill138.381ms extra, with zero EOF wait and zero speculative work. The54-word paced growth-race worst versus growth-event regresses110.100ms: producer wall127.289ms extra (CPU29.921ms, non-CPU97.368ms), owner queue only0.004ms extra, prefill14.954ms less. Those outliers do not support blaming direct worker queueing or the exit wait. Indirect resource contention and environment variation remain unresolved.',
           'E35最差突发off-race相对off仍慢144.433ms：工具后多115.438ms、累计prefill多138.381ms，EOF等待和推测工作均为零。54词持续growth-race相对growth-event最差慢110.100ms，producer墙钟多127.289ms（CPU29.921ms、非CPU97.368ms），owner排队仅多0.004ms，prefill反少14.954ms。这些负对不支持直接归咎于worker排队或退出等待；间接资源争用与环境波动仍未细分。'), '',
        tr('E33 per-tool owner queue medians for timer/growth/thread-only are0.013/0.006/0.014ms, maxima2.210/0.486/11.388ms; callback maxima0.063/0.030/0.074ms. The thread-only queue outlier remains visible; small medians are not an assertion of zero contention. All500 separate syscall observations are in [exit probes](data/tool-output-exit-probes.csv), with concurrent-development rows clearly labeled.',
           'E33逐工具owner排队中位数：timer/growth/thread-only为0.013／0.006／0.014ms，最大2.210／0.486／11.388ms；回调最大0.063／0.030／0.074ms。线程控制的排队异常值仍展示，小中位数不等于没有争用。另500条系统调用观测见[退出探针](data/tool-output-exit-probes.csv)，并发开发期记录单独标注。'), '',
        '![Exit race validation](figures/tool-output-race.svg)', '',
        tr('E34 retains large negatives:44-word burst on-event versus on has a132.809ms worst regression with zero speculative updates; startup adds26.051ms and cumulative prefill105.400ms.50-word burst progress-event versus progress has an82.384ms worst regression, including11.317ms EOF wait and73.088ms post-tool wait. No negative was removed or relabeled as a win.',
           'E34保留大幅负对：44词突发on-event相对on最差慢132.809ms，推测更新仍为零，启动多26.051ms、累计prefill多105.400ms；50词突发progress-event相对progress最差慢82.384ms，含11.317ms EOF等待和73.088ms工具后等待。没有删负样本或把负结果改称收益。'), '',
        tr('A separate100-exit syscall probe found10 waits over1ms, all after kevent registration returned ESRCH with no exit event. Retrying waitpid once is insufficient in that exit-in-progress window. E35 freezes a1ms bounded retry only after ESRCH or observed NOTE_EXIT, otherwise keeping normal event waiting and timeout checks. It validates46/54-word,0/15M-iteration new workloads, off/off-event/progress-event/off-race/progress-race, one warmup plus seven evaluations each. The isolated final200-exit alternating probe triggered no positive waits in either mode, retained as a non-reproduction rather than evidence of a speedup. Runtime success and timing effects are distinct.',
           '独立100次退出系统调用探针中，10次超过1ms的等待全部发生在kevent注册返回ESRCH且未收到退出事件之后；只再试一次waitpid不足以避开该退出窗口。E35冻结仅在ESRCH或已收到NOTE_EXIT后用1ms有界重试，其他情况仍正常等事件并检查超时。换46/54词、0/1500万循环的新负载，off/off-event/progress-event/off-race/progress-race各1预热＋7评价。最终独占200次交替探针两组均未触发正等待，保留为未复现，不能拿它当提速证据。功能正确与性能效果分开。'), '',
        tr('E35 adds13 sanitizer unit cases,40 real CLI tasks and both event/race EOF/status/timeout/once checks. The corrected policy remains opt-in: /tool-output-policy progress-race with prefill on; off-race with prefill off is its executor-only control. The report tables include the exact paired whole-task results and all negatives; old evidence/source archives remain immutable.',
           'E35增加13个sanitizer单元场景、40个真实CLI任务和event/race两路径的EOF／状态／超时／执行一次检查。修正版仍显式可选：/tool-output-policy progress-race配合prefill on；off-race配合prefill off是执行器控制。上表保留逐对完整任务成绩和全部负对；历史证据与实测源码归档不变。'), '',
        '## '+tr('E36/E37 · remaining regressions and lazy consumer launch', 'E36/E37 · 剩余回退隔离与按需启动消费者'), '',
        tr('E36 repeats46/54-word,0/15M-iteration tasks with off-race, dormant consumer, same-growth-gate owner no-op, tokenizer-only and real prefill controls. Every group retains the exit-race correction and identical final receipts/tokens/greedy. E37 freezes lazy consumer creation and validates new42/55-word,0/18M tasks with off/eager/lazy growth. KV remains resident; no snapshot, eviction or build-command change.',
           'E36同46/54词、0/1500万循环负载，比较off-race、休眠消费者、同增长门槛owner空操作、仅分词和真实预填充；退出竞态修正及最终收据／token／greedy保持一致。E37冻结按需创建消费者，再换42/55词、0/1800万循环验证off／原增长／按需增长。KV常驻，无快照、逐出或构建命令优化。'), '',
        table(['Experiment','Words','Iterations','Baseline','Candidate','Task saving ms [min,max]','Faster /7','Producer saving ms','Final prefill saving ms','Final prepare CPU saving ms'],[[eid,r['words'],r['producer_iterations'],r['baseline'],r['mode'],f"{r['task_ms']['median_saving']:.3f} [{r['task_ms']['min_saving']:.3f},{r['task_ms']['max_saving']:.3f}]",r['task_ms']['positive_pairs'],f"{r['producer_wall_ms']['median_saving']:.3f}",f"{r['final_prefill_ms']['median_saving']:.3f}",f"{r['final_prepare_cpu_ms']['median_saving']:.3f}"] for eid in ['E36','E37'] for r in e[eid]['contention_contrasts']]), '',
        '![Same-load isolation](figures/tool-output-contention.svg)', '',
        tr('Inference execution varies even with no consumer: burst off-race has identical work, eight decode calls and2407/2599 evaluated tokens at46/54 words, yet cumulative final prefill spans663.212–773.431ms and652.351–723.838ms. The46-word dormant-consumer worst pair regresses52.427ms: final prefill51.812ms extra, process CPU0.342ms less, producer0.292ms less. The46-word tokenizer-control worst regresses176.074ms: final prefill135.522ms extra but only11.641ms extra process CPU, identical work and zero stream evaluation. Later prepares execute after consumer join; direct simultaneous consumer/owner contention cannot explain this phase. Indirect effects and device/system scheduling remain unseparated; CPU time is not GPU time.',
           '没有消费者时推理执行也会波动：突发off-race的计算量固定为8次decode、46／54词分别2407／2599个evaluated token，累计最终prefill仍为663.212–773.431ms／652.351–723.838ms。46词休眠线程最差对慢52.427ms，prefill多51.812ms，processCPU反少0.342ms，producer少0.292ms。46词仅分词控制最差慢176.074ms，prefill多135.522ms、processCPU仅多11.641ms，计算量相同且推测求值为零。后续prepare在消费者join之后运行，不能用消费者同时抢owner解释该阶段；间接历史效应与设备／系统调度仍未分开，CPU时间不代表GPU时间。'), '',
        tr('Tool slowdown is also real: E36 paced46-word real prefill versus off has one46.110ms negative task pair despite232.001ms less final prefill. Producer wall increases82.061ms, comprising18.017ms CPU and64.044ms non-CPU; owner queue adds0.404ms. Dormant/thread/token controls do not establish a consistent tens-of-milliseconds thread penalty. No hardware counters prove which indirect effect caused producer descheduling. Separate component medians must not be added.',
           '工具阶段也确有回退：E36持续46词真实预填充相对关闭有一对任务慢46.110ms，尽管最终prefill少232.001ms。producer墙钟多82.061ms，其中CPU多18.017ms、非CPU多64.044ms，owner排队仅多0.404ms。休眠／线程／分词控制未建立稳定的几十毫秒线程惩罚；没有硬件计数器进一步证明哪种间接影响导致producer非CPU时间增加。独立分量中位数不可相加。'), '',
        '![Lazy consumer validation](figures/tool-output-lazy.svg)', '',
        tr('Lazy launch removes provably unused work, not the large regressions:42 evaluated burst tool calls create42 eager consumers versus zero lazy consumers, with zero speculative evaluation in both. Eager launch cost sums to paired medians0.079/0.049ms per three-tool burst task. Lazy whole-task medians versus eager regress2.556/1.157ms on burst and8.057/1.786ms on paced sources; all four comparisons are retained as negative. Sustained lazy streaming versus off still saves141.552/186.168ms (6/7,7/7); burst−1.018/−0.706ms has no stable gain. Resource reduction is verified; a latency improvement over eager is not established. Default remains unchanged.',
           '按需启动只消除确定无用的工作，没有消掉大回退：42次评价突发工具调用，原增长策略创建42个消费者、按需版为零，两组推测求值均为零。原线程构造在每个三工具突发任务的逐对中位合计0.079／0.049ms。按需版相对原版完整任务，突发反慢2.556／1.157ms，持续反慢8.057／1.786ms，四项负结果全部保留。按需持续流式相对关闭仍快141.552／186.168ms（6/7、7/7）；突发−1.018／−0.706ms无稳定收益。已证明减少资源操作，未证明比原增长策略更快。默认不切换。'), '',
        tr('E37 worst lazy versus eager paced regressions99.683/165.583ms primarily include producer wall+92.094/+244.519ms, non-CPU+69.954/+223.439ms. In the55-word pair final prefill is67.928ms less, owner queue4.553ms more and final decode count unchanged. Moving a0.05ms constructor cannot explain that165ms pair. Negative results and final timings stay visible; no outlier rejection or evaluation tuning.',
           'E37按需相对原版持续最差慢99.683／165.583ms，producer墙钟分别多92.094／244.519ms、非CPU多69.954／223.439ms；55词该对最终prefill反少67.928ms，owner排队多4.553ms、最终decode数相同。移动约0.05ms的构造不能解释165ms整任务负对。全部负结果保留，不剔除异常值、不据评价调参。'), '',
        tr('Detailed [tasks](data/tool-output-contention-tasks.csv), [all contrasts](data/tool-output-contention-pairs.csv) and [indexed phases](data/tool-output-contention-phases.csv) retain CPU, decode, producer and constructor observations. Process CPU may exceed wall due to parallel workers; final decode savings mean work moved earlier, not less total inference.13/22 native sanitizer cases and40/24 real CLI sanitizer tasks pass, plus final default C/HTTP/CLI regression. Lazy cancellation before launch, exit3, timeout, truncation, Unicode/NUL and once-only capacity are tested; thread-constructor OOM is not injected. Native14K/full Stream remain historical E29 checks. No GPU-frequency or Windows/CUDA conclusion.',
           '明细见[任务](data/tool-output-contention-tasks.csv)、[全部配对](data/tool-output-contention-pairs.csv)、[索引阶段](data/tool-output-contention-phases.csv)，保留CPU、decode、producer和线程构造观测。并行worker可使processCPU超过wall；最终decode减少表示工作提前，不表示总推理工作减少。13／22个原生sanitizer场景、40／24个真实CLI sanitizer任务及最终默认C/HTTP/CLI回归通过。覆盖按需启动前取消、exit3、超时、截断、Unicode/NUL和容量拒绝不重执行；未注入线程构造OOM。Native14K／完整Stream仍为E29历史检查。不作GPU频率或Windows/CUDA结论。'), '',
        '## '+tr('E38/E39 · decode, synchronization and runnable scheduling', 'E38/E39 · decode、同步与可运行调度'), '',
        tr('E38 repeats42/55-word,0/18M-iteration workloads with off/dormant/thread-only/growth controls. E39 validates new43/53-word,0/16M workloads with strict versus deferred internal synchronization, both with and without streaming. Each experiment has1027 CLI records plus96 contemporaneous producer-alone records,1123 total. All commands are prebuilt and identical within case; model/KV stay resident. Standalone stdout is /dev/null rather than the CLI pipe, so only producer computation/scheduling observations are compared, not cross-parent startup or IO cost.',
           'E38在42/55词、0/1800万循环同负载比较关闭／休眠／仅线程／增长；E39换43/53词、0/1600万循环比较逐块／合并内部同步，并保留流式开关。每实验1027条CLI记录＋96条同期producer-alone记录，共1123条。命令预构建，模型／KV常驻。独立producer的stdout为/dev/null，CLI为管道，因此只比较计算／调度观测，不把不同父进程启动或IO差计为收益。'), '',
        table(['Experiment','Words','Iterations','Baseline','Candidate','Task saving ms [min,max]','Faster /7','Final decode saving ms','Final sync saving ms','Final prefill saving ms'],[[eid,r['words'],r['producer_iterations'],r['baseline'],r['mode'],f"{r['task_ms']['median_saving']:.3f} [{r['task_ms']['min_saving']:.3f},{r['task_ms']['max_saving']:.3f}]",r['task_ms']['positive_pairs'],f"{r['final_decode_ms']['median_saving']:.3f}",f"{r['final_sync_ms']['median_saving']:.3f}",f"{r['final_prefill_ms']['median_saving']:.3f}"] for eid in ['E38','E39'] for r in e[eid]['decode_contrasts']]), '',
        '![Decode and scheduler attribution](figures/decode-schedule.svg)', '',
        tr('E38 burst off groups: cumulative final decode-call medians8.478/19.754ms, explicit synchronization518.959/668.833ms; sync owner CPU only0.114/0.313ms. The42-word off max-minus-min prefill difference21.640ms comprises20.305ms more sync and1.336ms more decode, with unchanged token/decode work. The55-word difference22.904ms includes17.699ms more sync. Earlier71–110ms ranges do not recur in these controls; historical data remains intact. Waiting is localized, not measured as pure GPU kernel duration: decode may internally wait and synchronization includes outstanding work plus host wakeup/scheduling.',
           'E38突发关闭组，累计最终decode调用中位8.478／19.754ms，显式同步518.959／668.833ms，sync ownerCPU仅0.114／0.313ms。42词关闭组prefill最大减最小21.640ms，其中sync多20.305ms、decode多1.336ms，token／decode计算量相同；55词差22.904ms，其中sync多17.699ms。旧71–110ms范围本轮未复现，历史数据仍保留。已定位等待阶段，不能当作GPU核函数时长：decode可内部等待，同步还包含未完成工作及host唤醒／调度。'), '',
        tr('The producer is single-threaded. On M5, raw proc counters require Mach scaling125/3; the100ms CPU calibration reports2,400,083 CPU ticks versus100,000,083ns from CLOCK_THREAD_CPUTIME_ID. E38 paced42-word standalone producer reaches56.318ms ready-wait proxy even while the model process is idle; median wall150.745ms versus CPU142.341ms. Off/idle/thread/growth maximum per-tool ready proxies55.041/75.191/79.983/75.607ms are not a monotonic consumer penalty. Retired-instruction medians stay near873–876M. At55 words, standalone max is1.260ms, growth max11.949ms, with all instruction medians about865M. This establishes background CPU supply delay and possible smaller mode-dependent variation, not an attribution to a particular competing PID or proof of zero indirect contention.',
           'producer是单线程。本M5的proc原始计数须乘125/3：100ms CPU校验得到2,400,083个CPU ticks，对照CLOCK_THREAD_CPUTIME_ID为100,000,083ns。E38持续42词，即使模型进程空闲，独立producer的ready等待代理仍达56.318ms，中位墙钟150.745ms、CPU142.341ms；关闭／休眠／仅线程／增长的逐工具最大ready代理55.041／75.191／79.983／75.607ms，不是随消费者工作递增的惩罚。退休指令中位约873–876M。55词独立最大1.260ms、增长最大11.949ms，各模式指令中位约865M。这证明存在背景CPU供给延迟，也保留较小的模式相关变化；没有定位竞争PID，不能声称间接争用为零。'), '',
        tr('Runnable includes running time, so ready proxy=(runnable−CPU)×timebase; blocked proxy=wall−runnable×timebase. Counter updates lag: negative values, including task-summed medians around−13ms, are retained and are not physical negative waiting. Setup/output medians in the paced42-word groups are roughly0.08–0.13ms per tool; large delays are in compute/runnable spans rather than the measured file/output spans. The independent100ms sleep calibration also exposes counter-update error. Paced42-word standalone involuntary switches have median790 versus37 at55 words. Across105 evaluated producer calls per shape (five modes), ready proxy and involuntary-switch Pearson r are0.700/0.405; correlation supports a scheduling mechanism but does not identify the competing process. No exact decomposition of every non-CPU millisecond is claimed.',
           'runnable包含正在运行，故ready代理=(runnable−CPU)×timebase，blocked代理=wall−runnable×timebase。计数更新有滞后，任务合计中位约−13ms等负值保留，不代表物理负等待。持续42词的setup／output逐工具中位约0.08–0.13ms，较大延迟落在compute／runnable跨度，未落在已测文件／输出跨度；独立100ms sleep校验也暴露更新误差。持续42词独立producer的非自愿切换中位790次，55词37次。每shape五模式共105次评价调用，ready代理与非自愿切换的Pearson r为0.700／0.405；相关支持调度机制，但没有定位竞争进程，不宣称精确分解每一毫秒非CPU时间。'), '',
        '![Deferred internal synchronization](figures/deferred-sync.svg)', '',
        tr('E39 removes explicit host barriers only inside a single prefill. Every public return drains pending work; greedy replay and failure still synchronize.43-word tasks save one final explicit sync call;53-word burst saves four. Most apparent sync savings move into decode:53-word burst off-drain versus off-race saves496.522ms explicit sync but adds491.394ms in decode; final prefill saves5.262ms and whole task2.369ms. That is not a497ms speedup. On43-word paced off-drain final prefill actually regresses2.956ms despite a2.616ms task median saving; all negatives remain.',
           'E39只在同一次prefill内部减少显式host屏障，公开返回前排空，greedy重放／失败仍同步。43词任务少一次最终显式同步，53词突发少四次。大部分同步下降移入decode：53词突发off-drain相对off-race，sync少496.522ms，decode多491.394ms，最终prefill只少5.262ms、整任务快2.369ms，不能宣传为497ms提速。43词持续off-drain的最终prefill反慢2.956ms，虽整任务中位快2.616ms；负结果均保留。'), '',
        tr('Matched off-drain task medians versus strict improve2.332/2.616/2.369/3.904ms across four cases; growth-drain improves10.408/8.022/1.331/11.822ms. Only4–5 of7 pairs improve, and worst regressions reach44.039ms (off) and35.597ms (growth). Streaming over the same deferred baseline still saves123.224/169.701ms on paced sources,7/7 each; burst+0.083/−3.296ms has no stable gain. Keep deferred synchronization explicit, defaults unchanged. No evaluation tuning, no outlier deletion, no cross-run subtraction.',
           '四个case中off-drain相对strict整任务中位快2.332／2.616／2.369／3.904ms；growth-drain快10.408／8.022／1.331／11.822ms，但每项仅4–5/7获益，最差仍慢44.039ms（关闭）和35.597ms（增长）。相同合并同步基线上，流式持续任务仍快123.224／169.701ms，均7/7；突发+0.083／−3.296ms无稳定收益。合并同步保持显式选择，默认不变；未据评价调参、未删负样本、不跨轮相减。'), '',
        tr('E39 worst off-drain53-word paced pair regresses44.039ms: producer wall23.529ms extra, CPU19.195ms extra and ready proxy only3.137ms extra; final prefill18.720ms extra, owner queue zero. Producer retired instructions increase0.186%, cycles0.316%, CPU time5.871%. Even without overlapping inference, execution rate varies; these counters are consistent with CPU-rate/supply effects but do not measure frequency or core residency. The arithmetic producer does not represent memory-bandwidth-heavy tools.',
           'E39最差off-drain持续53词对慢44.039ms：producer墙钟多23.529ms、CPU多19.195ms、ready代理仅多3.137ms；最终prefill多18.720ms、owner排队为零。producer退休指令多0.186%、cycles多0.316%、CPU时间多5.871%。没有重叠推理时运行速率也会变化；计数与CPU运行速率／供给变化相容，但没有直接测频率或核心驻留。算术producer也不能代表内存带宽密集工具。'), '',
        tr('Detailed [tasks](data/decode-schedule-tasks.csv), [matched pairs](data/decode-schedule-pairs.csv), [all producers](data/decode-schedule-producers.csv) and [indexed decode phases](data/decode-schedule-phases.csv) retain raw counters and negative proxies. E38/E39 have22/30 native sanitizer cases and32/32 real CLI sanitizer tasks plus24/24 producer controls; final E39 source passes14,357-token deferred Native, full strict Stream and default C/HTTP/CLI regression. Long/Stream checks are E39 acceptance, not a relabeling of E38 source. No injected decode failure or thread-constructor OOM; no Windows/CUDA or GPU hardware timestamps.',
           '明细见[任务](data/decode-schedule-tasks.csv)、[配对](data/decode-schedule-pairs.csv)、[全部producer](data/decode-schedule-producers.csv)和[decode阶段](data/decode-schedule-phases.csv)，保留原始计数与负代理值。E38/E39通过22／30个原生sanitizer场景、32／32个真实CLI sanitizer任务及24／24个producer控制；E39当前源码通过14,357-token合并同步Native、完整strict Stream与默认C/HTTP/CLI回归。长上下文／Stream是E39验收，不将其标为E38源码重跑。未注入decode失败或线程构造OOM；未验收Windows/CUDA或GPU硬件时间戳。'), '',
        tr('Interpretation is checked against the pinned [Metal synchronization code](https://github.com/ggml-org/llama.cpp/blob/f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93/ggml/src/ggml-metal/ggml-metal-context.m), [XNU runnable timer lifecycle](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/sched_prim.c) and [task timer aggregation](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/task.c). The causal limits above are inferences from code plus measured controls, not hardware trace attribution.',
           '口径对照固定版本[Metal同步实现](https://github.com/ggml-org/llama.cpp/blob/f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93/ggml/src/ggml-metal/ggml-metal-context.m)、[XNU runnable计时生命周期](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/sched_prim.c)和[task计数汇总](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/task.c)。上述因果边界是代码与对照观测的推断，不是硬件trace归因。'), '',
        '## '+tr('E40/E41 · model CPU source isolation', 'E40/E41 · 模型进程CPU竞争源隔离'), '',
        tr('E38 producer-alone still kept the model alive. E40/E41 therefore bracket resident observations with model-absent-before and model-absent-after controls. Every rep opens a fresh model, passes a real four-Native/three-tool fixture, observes immediately after completion and again after100ms idle, then exits the model normally. E40 initializes with prefill off; E41 with growth streaming enabled. Both use43/53-word,16M producers, three per state, one warmup plus seven evaluations:192 producer controls,16 fixture records and3 status records=211 each. Fixed order and time drift remain; model CPU is sampled across the whole producer subprocess, a slightly wider interval than producer main.',
           'E38的producer-alone仍让模型存活。E40/E41因此用加载前／退出后两侧absent控制夹住resident观测：每rep重开模型，通过真实四次Native／三工具fixture，完成后立即测、静置100ms后再测，然后正常退出模型。E40以prefill关闭任务初始化，E41开启增长流式。均43/53词、1600万循环，每状态3次producer，1预热＋7评价：192条producer、16条fixture、3条状态，共211条／实验。顺序固定、时间漂移仍存在；模型CPU采样覆盖整个producer子进程，比producer main窗口略宽。'), '',
        table(['Experiment','Words','State','Calls','Producer wall median [min,max] ms','Producer CPU median ms','Ready proxy max ms','Model CPU median / max ms'],[[eid,r['words'],r['mode'],r['samples'],f"{r['wall_ms']['median']:.3f} [{r['wall_ms']['min']:.3f},{r['wall_ms']['max']:.3f}]",f"{r['cpu_ms']['median']:.3f}",f"{r['ready_proxy_ms']['max']:.3f}",f"{r['model_cpu_ms']['median']:.4f} / {r['model_cpu_ms']['max']:.4f}"] for eid in ['E40','E41'] for r in e[eid]['idle_summary']]), '',
        '![Model CPU source controls](figures/model-idle.svg)', '',
        tr('The off-warm probe E40 does not reproduce a large wait; resident model CPU maxima are0.1324ms or less. The streaming-warm E41 does:53-word settled-idle producer ready proxy70.635ms, main wall184.853ms, own CPU108.246ms, compute184.680ms, output0.096ms and312 involuntary switches. During its whole subprocess the model uses0.4223ms CPU and the collector1.015ms. A model-absent-before43-word call also has27.228ms ready proxy, wall125.423ms versus CPU98.741ms. Thus substantial runnable delay exists without an active consumer, with negligible model CPU and even with the model absent. Residual model-thread CPU spinning is not supported as the explanation for these samples.',
           'E40关闭预热组没有复现大等待，resident模型CPU最高不超过0.1324ms。E41流式预热组复现了：53词静置后producer ready代理70.635ms，main墙钟184.853ms、自身CPU108.246ms、compute184.680ms、output0.096ms、非自愿切换312次；覆盖整个子进程的窗口里模型CPU仅0.4223ms、采集器1.015ms。另43词加载模型前也有27.228ms ready代理，墙钟125.423ms、CPU98.741ms。因此无活动消费者、模型CPU很少甚至模型进程不存在时，也会出现显著可运行延迟；这些样本不支持以模型残留线程忙转解释。'), '',
        tr('This distinguishes runnable CPU supply from own model-process CPU occupancy, not the identity of all competing work. No other PID inventory was collected. GPU/driver, cache, thermal and CPU/core-rate history are not fully profiled; no assertion excludes all indirect effects. Negative ready proxies remain. The absent-before/after bracket averages in CSV are descriptive, not a drift-corrected causal estimator. Both complete diagnostic runs are retained, including the initial non-reproduction. They add no runtime optimization or default change.',
           '这区分了可运行CPU供给延迟与自有模型进程CPU占用，没有定位所有竞争工作；没有采其他PID名单。GPU／驱动、缓存、热状态、CPU／核心运行速率的历史效应未全面profile，不声称排除全部间接影响。负ready代理保留。CSV的前后absent平均只作描述，不能当作已校正时间漂移的因果估计。两次完整诊断均保留，包括第一轮未复现；未据此再加运行时优化或改变默认。'), '',
        tr('See [all controls](data/model-idle-controls.csv), [summaries](data/model-idle-summary.csv), [bracket comparisons](data/model-idle-pairs.csv).32 model fixtures pass canonical/token/greedy and96 actual tool invocations;32 owned model processes close normally. These are CPU-source diagnostics using the E39 qualified binary, not192 extra autonomous model tasks per experiment or a general tool benchmark.',
           '见[全部控制](data/model-idle-controls.csv)、[统计](data/model-idle-summary.csv)、[前后括号对照](data/model-idle-pairs.csv)。32个模型fixture通过canonical／token／greedy和96次实际工具调用，32个自有模型进程正常关闭。这是使用E39已验收二进制的CPU竞争源诊断，不是每轮192个额外自主模型任务或通用工具能力成绩。'), '',
        '## '+tr('L01 · historical observations (reported only)', 'L01 · 早期观测（仅文档读数）'), '',
        tr('The earlier external-service concurrency, context-budget marker fixture, and memcpy timings are retained in [L01](../evidence/legacy-observations-20261020.json). Their original CSV/raw timing samples are unavailable, so they do not support the headline optimization claims. Concurrency p50/p95 values are historical reported figures, not recalculated tail estimates. The marker fixture measures retrieval coverage and budget, not answer accuracy. The concurrency-snapshot document was a design only and was never run.',
           '早期外部服务并发、上下文预算标记夹具与 memcpy 读数保存在 [L01](../evidence/legacy-observations-20261020.json)。原始 CSV／计时样本缺失，因此不支撑首页优化结论。并发 p50/p95 为历史文档读数，不是重新计算的尾部统计。标记夹具只测检索覆盖与预算，不代表回答准确率。并发快照方案文档只是设计，从未运行。'), '',
        table(['Concurrency','OK / requests','Wall s','Reported p50 / p95 s','Reported req/s'],[
            [r['concurrency'],f"{r['ok']} / {r['requests']}",r['wall_s'],f"{r['reported_p50_s']} / {r['reported_p95_s']}",r['reported_rps']]
            for r in e['L01']['external_service_capacity']['rows']]), '',
        table(['Budget fixture (12 files, 10136 bytes)','Markers found / 8','Worst budget bytes','Noise'],[
            [r['variant'],f"{r['hits']} / 8",r['worst_budget_bytes'] if r['worst_budget_bytes'] is not None else 'no finite budget',r['noise'] if r['noise'] is not None else '—']
            for r in e['L01']['context_budget_fixture']['rows']]), '',
        table(['Copy microbenchmark bytes','Reported approximate ns/op'],[
            [r['bytes'],r['approx_ns_per_op']] for r in e['L01']['copy_microbench']['reported']]), '',
        '## '+tr('Reproduce and publish', '复核与发布'), '',
        tr('No model or network is needed to recompute this report from the archived evidence:', '从归档证据重新生成／复核报告，不需要模型与网络：'), '',
        '```sh\npython3 tools/build_benchmark_report.py --check\npython3 tools/build_benchmark_report.py\n# Optional: ReportLab + macOS sips for SVG/PNG charts\npython3 tools/render_benchmark_figures.py\n```', '',
        tr('See [METHODOLOGY.md](METHODOLOGY.md) for model rerun commands and exclusions, [PUBLISHING.md](PUBLISHING.md) for release/privacy, [catalog.json](data/catalog.json) for hashes, and [run-inventory.json](data/run-inventory.json) for official/superseded runs. Follow the [maintenance workflow](MAINTENANCE.md) and [change record](CHANGELOG.md). Report generation is offline; E13–E49 were measured separately. No GitHub push.',
           '模型重跑与排除项见 [METHODOLOGY.md](METHODOLOGY.md)，发布与隐私见 [PUBLISHING.md](PUBLISHING.md)，哈希见 [catalog.json](data/catalog.json)，正式／被替代运行见 [run-inventory.json](data/run-inventory.json)。后续遵循 [维护流程](MAINTENANCE.md) 和 [变更记录](CHANGELOG.md)。报告生成本身离线，E13–E49 为独立实测；未推送 GitHub。'), '']
    index=lines.index('## '+tr('L01 · historical observations (reported only)', 'L01 · 早期观测（仅文档读数）'))
    lines[index:index]=metal_report(e,zh)+tailcapacity_report(e,zh)+contention_report(e,zh)
    return '\n'.join(lines)


def outputs(evidence, refresh_inventory=False):
    from bonsai_length_report import summarize as summarize_bonsai_lengths
    bonsai_bins=[]
    for g in summarize_bonsai_lengths(evidence['E118']):
        bonsai_bins.append(dict(band=g['band'],pairs=g['n'],bonsai_tokens_median=g['tokens'],
            mac_prompt_median=g['prompt'],pre_end_cached_median=g['early_kv'],pre_end_cached_min=g['early_range'][0],
            pre_end_cached_max=g['early_range'][1],final_reuse_median=g['reused'],final_evaluated_median=g['evaluated'],
            wait_first_p95_ms=g['wait-all']['first_ms'],live_first_p95_ms=g['stable']['first_ms'],
            wait_task_p95_ms=g['wait-all']['task_ms'],live_task_p95_ms=g['stable']['task_ms'],
            task_p95_saved_ms=g['task_saved'],paired_saved_median_ms=g['pair_median'],pairs_saved_one_second=g['over_second']))

    from analyze_json_latency import parts as latency_parts
    catalog, raw, metrics = data_products(evidence)
    checks = check_summaries(evidence)
    validation = validation_rows(evidence)
    residency = resident_prefix_summaries(evidence['E126'])
    for group in residency:
        if group['mode'] == 'resident' and group['population'] == 'followup':
            validation.append(dict(category='cross-session KV',case=f"E126 {group['prefix_tokens']} tokens",
                result='PASS' if group['cold_matches']==group['samples'] else 'COLD_TOKEN_DIVERGENCE',
                evidence='docs/evidence/resident-prefix-20261130.json',
                detail=f"{group['samples']} resident vs retransfer matched; {group['cold_matches']} matched cold; zero transfers/imports"))
    from impact_band_report import aggregate as impact_bands
    from impact_tail_report import per_sample, summaries as tail_summaries
    from metal_tail_report import comparisons as metal_pairs, summaries as metal_checks, token_rows
    metal_token_rows=token_rows(evidence['E125'])
    metal_tail_pairs=metal_pairs(evidence['E125'])
    for g in metal_checks(evidence['E125']):
        validation.append(dict(category='per-token Metal timing',case=f"E125 {g['run']} {g['mode']}",
            result='PASS' if g['correct']==g['matches']==20 else 'FAIL',evidence='docs/evidence/metal-tail-20261130.json',
            detail=f"{g['correct']}/20 correct, {g['matches']}/20 exact token sequences"))
    tail_rows=per_sample(evidence['E124'])
    for g in tail_summaries(evidence['E124']):
        validation.append(dict(category='paired latency diagnosis',case=f"E124 {g['run']} {g['mode']}",
            result='PASS' if g['good']==g['matching']==20 else 'FAIL',evidence='docs/evidence/impact-tail-20261130.json',
            detail=f"{g['good']}/20 correct diagnoses, {g['matching']}/20 matching token sequences"))
    band_stats = impact_bands(evidence['E123'])
    for group in band_stats:
        validation.append(dict(category='length-banded review',case=f"E123 {group['width']} {group['band']} {group['mode']}",
            result='PASS' if group['correct']==group['token_matches']==group['count'] else 'FAIL',
            evidence='docs/evidence/impact-bands-20261130.json',
            detail=f"{group['correct']}/{group['count']} correct at both stages, {group['token_matches']} three-way token matches"))
    from impact_pair_report import summarize as summarize_impact_pairs
    for group in summarize_impact_pairs(evidence['E122']):
        if group['mode'] == 'adaptive':
            count = group['n']
            validation.append(dict(category='paired review', case=f"E122 {group['width']} concurrent",
                result='PASS' if group['good'] == group['token_matches'] == count else 'FAIL',
                evidence='docs/evidence/impact-pairs-20261129.json',
                detail=f"{group['good']}/{count} correct diagnoses and summaries, {group['token_matches']}/{count} identical output token sequences"))
    from impact_long_report import summarize as summarize_long_impact
    for g in summarize_long_impact(evidence['E120']):
        validation.append(dict(category='model diagnosis',case=f"E120 {g['condition']} {g['width']} {g['policy']}",
            result='PASS' if g['correct']==g['n'] else 'FAIL',
            evidence='docs/evidence/impact-long-20261129.json',detail=f"{g['correct']}/{g['n']} correct diagnoses, {g['matched']} matching token sequences"))
    for name,case in evidence['E119']['cases'].items():
        validation.append(dict(category='model verdict',case='E119 '+name,result='PASS' if case['live']['correct'] else 'FAIL',
            evidence='docs/evidence/impact-review-20261129.json',detail=f"Host exit {case['tool']['exit']}, local answer {case['live']['answer']}"))
    shape_cells=[dict(experiment=eid,**{k:v for k,v in c.items() if k!='errors'},**{k:v for k,v in error.items() if k!='samples'})
                 for eid in ['E16','E17'] for c in evidence[eid]['cell_summary'] for error in c['errors']]
    frozen_cells=[dict(experiment='E19',**{k:v for k,v in c.items() if k!='errors'},**{k:v for k,v in error.items() if k!='samples'})
                  for c in evidence['E19']['cell_summary'] for error in c['errors']]
    traces=[r for r in evidence['E20']['filter_rows'] if r['kind']=='filter_prediction']
    kalman_cells=[]
    for batch in [256,64]:
        for base_id,base in enumerate(evidence['E20']['method']['bases']):
            for prefix in [1792,3840,5504]:
                for n in [11,18,26,88,208,400,688]:
                    group=[r for r in traces if r['batch_tokens']==batch and r['base_id']==base_id and r['prefix_tokens']==prefix and r['new_tokens']==n]
                    assert len(group)==7
                    for mode in ['base','ewma','fixed','scaled']:
                        errors=[r[mode+'_ms']-r['actual_ms'] for r in group]
                        kalman_cells.append(dict(batch_tokens=batch,base=base,prefix_tokens=prefix,new_tokens=n,mode=mode,samples=len(group),
                            mae_ms=statistics.mean(abs(x) for x in errors),rmse_ms=math.sqrt(statistics.mean(x*x for x in errors)),
                            max_abs_error_ms=max(abs(x) for x in errors),mean_signed_error_ms=statistics.mean(errors)))
    from bench_restore_timing import parts as timing_parts,common_parts
    from bench_restore_balance import parts as balance_parts
    from bench_tool_taskcost import parts as taskcost_parts
    stage_rows=[];stage_summaries=[];control_pairs=[];restore_tasks=[];estimate_audit=[];taskcost_pairs=[]
    for eid,parts in [('E22',timing_parts),('E23',balance_parts),('E24',taskcost_parts)]:
        for index,r in enumerate(evidence[eid]['rows']):
            if r['kind']=='timing' and r['phase']=='evaluation':
                stage_rows.append(dict(experiment=eid,record_index=index,**{k:r[k] for k in ['scenario','words','mode','rep','step']},**parts(r)))
        for g in evidence[eid]['stage_summary']:
            for metric,value in g.items():
                if isinstance(value,dict):stage_summaries.append(dict(experiment=eid,**{k:g[k] for k in ['scenario','words','mode','samples']},metric=metric,**value))
        for g in evidence[eid]['paired_summary']:
            for metric,value in g.items():
                if isinstance(value,dict):control_pairs.append(dict(experiment=eid,**{k:g[k] for k in ['scenario','words','baseline','mode','pairs']},both_lower_pairs=g.get('both_wait_and_hold_lower_pairs',''),metric=metric,**value))
        for g in evidence[eid]['summary']:
            if g['kind']=='task_timing':restore_tasks.append(dict(experiment=eid,**{k:g[k] for k in ['scenario','words','mode','samples']},**{f'{metric}_{stat}':value[stat] for metric,value in g.items() if isinstance(value,dict) for stat in ['median','min','max']}))
    for index,r in enumerate(evidence['E21']['rows']):
        if r['kind']=='timing' and r['phase']=='evaluation' and r['mode'].startswith('restore_'):
            estimate_audit.append(dict(experiment='E21',record_index=index,**{k:r[k] for k in ['scenario','words','mode','rep','step']},**common_parts(r)))
    from bench_tool_taskcost import COMPARISONS,COMPONENTS
    for scenario in ['read','compile_test']:
        for words in [512,2304]:
            for baseline,mode in COMPARISONS:
                select=lambda m:{r['rep']:r for r in evidence['E24']['task_accounting'] if r['phase']=='evaluation' and r['scenario']==scenario and r['words']==words and r['mode']==m}
                a,b=select(baseline),select(mode)
                for rep in range(7):
                    values={f+'_saving':a[rep][f]-b[rep][f] for f in ['task_ms',*COMPONENTS,'save_sum_ms']}
                    assert math.isclose(values['task_ms_saving'],sum(values[f+'_saving'] for f in COMPONENTS),abs_tol=1e-8)
                    taskcost_pairs.append(dict(experiment='E24',scenario=scenario,words=words,baseline=baseline,mode=mode,rep=rep,
                        baseline_task_index=a[rep]['record_index'],candidate_task_index=b[rep]['record_index'],
                        baseline_call_indices=a[rep]['source_call_indices'],candidate_call_indices=b[rep]['source_call_indices'],**values))
    stage_fields=['experiment','record_index','scenario','words','mode','rep','step']+sorted(set().union(*(set(r) for r in stage_rows))-{'experiment','record_index','scenario','words','mode','rep','step'})
    from bench_tool_isolate import parts as isolate_parts
    isolated=[dict(record_index=i,mode=r['mode'],phase=r['phase'],rep=r['rep'],step=r['step'],retained_file_bytes=r['restored_bytes'] if r['hold_snapshot_file'] else 0,retained_after_unlink_ms=(r['drop_end_ns']-r['early_drop_end_ns'])/1e6 if r['hold_snapshot_file'] else 0,**isolate_parts(r)) for i,r in enumerate(evidence['E25']['rows']) if r['kind']=='timing']
    isolated_fields=['record_index','mode','phase','rep','step']+sorted(set().union(*(set(r) for r in isolated))-{'record_index','mode','phase','rep','step'})
    isolated_pair_summary=[dict(baseline=r['baseline'],mode=r['mode'],pairs=r['pairs'],metric=f,**v) for r in evidence['E25']['paired_summary'] for f,v in r.items() if isinstance(v,dict)]
    from bench_tool_launch import parts as launch_parts
    launch_rows=[dict(record_index=i,mode=r['mode'],phase=r['phase'],rep=r['rep'],step=r['step'],**launch_parts(r)) for i,r in enumerate(evidence['E26']['rows']) if r['kind']=='timing']
    launch_fields=['record_index','mode','phase','rep','step']+sorted(set().union(*(set(r) for r in launch_rows))-{'record_index','mode','phase','rep','step'})
    launch_pairs=[dict(baseline=r['baseline'],mode=r['mode'],pairs=r['pairs'],metric=f,**v) for r in evidence['E26']['paired_summary'] for f,v in r.items() if isinstance(v,dict)]
    launch_stats=[dict(compiled_this_call=r['compiled_this_call'],execution=r['execution'],samples=r['samples'],metric=f,**v) for r in evidence['E26']['launch_summary'] for f,v in r.items() if isinstance(v,dict)]
    resident_calls=[dict(record_index=i,**r) for i,r in enumerate(evidence['E27']['rows']) if r['kind']=='timing']
    resident_stream=[{k:v for k,v in r.items() if k!='arrivals'} for r in evidence['E28']['tasks']]
    resident_arrivals=[dict(record_index=i,words=r['words'],producer_iterations=r['producer_iterations'],mode=r['mode'],rep=r['rep'],**a) for i,r in enumerate(evidence['E28']['rows']) if r['kind']=='timing' for a in r['arrivals']]
    resident_summaries=[dict(experiment=eid,**{k:v for k,v in r.items() if not isinstance(v,dict)},metric=f,**v) for eid in ['E27','E28'] for r in evidence[eid]['summary'] for f,v in r.items() if isinstance(v,dict)]
    resident_pairs=[dict(experiment=eid,**{k:v for k,v in r.items() if not isinstance(v,dict)},metric=f,**v) for eid in ['E27','E28'] for r in evidence[eid]['paired_summary'] for f,v in r.items() if isinstance(v,dict)]
    def union_fields(rows):return sorted(set().union(*(set(r) for r in rows)))
    tail_tasks = list(token_tail.task_rows(evidence['E81']))
    tail_groups = token_tail.summaries(evidence['E81'])
    tail_steps = list(token_tail.token_rows(evidence['E81']))
    thread_groups = thread_sweep.groups(evidence['E82'])
    thread_tasks = [thread_sweep.task_stats(r) for r in evidence['E82']['rows']]
    thread_steps = list(thread_sweep.token_rows(evidence['E82']))
    from bench_tool_output import tasks as output_tasks
    output_summary=[dict(**{k:v for k,v in r.items() if not isinstance(v,dict)},metric=f,**v) for r in evidence['E29']['summary'] for f,v in r.items() if isinstance(v,dict)]
    output_pairs=[dict(**{k:v for k,v in r.items() if not isinstance(v,dict)},metric=f,**v) for r in evidence['E29']['paired_summary'] for f,v in r.items() if isinstance(v,dict)]
    output_detail=[dict(record_index=i,**r) for i,r in enumerate(evidence['E29']['rows']) if r['kind'] in ('step','tool')]
    isolation_rows=[dict(experiment=eid,record_index=i,**r) for eid in ['E31','E32'] for i,r in enumerate(evidence[eid]['rows']) if r['kind'] in ('task_timing','tool','step')]
    from analyze_output_reap import stages
    reap_rows=[dict(experiment=eid,**r) for eid in ['E33','E34','E35'] for r in stages(evidence[eid]['rows'])]
    reap_pairs=[dict(experiment=eid,**{k:v for k,v in r.items() if not isinstance(v,dict)},metric=f,**v) for eid in ['E33','E34','E35'] for r in evidence[eid]['attribution'] for f,v in r.items() if isinstance(v,dict)]
    from analyze_model_idle import controls as idle_controls
    idle_rows=[dict(experiment=eid,**r) for eid in ['E40','E41'] for r in idle_controls(evidence[eid]['rows'],False)]
    idle_summaries=[dict(experiment=eid,words=r['words'],mode=r['mode'],samples=r['samples'],metric=f,**v) for eid in ['E40','E41'] for r in evidence[eid]['idle_summary'] for f,v in r.items() if isinstance(v,dict)]
    idle_pairs=[dict(experiment=eid,**r) for eid in ['E40','E41'] for r in evidence[eid]['idle_pairs']]
    from analyze_metal_timeline import scope as metal_scope
    metal_rows=[dict(experiment=eid,**r) for eid in ['E42','E43','E44','E45','E46','E47','E49'] for r in evidence[eid]['metal_tasks']]
    metal_pairs=[dict(experiment=eid,**{k:v for k,v in r.items() if not isinstance(v,dict)},metric=f,**v) for eid in ['E42','E43','E44','E45','E46','E47','E49'] for r in evidence[eid]['metal_contrasts'] for f,v in r.items() if isinstance(v,dict)]
    metal_raw=[];metal_scopes=[];metal_waits=[]
    from analyze_batch_trace import batches as batch_samples
    batch_rows=[dict(experiment=eid,**r) for eid in ['E47','E48','E49'] for r in batch_samples(evidence[eid])]
    isolation_rows=evidence['E48']['isolation_samples']
    isolation_pairs=[dict(**{k:v for k,v in r.items() if not isinstance(v,dict)},metric=f,**v) for r in evidence['E48']['isolation_contrasts'] for f,v in r.items() if isinstance(v,dict)]
    for eid in ['E42','E43','E44','E45','E46','E47','E48','E49']:
        groups={}
        for i,r in enumerate(evidence[eid]['metal_commands']):
            if 'scope_id' in r:groups.setdefault(r['scope_id'],[]).append(r);metal_raw.append(dict(experiment=eid,aux_record_index=i,**r))
        owners={r.get('metal',{}).get('scope_id',r.get('scope_id')):(i,r) for i,r in enumerate(evidence[eid]['rows']) if 'metal' in r or r['kind']=='isolation'}
        for records in groups.values():
            commands={r['cb']:r for r in records if r['kind']=='metal_command'}
            for w in records:
                if w['kind']!='metal_wait':continue
                i,r=owners[w['scope_id']];c=commands[w['cb']]
                part=metal_scope(list(commands.values())+[w]);label={0:'other',1:'decode',2:'sync'}[w['api_phase']]
                metal_waits.append(dict(experiment=eid,record_index=i,**{k:r[k] for k in ['phase','words','producer_iterations','mode','rep','pressure','policy','prefix_tokens','new_tokens'] if k in r},**w,**{k:v for k,v in part.items() if k.startswith(label+'_')},notify_registered=c.get('notify_registered',False),notify_begin=c.get('notify_begin',0),notify_end=c.get('notify_end',0)))
        for i,r in enumerate(evidence[eid]['rows']):
            if r['kind']=='isolation':metal_scopes.append(dict(experiment=eid,record_index=i,**{k:r[k] for k in ['kind','phase','pressure','policy','rep','prefix_tokens','new_tokens']},scope_id=r['scope_id'],**metal_scope(groups.get(r['scope_id'],[]))))
            if 'metal' in r:metal_scopes.append(dict(experiment=eid,record_index=i,**{k:r[k] for k in ['kind','phase','words','producer_iterations','mode','rep']},scope_id=r['metal']['scope_id'],**metal_scope(groups.get(r['metal']['scope_id'],[]))))
    decode_rows=[dict(experiment=eid,**r) for eid in ['E38','E39'] for r in evidence[eid]['decode_tasks']]
    decode_pairs=[dict(experiment=eid,**{k:v for k,v in r.items() if not isinstance(v,dict)},metric=f,**v) for eid in ['E38','E39'] for r in evidence[eid]['decode_contrasts'] for f,v in r.items() if isinstance(v,dict)]
    from analyze_decode_schedule import producer
    decode_producers=[dict(experiment=eid,record_index=i,**{k:r[k] for k in ['kind','words','producer_iterations','mode','rep','phase']},**{'raw_'+k:v for k,v in r['producer'].items()},**producer(r['producer'])) for eid in ['E38','E39'] for i,r in enumerate(evidence[eid]['rows']) if r['kind'] in ('tool','producer_control')]
    decode_phases=[dict(experiment=eid,record_index=i,**{k:v for k,v in r.items() if not isinstance(v,dict)}) for eid in ['E38','E39'] for i,r in enumerate(evidence[eid]['rows']) if r['kind'] in ('step','tool')]
    contention_rows=[dict(experiment=eid,**r) for eid in ['E36','E37'] for r in evidence[eid]['contention_tasks']]
    contention_pairs=[dict(experiment=eid,**{k:v for k,v in r.items() if not isinstance(v,dict)},metric=f,**v) for eid in ['E36','E37'] for r in evidence[eid]['contention_contrasts'] for f,v in r.items() if isinstance(v,dict)]
    contention_phases=[dict(experiment=eid,record_index=i,**{k:v for k,v in r.items() if not isinstance(v,dict)},**{'producer_'+k:v for k,v in r.get('producer',{}).items()}) for eid in ['E36','E37'] for i,r in enumerate(evidence[eid]['rows']) if r['kind'] in ('step','tool')]
    probe_rows=[dict(stage=p['stage'],**r) for p in evidence['E35']['exit_probes'] for r in p['rows']]
    files = {
        'docs/benchmarks/data/model-idle-controls.csv':csv_text(union_fields(idle_rows),idle_rows),
        'docs/benchmarks/data/model-idle-summary.csv':csv_text(union_fields(idle_summaries),idle_summaries),
        'docs/benchmarks/data/model-idle-pairs.csv':csv_text(union_fields(idle_pairs),idle_pairs),
        'docs/benchmarks/data/tailwait-old86.csv':csv_text(union_fields(old86_steps(evidence['E44'])),old86_steps(evidence['E44'])),
        'docs/benchmarks/data/tailwait-worst.csv':csv_text(union_fields(tailwait_worst(evidence['E45'])),tailwait_worst(evidence['E45'])),
        'docs/benchmarks/data/capacity-worst.csv':csv_text(union_fields(capacity_worst(evidence['E46'])),capacity_worst(evidence['E46'])),
        'docs/benchmarks/data/capacity-runs.csv':csv_text(['id','capacity','block','row_begin','row_end','metal_compute_mib','cpu_compute_mib','physical_kv_mib','child_evidence_sha256','metal_raw_sha256','measured_source_archive_sha256'],[dict(**{k:v for k,v in r.items() if k!='allocation_mib'},**{k+'_mib':v for k,v in r['allocation_mib'].items()}) for r in evidence['E46']['capacity_runs']]),
        'docs/benchmarks/data/metal-batches.csv':csv_text(union_fields(batch_rows),batch_rows),
        'docs/benchmarks/data/device-isolation-samples.csv':csv_text(union_fields(isolation_rows),isolation_rows),
        'docs/benchmarks/data/device-isolation-pairs.csv':csv_text(union_fields(isolation_pairs),isolation_pairs),
        'docs/benchmarks/data/metal-tasks.csv':csv_text(union_fields(metal_rows),metal_rows),
        'docs/benchmarks/data/metal-pairs.csv':csv_text(union_fields(metal_pairs),metal_pairs),
        'docs/benchmarks/data/metal-commands.csv':csv_text(union_fields(metal_raw),[r for r in metal_raw if r['kind']=='metal_command']),
        'docs/benchmarks/data/metal-waits.csv':csv_text(union_fields(metal_waits),metal_waits),
        'docs/benchmarks/data/metal-scopes.csv':csv_text(union_fields(metal_scopes),metal_scopes),
        'docs/benchmarks/data/decode-schedule-tasks.csv':csv_text(union_fields(decode_rows),decode_rows),
        'docs/benchmarks/data/decode-schedule-pairs.csv':csv_text(union_fields(decode_pairs),decode_pairs),
        'docs/benchmarks/data/decode-schedule-producers.csv':csv_text(union_fields(decode_producers),decode_producers),
        'docs/benchmarks/data/decode-schedule-phases.csv':csv_text(union_fields(decode_phases),decode_phases),
        'docs/benchmarks/data/tool-output-contention-tasks.csv':csv_text(union_fields(contention_rows),contention_rows),
        'docs/benchmarks/data/tool-output-contention-pairs.csv':csv_text(union_fields(contention_pairs),contention_pairs),
        'docs/benchmarks/data/tool-output-contention-phases.csv':csv_text(union_fields(contention_phases),contention_phases),
        'docs/benchmarks/data/tool-output-exit-probes.csv':csv_text(union_fields(probe_rows),probe_rows),
        'docs/benchmarks/data/tool-output-process-stages.csv':csv_text(union_fields(reap_rows),reap_rows),
        'docs/benchmarks/data/tool-output-process-pairs.csv':csv_text(union_fields(reap_pairs),reap_pairs),
        'docs/benchmarks/data/tool-output-isolation.csv':csv_text(union_fields(isolation_rows),isolation_rows),
        'docs/benchmarks/data/tool-output-tasks.csv':csv_text(union_fields(output_tasks(evidence['E29']['rows'])),output_tasks(evidence['E29']['rows'])),
        'docs/benchmarks/data/tool-output-pairs.csv':csv_text(union_fields(evidence['E29']['pair_rows']),evidence['E29']['pair_rows']),
        'docs/benchmarks/data/tool-output-stages.csv':csv_text(union_fields(output_detail),output_detail),
        'docs/benchmarks/data/tool-output-summary.csv':csv_text(union_fields(output_summary),output_summary),
        'docs/benchmarks/data/tool-output-pair-summary.csv':csv_text(union_fields(output_pairs),output_pairs),
        'docs/benchmarks/data/resident-flow-calls.csv':csv_text(list(resident_calls[0]),resident_calls),
        'docs/benchmarks/data/resident-flow-tasks.csv':csv_text(list(evidence['E27']['tasks'][0]),evidence['E27']['tasks']),
        'docs/benchmarks/data/resident-flow-pairs.csv':csv_text(list(evidence['E27']['pair_rows'][0]),evidence['E27']['pair_rows']),
        'docs/benchmarks/data/resident-stream-tasks.csv':csv_text(list(resident_stream[0]),resident_stream),
        'docs/benchmarks/data/resident-stream-pairs.csv':csv_text(list(evidence['E28']['pair_rows'][0]),evidence['E28']['pair_rows']),
        'docs/benchmarks/data/resident-stream-arrivals.csv':csv_text(list(resident_arrivals[0]),resident_arrivals),
        'docs/benchmarks/data/resident-summary.csv':csv_text(union_fields(resident_summaries),resident_summaries),
        'docs/benchmarks/data/resident-pair-summary.csv':csv_text(union_fields(resident_pairs),resident_pairs),
        'docs/benchmarks/data/tool-launch-stages.csv':csv_text(launch_fields,launch_rows),
        'docs/benchmarks/data/tool-launch-tasks.csv':csv_text(list(evidence['E26']['task_accounting'][0]),evidence['E26']['task_accounting']),
        'docs/benchmarks/data/tool-launch-pairs.csv':csv_text(list(evidence['E26']['pair_rows'][0]),evidence['E26']['pair_rows']),
        'docs/benchmarks/data/tool-launch-pair-summary.csv':csv_text(list(launch_pairs[0]),launch_pairs),
        'docs/benchmarks/data/tool-launch-executions.csv':csv_text(list(launch_stats[0]),launch_stats),
        'docs/benchmarks/data/tool-isolate-resources.csv':csv_text(isolated_fields,isolated),
        'docs/benchmarks/data/tool-isolate-tasks.csv':csv_text(list(evidence['E25']['task_accounting'][0]),evidence['E25']['task_accounting']),
        'docs/benchmarks/data/tool-isolate-pairs.csv':csv_text(list(evidence['E25']['pair_rows'][0]),evidence['E25']['pair_rows']),
        'docs/benchmarks/data/tool-isolate-pair-summary.csv':csv_text(list(isolated_pair_summary[0]),isolated_pair_summary),
        'docs/benchmarks/data/tool-taskcost-pairs.csv':csv_text(list(taskcost_pairs[0]),taskcost_pairs),
        'docs/benchmarks/data/tool-taskcost-accounting.csv':csv_text(list(evidence['E24']['task_accounting'][0]),evidence['E24']['task_accounting']),
        'docs/benchmarks/data/tool-taskcost-e23-audit.csv':csv_text(list(evidence['E24']['e23_audit']['pairs'][0]),evidence['E24']['e23_audit']['pairs']),
        'docs/benchmarks/data/restore-stages.csv':csv_text(stage_fields,stage_rows),
        'docs/benchmarks/data/restore-stage-summary.csv':csv_text(['experiment','scenario','words','mode','samples','metric','mean','median','min','max'],stage_summaries),
        'docs/benchmarks/data/restore-control-pairs.csv':csv_text(['experiment','scenario','words','baseline','mode','pairs','both_lower_pairs','metric','median_saving_ms','min_saving_ms','max_saving_ms','positive_pairs'],control_pairs),
        'docs/benchmarks/data/restore-task-summary.csv':csv_text(list(restore_tasks[0]),restore_tasks),
        'docs/benchmarks/data/restore-estimate-audit.csv':csv_text(list(estimate_audit[0]),estimate_audit),
        'docs/benchmarks/data/tool-prepare-restore-components.csv':csv_text(list(tool_restore_components(evidence['E21'])[0]),tool_restore_components(evidence['E21'])),
        'docs/benchmarks/data/tool-prepare-tasks.csv':csv_text(list(next(r for r in evidence['E21']['rows'] if r['kind']=='task_timing')),
            [r for r in evidence['E21']['rows'] if r['kind']=='task_timing']),
        'docs/benchmarks/data/tool-prepare-summary.csv':csv_text(['scenario','words','mode','samples','task_median_ms','task_min_ms','task_max_ms','wait_sum_median_ms','tool_sum_median_ms','save_sum_median_ms','early_hold_sum_median_ms'],[
            dict(scenario=r['scenario'],words=r['words'],mode=r['mode'],samples=r['samples'],task_median_ms=r['task_ms']['median'],task_min_ms=r['task_ms']['min'],task_max_ms=r['task_ms']['max'],
                wait_sum_median_ms=r['post_tool_sum_ms']['median'],tool_sum_median_ms=r['tool_sum_ms']['median'],save_sum_median_ms=r['save_sum_ms']['median'],early_hold_sum_median_ms=r['early_hold_sum_ms']['median'])
            for r in evidence['E21']['summary'] if r['kind']=='task_timing']),
        'docs/benchmarks/data/tool-prepare-pairs.csv':csv_text(['scenario','words','baseline','mode','pairs','metric','median_saving_ms','min_saving_ms','max_saving_ms','positive_pairs'],[
            dict(**{k:r[k] for k in ['scenario','words','baseline','mode','pairs']},metric=metric,**r[metric])
            for r in evidence['E21']['paired_summary'] for metric in ['task_ms','post_tool_sum_ms','tool_sum_ms','early_hold_sum_ms']]),
        'docs/benchmarks/data/kalman-summary.csv':csv_text(list(evidence['E20']['prediction_summary'][0]),evidence['E20']['prediction_summary']),
        'docs/benchmarks/data/kalman-diagnostics.csv':csv_text(list(evidence['E20']['diagnostics'][0]),evidence['E20']['diagnostics']),
        'docs/benchmarks/data/kalman-errors.csv':csv_text(list(kalman_cells[0]),kalman_cells),
        'docs/benchmarks/data/kalman-replay.csv':csv_text(list(traces[0]),traces),
        **{f'docs/benchmarks/data/{stem}-{suffix}.csv':csv_text(union_fields(rows),rows) for eid,stem in [('E56','sandbox-cpp-diagnostic'),('E57','sandbox-cpp-tasks')] for suffix,rows in [('samples',evidence[eid]['rows']),('pairs',evidence[eid]['pairs']),('summary',cpp_flat_summary(evidence[eid]['summary'])),('paired-summary',cpp_flat_summary(evidence[eid]['paired_summary']))]},
        'docs/benchmarks/data/sandbox-cpp-aborted.csv':csv_text(union_fields([dict(trial=a['trial'],**r) for a in evidence['E57']['aborted_runs'] for r in a['rows']]),[dict(trial=a['trial'],**r) for a in evidence['E57']['aborted_runs'] for r in a['rows']]),
        'docs/benchmarks/data/sandbox-cpp-e55-audit.csv':csv_text(union_fields(evidence['E56']['historical_e55_pair_audit']),evidence['E56']['historical_e55_pair_audit']),
        **{f'docs/benchmarks/data/{stem}-{suffix}.csv':csv_text(union_fields(rows),rows) for eid,stem in [('E54','sandbox-cc-diagnostic'),('E55','sandbox-cc-tasks')] for suffix,rows in [('samples',evidence[eid]['rows']),('pairs',evidence[eid]['pairs']),('summary',cc_flat_summary(evidence[eid]['summary'])),('paired-summary',cc_flat_summary(evidence[eid]['paired_summary'],True))]},
        'docs/benchmarks/data/sandbox-cc-ipc.csv':csv_text(union_fields(evidence['E54']['ipc_rows']),evidence['E54']['ipc_rows']),
        'docs/benchmarks/data/test-sandbox-host-samples.csv':csv_text(sorted(set().union(*(r.keys() for r in evidence['E53']['rows']))),evidence['E53']['rows']),
        'docs/benchmarks/data/test-sandbox-host-pairs.csv':csv_text(sorted(set().union(*(r.keys() for r in evidence['E53']['pairs']))),evidence['E53']['pairs']),
        'docs/benchmarks/data/test-sandbox-host-summary.csv':csv_text(['kind','case','files','pairs','on_slower','metric','median_ms','min_ms','max_ms','off_wall_median_ms','on_wall_median_ms'],[dict(**{k:r[k] for k in ['kind','case','files','pairs','on_slower','off_wall_median_ms','on_wall_median_ms']},metric=k,median_ms=v['median'],min_ms=v['min'],max_ms=v['max']) for r in evidence['E53']['summary'] for k,v in r.items() if isinstance(v,dict)]),
        'docs/benchmarks/data/test-sandbox-samples.csv':csv_text(sorted(set().union(*(r.keys() for r in evidence['E52']['rows']))),evidence['E52']['rows']),
        'docs/benchmarks/data/test-sandbox-pairs.csv':csv_text(sorted(set().union(*(r.keys() for r in evidence['E52']['pairs']))),evidence['E52']['pairs']),
        'docs/benchmarks/data/test-sandbox-summary.csv':csv_text(['kind','case','files','pairs','on_slower','metric','median_ms','min_ms','max_ms','off_wall_median_ms','on_wall_median_ms'],[dict(**{k:r[k] for k in ['kind','case','files','pairs','on_slower','off_wall_median_ms','on_wall_median_ms']},metric=k,median_ms=v['median'],min_ms=v['min'],max_ms=v['max']) for r in evidence['E52']['summary'] for k,v in r.items() if isinstance(v,dict)]),
        'docs/benchmarks/README.md': report(evidence,catalog),
        'docs/benchmarks/README.zh-CN.md': report(evidence,catalog,True),
        'docs/benchmarks/data/bonsai-lan-lengths.csv': csv_text(list(bonsai_bins[0]),bonsai_bins),
        'docs/benchmarks/data/warehouse-review-answers.md': warehouse_answers(evidence['E109']),
        'docs/benchmarks/data/metal-tail-tokens.csv': csv_text(list(metal_token_rows[0]),metal_token_rows),
        'docs/benchmarks/data/resident-prefix.csv': csv_text(list(residency[0]),residency),
        'docs/benchmarks/data/metal-tail.csv': csv_text(list(dict.fromkeys(k for r in metal_tail_pairs for k in r)),metal_tail_pairs),
        'docs/benchmarks/data/impact-tail.csv': csv_text(list(dict.fromkeys(k for row in tail_rows for k in row)),tail_rows),
        'docs/benchmarks/data/impact-bands.csv': csv_text(list(band_stats[0]),band_stats),
        'docs/benchmarks/data/catalog.json': dump({'schema_version':1,'snapshot':evidence['E126']['measured_on'],'experiments':catalog}),
        'docs/benchmarks/data/affinity-loop.csv':csv_text(list(evidence['E103']['rows'][0]),
            [dict(r,confirmed=json.dumps(r['confirmed'])) for r in evidence['E103']['rows']]),
        'docs/benchmarks/data/shared-evidence.csv':csv_text(
            ['case','family','arm','chair','gold','initial','final','answer','correct','repaired','spoiled','chair_invalid',
             'choice_only_correct','prompt_tokens','completion_tokens','total_s'],
            [{k:(json.dumps(r[k]) if k in ('initial','final') else r[k]) for k in
              ('case','family','arm','chair','gold','initial','final','answer','correct','repaired','spoiled','chair_invalid',
               'choice_only_correct','prompt_tokens','completion_tokens','total_s')} for r in evidence['E102']['rows']]),
        'docs/benchmarks/data/bonsai-switch-returns.csv':csv_text(
            ('run','slots','step','session','turn','other_sessions','request_sha256','prompt_tokens','cached_tokens','computed_tokens','contiguous_tokens','extra_tokens','ttft_ms','contiguous_ms','host_slots_used'),
            bonsai_switch_aggregate(evidence['E101']['trials'])[1]),
        'docs/benchmarks/data/bonsai-host-kv-deltas.csv':csv_text(
            ['low_mib','high_mib','metric','forward_bytes','reverse_bytes','mean_delta_bytes'],evidence['E99']['paired']),
        'docs/benchmarks/data/xlam-teacher-skill.csv': csv_text(
            ('fixture','source','destination','arm',*SKILL_STAGES,'model_calls','answer'),
            [{k:r[k] for k in ('fixture','source','destination','arm',*SKILL_STAGES,'model_calls','answer')} for r in evidence['E97']['rows']]),
        'docs/benchmarks/data/xlam-full-agent.csv': csv_text(
            ('case','fixture','profile','arm','model_calls','requests','dispatch','behavior','state_ok','contains_value','exact_answer','passed','answer'),
            [dict({k:r[k] for k in ('case','fixture','profile','arm','model_calls','behavior','state_ok','contains_value','exact_answer','passed','answer')},
                  requests=' '.join(c['tool'] for turn in r['requested'] for c in turn),
                  dispatch=' '.join(f"{a['tool']}({a['rc']})" for a in r['dispatched'])) for r in evidence['E96']['rows']]),
        'docs/benchmarks/data/xlam-file-selection.csv': csv_text(
            ('case','fixture','arm','first_read_turn','first_read_args',*SELECTION_STAGES,'passed','model_calls','answer'),
            [dict({k:r[k] for k in ('case','fixture','arm','first_read_turn',*SELECTION_STAGES,'passed','model_calls','answer')},
                  first_read_args=json.dumps(r['first_read_args'],ensure_ascii=False)) for r in evidence['E95']['rows']]),
        **{f'docs/benchmarks/data/{stem}.csv': csv_text(
            ('case','fixture','arm',*PATH_HINT_STAGES,'passed','model_calls','answer'),
            [{k:r[k] for k in ('case','fixture','arm',*PATH_HINT_STAGES,'passed','model_calls','answer')}
             for r in evidence[eid]['rows']])
           for stem,eid in [('xlam-path-hint','E93'),('xlam-tool-example','E94')]},
        'docs/benchmarks/data/pi-peg-replay.csv': csv_text(
            ('case','fixture','turn','mode','http','error_code','raw','request_sha256','parser_sha256'),
            [dict(case=r['case'],fixture=r['fixture'],turn=r['turn'],mode=mode,http=a['http'],
                  error_code=a['error']['code'],raw=a['parser_input_after_prefix'],request_sha256=a['sent_sha256'],
                  parser_sha256=r['parser_sha256']) for r in evidence['E92']['rows'] for mode,a in r['arms'].items()]),
        'docs/benchmarks/data/pi-xlam-directory-turns.csv': csv_text(
            ('host','case','fixture','turn','receipts_in_request','actions','outcome','final_reply'),
            pi_turn_rows(evidence['E91'],evidence['E90'])),
        'docs/benchmarks/data/directory-prompt-forms.csv': csv_text(
            ['mode','arm','case','fixture',*FORM_METRICS,'listing_received','premature_read','answer_contains_value','exit','model_calls'],
            [dict({k:r[k] for k in ('mode','arm','case','fixture',*FORM_METRICS,'listing_received','premature_read','exit','model_calls')},
                  answer_contains_value=answer_contains_value(evidence['E90'],r))
             for r in evidence['E90']['rows']]),
        'docs/benchmarks/data/directory-system-prompts.csv': csv_text(
            ['mode','arm','case','fixture','tool_dispatched','listed','premature_read','selected_after_receipt',
             'exact_answer','passed','model_calls','exit'],
            [{**{k:r[k] for k in ('mode','arm','case','fixture','tool_dispatched','exact_answer','passed','model_calls','exit')},
              **{k:r['directory'][k] for k in ('listed','premature_read','selected_after_receipt')}}
             for r in evidence['E89']['rows']]),
        'docs/benchmarks/data/xlam-server-tasks.csv': csv_text(
            ['mode','case','fixture','tool_dispatched','passed','max_rss_bytes','peak_footprint_bytes',
             'http_agent_max_rss_bytes','http_agent_peak_footprint_bytes','listed','premature_read',
             'selected_after_receipt','waited_and_answered','http_status','rc'],
            [{**{k:r[k] for k in ('mode','case','fixture','tool_dispatched','passed','max_rss_bytes',
                 'peak_footprint_bytes','http_agent_max_rss_bytes','http_agent_peak_footprint_bytes') if k in r},
              **r.get('directory', {}), **r.get('provider_failure', {})} for r in evidence['E88']['rows']]),
        'docs/benchmarks/data/qwen-original-tasks.csv': csv_text(
            ['mode','case','fixture','tool_dispatched','passed','max_rss_bytes','peak_footprint_bytes',
             'listed','premature_read','selected_after_receipt','waited_and_answered'],
            [{**{k:r[k] for k in ('mode','case','fixture','tool_dispatched','passed','max_rss_bytes','peak_footprint_bytes')},
              **r.get('directory', {})} for r in evidence['E87']['rows']]),
        'docs/benchmarks/data/mpi-local-capacity.csv': csv_text(union_fields(evidence['E71']['summary']), evidence['E71']['summary']),
        'docs/benchmarks/data/linux-worker-tls.csv': csv_text(
            ['mode', 'samples', 'completed', 'p50_ns', 'p95_ns', 'handshakes'],
            [dict(mode=mode, **row) for mode, row in evidence['E72']['summary'].items()]),
        'docs/benchmarks/data/linux-worker-failover.csv': csv_text(
            ['mode', 'samples', 'total_median_ns', 'post_loss_median_ns', 'native_read_median_ns',
             'replacement_ready_vs_drop_median_ns'],
            [dict(mode=mode, **row) for mode, row in evidence['E73']['summary'].items()]),
        'docs/benchmarks/data/lan-draft-prefill.csv': csv_text(
            union_fields(evidence['E74']['summary']), evidence['E74']['summary']),
        'docs/benchmarks/data/lan-draft-stable-prefix.csv': csv_text(
            union_fields(evidence['E75']['summary']), evidence['E75']['summary']),
        'docs/benchmarks/data/local-draft-edits.csv': csv_text(
            union_fields(evidence['E76']['summary']), evidence['E76']['summary']),
        'docs/benchmarks/data/native-draft-edits.csv': csv_text(
            union_fields(evidence['E77']['summary']), evidence['E77']['summary']),
        'docs/benchmarks/data/cloud-draft-review.csv': csv_text(
            union_fields(evidence['E78']['summary']), evidence['E78']['summary']),
        'docs/benchmarks/data/adaptive-sse-review.csv': csv_text(
            union_fields(evidence['E79']['summary']), evidence['E79']['summary']),
        'docs/benchmarks/data/pipeline-threads-groups.csv': csv_text(union_fields(thread_groups), thread_groups),
        'docs/benchmarks/data/pipeline-threads-tasks.csv': csv_text(union_fields(thread_tasks), thread_tasks),
        'docs/benchmarks/data/pipeline-threads-steps.csv': csv_text(union_fields(thread_steps), thread_steps),
        'docs/benchmarks/data/pipeline-token-tail-tasks.csv': csv_text(
            union_fields(tail_tasks), tail_tasks),
        'docs/benchmarks/data/pipeline-token-tail-groups.csv': csv_text(
            union_fields(tail_groups), tail_groups),
        'docs/benchmarks/data/pipeline-token-tail-steps.csv': csv_text(
            union_fields(tail_steps), tail_steps),
        'docs/benchmarks/data/local-agent-pipeline.csv': csv_text(
            union_fields(evidence['E80']['summary']), evidence['E80']['summary']),
        'docs/benchmarks/data/raw-records.jsonl': ''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in raw),
        'docs/benchmarks/data/metrics.csv': csv_text(['experiment','dimensions','metric','unit','n','median','min','max','source'],metrics),
        'docs/benchmarks/data/validation.csv': csv_text(['category','case','result','evidence','detail'],validation),
        **{f'docs/benchmarks/data/json-{suffix}.csv':csv_text(union_fields(rows),rows) for suffix,rows in [
            ('timing',evidence['E66']['rows']),('pairs',evidence['E66']['micro_pairs']),
            ('correctness',[dict(r,build=label) for label in ['correctness','correctness_sanitized'] for r in evidence['E66'][label]['cases']]),
            ('cuts',[dict(r,build=label) for label in ['correctness','correctness_sanitized'] for r in evidence['E66'][label]['cuts']]),
            ('diagnostics',evidence['E66']['diagnostics']),('memory',evidence['E66']['memory']),
            ('cli',evidence['E66']['cli_rows']),('cli-pairs',evidence['E66']['cli_pairs']),
            ('preliminary',[dict(r,trial=run['label']) for run in evidence['E66']['preliminary_control_runs'] for r in run['rows']])]},
        **{f'docs/benchmarks/data/yyjson-default-{suffix}.csv':csv_text(union_fields(rows),rows) for suffix,rows in [
            ('timing',evidence['E67']['rows']),('pairs',evidence['E67']['micro_pairs']),
            ('correctness',[dict(r,build=label) for label in ['correctness','correctness_sanitized'] for r in evidence['E67'][label]['rows']]),
            ('cuts',[dict(r,build=label) for label in ['correctness','correctness_sanitized'] for r in evidence['E67'][label]['cuts']]),
            ('diagnostics',evidence['E67']['diagnostics']),('memory',evidence['E67']['memory']),
            ('cli',evidence['E67']['cli_rows']),('cli-pairs',evidence['E67']['cli_pairs']),('cli-memory',evidence['E67']['cli_memory']),
            ('validation',[dict(r,build=label) for label,d in evidence['E67']['cli_validation'].items() for r in d['cases']])]},
        **{f'docs/benchmarks/data/json-latency-{suffix}.csv':csv_text(union_fields(rows),rows) for suffix,rows in [
            ('fresh',evidence['E68']['rows']),('pairs',evidence['E68']['fresh_pairs']),
            ('diagnostics',evidence['E68']['diagnostic_rows']),('diagnostic-pairs',evidence['E68']['diagnostic_pairs']),
            ('stages',[dict(**{k:r[k] for k in ['stage','case','arm','block','warmup','order']},**latency_parts(r)) for r in evidence['E68']['diagnostic_rows']]),
            ('micro',evidence['E68']['micro_rows']),('micro-pairs',evidence['E68']['micro_pairs']),('allocator',evidence['E68']['micro_diagnostics']),
            ('qualification',evidence['E68']['qualification']['rows']),
            ('validation',[dict(r,build=label) for label,d in evidence['E68']['cli_validation'].items() for r in d['cases']])]},
        **{f'docs/benchmarks/data/cli-latency-{suffix}.csv':csv_text(union_fields(rows),rows) for suffix,rows in [
            ('fresh',evidence['E69']['rows']),('candidate-pairs',evidence['E69']['candidate_pairs']),('aa-pairs',evidence['E69']['aa_pairs']),('event-pairs',evidence['E69']['fresh_pairs']),
            ('diagnostics',evidence['E69']['diagnostic_rows']),('diagnostic-pairs',evidence['E69']['diagnostic_pairs']),('stages',evidence['E69']['stages']),
            ('observer',evidence['E69']['observer_rows']),('observer-pairs',evidence['E69']['observer_pairs']),
            ('preliminary',evidence['E69']['preliminary_rows']),('smoke',evidence['E69']['smoke_rows']),('validation',[dict(r,build=label) for label,d in evidence['E69']['cli_validation'].items() for r in d['cases']])]},
        **{f'docs/benchmarks/data/launch-stages-{suffix}.csv':csv_text(union_fields(rows),rows) for suffix,rows in [
            ('tasks',evidence['E70']['rows']),('pairs',evidence['E70']['pairs']),('aa-pairs',evidence['E70']['aa_pairs']),('diagnostics',evidence['E70']['diagnostic_rows']),('stages',evidence['E70']['stages']),('cold',evidence['E70']['cold_rows']),
            ('qualification',evidence['E70']['qualification']['cases']),('clock',evidence['E70']['qualification']['clock_rows']),('interrupted-cpp',evidence['E70']['interrupted_cpp_rows']),
            ('os-validation',[dict(build=label,case=case,passed=result['passed']) for label,result in evidence['E70']['os_validation'].items() for case in result['cases']])]},
        'docs/benchmarks/data/segment-overhead.csv':csv_text(union_fields(evidence['E65']['rows']),evidence['E65']['rows']),
        'docs/benchmarks/data/segment-tasks.csv':csv_text(union_fields(evidence['E65']['tasks']),evidence['E65']['tasks']),
        'docs/benchmarks/data/segment-rounds.csv':csv_text(union_fields(evidence['E65']['rounds']),evidence['E65']['rounds']),
        'docs/benchmarks/data/segment-pairs.csv':csv_text(union_fields(evidence['E65']['pairs']),evidence['E65']['pairs']),
        'docs/benchmarks/data/action-granularity-tasks.csv':csv_text(union_fields(evidence['E64']['tasks']),evidence['E64']['tasks']),
        'docs/benchmarks/data/action-granularity-mechanisms.csv':csv_text(union_fields(evidence['E64']['mechanism_cases']),evidence['E64']['mechanism_cases']),
        'docs/benchmarks/data/action-granularity-rounds.csv':csv_text(union_fields(evidence['E64']['rounds']),evidence['E64']['rounds']),
        'docs/benchmarks/data/cloud-rounds.csv':csv_text(['model',*union_fields(evidence['E62']['rows'])],[dict(model=evidence['E62']['model'],**r) for r in evidence['E62']['rows']]),
        'docs/benchmarks/data/cloud-tasks.csv':csv_text(['model',*union_fields(evidence['E62']['tasks'])],[dict(model=evidence['E62']['model'],**r) for r in evidence['E62']['tasks']]),
        'docs/benchmarks/data/cloud-tools.csv':csv_text(union_fields(evidence['E62']['tool_events']),evidence['E62']['tool_events']),
        'docs/benchmarks/data/cloud-pairs.csv':csv_text(union_fields(evidence['E62']['pairs']),evidence['E62']['pairs']),
        'docs/benchmarks/data/cloud-serialization.csv':csv_text(union_fields(evidence['E63']['rows']),evidence['E63']['rows']),
        'docs/benchmarks/data/versioned-edit-samples.csv':csv_text(union_fields(evidence['E59']['rows']),evidence['E59']['rows']),
        'docs/benchmarks/data/versioned-edit-paired.csv':csv_text(['case','file_bytes','pairs','median_us','min_us','max_us','current_slower'],[dict(case=r['case'],file_bytes=r['file_bytes'],pairs=r['pairs'],current_slower=r['current_slower'],**{k+'_us':v for k,v in r['overhead_us'].items()}) for r in evidence['E59']['paired_summary']]),
        'docs/benchmarks/data/versioned-edit-probes.csv':csv_text(union_fields(evidence['E61']['rows']),evidence['E61']['rows']),
        'docs/benchmarks/data/versioned-edit-model-tasks.csv':csv_text(union_fields(evidence['E60']['tasks']),evidence['E60']['tasks']),
        'docs/benchmarks/data/cost-shape-errors.csv': csv_text(['experiment','batch_tokens','prefix_tokens','new_tokens','mode','samples','wall_median_ms','wall_min_ms','wall_max_ms','wall_mad_ms','mae_ms','signed_bias_ms','max_abs_error_ms','wape_percent'],shape_cells),
        'docs/benchmarks/data/frozen-calibration-errors.csv': csv_text(['experiment','batch_tokens','prefix_tokens','new_tokens','mode','samples','wall_median_ms','wall_min_ms','wall_max_ms','wall_mad_ms','mae_ms','signed_bias_ms','max_abs_error_ms','wape_percent'],frozen_cells),
        'docs/benchmarks/data/frozen-calibration-anchors.csv': csv_text(['batch_tokens','prefix_tokens','new_tokens','stage','samples','median_ms','min_ms','max_ms'],evidence['E19']['anchor_summary']),
        'docs/benchmarks/data/frozen-calibration-training.csv': csv_text(['batch_tokens','coverage','mode','samples','mae_ms','signed_bias_ms','max_abs_error_ms','wape_percent'],frozen_training(evidence['E19'])),
        'docs/benchmarks/data/integrity.json': dump({'raw_records':len(raw),'evidence_files':len(catalog),
            'performance_record_files':sum(bool(c['raw_records']) for c in catalog),
            'metal_auxiliary_records':sum(len(d.get('metal_commands',[])) for d in evidence.values()),
            'metal_command_records':sum(r['kind']=='metal_command' for d in evidence.values() for r in d.get('metal_commands',[])),
            'metal_batch_records':sum(r['kind']=='metal_batch' for d in evidence.values() for r in d.get('metal_commands',[])),
            'metal_wait_records':sum(r['kind']=='metal_wait' for d in evidence.values() for r in d.get('metal_commands',[])),
            'summary_scalar_comparisons':checks,'all_archived_summary_values_match_raw':True,
            'stream_token_and_timestamp_invariants':True,'stream_paired_summaries_match_raw':True,
            'metric_summary_rows':len(metrics),'validation_rows':len(validation),
            'inference_rerun_during_consolidation':False}),
    }
    inv=ROOT/'docs/benchmarks/data/run-inventory.json'
    files['docs/benchmarks/data/run-inventory.json'] = dump(inventory(evidence)) if refresh_inventory or not inv.exists() else inv.read_text()
    return files


def allowlist():
    files = [ROOT/'README.md', ROOT/'README.zh-CN.md', ROOT/'docs/RELEASING.md', ROOT/'docs/basic-agent.md', ROOT/'docs/adaptation-status.md',
             ROOT/'tools/build_benchmark_report.py', ROOT/'tools/render_benchmark_figures.py', ROOT/'tools/render_sandbox_benchmark.py', ROOT/'tools/render_sandbox_final.py', ROOT/'tools/bench_test_sandbox.py', ROOT/'tools/bench_sandbox_cc.py', ROOT/'tools/bench_sandbox_cc_tasks.py', ROOT/'tools/probe_sandbox_cc.c', ROOT/'tools/probe_cc_phase.c', ROOT/'tools/probe_cc_ipc.c', ROOT/'tools/render_sandbox_cc.py', ROOT/'tools/bench_sandbox_cpp.py', ROOT/'tools/bench_sandbox_cpp_tasks.py', ROOT/'tools/build_sandbox_group_candidate.py', ROOT/'tools/probe_sandbox_cpp.c', ROOT/'tools/probe_cpp_cache.c', ROOT/'tools/probe_cpp_compiler.c', ROOT/'tools/probe_sandbox_patterns.c', ROOT/'tools/run_cpp_batch.sh', ROOT/'tools/render_sandbox_cpp.py',ROOT/'tools/bench_cost_estimator.py',ROOT/'tools/bench_roofline_estimator.py',ROOT/'tools/bench_roofline_diagnose.py',ROOT/'tools/bench_cost_shapes.py',ROOT/'tools/bench_frozen_calibration.py',ROOT/'tools/bench_kalman_cost.py',ROOT/'tools/bench_tool_prepare.py',ROOT/'tools/bench_restore_timing.py',ROOT/'tools/bench_restore_balance.py',ROOT/'tools/bench_tool_taskcost.py',ROOT/'tools/bench_tool_isolate.py',ROOT/'tools/bench_tool_launch.py',ROOT/'tools/bench_resident.py',ROOT/'tools/bench_tool_output.py',ROOT/'tools/analyze_output_isolation.py',ROOT/'tools/analyze_output_reap.py',ROOT/'tools/analyze_output_contention.py',ROOT/'tools/analyze_decode_schedule.py',ROOT/'tools/analyze_metal_timeline.py',ROOT/'tools/bench_batch_capacity.py',ROOT/'tools/bench_device_contention.py',ROOT/'tools/analyze_batch_trace.py',ROOT/'tools/probe_schedule_clock.c',ROOT/'tools/probe_model_idle.py',ROOT/'tools/analyze_model_idle.py',ROOT/'tools/probe_output_exit.c',ROOT/'tools/test_tool_prepare_cli.py',ROOT/'tools/analyze_frozen_calibration.py']
    files += [ROOT/'tools/resident_prefix_report.py',ROOT/'tools/render_resident_prefix.py',
              ROOT/'tests/bench_resident_prefix.py',ROOT/'tests/archive_resident_prefix.py',
              ROOT/'tests/diagnose_resident_prefix.py']
    files += [ROOT/'tools/kv_handoff.py', ROOT/'tests/test_kv_handoff.py', ROOT/'docs/validation/kv-handoff-20261130.json']
    files += [ROOT/p for p in ('tests/impact_plan_capture.py','tests/bench_impact_review.py',
              'tests/test_impact_review.py','tests/tool_receipt_capture.c','tools/impact_review_report.py',
              'tools/render_impact_review.py','tests/bench_impact_long.py','tests/test_impact_long.py',
              'tests/impact_failure_excerpt.py','tests/explain_impact_failure.py','tests/test_impact_diagnosis_native.py','docs/validation/impact-diagnosis-native-20261129.json','tools/impact_long_report.py','tools/render_impact_long.py','tests/bench_impact_windows.py','tests/test_impact_windows.py','tests/bench_impact_pairs.py','tests/archive_impact_pairs.py',
              'tools/impact_pair_report.py','tests/test_impact_pairs.py','tools/render_impact_pairs.py','tools/impact_band_report.py','tools/render_impact_bands.py',
              'tests/test_impact_bands.py','tests/bench_impact_bands.py','tests/archive_impact_bands.py','tests/bench_impact_tail.py','tests/archive_impact_tail.py',
              'tools/impact_tail_report.py','tests/test_impact_tail.py','tools/render_impact_tail.py','tests/archive_metal_tail.py','tests/test_metal_tail.py',
              'tools/metal_tail_report.py','tools/render_metal_tail.py')]
    files += [ROOT/'docs/tools-manual.md', ROOT/'docs/tools-catalog.json', ROOT/'docs/maintenance-state.json',
              ROOT/'tools/check_tool_manual.py', ROOT/'tools/check_docs_maintenance.py', ROOT/'tests/test_tool_docs.py', ROOT/'AGENTS.md']
    files += [ROOT/'docs/validation/security-boundary-20261119.json',
              ROOT/'docs/validation/public-tool-dispatch-20261119.json', ROOT/'tests/test_public_tool_dispatch.py']
    files += [ROOT/'docs/validation/linux-test-sandbox-20261119.json',
              ROOT/'tests/test_linux_sandbox.py', ROOT/'tests/linux_sandbox_probe.c']
    files += [ROOT/'tools/test_mpi_local.py', ROOT/'tools/render_mpi_local.py', ROOT/'tests/agent_mpi.cpp']
    files += [ROOT/'tools/test_mpi_ulfm.py',ROOT/'docs/validation/mpi-ulfm-20261124.json']
    files += [ROOT/'docs/linux-worker.md', ROOT/'docs/validation/linux-worker-rpc-20261124.json',
              ROOT/'tools/linux_worker.py', ROOT/'tests/agent_worker_read.c', ROOT/'tests/test_linux_worker.py']
    files += [ROOT/'tools/node_files.py',ROOT/'tools/node_window.py',ROOT/'tests/test_node_window.py',
              ROOT/'tests/test_node_window_live.py',ROOT/'docs/validation/bonsai-node-window-20261128.json']
    files += [ROOT/'tests/test_node_window_disconnect.py', ROOT/'tests/node_disconnect_worker.py',
              ROOT/'docs/validation/bonsai-node-disconnect-20261128.json',
              ROOT/'docs/validation/bonsai-node-link-only-20261128.json',
              ROOT/'docs/validation/bonsai-node-final-20261128.json']
    files += [ROOT/'tools/windows_summary.py', ROOT/'tests/test_windows_summary.py',
              ROOT/'tests/node_windows_receipt_live.py', ROOT/'tests/windows_summary_witness.py',
              ROOT/'docs/validation/bonsai-windows-summary-20261128.json',
              ROOT/'docs/validation/bonsai-online-summary-20261128.json',
              ROOT/'docs/validation/bonsai-online-precommit-20261128.json',
              ROOT/'docs/validation/bonsai-mac-summary-precommit-20261128.json',
              ROOT/'docs/validation/bonsai-mac-offline-display-20261128.json',
              ROOT/'docs/validation/bonsai-mac-auto-offline-display-20261128.json',
              ROOT/'docs/validation/bonsai-mac-auto-reconnect-summary-20261128.json',
              ROOT/'docs/validation/bonsai-auto-reconnect-both-unknown-20261128.json',
              ROOT/'docs/validation/bonsai-persist-peer-unknown-20261128.json',
              ROOT/'docs/validation/bonsai-windows-late-commit-20261128.json',
              ROOT/'docs/validation/bonsai-controller-standby-20261128.json',
              ROOT/'docs/validation/bonsai-summary-lease-20261128.json',ROOT/'tools/render_summary_lease.py',
              ROOT/'docs/validation/checkpoint-transport-20261128.json',ROOT/'tools/render_checkpoint_transport.py',
              ROOT/'tools/resident_checkpoint.py',ROOT/'tools/render_resident_checkpoint.py',
              ROOT/'tests/resident_checkpoint_live.py',ROOT/'tests/resident_body_witness.py',ROOT/'tests/test_resident_load_live.py',
              ROOT/'tests/archive_resident_checkpoint.py',ROOT/'tests/test_resident_checkpoint.py',ROOT/'docs/validation/resident-checkpoint-20261129.json',
              ROOT/'tests/checkpoint_transport_probe.py',ROOT/'tests/archive_checkpoint_transport.py']
    files += [ROOT/'tests/bench_review_content.py',ROOT/'tests/archive_review_content.py',ROOT/'tests/test_review_content.py']
    files += [ROOT/'tools/bonsai_stream.py',ROOT/'tools/lan_review_session.py',ROOT/'tools/window_review.py',
              ROOT/'tools/native_review_process.py',ROOT/'tests/bench_bonsai_live_review.py',ROOT/'tests/archive_bonsai_live_review.py',
              ROOT/'tests/diagnose_review_limit.py',ROOT/'tests/test_bonsai_live_review.py']
    files += [ROOT/'tools/lan_review.py',ROOT/'tools/lan_review_sink.py',ROOT/'tools/inspect_lan_review.py',ROOT/'tools/render_lan_review.py',
              ROOT/'tests/bench_lan_review.py',ROOT/'tests/archive_lan_review.py',ROOT/'tests/test_lan_review.py',
              ROOT/'tests/audit_lan_review_lease.py',ROOT/'tests/test_lan_review_checkpoint_live.py',ROOT/'docs/validation/lan-review-lease-20261129.json',ROOT/'tests/fixtures/warehouse-body-replay.json']
    files += [ROOT/'tools/operation_receipt.py', ROOT/'tests/test_operation_receipt.py',
              ROOT/'docs/validation/worker-operation-receipts-20261128.json', ROOT/'docs/validation/worker-operation-lan-20261128.json']
    files += [ROOT/'tools/render_linux_worker_tls.py', ROOT/'tests/test_linux_worker_reconnect.py',
              ROOT/'docs/validation/linux-worker-reconnect-20261124.json']
    files += [ROOT/'tools/render_linux_worker_failover.py', ROOT/'tools/test_linux_worker_failover.py',
              ROOT/'docs/validation/linux-worker-tailnet-20261124.json']
    files += [ROOT/'tests/audit_bonsai_length_block.py',ROOT/'tools/bonsai_length_report.py',ROOT/'tools/render_bonsai_lengths.py',ROOT/'tests/bench_bonsai_lengths.py']
    files += [ROOT/'tools/reclaim_report.py', ROOT/'tools/render_reclaim.py', ROOT/'tests/bench_gateway_tail_reclaim.py',
              ROOT/'docs/validation/gateway-tail-reclaim-20261129.json']
    files += [ROOT/'tests/review_buffer_profile.py',ROOT/'tests/test_gateway_shared.py',
              ROOT/'docs/validation/gateway-kv-budget-20261129.json']
    files += [ROOT/'tools/gateway_review_slots.py',ROOT/'tools/gateway_concurrent_report.py',ROOT/'tools/render_gateway_concurrent.py',
              ROOT/'tests/bench_gateway_concurrent.py',ROOT/'tests/test_gateway_concurrent.py',ROOT/'tests/mac_review_footprint.c',
              ROOT/'docs/validation/gateway-concurrent-review-20261129.json']
    files += [ROOT/'tools/gateway_resident_report.py',ROOT/'tools/render_gateway_resident.py',
              ROOT/'tests/bench_gateway_resident.py',ROOT/'tests/test_gateway_resident.py',
              ROOT/'docs/validation/gateway-resident-review-20261129.json']
    files += [ROOT/'tools/gateway_tail_report.py',ROOT/'tools/render_gateway_tail.py',ROOT/'tests/bench_gateway_tail.py',
              ROOT/'tests/archive_gateway_tail.py',ROOT/'tests/e111_clock_bounds.py',ROOT/'tests/test_gateway_tail.py',
              ROOT/'docs/validation/gateway-review-tail-20261129.json']
    files += [ROOT/'tools/gateway_length_report.py',ROOT/'tools/render_gateway_lengths.py',ROOT/'tests/bench_gateway_lengths.py',
              ROOT/'tests/test_gateway_lengths.py',ROOT/'tests/archive_gateway_lengths.py',ROOT/'docs/validation/gateway-live-lengths-20261129.json']
    files += [ROOT/'tools/gateway_sse.py',ROOT/'tests/test_gateway_sse.py',ROOT/'docs/validation/agentctl-gateway-sse-20261129.json']
    files += [ROOT/'tools/inference_gateway.py', ROOT/'tests/test_inference_gateway.py',
              ROOT/'docs/inference-gateway.md', ROOT/'docs/validation/inference-gateway-20261124.json']
    files += [ROOT/'cxf.command', ROOT/'tools/launch_tui.py', ROOT/'tools/native_launcher.py',
              ROOT/'tools/build_agent_native.py', ROOT/'tests/test_launch_tui.py', ROOT/'tests/test_launch_native.py',
              ROOT/'docs/validation/tui-launch-20261125.json', ROOT/'docs/validation/tui-native-replies-20261125.json',
              ROOT/'tools/launcher_context.py', ROOT/'docs/validation/tui-editable-context-20261125.json',
              ROOT/'tools/context_editor.py', ROOT/'docs/validation/tui-context-editor-20261125.json',
              ROOT/'docs/validation/tui-json-prefix-20261125.json',
              ROOT/'tests/test_server_editable_prefix.py', ROOT/'docs/validation/windows-lan-editable-prefix-20261125.json']
    files += [ROOT/'tests/agent_window_history.h', ROOT/'tests/test_window_tool_history.py',
              ROOT/'tests/bonsai_gpu_probe.py', ROOT/'tests/bench_bonsai_host_kv.py', ROOT/'tests/test_bonsai_host_kv.py',
              ROOT/'tests/affinity_cases.py',ROOT/'tests/bench_affinity_loop.py',ROOT/'tests/archive_affinity_loop.py',ROOT/'tests/test_affinity_loop.py',ROOT/'tests/grade_affinity_loop.py',ROOT/'tools/render_affinity_loop.py',
              ROOT/'tests/bench_shared_evidence.py',ROOT/'tests/archive_shared_evidence.py',ROOT/'tests/test_shared_evidence.py',ROOT/'tools/render_shared_evidence.py',
              ROOT/'tests/bench_bonsai_switch.py',ROOT/'tests/archive_bonsai_switch.py',ROOT/'tests/test_bonsai_switch.py',ROOT/'tests/verify_bonsai_switch_default.py',ROOT/'tools/render_bonsai_switch.py',
              ROOT/'tests/bonsai_weight_residency.py',ROOT/'tests/test_bonsai_host_states.py',ROOT/'tests/archive_bonsai_host_states.py',ROOT/'tools/render_bonsai_host_states.py',
              ROOT/'tests/archive_bonsai_host_kv.py',ROOT/'tools/analyze_bonsai_host_kv.py',ROOT/'tools/render_bonsai_host_kv.py',
              ROOT/'tests/test_bonsai_window_lan.py', ROOT/'tests/bonsai_window_monitor.py',
              ROOT/'tools/render_bonsai_window_memory.py', ROOT/'docs/validation/bonsai-window-tools-20261126.json',
              ROOT/'tests/test_window_tool_history_live.py', ROOT/'tests/check_bonsai_residency.py',
              ROOT/'docs/validation/window-tool-history-20261126.json', ROOT/'docs/validation/bonsai-single-residency-20261126.json']
    files += [ROOT/'tools/ssh_service.py', ROOT/'tests/test_three_window_chat.py',
              ROOT/'docs/validation/tui-attached-windows-20261126.json']
    files += [ROOT/'cxf.sh', ROOT/'tools/run_inference_gateway.py',
              ROOT/'docs/validation/inference-gateway-local-20261124.json']
    files += [ROOT/'docs/validation/wsl2-inference-gateway-20261124.json',
              ROOT/'docs/validation/wsl2-tailnet-direct-20261124.json']
    files += [ROOT/'docs/validation/mac-windows-lan-mtls-20261124.json']
    files += [ROOT/'docs/validation/mac-windows-llama-20261124.json']
    files += [ROOT/'tools/draft_prefill.py', ROOT/'tests/test_draft_prefill.py',
              ROOT/'tools/render_lan_draft_prefill.py', ROOT/'docs/validation/lan-draft-prefill-20261125.json']
    files += [ROOT/'tools/render_lan_draft_stable_prefix.py',
              ROOT/'docs/validation/lan-draft-stable-prefix-20261125.json']
    files += [ROOT/'tools/render_local_draft_edits.py',
              ROOT/'docs/validation/local-draft-edits-20261125.json']
    files += [ROOT/'tools/draftctl.c', ROOT/'tests/test_native_draft.py',
              ROOT/'docs/validation/native-draft-20261125.json']
    files += [ROOT/'tests/bench_native_draft.py', ROOT/'tools/render_native_draft_edits.py',
              ROOT/'docs/validation/native-draft-prefill-stages-20261125.json']
    files += [ROOT/'tools/draft_review_sse.c', ROOT/'tools/draft_review_sse.h',
              ROOT/'tests/test_cloud_draft_review.py', ROOT/'tests/bench_deepseek_draft_review.py',
              ROOT/'tools/render_cloud_draft_review.py', ROOT/'docs/validation/cloud-draft-review-20261125.json']
    files += [ROOT/'tests/bench_adaptive_sse.py', ROOT/'tools/render_adaptive_sse.py',
              ROOT/'docs/validation/adaptive-sse-review-20261125.json']
    files += [ROOT/'tests/bench_agent_pipeline.py', ROOT/'tools/render_local_agent_pipeline.py',
              ROOT/'docs/validation/local-agent-pipeline-20261125.json',
              ROOT/'docs/validation/pipeline-compute-audit-20261125.json']
    files += [ROOT/'tests/bench_pipeline_token_tail.py', ROOT/'tests/test_pipeline_token_tail.py',
              ROOT/'tools/analyze_pipeline_tokens.py', ROOT/'tools/render_pipeline_token_tail.py',
              ROOT/'tools/draft_token_profile.c', ROOT/'tools/draft_token_profile.h',
              ROOT/'docs/validation/pipeline-token-tail-20261125.json']
    files += [ROOT/'tools/render_windows_model_memory.py']
    files += [ROOT/'tests/mac_weight_backing.cpp', ROOT/'tests/bench_mac_weight_backing.py', ROOT/'tools/render_mac_weight_backing.py']
    files += [ROOT/'tests/test_quantized_agent_tools.py', ROOT/'tools/render_quantized_agent_tools.py']
    files += [ROOT/'tests/bench_tool_model_tasks.py', ROOT/'tests/test_tool_model_tui.py',
              ROOT/'tools/render_tool_model_discovery.py', ROOT/'docs/validation/tui-tool-model-20261126.json']
    files += [ROOT/'tests/bench_xlam_teacher_skill.py',ROOT/'tests/test_xlam_teacher_skill.py',ROOT/'docs/skills/copy-verified-value/SKILL.md']
    files += [ROOT/'tests/bench_xlam_full_agent.py',ROOT/'tests/test_xlam_full_agent.py',ROOT/'tests/test_full_agent_wiring.py',
              ROOT/'docs/validation/full-agent-mac-20261126.json',ROOT/'docs/validation/full-tool-wiring-20261126.json',
              ROOT/'docs/validation/full-agent-tui-20261126.json']
    files += [ROOT/'tests/bench_xlam_tool_example.py', ROOT/'tests/test_xlam_tool_example.py']
    files += [ROOT/'tests/bench_xlam_path_hint.py', ROOT/'tests/test_xlam_path_hint.py']
    files += [ROOT/'tests/bench_pi_peg.py', ROOT/'tests/archive_pi_peg.py', ROOT/'tests/pi_peg_probe.cpp', ROOT/'tests/test_pi_peg.py']
    files += [ROOT/'tests/bench_pi_directory.py', ROOT/'tests/archive_pi_directory.py', ROOT/'tests/test_pi_directory.py']
    files += [ROOT/'tests/bench_directory_prompt_forms.py', ROOT/'tests/test_directory_prompt_forms.py']
    files += [ROOT/'tests/bench_directory_prompts.py', ROOT/'tests/test_directory_prompts.py']
    files += [ROOT/'tests/bench_xlam_service.py', ROOT/'tests/test_xlam_service.py',
              ROOT/'tools/local_llama_server.py', ROOT/'tools/build_xlam_server.sh',
              ROOT/'docs/validation/tui-xlam-server-20261126.json']
    files += [ROOT/'tests/bench_qwen_original.py', ROOT/'tests/test_directory_receipt_order.py',
              ROOT/'docs/validation/tui-qwen-original-20261126.json']
    files += [ROOT/'tests/bench_pipeline_threads.py', ROOT/'tests/test_pipeline_threads.py',
              ROOT/'tools/analyze_pipeline_threads.py', ROOT/'tools/render_pipeline_threads.py',
              ROOT/'docs/validation/pipeline-threads-20261125.json']
    files += sorted((ROOT/'docs/history').glob('*.md'))
    files += [ROOT/'docs/validation/tool-names-20261116.json', ROOT/'tools/test_tool_names.py',
              ROOT/'tests/test_tool_names.c', ROOT/'tests/test_tool_names_cli.py', ROOT/'tests/test_agentctl_repl.py',
              ROOT/'tests/test_segment_cli.py', ROOT/'tests/agent_tool_names.c', ROOT/'tests/agent_llm.h']
    files += [ROOT/'LICENSE'] if (ROOT/'LICENSE').exists() else []
    files += [ROOT/'docs/self-speculation-handoff.md',ROOT/'tools/run_self_speculate.py',ROOT/'tools/test_self_speculate.py']
    files += [ROOT/'tools/bench_versioned_edit.py',ROOT/'tools/probe_versioned_edit.py',ROOT/'tools/test_versioned_edit.py',ROOT/'tools/render_versioned_edit.py']
    files += [ROOT/'docs/design/file-ownership-v1.md', ROOT/'docs/validation/file-ownership-20261128.json',
              ROOT/'tools/file_gc.py', ROOT/'tools/file_ownership.py', ROOT/'tests/agent_ownership.h', ROOT/'tests/test_file_ownership.py']
    files += [ROOT/'tools/file_manifest.py',ROOT/'tools/file_review.py',ROOT/'tests/test_file_manifest.py',
              ROOT/'docs/validation/file-manifest-cleanup-20261128.json', ROOT/'docs/validation/mpi-depfiles-dry-run-20261128.json',
              ROOT/'docs/validation/mpi-placeholder-cleanup-20261128.json', ROOT/'docs/validation/mpi-priority-cleanup-20261128.json']
    files += [ROOT/'docs/research/bonsai-agent-tasks-20261127.md', ROOT/'docs/validation/bonsai-agent-tasks-20261127.json',
              ROOT/'docs/validation/bonsai-agent-design-review-20261127.json', ROOT/'tests/bench_bonsai_agent_tasks.py',
              ROOT/'tests/archive_bonsai_agent_tasks.py', ROOT/'tests/test_bonsai_agent_tasks.py']
    files += [ROOT/'docs/research/session-affinity-hybrid-20261127.md', ROOT/'docs/research/session-affinity-hybrid-dialogue-20261127.md',
              ROOT/'tests/discuss_hybrid_affinity.py', ROOT/'tests/affinity_transfer_probe.py', ROOT/'tests/archive_hybrid_affinity.py', ROOT/'tests/test_hybrid_affinity.py']
    files += [ROOT/'docs/research/session-affinity-two-way-20261127.md', ROOT/'docs/research/session-affinity-two-way-transcript-20261127.md',
              ROOT/'tests/discuss_affinity_reveal.py', ROOT/'tests/archive_affinity_reveal.py', ROOT/'tests/test_affinity_reveal.py']
    files += [ROOT/'docs/research/session-affinity-design-20261127.md', ROOT/'docs/research/session-affinity-dialogue-20261127.md',
              ROOT/'tests/discuss_session_affinity.py', ROOT/'tests/archive_affinity_discussion.py', ROOT/'tests/test_affinity_discussion.py']
    files += [ROOT/'docs/research/action-recovery-20261102.md',ROOT/'docs/research/action-recovery-sources-20261102.json']
    files += [ROOT/'tools/archive_action_granularity.py',ROOT/'tools/archive_segment.py',ROOT/'tools/bench_segment_cloud.py',ROOT/'tools/render_segment.py']
    files += [ROOT/('tools/'+name+'.py') for name in ['archive_json_compare','analyze_json_compare','build_json_compare','bench_json_compare','test_json_compare_cli','render_json_compare']]
    files += [ROOT/('tools/'+name+'.py') for name in ['archive_json_default','analyze_json_default','build_json_default','bench_json_default','render_json_default']]
    files += [ROOT/('tools/'+name+'.py') for name in ['archive_json_latency','analyze_json_latency','build_json_latency','build_json_latency_poll','bench_json_latency','render_json_latency']]
    files += [ROOT/('tools/'+name+'.py') for name in ['archive_cli_latency','analyze_cli_latency','build_cli_latency','bench_cli_latency','bench_cli_observer','render_cli_latency']]
    files += [ROOT/('tools/'+name+'.py') for name in ['archive_launch_stages','analyze_launch_stages','build_launch_stages','bench_launch_stages','qualify_launch_stages','check_launch_equivalence','render_launch_stages']]
    files += [ROOT/'tools/probe_launch_stages.c']
    files += [ROOT/'docs/dependencies/json-libraries-20261113.json']
    files += [ROOT/'docs/tui.md',ROOT/'docs/llama-chat-v1.md',ROOT/'docs/llama-context-v1.md']
    files += [ROOT/'docs/llama-chat-compat-benchmark.md',ROOT/'docs/context-memory-audit.md',ROOT/'docs/llama-context-experiment.md',ROOT/'docs/examples/local-stream.ndjson']
    files += [ROOT/'tools/analyze_cloud_observe.py',ROOT/'tools/build_cloud_observe_baseline.py',ROOT/'tools/render_cloud_observe.py']
    files += sorted((ROOT/'docs/evidence').glob('*.json'))
    files += sorted((ROOT/'docs/design').glob('*.md'))
    files += sorted(p for p in OUT.rglob('*') if p.is_file() and p.name!='publication-manifest.json')
    return sorted(set(files))


def privacy_and_links(files):
    checks = [r'/Users/',r'/home/',r'[A-Za-z]:\\Users\\',
              # Generic loopback fixture URLs are public, as in prepare_github_release.
              r'https?://(?:10\.|192\.168\.|172\.(?:1[6-9]|2[0-9]|3[01])\.)',
              r'\bsk-[A-Za-z0-9_-]{20,}',r'\bgh[pousr]_[A-Za-z0-9]{20,}',
              r'Bearer\s+[A-Za-z0-9_.-]{16,}']
    failures=[]
    allowed={p.resolve() for p in files}
    allowed.add((OUT/'publication-manifest.json').resolve())
    def heading_ids(path):
        seen=collections.Counter()
        identifiers=set(re.findall(r'<a id="([^"]+)"></a>',path.read_text()))
        for heading in re.findall(r'^#{1,6}\s+(.+?)\s*#*$',path.read_text(),re.MULTILINE):
            heading=re.sub(r'<[^>]+>','',heading).lower()
            slug=re.sub(r'[^\w\- ]','',heading).replace(' ','-')
            suffix=seen[slug];seen[slug]+=1
            identifiers.add(slug+('-'+str(suffix) if suffix else ''))
        return identifiers
    for path in files:
        if path.suffix == '.png':
            continue
        text=path.read_text()
        # The scanner's own literal patterns are not credential contents.
        if path.name != 'build_benchmark_report.py':
            for pattern in checks:
                if re.search(pattern,text): failures.append((str(path.relative_to(ROOT)),'privacy pattern'))
        if path.suffix=='.md':
            for target in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)',text):
                if re.match(r'https?://',target): continue
                target,separator,fragment=target.partition('#')
                destination=(path.parent/unquote(target)).resolve() if target else path.resolve()
                if destination not in allowed:
                    failures.append((str(path.relative_to(ROOT)), 'missing/unexported link '+target))
                elif fragment and destination.suffix=='.md' and unquote(fragment) not in heading_ids(destination):
                    failures.append((str(path.relative_to(ROOT)), 'missing heading '+target+'#'+fragment))
    assert not failures, failures  # Report filenames/categories, never matching secret values.


def check_figures(evidence):
    provenance=json.loads((OUT/'figures/provenance.json').read_text())
    assert provenance['renderer_source_sha256']==sha(ROOT/'tools/render_benchmark_figures.py'), 'stale figure renderer'
    for name,digest in provenance['evidence_sha256'].items():
        assert sha(ROOT/name)==digest, 'stale figure evidence: '+name
    for record in provenance['input_statistics']:
        assert stats(evidence,record['experiment'],record['metric'],**record['filters'])==record['statistics'], 'stale figure statistics'
    current=json.loads((OUT/'figures/sandbox-provenance.json').read_text())
    assert current['renderer_source_sha256']==sha(ROOT/'tools/render_sandbox_benchmark.py')
    assert current['evidence_sha256']==sha(ROOT/'docs/evidence/test-sandbox-20261101.json')
    assert current['summary']==evidence['E52']['summary']
    for name,digest in current['figures'].items():assert sha(OUT/'figures'/name)==digest
    final=json.loads((OUT/'figures/sandbox-final-provenance.json').read_text())
    assert final['renderer_source_sha256']==sha(ROOT/'tools/render_sandbox_final.py')
    assert final['base_renderer_sha256']==sha(ROOT/'tools/render_sandbox_benchmark.py')
    assert final['evidence_sha256']==sha(ROOT/'docs/evidence/test-sandbox-host-20261101.json')
    assert final['summary']==evidence['E53']['summary']
    for name,digest in final['figures'].items():assert sha(OUT/'figures'/name)==digest
    cc=json.loads((OUT/'figures/sandbox-cc-provenance.json').read_text())
    assert cc['renderer_source_sha256']==sha(ROOT/'tools/render_sandbox_cc.py')
    for name,digest in cc['evidence_sha256'].items():assert sha(ROOT/'docs/evidence'/name)==digest
    assert cc['diagnostic_summary']==evidence['E54']['summary']
    assert cc['task_paired_summary']==evidence['E55']['paired_summary']
    for name,digest in cc['figures'].items():assert sha(OUT/'figures'/name)==digest
    cpp=json.loads((OUT/'figures/sandbox-cpp-provenance.json').read_text())
    assert cpp['renderer_source_sha256']==sha(ROOT/'tools/render_sandbox_cpp.py')
    for name,digest in cpp['evidence_sha256'].items():assert sha(ROOT/'docs/evidence'/name)==digest
    assert cpp['diagnostic_summary']==evidence['E56']['summary'] and cpp['paired_summary']==evidence['E57']['paired_summary']
    for name,digest in cpp['figures'].items():assert sha(OUT/'figures'/name)==digest
    edit=json.loads((OUT/'figures/versioned-edit-provenance.json').read_text())
    assert edit['renderer_source_sha256']==sha(ROOT/'tools/render_versioned_edit.py')
    for name,digest in edit['evidence_sha256'].items():assert sha(ROOT/'docs/evidence'/name)==digest
    assert edit['paired_summary']==evidence['E59']['paired_summary'] and edit['probe_summary']==evidence['E61']['summary']
    for name,digest in edit['figures'].items():assert sha(OUT/'figures'/name)==digest

    cloud=json.loads((OUT/'figures/cloud-request-provenance.json').read_text())
    assert cloud['renderer_source_sha256']==sha(ROOT/'tools/render_cloud_observe.py')
    for name,digest in cloud['evidence_sha256'].items():assert sha(ROOT/'docs/evidence'/name)==digest
    for name,digest in cloud['figures'].items():assert sha(OUT/'figures'/name)==digest

    segment=json.loads((OUT/'figures/serial-segment-provenance.json').read_text())
    assert segment['renderer_source_sha256']==sha(ROOT/'tools/render_segment.py')
    for name,digest in segment['evidence_sha256'].items():assert sha(ROOT/'docs/evidence'/name)==digest
    for name,digest in segment['figures'].items():assert sha(OUT/'figures'/name)==digest
    js=json.loads((OUT/'figures/json-backends-provenance.json').read_text())
    assert js['renderer_source_sha256']==sha(ROOT/'tools/render_json_compare.py')
    for name,digest in js['evidence_sha256'].items():assert sha(ROOT/'docs/evidence'/name)==digest
    for name,digest in js['figures'].items():assert sha(OUT/'figures'/name)==digest
    default=json.loads((OUT/'figures/yyjson-default-provenance.json').read_text())
    assert default['renderer_source_sha256']==sha(ROOT/'tools/render_json_default.py')
    for name,digest in default['evidence_sha256'].items():assert sha(ROOT/'docs/evidence'/name)==digest
    for name,digest in default['figures'].items():assert sha(OUT/'figures'/name)==digest
    latency=json.loads((OUT/'figures/json-latency-provenance.json').read_text())
    assert latency['renderer_source_sha256']==sha(ROOT/'tools/render_json_latency.py')
    for name,digest in latency['evidence_sha256'].items():assert sha(ROOT/'docs/evidence'/name)==digest
    for name,digest in latency['figures'].items():assert sha(OUT/'figures'/name)==digest
    cli=json.loads((OUT/'figures/cli-latency-provenance.json').read_text())
    assert cli['renderer_source_sha256']==sha(ROOT/'tools/render_cli_latency.py')
    for name,digest in cli['evidence_sha256'].items():assert sha(ROOT/'docs/evidence'/name)==digest
    for name,digest in cli['figures'].items():assert sha(OUT/'figures'/name)==digest
    launch=json.loads((OUT/'figures/launch-stages-provenance.json').read_text())
    assert launch['renderer_source_sha256']==sha(ROOT/'tools/render_launch_stages.py')
    for name,digest in launch['evidence_sha256'].items():assert sha(ROOT/'docs/evidence'/name)==digest
    for name,digest in launch['figures'].items():assert sha(OUT/'figures'/name)==digest
    mpi = json.loads((OUT/'figures/mpi-local-capacity-provenance.json').read_text())
    assert sha(ROOT/'tools/render_mpi_local.py') == mpi['renderer_source_sha256']
    for name,digest in mpi['evidence_sha256'].items():assert sha(ROOT/'docs/evidence'/name)==digest
    for name,digest in mpi['figures'].items():assert sha(OUT/'figures'/name)==digest
    tls = json.loads((OUT/'figures/linux-worker-tls-provenance.json').read_text())
    assert sha(ROOT/'tools/render_linux_worker_tls.py') == tls['renderer_source_sha256']
    assert sha(ROOT/'docs/evidence/linux-worker-tls-20261124.json') == tls['evidence_sha256']
    for name,digest in tls['figures'].items():assert sha(OUT/'figures'/name)==digest
    failover = json.loads((OUT/'figures/linux-worker-failover-provenance.json').read_text())
    assert sha(ROOT/'tools/render_linux_worker_failover.py') == failover['renderer_source_sha256']
    assert sha(ROOT/'docs/evidence/linux-worker-failover-latency-20261124.json') == failover['evidence_sha256']
    for name,digest in failover['figures'].items():assert sha(OUT/'figures'/name)==digest
    draft = json.loads((OUT/'figures/lan-draft-prefill-provenance.json').read_text())
    assert sha(ROOT/'tools/render_lan_draft_prefill.py') == draft['renderer_source_sha256']
    assert sha(ROOT/'docs/evidence/lan-draft-prefill-20261125.json') == draft['evidence_sha256']
    for name, digest in draft['figures'].items():
        assert sha(OUT/'figures'/name) == digest
    stable = json.loads((OUT/'figures/lan-draft-stable-prefix-provenance.json').read_text())
    assert sha(ROOT/'tools/render_lan_draft_stable_prefix.py') == stable['renderer_source_sha256']
    assert sha(ROOT/'docs/evidence/lan-draft-stable-prefix-20261125.json') == stable['evidence_sha256']
    for name, digest in stable['figures'].items():
        assert sha(OUT/'figures'/name) == digest
    local = json.loads((OUT/'figures/local-draft-edits-provenance.json').read_text())
    assert sha(ROOT/'tools/render_local_draft_edits.py') == local['renderer_source_sha256']
    assert sha(ROOT/'docs/evidence/local-draft-edits-20261125.json') == local['evidence_sha256']
    for name, digest in local['figures'].items():
        assert sha(OUT/'figures'/name) == digest
    native = json.loads((OUT/'figures/native-draft-edits-provenance.json').read_text())
    assert sha(ROOT/'tools/render_native_draft_edits.py') == native['renderer_source_sha256']
    assert sha(ROOT/'docs/evidence/native-draft-edits-20261125.json') == native['evidence_sha256']
    for name, digest in native['figures'].items():
        assert sha(OUT/'figures'/name) == digest
    review = json.loads((OUT/'figures/cloud-draft-review-provenance.json').read_text())
    assert sha(ROOT/'tools/render_cloud_draft_review.py') == review['renderer_source_sha256']
    assert sha(ROOT/'docs/evidence/cloud-draft-review-20261125.json') == review['evidence_sha256']
    for name, digest in review['figures'].items():
        assert sha(OUT/'figures'/name) == digest
    adaptive = json.loads((OUT/'figures/adaptive-sse-review-provenance.json').read_text())
    assert sha(ROOT/'tools/render_adaptive_sse.py') == adaptive['renderer_source_sha256']
    assert sha(ROOT/'docs/evidence/adaptive-sse-review-20261125.json') == adaptive['evidence_sha256']
    for name, digest in adaptive['figures'].items():
        assert sha(OUT/'figures'/name) == digest
    pipeline = json.loads((OUT/'figures/local-agent-pipeline-provenance.json').read_text())
    assert sha(ROOT/'tools/render_local_agent_pipeline.py') == pipeline['renderer_source_sha256']
    assert sha(ROOT/'docs/evidence/local-agent-pipeline-20261125.json') == pipeline['evidence_sha256']
    for name, digest in pipeline['figures'].items():
        assert sha(OUT/'figures'/name) == digest
    tail = json.loads((OUT/'figures/pipeline-token-tail-provenance.json').read_text())
    assert sha(ROOT/'tools/render_pipeline_token_tail.py') == tail['renderer_source_sha256']
    assert sha(ROOT/'tools/analyze_pipeline_tokens.py') == tail['analysis_source_sha256']
    assert sha(ROOT/'docs/evidence/pipeline-token-tail-20261125.json') == tail['evidence_sha256']
    assert sha(ROOT/'docs/evidence/local-agent-pipeline-20261125.json') == evidence['E81']['e80_sha256']
    for name, digest in tail['figures'].items():
        assert sha(OUT/'figures'/name) == digest
    sweep = json.loads((OUT/'figures/pipeline-threads-provenance.json').read_text())
    assert sha(ROOT/'tools/render_pipeline_threads.py') == sweep['renderer_source_sha256']
    assert sha(ROOT/'tools/analyze_pipeline_threads.py') == sweep['analysis_source_sha256']
    assert sha(ROOT/'docs/evidence/pipeline-threads-20261125.json') == sweep['evidence_sha256']
    assert sha(ROOT/'docs/evidence/pipeline-token-tail-20261125.json') == evidence['E82']['e81_sha256']
    for name, digest in sweep['figures'].items():
        assert sha(OUT/'figures'/name) == digest


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check',action='store_true')
    ap.add_argument('--refresh-inventory',action='store_true',help='Refresh safe metadata of local run directories')
    ap.add_argument('--export',type=Path,help='Write deterministic allowlisted ZIP after validation')
    args=ap.parse_args()
    evidence=load_evidence()
    check_figures(evidence)
    generated=outputs(evidence,args.refresh_inventory)
    if args.check:
        for name,content in generated.items():
            assert (ROOT/name).read_text()==content, 'stale generated report: '+name
    else:
        for name,content in generated.items():
            path=ROOT/name; path.parent.mkdir(parents=True,exist_ok=True); path.write_text(content)
    files=allowlist()
    privacy_and_links(files)
    latest_attach = json.loads((ROOT/'docs/validation/tui-attached-windows-20261126.json').read_text())
    manifest={'schema_version':1,'snapshot':max(evidence['E126']['measured_on'], latest_attach['verified_on']),
              'scope':'Benchmark data release only; not a whole-repository credential audit or inference rerun',
              'files':[{'path':str(p.relative_to(ROOT)),'bytes':p.stat().st_size,'sha256':sha(p)} for p in files]}
    manifest_path=OUT/'publication-manifest.json'
    if args.check:
        assert json.loads(manifest_path.read_text())==manifest,'stale publication manifest'
    else: manifest_path.write_text(dump(manifest))
    if args.export:
        args.export.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(args.export,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
            for path in sorted(files+[manifest_path]):
                item=zipfile.ZipInfo(str(path.relative_to(ROOT)),date_time=(2026,10,31,0,0,0))
                item.compress_type=zipfile.ZIP_DEFLATED
                item.external_attr=0o644 << 16
                archive.writestr(item,path.read_bytes())
        print('Exported',args.export.name,'sha256='+sha(args.export))
    print(f'PASS: {len(SPECS)} evidence files, {sum(len(d.get("rows",[])) for d in evidence.values())} raw records; summary/invariant, link, manifest and scoped privacy checks; {len(files)+1} release files')


if __name__=='__main__':
    main()
