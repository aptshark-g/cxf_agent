"""Verify the exhaustive suite, immutable plan selection and evidence-based explanation."""
import json
from pathlib import Path
import tempfile
import unittest

from bench_impact_long import BATCHES, PER_BATCH, PLANS, audit, diagnosis, install
from bench_impact_review import tool_stream
from impact_failure_excerpt import explains_boundary, host_question, with_excerpt


class LongSuite(unittest.TestCase):
    def test_real_cases_and_missing_receipt(self):
        cases=json.loads(PLANS.read_bytes())['cases']
        self.assertEqual(len({i*181%(BATCHES*PER_BATCH) for i in range(BATCHES*PER_BATCH)}),576)
        for name,case in cases.items():
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                install(root,name)
                frames,tool=[],{}
                parts=list(tool_stream(root,case['planner']['plan'],frames,tool))
                self.assertEqual(audit(name,case['planner'],frames),tool['exit'])
                self.assertEqual(tool['exit'],int(name=='allocation'))
                self.assertGreater(len(frames),4)
                with self.assertRaises(ValueError):
                    list(with_excerpt(parts[:-1]))
                focused=list(with_excerpt(parts))
                self.assertEqual(focused[:-1],parts[:-1])
                self.assertTrue(focused[-1].startswith(parts[-1]))
                question=list(host_question(parts,name))
                self.assertEqual(question[:-1],parts[:-1])
                if tool['exit']:
                    self.assertIn('Before:',question[-1])
                    self.assertIn('After:',question[-1])
                    self.assertIn('not ok inventory input=12 expected=ACCEPT actual=REJECT',focused[-1])
                    with self.assertRaises(ValueError):
                        list(with_excerpt(parts[:-1]+[parts[-1].replace('exit=1','exit=0')]))
                with self.assertRaises(ValueError):
                    list(with_excerpt(parts+['late data']))
                with self.assertRaises(AssertionError):
                    audit(name,case['planner'],frames[1:])

    def test_diagnosis_scoring(self):
        self.assertTrue(diagnosis(0,'NONE'))
        self.assertTrue(diagnosis(1,'inventory input=12 expected=ACCEPT actual=REJECT'))
        for answer in ('NONE','FAIL','inventory input=13 expected=ACCEPT actual=REJECT',
                       'inventory input=12 expected=REJECT actual=ACCEPT'):
            self.assertFalse(diagnosis(1,answer))
        detail='inventory input=12 expected=ACCEPT actual=REJECT; changed from >=12 to >12'
        self.assertTrue(explains_boundary(1,detail))
        self.assertFalse(explains_boundary(1,detail.replace('>=12','>12')))
        self.assertFalse(explains_boundary(1,detail.replace('actual=REJECT','actual=ACCEPT')))
        with self.assertRaises(ValueError):
            diagnosis(-1,'NONE')


if __name__=='__main__':
    unittest.main()
