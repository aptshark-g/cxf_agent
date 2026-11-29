"""Check the E82 design and replay thread-count comparisons from raw tasks."""
from collections import Counter, defaultdict
from itertools import permutations, product
from statistics import median

from analyze_pipeline_tokens import FIELDS, PATHS, POLICIES, STAGES, attributed, native_steps, observer_tail, p95

THREADS = (1, 2, 4)
IDENTITY = ('source_input_sha256', 'source_ids_sha256', 'content_sha256', 'input_sha256', 'output_ids')


def verify(data, reference):
    assert data['model_sha256'] == reference['model_sha256']
    assert data['binary_sha256'] == reference['binary_sha256']
    assert data['token_fields'] == list(FIELDS) and data['pairs'] == 12
    identity = reference['rows'][0]
    assert all(all(r[k] == identity[k] for k in IDENTITY) for r in reference['rows'])
    blocks = defaultdict(list)
    for r in data['rows']:
        assert r['a_engine'] == reference['a_engine']
        assert r['b_engine'] == dict(reference['b_engine'], threads=r['threads'])
        assert r['matched'] == all(r[key] == identity[key] for key in IDENTITY)
        assert 0 < r['source_done_ns'] <= r['complete_ns'] and r['handoff_ns'] >= 0
        assert observer_tail(r) == r['complete_ns'] - r['source_done_ns'] - r['handoff_ns']
        assert len(r['observer_gaps_ns']) == len(r['output_ids']) and min(r['observer_gaps_ns']) >= 0
        assert 0 <= r['reused'] <= r['prompt_tokens'] and r['wasted'] >= 0
        if r['matched']:
            assert len(r['output_ids']) == 32 and r['prompt_tokens'] == 556
        if r['trace']:
            profile = r['token_profile']
            assert profile['finish_ns'] >= 0 and len(profile['tokens']) == len(r['output_ids'])
            for i, (values, step) in enumerate(zip(profile['tokens'], native_steps(r))):
                assert len(values) == len(FIELDS) and min(values) >= 0
                assert step['other_ns'] >= 0 and sum(step[k] for k in STAGES) == step['wall_ns']
                assert (step['decode_ns'] > 0) == (i > 0)
        else:
            assert not r['token_profile']
        blocks[r['case'], r['transport'], r['policy']].append((r['threads'], r['trace']))
    assert set(blocks) == set(product(range(13), PATHS, POLICIES))
    for arm in blocks.values():
        assert len(arm) == 6 and set(arm) == set(product(THREADS, (False, True)))
        assert all(arm[i][0] == arm[i+1][0] for i in (0, 2, 4))
    for path, policy in product(PATHS, POLICIES):
        formal = [blocks[i,path,policy] for i in range(1,13)]
        assert Counter(tuple(n for n, _ in arm[::2]) for arm in formal) == {
            p:2 for p in permutations(THREADS)}
        assert Counter(n for arm in formal for n, first_trace in arm[::2] if first_trace) == {
            n:6 for n in THREADS}
    return len(data['rows'])


def task_stats(row):
    task = {k:row[k] for k in ('case', 'transport', 'policy', 'threads', 'trace', 'matched',
                               'source_done_ns', 'handoff_ns', 'complete_ns', 'reused', 'wasted')}
    task['observer_tail_ns'] = observer_tail(row)
    task['max_observer_token_gap_ns'] = max(row['observer_gaps_ns'][:-1], default=0)
    if row['trace']:
        totals = attributed(row)
        task.update({k:totals[k] for k in (*STAGES, 'native_tail_ns', 'decode_ns', 'process_cpu_ns')})
        task['intertoken_wall_ns'] = totals['wall_ns']
        steps = list(native_steps(row))[1:]
        if steps:
            i, worst = max(enumerate(steps, 2), key=lambda pair:pair[1]['decode_ns'])
            task.update(peak_token=i, peak_decode_ns=worst['decode_ns'],
                        peak_decode_owner_ns=worst['decode_owner_ns'],
                        peak_decode_offcpu_ns=worst['decode_offcpu_ns'])
        else:
            task.update(peak_token=None, peak_decode_ns=0, peak_decode_owner_ns=0, peak_decode_offcpu_ns=0)
    return task


def groups(data):
    cells = defaultdict(dict)
    decode_tokens = defaultdict(list)
    for row in data['rows']:
        if row['case']:
            cells[row['transport'],row['policy'],row['threads'],row['trace']][row['case']] = task_stats(row)
            if row['trace']:
                decode_tokens[row['transport'],row['policy'],row['threads']].extend(
                    s['decode_ns'] for s in list(native_steps(row))[1:])
    output = []
    for path, policy, threads in product(PATHS, POLICIES, THREADS):
        off = cells[path,policy,threads,False]
        on = cells[path,policy,threads,True]
        base = cells[path,policy,4,False]
        assert off and off.keys() == on.keys() == base.keys()
        delta = [off[i]['complete_ns'] - base[i]['complete_ns'] for i in off]
        probe = [on[i]['complete_ns'] - off[i]['complete_ns'] for i in off]
        result = dict(transport=path, policy=policy, threads=threads, pairs=len(off),
                      matched_tasks=sum(r['matched'] for r in (*off.values(), *on.values())),
                      paired_minus_4_median_ns=median(delta), faster_than_4=sum(d < 0 for d in delta),
                      probe_minus_off_median_ns=median(probe))
        tokens = decode_tokens[path,policy,threads]
        result['traced_decode_tokens'] = len(tokens)
        result['token_decode_p95_ns'] = p95(tokens) if tokens else 0
        for name, cell, field in [('complete_off',off,'complete_ns'), ('source_off',off,'source_done_ns'),
                                  ('handoff_off',off,'handoff_ns'), ('observer_tail_off',off,'observer_tail_ns'),
                                  ('max_gap_off',off,'max_observer_token_gap_ns'), ('complete_on',on,'complete_ns'),
                                  ('native_tail_on',on,'native_tail_ns'), ('decode_sum_on',on,'decode_ns'),
                                  ('peak_decode_on',on,'peak_decode_ns')]:
            values = [r[field] for r in cell.values()]
            result[name+'_p95_ns'] = p95(values)
            result[name+'_p50_ns'] = median(values)
        result['reused_off_p50_tokens'] = median(r['reused'] for r in off.values())
        result['wasted_off_p50_tokens'] = median(r['wasted'] for r in off.values())
        token_wall = sum(r['intertoken_wall_ns'] for r in on.values())
        result['process_cpu_per_wall_on'] = (sum(r['process_cpu_ns'] for r in on.values())/token_wall
                                             if token_wall else None)
        worst = max(on.values(), key=lambda r:r['peak_decode_ns'])
        result.update(peak_case=worst['case'], peak_token=worst['peak_token'],
                      peak_owner_ns=worst['peak_decode_owner_ns'], peak_offcpu_ns=worst['peak_decode_offcpu_ns'])
        output.append(result)
    return output


def token_rows(data):
    for r in data['rows']:
        steps = list(native_steps(r)) if r['trace'] else [{} for _ in r['output_ids']]
        for i, (token, step) in enumerate(zip(r['output_ids'], steps)):
            yield dict(case=r['case'], transport=r['transport'], policy=r['policy'], threads=r['threads'],
                       trace=r['trace'], token_index=i+1, token_id=token,
                       observer_gap_ns=r['observer_gaps_ns'][i-1] if i else '', **step)


def peak_block(data):
    """Select by maximum individual decode, then keep all three contemporaneous arms."""
    traced = [r for r in data['rows'] if r['case'] and r['trace']]
    worst = max(traced, key=lambda r:task_stats(r)['peak_decode_ns'])
    same_block = [r for r in traced if (r['case'], r['transport'], r['policy']) ==
                  (worst['case'], worst['transport'], worst['policy'])]
    return sorted(same_block, key=lambda r:r['threads'])


if __name__ == '__main__':
    import argparse
    import csv
    import json
    from pathlib import Path
    import sys

    parser = argparse.ArgumentParser(description='Print E82 group statistics from a completed local run.')
    parser.add_argument('input', type=Path)
    args = parser.parse_args()
    data = json.loads(args.input.read_text())
    if len(data['rows']) != (data['pairs'] + 1) * 36:
        parser.error('the run is incomplete')
    summary = groups(data)
    writer = csv.DictWriter(sys.stdout, fieldnames=list(summary[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(summary)
