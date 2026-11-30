"""Verify confirmed cross-host receipts and refusal to redispatch an uncertain operation."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bench_impact_windows import ARCHIVE, ROOT, run_once
from impact_failure_excerpt import host_question
from native_launcher import digest


class WindowsImpact(unittest.TestCase):
    def test_unknown_blocks_repeat(self):
        calls=[]
        def ambiguous():
            calls.append(1)
            raise EOFError
        with TemporaryDirectory() as tmp:
            with self.assertRaises(EOFError):
                run_once(Path(tmp),'original',ambiguous)
            with self.assertRaises(FileExistsError):
                run_once(Path(tmp),'original',ambiguous)
            self.assertEqual(calls,[1])

    def test_measured_pair(self):
        old=json.loads(ARCHIVE.read_bytes())
        data=json.loads((ROOT/'docs/evidence/impact-windows-20261129.json').read_bytes())
        self.assertEqual(data['e120_sha256'],digest(ARCHIVE))
        for name,case in data['cases'].items():
            reference=old['cases'][name]
            self.assertEqual(case['planner']['source'],'live-provider')
            self.assertEqual(case['planner']['plan']['suite'],reference['planner']['plan']['suite'])
            self.assertEqual((case['receipt_sha256'],case['exit']),(reference['tool']['receipt_sha256'],reference['tool']['exit']))
            self.assertEqual(case['prompt'],'Test execution log:\n'+''.join(host_question(
                (part for _,part in reference['frames']),name)))
            self.assertEqual(case['windows']['finish'],'stop')
        self.assertEqual(data['cases']['shipping']['windows']['answer'],'NONE')
        answer=data['cases']['allocation']['windows']['answer']
        for word in ('inventory','12','ACCEPT','REJECT','-ge','-gt'):
            self.assertIn(word,answer)
        p=data['pair']
        self.assertEqual(''.join(s for _,s in p['frames']),p['windows_answer'])
        self.assertEqual(p['adaptive']['input_sha256'],p['wait_all']['input_sha256'])
        self.assertEqual(p['adaptive']['ids'],p['wait_all']['ids'])
        self.assertTrue(0<p['adaptive']['before_done']<=p['adaptive']['prompt_tokens'])
        self.assertEqual(p['wait_all']['before_done'],0)
        for row in [p['adaptive'],p['wait_all']]:
            self.assertTrue(0<=row['before_first']<=row['before_done'])
            self.assertLess(row['first_ms'],row['task_ms'])


if __name__=='__main__':
    unittest.main()
