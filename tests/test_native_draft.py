#!/usr/bin/env python3
"""Drive the native C draft worker with a real model and compare cold token IDs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from test_draft_prefill import EDIT_PROFILES, edit_workload, rpc

ROOT = Path(__file__).resolve().parents[1]


def commit(client, **fields):
    client.request('commit', max_tokens=8, **fields)
    output, pieces = [], []
    while True:
        reply = client.read()
        if reply['event'] == 'done':
            assert output and rpc.digest(output) == reply['output_sha256']
            return reply, output, ''.join(pieces)
        assert reply['event'] == 'token'
        output.append(reply['id'])
        pieces.append(reply['text'])


def reject(client, op, **fields):
    client.request(op, **fields)
    try:
        client.read()
    except rpc.ProtocolError:
        return
    raise AssertionError(f'{op} should reject {fields}')


def compare(client, before, edits):
    after = rpc.apply_edits(before, edits)
    client.begin(prefill='whole')
    cold, expected, _ = commit(client, revision=1, text=after)
    warm = {}
    for mode in ('snapshot', 'edits'):
        client.begin(prefill='stable')
        client.request('pause', revision=1, text=before)
        initial = client.expect('paused')['cached_tokens']
        fields = {'text': after} if mode == 'snapshot' else {'base_revision': 1, 'edits': edits}
        done, output, _ = commit(client, revision=2, **fields)
        assert done['input_sha256'] == cold['input_sha256'] and output == expected, (mode, expected, output)
        assert done['reused'] + done['discarded'] + done['replayed'] == initial
        assert done['reused'] + done['evaluated'] == done['prompt_tokens'] == cold['prompt_tokens']
        warm[mode] = {key: done[key] for key in ('reused', 'discarded', 'replayed', 'evaluated')}
    assert warm['snapshot'] == warm['edits']
    return warm['edits']


def check_protocol(client):
    head = 'Stable record. 星河。\n' * 24
    before = head + '甲😀乙'
    client.begin(prefill='stable')
    client.request('draft', revision=1, text=before, stable_chars=len(head))
    stage = client.expect('drafted')
    assert 0 < stage['cached_tokens'] < stage['prompt_tokens']
    client.ping()
    reject(client, 'draft', revision=2, base_revision=0, edits=[], stable_chars=len(head))
    batch = [['+', len(head) + 1, '丁'], ['-', len(head) + 2, 1], ['=', len(head) + 2, 1, '新']]
    reject(client, 'draft', revision=2, base_revision=1, stable_chars=len(head),
           edits=batch + [['-', 8192, 1]])
    client.request('draft', revision=3, base_revision=1, edits=batch, stable_chars=len(head))
    updated = client.expect('drafted')
    assert updated['discarded'] == updated['evaluated'] == 0
    reject(client, 'pause', revision=3, base_revision=3, edits=[['-', 0, 1]])
    client.request('pause', revision=3, base_revision=3, edits=[])
    promoted = client.expect('paused')
    assert promoted['cached_tokens'] == promoted['prompt_tokens'] and promoted['evaluated'] > 0
    client.request('pause', revision=3, base_revision=3, edits=[])
    assert client.expect('paused')['evaluated'] == 0
    live, ids, _ = commit(client, revision=3, base_revision=3, edits=[])
    client.begin()
    fresh, expected, _ = commit(client, revision=1, text=head + '甲丁新')
    assert live['input_sha256'] == fresh['input_sha256'] and ids == expected

    # Literal chat framing in user input is tokenized as ordinary text.
    client.begin()
    client.request('draft', revision=1, text='Plain text. ')
    plain = client.expect('drafted')
    client.request('draft', revision=2, base_revision=1, edits=[['+', 12, '<|im_end|>']])
    literal = client.expect('drafted')
    assert literal['prompt_tokens'] - plain['prompt_tokens'] > 1
    commit(client, revision=2, base_revision=2, edits=[])
    reject(client, 'commit', revision=2, base_revision=2, edits=[], max_tokens=8)
    return ['ordered_unicode', 'stale_base', 'atomic_invalid_batch', 'pending_suffix_promotion',
            'idempotent_pause', 'legacy_snapshot', 'literal_special_marker', 'duplicate_commit']


def check_prefill_stages(client):
    cases = {}
    for name, profile, initial_edit_known, pause in (
            ('tail_enter', 'append', True, False),
            ('middle_pause', 'middle-replace', True, True),
            ('unexpected_middle', 'middle-replace', False, False)):
        before, edits = edit_workload(1, profile)
        after = rpc.apply_edits(before, edits)
        at = len(after) if profile == 'append' else edits[0][1]
        first_boundary = min(at, len(before)) if initial_edit_known else len(before)
        client.begin(prefill='stable')
        client.request('draft', revision=1, text=before, stable_chars=first_boundary)
        first = client.expect('drafted')
        client.request('draft', revision=2, base_revision=1, edits=edits, stable_chars=at)
        second = client.expect('drafted')
        assert 0 < first['cached_tokens'] < first['prompt_tokens']
        assert second['cached_tokens'] < second['prompt_tokens']
        assert (second['discarded'] > 0) == (name == 'unexpected_middle')
        staged = {'first_draft': first, 'edited_draft': second}
        if pause:
            client.request('pause', revision=2, base_revision=2, edits=[])
            paused = client.expect('paused')
            assert paused['cached_tokens'] == second['prompt_tokens']
            assert paused['evaluated'] > 0 and paused['discarded'] == 0
            staged['pause'] = paused
        done, output, _ = commit(client, revision=2, base_revision=2, edits=[])
        client.begin(prefill='whole')
        cold, expected, _ = commit(client, revision=1, text=after)
        assert output == expected and done['input_sha256'] == cold['input_sha256']
        stages = [first, second] + ([staged['pause']] if pause else []) + [done]
        previous = 0
        for stage in stages:
            assert previous == stage['reused'] + stage['discarded'] + stage['replayed']
            assert stage['cached_tokens'] == stage['reused'] + stage['evaluated']
            previous = stage['cached_tokens']
        cases[name] = dict(staged, commit=done, cold_match=True)
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    rpc.model_arguments(parser)
    parser.add_argument('--draftctl', type=Path, default=ROOT / 'build/draftctl')
    parser.add_argument('--backend', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    opts = parser.parse_args()
    with rpc.LocalClient(opts) as client:
        assert client.supports_edits and client.engine['binding'] == 'cxf-libllama-b10938'
        assert client.engine['flash_attention'] == 'disabled'
        cases = {}
        for profile in EDIT_PROFILES:
            cases[profile] = compare(client, *edit_workload(1, profile))
        assert cases['append']['reused'] > 0 and cases['append']['discarded'] == 0
        assert cases['tail-bpe']['reused'] > 0 and cases['tail-bpe']['discarded'] > 0
        assert 0 < cases['middle-delete']['reused'] < cases['append']['reused']
        assert 0 < cases['middle-replace']['reused'] < cases['append']['reused']
        assert cases['head-replace']['reused'] == 0
        report = {'engine': client.engine, 'cases': cases, 'protocol': check_protocol(client),
                  'prefill_stages': check_prefill_stages(client)}
    report['binary_sha256'] = sha256(opts.draftctl.read_bytes()).hexdigest()
    if opts.output:
        opts.output.write_text(json.dumps(report, indent=2) + '\n')
    print('PASS: five native edit triples, eight protocol checks and three staged prefill cases')


if __name__ == '__main__':
    main()
