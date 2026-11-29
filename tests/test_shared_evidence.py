import copy
import unittest

from archive_shared_evidence import solve, verify
from bench_shared_evidence import MODEL, board, digest, encoded, fixtures, run_case


def fake(messages,cap):
    blank='{"answer":"K","note":"synthetic test"}'
    payload=dict(model=MODEL,thinking={'type':'disabled'},temperature=0,stream=False,response_format={'type':'json_object'},max_tokens=cap,messages=messages)
    return dict(messages=messages,text=blank,answer='K',valid=True,finish='stop',elapsed_s=.01,model=MODEL,
                usage={'prompt_tokens':100,'completion_tokens':10},cap=cap,request_hash=digest(encoded(payload)))


class EvidenceTests(unittest.TestCase):
    def test_views_and_oracle(self):
        for c in fixtures():
            self.assertEqual(solve(board(c)),c['gold'])
            for role in (0,1):
                view=board(c,role)
                self.assertEqual(solve(view),c['local'][role])
                self.assertEqual(view['records'],c['common']['records']+c['panels'][role])
                self.assertFalse(any(r in view['records'] for r in c['panels'][1-role]))
                self.assertNotIn('gold',view)
        self.assertEqual(sorted(c['local'].count(c['gold']) for c in fixtures()),[0,0,0,0,1,1,2,2])

    def test_budget_blinding_and_pairing(self):
        c=fixtures()[0]
        trial=run_case(c,0,fake)
        rows,receipts=verify(c,trial,0)
        self.assertEqual([r['out_cap'] for r in rows],[512]*4)
        for arm in ('masked','reveal_only'):
            self.assertEqual(receipts[arm]['first'],receipts['masked']['first'])
        bad=copy.deepcopy(trial)
        bad['arms']['masked']['first'][0]['messages'][1]['content']+=' hidden field'
        with self.assertRaises(ValueError): verify(c,bad,0)

    def test_strict_length_failure(self):
        c=fixtures()[0]; trial=run_case(c,0,fake)
        trial['arms']['masked']['final'][0].update(text='{"answer":"R","note":"',finish='length',answer=None,valid=False)
        rows,_=verify(c,trial,0)
        self.assertFalse(rows[2]['correct'])
        self.assertTrue(rows[2]['choice_only_correct'])


if __name__=='__main__': unittest.main()
