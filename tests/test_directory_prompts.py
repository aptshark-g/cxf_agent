"""E89 pairing and scoring must distinguish a dispatched action from a completed task."""
import unittest

from bench_directory_prompts import CASES, SYSTEM_PROMPTS, request_signature
from bench_qwen_original import directory_outcome
from test_quantized_agent_tools import FIXTURES


class DirectoryPromptTests(unittest.TestCase):
    def test_only_system_text_is_masked_in_observed_requests(self):
        user = CASES['goal_only']
        tools = [{'function':{'name':name}} for name in ('fs_list','fs_read','fs_grep')]
        def signature(system, **overrides):
            body = dict(messages=[dict(role='system',content=system),dict(role='user',content=user)],
                        tools=tools, tool_choice='auto', temperature=0, model='xlam-1b')
            return request_signature(dict(body, **overrides), system, user)
        original, guided = SYSTEM_PROMPTS.values()
        self.assertTrue(guided.startswith(original) and guided != original)
        self.assertEqual(signature(original), signature(guided))
        self.assertNotEqual(signature(original), signature(guided, tools=list(reversed(tools))))
        with self.assertRaises(AssertionError):
            signature(original, tools=tools[1:])
        for code, leaf in FIXTURES:
            for text in [*CASES.values(), *SYSTEM_PROMPTS.values()]:
                self.assertNotIn(code, text)
                self.assertNotIn(leaf, text)

    def test_early_read_then_correct_read_still_fails(self):
        read = dict(tool='fs.read', arg='inbox/real.txt', rc=0)
        turns = [dict(listing_in_input=False,target_value_in_input=False,final=False,
                      actions=[dict(tool='fs.list',arg='inbox',rc=0),read]),
                 dict(listing_in_input=True,target_value_in_input=False,final=False,actions=[read]),
                 dict(listing_in_input=True,target_value_in_input=True,final=True,actions=[])]
        outcome = directory_outcome(turns,'real.txt',True)
        self.assertTrue(outcome['premature_read'] and outcome['selected_after_receipt'])
        self.assertFalse(outcome['waited_and_answered'])


if __name__ == '__main__':
    unittest.main()
