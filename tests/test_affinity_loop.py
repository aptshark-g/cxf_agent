from pathlib import Path
import tempfile
import unittest

from affinity_cases import cases
from archive_affinity_loop import analyze, blind_sheet, load_trials, parent_result, totals
from bench_affinity_loop import parsed, prepare, revised
from bench_shared_evidence import encoded


class AffinityTests(unittest.TestCase):
    def test_visibility_and_counterfactual(self):
        examples=cases()
        self.assertEqual(sum(not c['sealed']['parent'] for c in examples),5)
        a,b=examples[2],examples[8]
        self.assertEqual(a['public'],b['public'])
        self.assertNotEqual(a['sealed']['parent'],b['sealed']['parent'])
        for i,c in enumerate(examples):
            for r in range(2):
                first=prepare(c,r,'masked',i%2)
                self.assertNotIn(c['sealed']['reveal'],first[-1]['content'])
                for j,clue in enumerate(c['public']['clues']):
                    self.assertEqual(clue in first[-1]['content'],(j%2)==((i+r)%2))
                shared=prepare(c,r,'shared',i%2)
                self.assertTrue(all(t in shared[-1]['content'] for t in c['public']['clues']))
                final=revised(c,dict(messages=first,text='self'),dict(text='peer'))
                self.assertIn('peer',final[-1]['content'])
                self.assertTrue(all(t in final[-1]['content'] for t in c['public']['clues']))
                self.assertNotIn(c['sealed']['reveal'],str(final))
                self.assertEqual(prepare(a,r,'masked',0),prepare(b,r,'masked',0))

    def test_parent_and_schema(self):
        c=cases()[0]
        self.assertEqual(parent_result('',c),'false_split')
        self.assertEqual(parent_result(c['public']['message'],c),'unresolved_quote')
        self.assertEqual(parent_result(c['sealed']['parent'],c),'continued')
        self.assertIsNone(parsed(dict(text='{"parent":"","predictions":["maybe"]}',finish='stop')))
        self.assertIsNone(parsed(dict(text='{}',finish='length')))

    def test_lock_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/'locked.json').write_bytes(encoded([]))
            with self.assertRaises(ValueError): load_trials(path)

    def test_fact_dedup_and_catchup(self):
        rows=[]
        for c in cases():
            for arm in ('shared','masked'):
                for stage in ('first','final'):
                    for r in range(2):
                        preds=['extra','common'] if arm=='masked' or stage=='final' else ['common','unseen']
                        rows.append(dict(case=c['case'],arm=arm,stage=stage,role=r,chair=r==0,
                                         parent=c['sealed']['parent'],predictions=preds,phase_s=1,
                                         usage={'prompt_tokens':10,'completion_tokens':5}))
        sheet=blind_sheet(rows)
        grades={k:[{'extra':'1','common':'2','unseen':'?'}[p] for p in v['claims']] for k,v in sheet.items()}
        scored,novel=analyze(rows,sheet,grades)
        s=totals(scored,novel)['masked']
        self.assertEqual((s['novelty']['first_unique'],s['novelty']['never_in_other'],s['novelty']['other_caught_up']),(10,0,10))
        self.assertEqual(s['first']['confirmed_facts'],20)
        self.assertEqual(s['first']['predictions'],40)


if __name__=='__main__': unittest.main()
