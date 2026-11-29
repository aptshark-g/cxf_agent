#!/usr/bin/env python3
"""Offline, standard-library-only E66 summaries. Positive deltas mean slower."""
import statistics

BACKENDS = ['legacy', 'simdjson', 'yyjson']


def spread(values):
    return dict(n=len(values), median=statistics.median(values), min=min(values), max=max(values))


def micro_summary(rows):
    result = []
    for case, layout, life, backend in sorted({(r['case'], r['layout'], r['lifecycle'], r['backend_name']) for r in rows}):
        group = [r for r in rows if (r['case'], r['layout'], r['lifecycle'], r['backend_name'], r['warmup']) == (case, layout, life, backend, False)]
        result.append(dict(case=case, layout=layout, lifecycle=life, backend=backend,
                           wall_us=spread([r['wall_ns']/r['iterations']/1000 for r in group]),
                           thread_cpu_us=spread([r['thread_cpu_ns']/r['iterations']/1000 for r in group])))
    return result


def micro_pairs(rows):
    out = []
    index = {(r['case'], r['layout'], r['lifecycle'], r['block'], r['backend_name']): r for r in rows if not r['warmup']}
    for case, layout, life, block, backend in sorted(index):
        if backend == 'legacy':
            continue
        a = index[case, layout, life, block, 'legacy']; b = index[case, layout, life, block, backend]
        x = a['wall_ns']/a['iterations']/1000; y = b['wall_ns']/b['iterations']/1000
        out.append(dict(case=case, layout=layout, lifecycle=life, block=block, backend=backend,
                        legacy_us=x, candidate_us=y, delta_us=y-x, ratio=y/x))
    return out


def pair_summary(rows):
    out = []
    for case, layout, life, backend in sorted({(r['case'], r['layout'], r['lifecycle'], r['backend']) for r in rows}):
        group = [r for r in rows if (r['case'], r['layout'], r['lifecycle'], r['backend']) == (case, layout, life, backend)]
        out.append(dict(case=case, layout=layout, lifecycle=life, backend=backend,
                        delta_us=spread([r['delta_us'] for r in group]),
                        ratio=spread([r['ratio'] for r in group]), slower=sum(r['delta_us'] > 0 for r in group)))
    return out


def memory_summary(rows):
    out = []
    for case, layout, backend in sorted({(r['case'], r['layout'], r['backend_name']) for r in rows}):
        group = [r for r in rows if (r['case'], r['layout'], r['backend_name']) == (case, layout, backend)]
        item = dict(case=case, layout=layout, backend=backend)
        for label, after in [('retained_delta_bytes', 'heap_after_parse'), ('sampled_peak_delta_bytes', 'heap_sampled_peak'), ('after_destroy_delta_bytes', 'heap_after_destroy')]:
            item[label] = spread([r[after]-r['heap_before'] for r in group])
        item['process_max_rss_bytes'] = spread([r['process_max_rss_bytes'] for r in group])
        out.append(item)
    return out


def cli_pairs(rows):
    out = []
    index = {(r['run'], r['case'], r['block'], r['backend']): r for r in rows if not r['warmup']}
    for run, case, block, backend in sorted(index):
        if backend == 'legacy':
            continue
        a = index[run, case, block, 'legacy']; b = index[run, case, block, backend]
        assert a['request_body_sha256'] == b['request_body_sha256']
        item = dict(run=run, case=case, block=block, backend=backend)
        for field in ['full_cli_ms', 'provider_ms', 'tool_ms', 'request_bytes']:
            item[field+'_delta'] = b[field]-a[field]
        out.append(item)
    return out


def cli_summary(rows, pairs):
    out = []
    for run, case, backend in sorted({(r['run'], r['case'], r['backend']) for r in pairs}):
        group = [r for r in pairs if (r['run'], r['case'], r['backend']) == (run, case, backend)]
        item = dict(run=run, case=case, backend=backend, slower=sum(r['full_cli_ms_delta'] > 0 for r in group))
        for field in ['full_cli_ms_delta', 'provider_ms_delta', 'tool_ms_delta']:
            item[field] = spread([r[field] for r in group])
        for b in ['legacy', backend]:
            item[b+'_full_cli_ms'] = spread([r['full_cli_ms'] for r in rows if (r['run'], r['case'], r['backend'], r['warmup']) == (run, case, b, False)])
        out.append(item)
    return out


def summarize(data):
    pairs = micro_pairs(data['rows']); end = cli_pairs(data['cli_rows'])
    return dict(micro_summary=micro_summary(data['rows']), micro_pairs=pairs,
                micro_paired_summary=pair_summary(pairs), memory_summary=memory_summary(data['memory']),
                cli_pairs=end, cli_summary=cli_summary(data['cli_rows'], end))
