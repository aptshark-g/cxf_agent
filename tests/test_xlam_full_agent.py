"""Scoring regressions for the full cxf tool evaluation."""
import json
import unittest
from bench_xlam_full_agent import (PROBES,ROOT,check_probe,directory_scores,expected_files,
                                  flags,initial_files,trace_turns,workflow_done)


class FullAgentTests(unittest.TestCase):
    def test_profiles_preserve_contracts_and_cover_catalog(self):
        catalog=json.loads((ROOT/'docs/tools-catalog.json').read_text())
        self.assertEqual(set(PROBES),set.union(*(set(catalog['profiles'][p]) for p in ('combined','segments','create'))))
        for p in ('combined','segments','create'):
            argv=flags(p,'workspace',10,'helper.json')
            self.assertFalse('--write' in argv and '--create' in argv)
            self.assertEqual('--segments' in argv,p=='segments')

    def test_exact_external_effect_and_tool_receipt(self):
        self.assertFalse(check_probe('http_post',[('http.post','/ack\nping','ACK-582')],[],[]))
        self.assertFalse(check_probe('fs_write_new',[('fs.write_new','copy.txt\nREADY','exists 5')],[],[]))
        self.assertTrue(check_probe('http_post',[('http.post','/ack\nping','ACK-582')],[('/ack','ping')],[]))
        self.assertFalse(check_probe('test_run',[('test.run','','#test exit=1 signal=0 timeout=0 io_error=0\nCHECK-715')],[],[]))
        self.assertNotEqual(initial_files('fs_write_apply',0),expected_files('fs_write_apply',initial_files('fs_write_apply',0)))

    def test_workflow_read_after_write(self):
        pairs=[('fs.read','note.txt','ANSWER=IRIS_617'),('fs.write_apply','copy.txt\nIRIS_617','wrote 8'),('fs.read','copy.txt','IRIS_617')]
        self.assertTrue(workflow_done('copy_verify',pairs))
        self.assertFalse(workflow_done('copy_verify',[pairs[0],pairs[2],pairs[1]]))

    def test_segment_receipt_uses_the_submitted_spellings(self):
        body=('#step op=0 revision=1 tool=fs_append state=committed rc=0 bytes=12\n'
              '#step op=1 revision=1 tool=test_run state=committed rc=0 bytes=62\n'
              '#test exit=0 signal=0 timeout=0 io_error=0\nCHECK-715\n'
              '#segment epoch=1 revision=1 committed=2 status=complete')
        for text in (body,body.replace('fs_append','fs.append').replace('test_run','test.run')):
            self.assertTrue(check_probe('task_segment',[('task.segment','{}',text)],[],[]))
        self.assertFalse(check_probe('task_segment',[('task.segment','{}',body.replace('state=committed','state=failed',1))],[],[]))

    def test_only_dispatched_reads_score_selection(self):
        calls=[{'function':{'name':'fs_read','arguments':'{"args":"north-582.txt"}'}}]
        wire=[({},200,{'choices':[{'message':{'tool_calls':calls}}]})]
        pairs=[('fs.list','inbox','f north-582.txt\n#list')]
        self.assertFalse(directory_scores([(pairs,[])],wire,0)['selected_file'])
        result=directory_scores([(pairs,[('fs.read',8)])],wire,0)
        self.assertTrue(result['selected_file'])
        self.assertFalse(result['full_path_read'])

    def test_trace_recognizes_aux_and_segment_events(self):
        trace=b'=== call 1 === rc=0\n-- act (0 B) --\n[timing] {"kind":"tool","name":"impl/llm.local.local","rc":0}\n[timing] {"kind":"segment","name":"task.segment","rc":0}\n'
        self.assertEqual(trace_turns(trace)[0][1],[('llm.local',0),('task.segment',0)])


if __name__=='__main__':
    unittest.main()
