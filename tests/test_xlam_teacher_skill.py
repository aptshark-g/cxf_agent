"""E97 regression tests for receipts, exact state and the transferred call format."""
import json
import unittest
from bench_xlam_teacher_skill import CASES, DEMO, SKILL, receipt_order, score, skill_body


class TeacherSkillTests(unittest.TestCase):
    def setUp(self):
        self.src,self.dst,self.value=DEMO
        self.initial={self.src:('ANSWER='+self.value+'\n').encode()}
        self.files={**self.initial,self.dst:self.value.encode()}
        self.get=('fs.read',self.src,'#file\nANSWER='+self.value+'\n')
        self.put=('fs.write_apply',self.dst+'\n'+self.value,'wrote 10\n')
        self.verify=('fs.read',self.dst,'#file\n'+self.value)
        self.pairs=[self.get,self.put,self.verify]
        self.actions=[(n,0) for n,_,_ in self.pairs]

    def test_strict_does_not_credit_text_or_incorrect_disk(self):
        def result(pairs,actions,files,answer='VIOLET_208',other=False):
            return score(*DEMO,pairs,actions,files,self.initial,answer,0,other)['passed']
        self.assertTrue(result(self.pairs,self.actions,self.files))
        self.assertFalse(result([],[],self.initial))
        self.assertFalse(result(self.pairs,self.actions,dict(self.files,extra=b'')))
        self.assertFalse(result(self.pairs,self.actions,self.files,answer='The value is VIOLET_208'))
        self.assertFalse(result(self.pairs,self.actions+[('fs.write_apply',0)],self.files))
        self.assertFalse(result(self.pairs,self.actions,self.files,other=True))

    def test_batch_guess_is_not_receipt_driven(self):
        real=[([],self.actions[:1]),([self.get],self.actions[1:2]),
              (self.pairs[:2],self.actions[2:]),(self.pairs,[])]
        self.assertTrue(receipt_order(real,*DEMO))
        self.assertFalse(receipt_order([([],self.actions),(self.pairs,[])],*DEMO))
        self.assertFalse(receipt_order(real[:-1],*DEMO))

    def test_worked_example_decodes_to_real_tool_arguments(self):
        body=skill_body(SKILL.read_text())
        calls=[json.loads(line)[0] for line in body.splitlines() if line.startswith('[')]
        self.assertEqual([(c['name'],c['arguments']) for c in calls],
                         [(n.replace('.','_'),{'args':a}) for n,a,_ in self.pairs])
        self.assertTrue(all(v not in body for sample in CASES for v in sample))


if __name__=='__main__':
    unittest.main()
