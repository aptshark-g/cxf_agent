"""E123 replay isolation, exact source timeline and per-wave throughput accounting."""
from contextlib import contextmanager
from hashlib import sha256
import io
import json
import unittest

from bench_impact_bands import ROOT, FOOTER, MODES, ReplayInput, question
from impact_band_report import aggregate, token_band
from impact_pair_report import totals


class ImpactBands(unittest.TestCase):
    def test_buffered_body_is_atomic_with_stop(self):
        class FakeEngine:
            def __init__(self):
                self.stdin = io.BytesIO()
                self.events = iter([{'event':'token','text':'ok'},{'event':'done'},{'event':'idle'}])

            @contextmanager
            def slot(self):
                yield (self, lambda deadline: (0,next(self.events))), lambda: None

        for mode in MODES:
            engine = FakeEngine()
            def parts():
                yield 'new'
                self.assertEqual(b'new' in engine.stdin.getvalue(),mode!='known')
                yield ' body'
            ReplayInput(engine,mode,'known prefix').review_local(parts(),None)
            wire = engine.stdin.getvalue()
            frames = [json.loads(line[6:])['choices'][0] for line in wire.splitlines()
                      if line.startswith(b'data: {')]
            self.assertEqual(''.join(f['delta']['content'] for f in frames),'known prefixnew body'+FOOTER)
            if mode=='known':
                self.assertEqual([f['delta']['content'] for f in frames],['known prefix','new body'+FOOTER])
            self.assertEqual([f['finish_reason'] for f in frames],[None]*(len(frames)-1)+['stop'])
            self.assertTrue(wire.endswith(b'data: [DONE]\n\n'))

    def test_usage_and_frozen_evidence(self):
        self.assertEqual([token_band(n) for n in (1,110,111,240,241)],['1–110','1–110','111–240','111–240','241+'])
        self.assertTrue(question('Original format\nReceipt and patch',75).endswith('\nReceipt and patch'))
        with self.assertRaises(ValueError):
            token_band(0)

    def test_measured_triples(self):
        data = json.loads((ROOT/'docs/evidence/impact-bands-20261130.json').read_bytes())
        prev = ROOT/'docs/evidence/impact-pairs-20261129.json'
        self.assertEqual(data['e122_sha256'],sha256(prev.read_bytes()).hexdigest())
        self.assertEqual((data['windows_calls'],data['cloud_calls'],data['tool_runs']),(120,0,0))
        for text_id,grade in data['grades'].items():
            self.assertEqual(text_id,sha256(grade['answer'].encode()).hexdigest())
            self.assertIs(type(grade['correct']),bool)
        for r in data['rows']:
            parts = data['frame_text'][r['frame_shape']]
            self.assertEqual(len(parts),len(r['arrivals_ns']))
            self.assertEqual(r['arrivals_ns'],sorted(r['arrivals_ns']))
            self.assertLessEqual(r['arrivals_ns'][-1],r['done_ns'])
            self.assertEqual(sha256(''.join(parts).encode()).hexdigest(),r['source_sha256'])
            for mode in MODES:
                x = r[mode]
                self.assertEqual(x['input_sha256'],r['input_sha256'])
                self.assertEqual(x['early'],totals(x,r['cuts']))
                if mode=='known':
                    self.assertTrue(all(d['end']<=r['cuts'][2] for d in x['drafts']))
                if mode=='wait-all':
                    self.assertEqual(x['drafts'],[])
                self.assertGreaterEqual(x['first_ms']*1e6,x['seen_done_ns'])
            self.assertEqual(r['wait-all']['ids'],r['known']['ids'])
            self.assertEqual(r['wait-all']['ids'],r['stream']['ids'])
        summary = aggregate(data)
        self.assertEqual(len(summary),18)
        self.assertTrue(all(g['count']==20 for g in summary))
        # Verify the elapsed-time denominator for concurrent (two-member) waves independently.
        pairs = [w for w in data['waves'] if w['mode']=='known' and len(w['samples'])==2]
        durations = sum(w['span_ns'] for w in pairs)
        dual = [g for g in summary if g['mode']=='known' and g['width']==2]
        self.assertAlmostEqual(sum(g['correct']/g['correct_min'] for g in dual),durations/60e9)
        # A wrong upstream diagnosis stays in the latency and accuracy denominators.
        data['grades'][data['rows'][0]['source_sha256']]['correct'] = False
        changed = aggregate(data)
        self.assertEqual([g['task_ms'] for g in changed],[g['task_ms'] for g in summary])
        self.assertTrue(any(a['correct_min']<b['correct_min'] for a,b in zip(changed,summary)))


if __name__=='__main__':
    unittest.main()
