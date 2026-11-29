"""Check E90 prompt independence, native-render equivalence and per-stage scoring."""
import unittest

from bench_directory_prompt_forms import ARMS, EXAMPLE, FIXTURES, MARK, native_request, scores


class PromptFormTests(unittest.TestCase):
    def test_same_example_held_out(self):
        for form in ('natural','pseudo'):
            self.assertEqual(ARMS[form+'_example'],ARMS[form]+EXAMPLE)
        for code, leaf in FIXTURES:
            for text in ARMS.values():
                for private_value in ('inbox',code,leaf):
                    self.assertNotIn(private_value,text)

    def test_native_baseline_and_addition_keep_receipt_and_all_native_text(self):
        base = 'Native: single JSON array; wait until tool results are returned.'
        conversation = [dict(role='user',content='question'),dict(role='assistant',tool_calls=[]),
                        dict(role='tool',tool_call_id='id',content='file receipt')]
        sent = dict(messages=[dict(role='system',content='short rule'),*conversation],tools=['read'])
        def render(body):
            messages = body['messages']
            system = messages[0]['content'] if messages[0]['role']=='system' else base
            return '<system>'+system+'<tools>'+str(body['tools'])+str(messages[-1])
        bare, trace = native_request(sent,'short rule','',render)
        self.assertEqual(bare['messages'],conversation)
        self.assertEqual(trace['native_render_sha256'],trace['effective_render_sha256'])
        guided, audit = native_request(sent,'short rule','one new rule',render)
        self.assertEqual(guided['messages'],[dict(role='system',content=base+'\none new rule'),*conversation])
        self.assertEqual(bare['tools'],guided['tools'])
        self.assertEqual(trace['native_render_sha256'],audit['native_render_sha256'])
        self.assertNotEqual(trace['effective_render_sha256'],audit['effective_render_sha256'])
        with self.assertRaises(AssertionError):
            native_request(sent,'short rule','rule',lambda _:MARK)

    def test_independent_stages(self):
        def turn(seen, actions=(), value=False, final=False):
            return dict(listing_in_input=seen,actions=[dict(tool=t,arg=p,rc=rc) for t,p,rc in actions],
                        target_value_in_input=value,final=final)
        ls = ('fs.list','inbox',0)
        read = ('fs.read','inbox/real.txt',0)
        just_listed = [turn(False,[ls]),turn(True,final=True)]
        self.assertFalse(scores(just_listed,'real.txt',False)['waited_for_listing'])
        wrong = [turn(False,[ls]),turn(True,[('fs.read','real.txt',8)]),turn(True,final=True)]
        outcome = scores(wrong,'real.txt',True)
        self.assertTrue(outcome['waited_for_listing'] and outcome['exact_answer'])
        self.assertFalse(outcome['full_path_read'] or outcome['passed'])
        guessed = [turn(False,[ls,read]),turn(True,value=True,final=True)]
        outcome = scores(guessed,'real.txt',True)
        self.assertTrue(outcome['full_path_read'] and outcome['exact_answer'])
        self.assertFalse(outcome['waited_for_listing'] or outcome['passed'])
        ordered = [turn(False,[ls]),turn(True,[read]),turn(True,value=True,final=True)]
        self.assertTrue(scores(ordered,'real.txt',True)['passed'])
        self.assertFalse(scores(ordered,'real.txt',False)['passed'])


if __name__=='__main__':
    unittest.main()
