"""Replay E81 stage accounting from the per-token native and observer clocks."""
from collections import Counter, defaultdict
import hashlib
from itertools import permutations
import json
import statistics

POLICIES = ('wait-all', 'overlap', 'adaptive')
PATHS = ('pipe', 'mtls')
STAGES = ('decode_owner_ns', 'decode_offcpu_ns', 'sync_ns', 'logits_ns', 'scan_ns', 'other_ns')
STATES = ('waiting_samples', 'barrier_samples', 'running_other_samples', 'unknown_samples')
FIELDS = ('wall_ns', 'owner_cpu_ns', 'process_cpu_ns', 'decode_ns', 'decode_cpu_ns',
          'sync_ns', 'sync_cpu_ns', 'logits_ns', 'scan_ns', *STATES)


def p95(values):
    ordered = sorted(values)
    return ordered[(len(ordered) * 95 + 99) // 100 - 1]


def native_steps(row):
    for values in row['token_profile']['tokens']:
        t = dict(zip(FIELDS, values))
        t['decode_owner_ns'] = min(t['decode_ns'], t['decode_cpu_ns'])
        t['decode_offcpu_ns'] = t['decode_ns'] - t['decode_owner_ns']
        t['other_ns'] = t['wall_ns'] - sum(t[k] for k in STAGES[:-1])
        yield t


def observer_tail(row):
    return sum(row['observer_gaps_ns'])


def attributed(row):
    totals = Counter()
    for t in list(native_steps(row))[1:]:
        totals.update(t)
    finish = row['token_profile']['finish_ns']
    totals['other_ns'] += finish
    totals['native_tail_ns'] = totals['wall_ns'] + finish
    return totals


def verify(data, historical):
    assert list(FIELDS) == data['token_fields']
    assert data['model_sha256'] == historical['model_sha256']
    long_runs = [r for r in historical['rows'] if r['profile'] == 'live-long']
    previous = long_runs[0]
    assert all((r['content_sha256'], r['commit']['input_sha256'], r['output_ids']) ==
               (previous['content_sha256'], previous['commit']['input_sha256'], previous['output_ids'])
               for r in long_runs)
    assert (data['a_engine'], data['b_engine']) == (previous['a_engine'], previous['b_engine'])
    expected_ids = hashlib.sha256(json.dumps(previous['source_ids'], separators=(',', ':')).encode()).hexdigest()
    blocks = defaultdict(list)
    for r in data['rows']:
        assert (r['source_ids_sha256'], r['source_input_sha256'], r['content_sha256']) == (
            expected_ids, previous['source_input_sha256'], previous['content_sha256'])
        assert r['input_sha256'] == previous['commit']['input_sha256'] and r['output_ids'] == previous['output_ids']
        assert len(r['observer_gaps_ns']) == len(r['output_ids']) == 32 and min(r['observer_gaps_ns']) >= 0
        assert observer_tail(r) == r['complete_ns'] - r['source_done_ns'] - r['handoff_ns']
        blocks[r['case']].append((r['transport'], r['policy'], r['trace']))
        if r['trace']:
            profile = r['token_profile']
            assert profile['finish_ns'] >= 0 and len(profile['tokens']) == 32
            assert all(len(v) == len(FIELDS) and min(v) >= 0 for v in profile['tokens'])
            for i, t in enumerate(native_steps(r)):
                assert sum(t[k] for k in STAGES) == t['wall_ns']
                assert t['other_ns'] >= 0 and t['scan_ns'] > 0
                assert (t['decode_ns'] > 0) == (i > 0)
            totals = attributed(r)
            assert sum(totals[k] for k in STAGES) == totals['native_tail_ns']
        else:
            assert not r['token_profile']
    orders = tuple(permutations(POLICIES))
    assert set(blocks) == set(range(13))
    for case, block in blocks.items():
        paths = PATHS if case % 2 else PATHS[::-1]
        expected = [(path, policy, trace) for ti, path in enumerate(paths)
                    for pi, policy in enumerate(orders[(case-1) % 6])
                    for trace in ((False, True) if (case + ti + pi) % 2 else (True, False))]
        assert block == expected
    return len(data['rows'])


def summaries(data):
    result = []
    for path in PATHS:
        for policy in POLICIES:
            group = [r for r in data['rows'] if r['case'] and r['transport'] == path and r['policy'] == policy]
            off, on = ([r for r in group if r['trace'] == trace] for trace in (False, True))
            assert [r['case'] for r in off] == [r['case'] for r in on]
            observer_delta = [b['complete_ns'] - a['complete_ns'] for a, b in zip(off, on)]
            total = Counter()
            for r in on:
                total.update(attributed(r))
            item = dict(transport=path, policy=policy, pairs=len(off),
                        complete_off_p95_ns=p95([r['complete_ns'] for r in off]),
                        complete_on_p95_ns=p95([r['complete_ns'] for r in on]),
                        tail_off_p95_ns=p95([observer_tail(r) for r in off]),
                        tail_on_p95_ns=p95([observer_tail(r) for r in on]),
                        paired_probe_delta_ns=statistics.median(observer_delta),
                        probe_slower_pairs=sum(d > 0 for d in observer_delta),
                        observed_gap_p95_ns=p95([d for r in off for d in r['observer_gaps_ns'][:-1]]))
            result.append(dict(item, **{k: total[k] for k in (*STAGES, *STATES, 'native_tail_ns')}))
    return result


def token_rows(data):
    for row in data['rows']:
        steps = list(native_steps(row)) if row['trace'] else [{} for _ in row['output_ids']]
        for i, (token, step) in enumerate(zip(row['output_ids'], steps)):
            yield dict(case=row['case'], transport=row['transport'], policy=row['policy'], trace=row['trace'],
                       token_index=i+1, token_id=token, observer_gap_ns=row['observer_gaps_ns'][i-1] if i else '',
                       **step)


def task_rows(data):
    for row in data['rows']:
        item = {k:row[k] for k in ('case', 'transport', 'policy', 'trace', 'complete_ns', 'source_done_ns', 'handoff_ns')}
        item.update(observer_tail_ns=observer_tail(row), observer_finish_ns=row['observer_gaps_ns'][-1])
        if row['trace']:
            totals = attributed(row)
            item.update({k:totals[k] for k in (*STAGES, *STATES, 'native_tail_ns', 'process_cpu_ns')})
            item['finish_ns'] = row['token_profile']['finish_ns']
        yield item
