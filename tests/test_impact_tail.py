"""Test historical attribution and slot/clock/KV accounting against native replay evidence."""
import json
import unittest
from bench_impact_tail import BASE, ROOT, digest
from impact_tail_report import MODES, PASSES, overlap_ms, per_sample, profile, summaries


class ImpactTail(unittest.TestCase):
    def test_overlap_is_only_simultaneous_time(self):
        self.assertEqual(overlap_ms(1,8,8,11),0)
        self.assertEqual(overlap_ms(1,8,0,3),2e-6)
        self.assertEqual(overlap_ms(1,8,2,6),4e-6)

    def test_paired_native_and_source(self):
        data=json.loads((ROOT/'docs/evidence/impact-tail-20261130.json').read_bytes())
        self.assertEqual(digest(BASE),data['e123_sha256'])
        parent=json.loads(BASE.read_bytes())
        source={r['sample_id']:r for r in parent['rows'] if r['width']==2 and r['windows_tokens']==147}
        rows={r['sample_id']:r for r in data['rows']}
        self.assertEqual(set(rows),set(source))
        for rec in per_sample(data):
            self.assertAlmostEqual(sum(rec[k] for k in ('terminal_ms','to_first_ms','after_first_ms')),rec['task_ms'])
        for p in PASSES:
            for m in MODES:
                waves=[w for w in data['waves'] if (w['mode'],w['run'])==(m,p)]
                self.assertEqual(sorted(i for w in waves for i in w['samples']),sorted(source))
                for w in waves:
                    self.assertEqual(len(w['samples']),2)
                    if p=='probe':
                        holds=sorted((ev['lock_acquired_ns'],ev['hold_observed_ns'])
                                     for ident in w['samples'] for ev in rows[ident][p][m]['work'])
                        self.assertTrue(all(a[1]<=b[0] for a,b in zip(holds,holds[1:])))
                    for ident,other in (w['samples'],w['samples'][::-1]):
                        x=rows[ident][p][m]
                        self.assertEqual(x['input_sha256'],source[ident]['input_sha256'])
                        self.assertEqual(x['ids'],source[ident][m]['ids'])
                        self.assertTrue(x['correct'])
                        if p=='e123':
                            self.assertEqual(x['task_ms'],source[ident][m]['task_ms'])
                            continue
                        self.assertEqual(x['token_ns'],sorted(x['token_ns']))
                        self.assertEqual(len(x['ids']),len(x['token_ns']))
                        self.assertEqual(x['extra_evaluations'],sum(v['evaluated'] for v in x['work'])-x['work'][-1]['prompt_tokens'])
                        if p=='probe':
                            self.assertEqual(x['profile'],profile(x,rows[other][p][m]))
                            self.assertEqual(x['work'][-1]['tail_decode_calls'],len(x['ids'])-1)
        original=[g for g in summaries(data) if g['run']=='e123']
        self.assertEqual([r['p95_id'] for r in original],['w2-p1-11']*2)
        self.assertAlmostEqual(original[1]['task_p95_ms']-original[0]['task_p95_ms'],135.3,places=1)


if __name__=='__main__':
    unittest.main()
