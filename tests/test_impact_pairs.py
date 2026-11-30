"""Check clock-boundary attribution, BPE boundary changes and all E122 replay identities."""
from hashlib import sha256
import json
from pathlib import Path
import unittest

from bench_impact_pairs import BASE, ROOT
from impact_pair_report import common,divide,summarize,totals


class PairAccounting(unittest.TestCase):
    def test_boundary_merge_and_terminal(self):
        self.assertEqual(common([1,2,3],[1,2,4,5]),2)
        cuts=[1,4,7,10]
        self.assertEqual(divide(2,9,cuts),dict(log=2,other_known=3,windows=2,footer=0))
        row=dict(seen_done_ns=100,drafts=[dict(at_ns=90,begin=0,end=6,evaluated=6),
                                          dict(at_ns=99,begin=6,end=9,evaluated=3),
                                          dict(at_ns=100,begin=9,end=11,evaluated=2)])
        self.assertEqual(totals(row,cuts),dict(log=3,other_known=4,windows=2,footer=0))
        with self.assertRaises(ValueError):
            divide(0,5,[2,4,3,7])

    def test_measured_pairs(self):
        data=json.loads((ROOT/'docs/evidence/impact-pairs-20261129.json').read_bytes())
        self.assertEqual(data['e121_sha256'],sha256(BASE.read_bytes()).hexdigest())
        self.assertEqual((data['windows_calls'],data['cloud_calls'],data['tool_runs']),(40,0,0))
        for r in data['rows']:
            sha=lambda s:sha256(s.encode()).hexdigest()
            self.assertEqual(r['windows_sha'],sha(''.join(s for _,s in r['frames'])))
            offsets=[ns for ns,_ in r['frames']]
            self.assertEqual(offsets,sorted(offsets))
            self.assertLessEqual(offsets[-1],r['done_ns'])
            for mode in ('adaptive','wait_all'):
                x=r[mode]
                self.assertEqual(x['answer_sha'],sha(data['grades'][x['answer_sha']]['answer']))
                self.assertEqual(sum(x['reuse_parts'].values()),x['reused'])
                self.assertGreaterEqual(x['first_ms']*1e6,x['seen_done_ns'])
            self.assertEqual(r['adaptive']['input_sha256'],r['wait_all']['input_sha256'])
        groups=summarize(data)
        self.assertEqual([g['n'] for g in groups],[20]*4)
        self.assertEqual([g['token_matches'] for g in groups],[20]*4)


if __name__=='__main__':
    unittest.main()
