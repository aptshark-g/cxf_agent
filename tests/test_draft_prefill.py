#!/usr/bin/env python3
"""Run protocol regression or a paired live benchmark against a LAN draft worker."""
import argparse
from collections import defaultdict
from hashlib import sha256
from itertools import permutations
import json
import math
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import time
import unittest

from test_linux_worker import certificates

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import draft_prefill as rpc

MODES = tuple(permutations(('cold', 'draft', 'stable')))


class FakeEngine:
    def __init__(self):
        self.operations = []
        self.tokenized = []

    def reset(self):
        self.operations.append(('reset',))
        self.ids = []

    def tokenize(self, text):
        # A boundary-sensitive fake tokenizer exercises changes before the final character.
        self.tokenized.append(text)
        chars = text.encode()
        ids = [int.from_bytes(chars[i:i + 2], 'big') + 2 for i in range(0, len(chars), 2)]
        return [0] + ids

    def finish_prompt(self, draft_ids):
        return draft_ids + [1]

    def prefill(self, prefix, suffix):
        self.operations.append(('prefill', prefix, suffix))
        self.ids = self.ids[:prefix] + suffix
        return len(suffix)

    def generate(self, limit):
        self.operations.append(('generate', limit))
        yield sum(self.ids), 'ok'

    def info(self):
        return {'binding': 'fixture'}


class DraftTests(unittest.TestCase):
    def test_indexed_edits_and_atomic_rejection(self):
        engine = FakeEngine()
        session = rpc.Session(engine)

        def handle(op, **fields):
            return list(session.handle(dict(op=op, **fields)))

        handle('begin', prefill='stable')
        head = 'ab' * 100
        head_len = len(head)
        handle('draft', revision=1, text=head + '甲😀乙丙', stable_chars=head_len)
        before = list(engine.operations)
        for batch in ([['+', head_len, '新增'], ['-', 8192, 1]],
                      [['=', head_len, 1, '\ud800']], [['-', True, 1]], [['-', 0, 0]],
                      [['+', 0, '']]*33, [['+', 0, 'é'*4096]]):
            with self.assertRaises(rpc.ProtocolError):
                handle('draft', revision=2, base_revision=1, edits=batch, stable_chars=head_len)
        with self.assertRaises(rpc.ProtocolError):
            handle('draft', revision=2, base_revision=0, edits=[], stable_chars=head_len)
        self.assertEqual(before, engine.operations)
        self.assertEqual((session.revision, session.text), (1, head + '甲😀乙丙'))

        edited = head + '甲丁新丙'
        row, = handle('draft', revision=3, base_revision=1, stable_chars=head_len,
                      edits=[['+', head_len + 1, '丁'], ['-', head_len + 2, 1], ['=', head_len + 2, 1, '新']])
        self.assertEqual(session.text, edited)
        self.assertEqual((row['discarded'], row['evaluated']), (0, 0))
        tokenized = list(engine.tokenized)
        handle('pause', revision=3, base_revision=3, edits=[])
        changed, done = handle('commit', revision=3, base_revision=3, edits=[], max_tokens=4)
        self.assertEqual(engine.tokenized, tokenized)
        handle('begin', prefill='whole')
        cold, cold_done = handle('commit', revision=1, text=edited, max_tokens=4)
        self.assertEqual((changed, done['input_sha256']), (cold, cold_done['input_sha256']))

    def test_editor_delta_uses_acknowledged_revision(self):
        before = 'a' * 250 + '甲😀乙丙'
        self.assertEqual(rpc.edits_between(before, before + '尾'), [['+', len(before), '尾']])
        self.assertEqual(rpc.edits_between(before, before[:-1]), [['-', len(before) - 1, 1]])
        after = before.replace('😀', '新')
        fields = rpc.update_fields({'text': after, 'revision': 9, 'stable_chars': 250}, 3, before)
        self.assertEqual(fields, dict(base_revision=3, revision=9, stable_chars=250,
                                      edits=[['=', 251, 1, '新']]))
        self.assertEqual(rpc.apply_edits(before, fields['edits']), after)
        same = rpc.update_fields({'text': after, 'revision': 9}, 9, after)
        self.assertEqual(same, dict(base_revision=9, revision=9, edits=[]))
        initial = {'text': before, 'revision': 1}
        self.assertEqual(rpc.update_fields(initial, 0, ''), initial)

    def test_stable_prefix_pause_and_commit(self):
        engine = FakeEngine()
        session = rpc.Session(engine)

        def handle(op, **fields):
            return list(session.handle(dict(op=op, **fields)))

        head = 'ab' * 99
        handle('begin', prefill='stable')
        first, = handle('draft', revision=1, text=head + '旧稿' * 10, stable_chars=len(head))
        second, = handle('draft', revision=2, text=head + '改稿' * 10, stable_chars=len(head))
        self.assertEqual(first['cached_tokens'], rpc.PREFILL_QUANTUM)
        self.assertEqual((second['discarded'], second['evaluated']), (0, 0))
        self.assertLess(second['cached_tokens'], second['prompt_tokens'])
        before = list(engine.operations)
        for fields in ({'revision': 1, 'text': head}, {'revision': 2, 'text': head + '冲突'}):
            with self.assertRaises(rpc.ProtocolError):
                handle('pause', **fields)
        for boundary in (-1, True, len(head) + 1):
            with self.assertRaises(rpc.ProtocolError):
                handle('draft', revision=3, text=head, stable_chars=boundary)
        handle('ping')
        self.assertEqual(before, engine.operations)
        paused, = handle('pause', revision=2, text=head + '改稿' * 10)
        self.assertEqual(paused['cached_tokens'], second['prompt_tokens'])
        duplicate, = handle('pause', revision=2, text=head + '改稿' * 10)
        self.assertEqual(duplicate['evaluated'], 0)
        revised = head + '改稿' * 9 + '新版'
        third, = handle('draft', revision=3, text=revised, stable_chars=len(head))
        self.assertGreater(third['reused'], first['cached_tokens'])
        self.assertGreater(third['discarded'], 0)
        self.assertEqual(third['evaluated'], 0)
        self.assertFalse(any(row[0] == 'generate' for row in engine.operations))
        warm_token, warm = handle('commit', revision=3, text=revised, max_tokens=4)
        handle('begin', prefill='whole')
        cold_token, cold = handle('commit', revision=1, text=revised, max_tokens=4)
        self.assertEqual((warm_token, warm['input_sha256']), (cold_token, cold['input_sha256']))
        self.assertGreater(warm['replayed'], 0)
        self.assertEqual(cold['replayed'], 0)

    def test_input_timers_keep_earliest_edit(self):
        schedule = rpc.DraftSchedule()
        schedule.change('abcdefgh', 0, 8, 0)
        self.assertIsNone(schedule.ready(.119))
        self.assertEqual(schedule.ready(.120)[1]['stable_chars'], 8)
        schedule.change('aXcdefgh', 1, 2, .20)
        schedule.change('aXcdefghY', 8, 9, .40)
        draft, fields = schedule.ready(.53)
        self.assertEqual((draft, fields['revision'], fields['stable_chars']), ('draft', 3, 1))
        self.assertIsNone(schedule.ready(1.04))
        self.assertEqual(schedule.ready(1.06), ('pause', {'revision': 3, 'text': 'aXcdefghY'}))
        schedule.change('aXcdefghYZ', 9, 10, 1.1)
        self.assertEqual(schedule.ready(1.24)[1]['stable_chars'], 10)
        self.assertEqual(schedule.commit()[0], 'commit')
        self.assertIsNone(schedule.ready(2))

    def test_versioning_and_token_boundary(self):
        engine = FakeEngine()
        session = rpc.Session(engine)
        handle = lambda op, **fields: list(session.handle(dict(op=op, **fields)))
        handle('begin')
        first, = handle('draft', revision=1, text='abé')
        second, = handle('draft', revision=3, text='abœz')
        self.assertEqual((first['evaluated'], second['reused'], second['discarded'],
                          second['evaluated']), (3, 2, 1, 2))
        before = list(engine.operations)
        self.assertEqual(handle('ping'), [{'event': 'pong'}])
        for op, revision, text in [('draft', 2, 'a'), ('draft', 3, 'abœz'),
                                   ('commit', 3, 'abé'), ('draft', True, 'abœz'),
                                   ('draft', 4, '\ud800'), ('draft', 4, 'a' * 8193)]:
            with self.assertRaises(rpc.ProtocolError):
                fields = {'max_tokens': 4} if op == 'commit' else {}
                handle(op, revision=revision, text=text, **fields)
        self.assertEqual(before, engine.operations)
        token, done = handle('commit', revision=3, text='abœz', max_tokens=4)
        self.assertEqual(token['event'], 'token')
        self.assertEqual(done['evaluated'], 1)
        with self.assertRaises(rpc.ProtocolError):
            handle('commit', revision=3, text='abœz', max_tokens=4)
        self.assertEqual([op[0] for op in engine.operations].count('generate'), 1)
        handle('begin')
        cold_token, cold = handle('commit', revision=1, text='abœz', max_tokens=4)
        self.assertEqual(token, cold_token)
        self.assertEqual(done['input_sha256'], cold['input_sha256'])

    def test_login_and_reconnect(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            fingerprint = certificates(base)
            with subprocess.Popen(
                [sys.executable, __file__, 'fixture', str(base), fingerprint],
                stdout=subprocess.PIPE, text=True,
            ) as worker:
                try:
                    ready = worker.stdout.readline().split()
                    self.assertEqual(ready[:3], ['draft', 'worker', 'ready'])
                    settings = SimpleNamespace(
                        host='127.0.0.1', port=int(ready[3]), server_name='worker.example.com',
                        ca=base / 'ca.pem', cert=base / 'other.pem', key=base / 'other.key')
                    with self.assertRaises((OSError, EOFError)):
                        with rpc.Client(settings):
                            self.fail('same CA with an unlisted certificate must fail')
                    settings.cert, settings.key = base / 'controller.pem', base / 'controller.key'
                    settings.server_name = 'wrong.example.com'
                    with self.assertRaises(OSError):
                        with rpc.Client(settings):
                            self.fail('wrong server name must fail')
                    settings.server_name = 'worker.example.com'
                    with rpc.Client(settings) as client:
                        self.assertTrue(client.supports_edits)
                        client.begin()
                        client.request('draft', revision=1, text='abc')
                        self.assertEqual(client.expect('drafted')['reused'], 0)
                        client.request('draft', revision=2, base_revision=1, edits=[['+', 3, '!']])
                        client.expect('drafted')
                        client.ping()
                    with rpc.Client(settings) as client:
                        with self.assertRaises(rpc.ProtocolError):
                            client.request('commit', revision=1, text='abc', max_tokens=1)
                            client.read()
                        client.begin()
                        client.request('commit', revision=1, text='abc', max_tokens=1)
                        self.assertEqual(client.expect('token')['text'], 'ok')
                        self.assertEqual(client.expect('done')['reused'], 0)
                finally:
                    worker.terminate()
                    worker.wait(timeout=5)


def model_input(index, profile):
    prefix = (f'Record {index:02d}: the river runs north. 星河灿烂。\n' * 22)
    question = '\nAnswer in English: list the first six days of the week, in order.'
    if profile == 'late-edit':
        return [prefix + 'Marker: 雪', prefix + 'Marker: 雪山',
                prefix + 'Marker: 雪景' + question]
    split = len(prefix) // 2
    return [prefix[:split] + 'Early marker\n' + prefix[split:],
            prefix[:split] + 'Revised marker 星\n' + prefix[split:],
            prefix[:split] + 'Revised marker 星\n' + prefix[split:] + question]


def run_arm(client, texts, offsets_ms, mode, profile):
    client.ping()
    client.begin(prefill='stable' if mode == 'stable' else 'whole')
    start = time.monotonic_ns()
    for i, offset in enumerate(offsets_ms):
        wait = (start + offset * 1_000_000 - time.monotonic_ns()) / 1e9
        if wait > 0:
            time.sleep(wait)
        if mode != 'cold' and i < len(offsets_ms) - 1:
            text = texts[i]
            fields = {}
            if mode == 'stable':
                boundary = len(text) if profile == 'late-edit' else text.index(
                    'Early marker\n' if i == 0 else 'Revised marker 星\n')
                fields['stable_chars'] = boundary
            client.request('draft', revision=i + 1, text=text, **fields)
    submitted = time.monotonic_ns()
    client.request('commit', revision=3, text=texts[-1], max_tokens=8)

    drafts, output = [], []
    first_ns = None
    while True:
        reply = client.read()
        event = reply['event']
        if event == 'drafted' and first_ns is None:
            drafts.append(reply)
        elif event == 'token':
            if first_ns is None:
                first_ns = time.monotonic_ns() - submitted
            output.append(reply['id'])
        elif event == 'done':
            assert first_ns is not None and rpc.digest(output) == reply['output_sha256']
            assert [draft['revision'] for draft in drafts] == ([] if mode == 'cold' else [1, 2])
            stages = drafts + [reply]
            assert all(r['reused'] + r['evaluated'] == r.get('cached_tokens', r['prompt_tokens'])
                       <= r['prompt_tokens'] for r in stages)
            return {'first_token_ns': first_ns, 'input_sha256': reply['input_sha256'],
                    'output_ids': output, 'commit': reply, 'drafts': drafts,
                    'discarded_tokens': sum(r['discarded'] for r in stages),
                    'evaluated_tokens': sum(r['evaluated'] for r in stages)}
        else:
            raise AssertionError(f'unexpected event {event}')


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        if not row['warmup']:
            groups[row['profile'], row['mode']].append(row)
    result = []
    for (profile, mode), group in sorted(groups.items()):
        sample = sorted(r['first_token_ns'] for r in group)
        result.append(dict(profile=profile, mode=mode, samples=len(sample),
                           first_p50_ns=statistics.median(sample),
                           first_p95_ns=sample[math.ceil(len(sample) * .95) - 1],
                           discarded_tokens=sum(r['discarded_tokens'] for r in group),
                           evaluated_tokens=sum(r['evaluated_tokens'] for r in group)))
    return result


def benchmark(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    rpc.client_arguments(parser)
    parser.add_argument('--pairs', type=int, default=24)
    parser.add_argument('--first-pair', type=int, default=1,
                        help='start new synthetic cases at this index after an interrupted run')
    parser.add_argument('--offset-ms', type=int, nargs=3, default=(0, 400, 800),
                        metavar=('FIRST_DRAFT', 'SECOND_DRAFT', 'ENTER'))
    parser.add_argument('--output', type=Path, required=True)
    opt = parser.parse_args(argv)
    if not 1 <= opt.first_pair <= 1000 or not 1 <= opt.pairs <= 100 or not 0 <= opt.offset_ms[0] < opt.offset_ms[1] < opt.offset_ms[2] <= 5000:
        parser.error('expected 1–100 pairs and increasing offsets of 0–5000 ms')
    rows = []
    with rpc.Client(opt) as client:
        evidence = dict(tls=client.tls_version, engine=client.engine, offsets_ms=opt.offset_ms,
                        prefill_quantum=rpc.PREFILL_QUANTUM,
                        pairs=opt.pairs, first_pair=opt.first_pair, rows=rows, source_sha256={str(path.relative_to(ROOT)):
                        sha256(path.read_bytes()).hexdigest() for path in
                        (Path(__file__).resolve(), ROOT / 'tools/draft_prefill.py')})
        for i in (0, *range(opt.first_pair, opt.first_pair + opt.pairs)):
            for profile in ('late-edit', 'middle-edit'):
                modes = MODES[(i - 1) % len(MODES)]
                # Match E74's original inputs, including its replacement for the interrupted mid-edit case.
                case_index = i + 1 if profile == 'middle-edit' and i >= 14 else i
                texts = model_input(case_index, profile)
                pair = []
                for mode in modes:
                    result = run_arm(client, texts, opt.offset_ms, mode, profile)
                    pair.append(dict(result, profile=profile, mode=mode, pair=i,
                                     case_index=case_index, warmup=i == 0))
                matches = all(pair[0][key] == row[key] for row in pair[1:]
                              for key in ('input_sha256', 'output_ids'))
                rows.extend(dict(r, matches=matches) for r in pair)
                evidence['summary'] = summarize(rows)
                opt.output.write_text(json.dumps(evidence, indent=2) + '\n')
                print(profile, i, 'matched' if matches else 'DIFFERENT TOKEN IDS', flush=True)
    if not all(row['matches'] for row in rows):
        sys.exit('pair token mismatch; evidence retained')


EDIT_PROFILES = ('append', 'tail-bpe', 'middle-delete', 'middle-replace', 'head-replace')
EDIT_ORDERS = tuple(permutations(('cold', 'snapshot', 'edits')))


def edit_workload(case, profile):
    line = f'Record {case:02d}: a local document is being edited. 星河灿烂。\n'
    text = line * 18
    request = '\nAnswer in English. List the first six days of the week.\n'
    if profile == 'append':
        before = text + request
        return before, [['+', len(before), 'Output list only.']]
    if profile == 'tail-bpe':
        before = text + request + 'Memo: worl'
        return before, [['+', len(before), 'd']]
    if profile == 'head-replace':
        return text + request, [['=', 0, 1, 'Z']]
    middle = len(line) * 9
    before = text[:middle] + '标记🔬：旧版\n' + text[middle:] + request
    if profile == 'middle-delete':
        return before, [['-', middle + 2, 1]]
    return before, [['=', middle + 4, 2, '新稿']]


def local_edit_arm(engine, before, edits, mode):
    session = rpc.Session(engine)
    list(session.handle({'op': 'begin', 'prefill': 'stable' if mode != 'cold' else 'whole'}))
    initial_tokens = 0
    if mode != 'cold':
        stage, = session.handle({'op': 'pause', 'text': before, 'revision': 1})
        initial_tokens = stage['cached_tokens']
    request = {'op': 'commit', 'max_tokens': 8, 'revision': 2}
    if mode == 'edits':
        request.update(base_revision=1, edits=edits)
    else:
        request['text'] = rpc.apply_edits(before, edits)
    wire_bytes = len(rpc.wire_frame(request))
    started = time.monotonic_ns()
    response = session.handle(request)
    first = next(response)
    first_ns = time.monotonic_ns() - started
    assert first['event'] == 'token'
    result = [first, *response]
    done = result.pop()
    assert all(item['event'] == 'token' for item in result) and done['event'] == 'done'
    output = [item['id'] for item in result]
    assert rpc.digest(output) == done['output_sha256']
    assert done['reused'] + done['discarded'] + done['replayed'] == initial_tokens
    return dict(mode=mode, first_token_ns=first_ns, input_sha256=done['input_sha256'],
                output_ids=output, commit=done, initial_tokens=initial_tokens, wire_bytes=wire_bytes)


def summarize_local_edits(rows):
    result = []
    for profile in EDIT_PROFILES:
        for mode in ('cold', 'snapshot', 'edits'):
            group = [r for r in rows if (r['profile'], r['mode']) == (profile, mode) and not r['warmup']]
            if not group:
                continue
            latency = sorted(r['first_token_ns'] for r in group)
            counts = {key: statistics.median(r['commit'][key] for r in group)
                      for key in ('reused', 'discarded', 'replayed', 'evaluated')}
            result.append(dict(profile=profile, mode=mode, samples=len(group),
                               first_p50_ns=statistics.median(latency),
                               first_p95_ns=latency[math.ceil(len(latency) * .95) - 1],
                               median_wire_bytes=statistics.median(r['wire_bytes'] for r in group), **counts))
    return result


def benchmark_local_edits(argv):
    parser = argparse.ArgumentParser(description='Compare local indexed edits with snapshot reuse and a cold commit.')
    rpc.model_arguments(parser)
    parser.add_argument('--pairs', type=int, default=24)
    parser.add_argument('--output', type=Path, required=True)
    opts = parser.parse_args(argv)
    if not 1 <= opts.pairs <= 100:
        parser.error('expected 1–100 pairs')
    engine = rpc.Engine(opts.model, opts.threads, opts.gpu_layers)
    rows = []
    paths = (Path(__file__).resolve(), ROOT / 'tools/draft_prefill.py')
    model_hash = sha256()
    with opts.model.open('rb') as model:
        for chunk in iter(lambda: model.read(1024 * 1024), b''):
            model_hash.update(chunk)
    evidence = dict(engine=engine.info(), machine=platform.machine(), system=platform.system(),
                    os_version=platform.mac_ver()[0] or platform.release(),
                    model_sha256=model_hash.hexdigest(),
                    source_sha256={str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest() for p in paths},
                    prefill_quantum=rpc.PREFILL_QUANTUM, rows=rows)
    for case in range(opts.pairs + 1):
        for profile in EDIT_PROFILES:
            before, edits = edit_workload(case, profile)
            trio = [local_edit_arm(engine, before, edits, mode)
                    for mode in EDIT_ORDERS[(case - 1) % len(EDIT_ORDERS)]]
            matches = all(row['input_sha256'] == trio[0]['input_sha256'] and row['output_ids'] == trio[0]['output_ids']
                          for row in trio)
            rows.extend(dict(row, profile=profile, case=case, warmup=case == 0, matches=matches) for row in trio)
        opts.output.write_text(json.dumps(dict(evidence, summary=summarize_local_edits(rows)), indent=2) + '\n')
        print(f'local round {case}/{opts.pairs}', flush=True)
    if not all(row['matches'] for row in rows):
        sys.exit('token mismatch; records retained')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'fixture':
        base = Path(sys.argv[2])
        rpc.serve(SimpleNamespace(ca=base / 'ca.pem', cert=base / 'server.pem', key=base / 'server.key',
                                 client_sha256=sys.argv[3], listen='127.0.0.1', port=0), FakeEngine())
    elif len(sys.argv) > 1 and sys.argv[1] == 'bench':
        benchmark(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == 'local-edits':
        benchmark_local_edits(sys.argv[2:])
    else:
        unittest.main()
