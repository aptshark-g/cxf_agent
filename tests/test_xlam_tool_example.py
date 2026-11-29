"""Regression checks for the native example replacement and its render audit."""
import json
import unittest

from bench_xlam_tool_example import (ARM, BASELINE, EXAMPLE, FIXTURES, PLACEHOLDER, SELECTION,
                                     SELECT_EXAMPLE, expected_render, first_read_choice, replace_example)


class ToolExampleTests(unittest.TestCase):
    def test_two_separate_calls_and_listing(self):
        heading, first, receipt, entry, next_heading, second = EXAMPLE.splitlines()
        self.assertEqual((heading, receipt, entry, next_heading),
                         ('Assistant:', 'Tool result (excerpt):', 'f guide.md', 'Assistant:'))
        self.assertEqual(json.loads(first), [{'name':'fs_list', 'arguments':{'args':'docs'}}])
        self.assertEqual(json.loads(second), [{'name':'fs_read', 'arguments':{'args':'docs/guide.md'}}])
        for text in ('inbox', 'archive.csv', 'ANSWER', *(v for f in FIXTURES for v in f)):
            self.assertNotIn(text, EXAMPLE)

    def test_replace_only_native_example_and_preserve_history(self):
        prefix = '<|im_start|>system\nNative instructions \n\n'
        suffix = '\n\nWait.  \nThe available tools are: fs_list fs_read fs_grep\n<|im_end|>\n' + PLACEHOLDER
        native = prefix + PLACEHOLDER + suffix
        self.assertEqual(expected_render(native, BASELINE), native)
        self.assertEqual(expected_render(native, ARM), prefix + EXAMPLE + suffix)

    def test_reject_missing_partial_or_duplicate_placeholder(self):
        for text in ('no example', 'prefix '+PLACEHOLDER, PLACEHOLDER+'\n'+PLACEHOLDER):
            with self.subTest(text=text), self.assertRaises(ValueError):
                replace_example(text)

    def test_extension_example_adds_only_the_condition_and_decoy(self):
        self.assertEqual(SELECT_EXAMPLE.splitlines(), [
            'User: Read the .md file in docs.', *EXAMPLE.splitlines()[:3],
            'f archive.csv', *EXAMPLE.splitlines()[3:]])
        for value in ['inbox', '.txt', 'ANSWER', *(v for fixture in FIXTURES for v in fixture)]:
            self.assertNotIn(value, SELECT_EXAMPLE)
        native = '<|im_start|>system\n'+PLACEHOLDER+'\nThe available tools are:\n'+EXAMPLE
        self.assertEqual(expected_render(native, SELECTION),
                         expected_render(native, ARM).replace(EXAMPLE, SELECT_EXAMPLE, 1))

    def test_first_choice_is_independent_of_path_success_and_later_retries(self):
        def turn(seen, *args):
            return dict(listing_in_input=seen, actions=[dict(tool='fs.read',arg=p,rc=rc) for p,rc in args])
        leaf = 'target.txt'
        bare, correct, wrong = (leaf,8), ('inbox/'+leaf,0), ('inbox/archive.csv',0)
        cases = [
            ([turn(True,bare)], True), ([turn(True,correct)], True),
            ([turn(True,wrong),turn(True,correct)], False),
            ([turn(False,bare),turn(True,correct)], False), ([turn(True,correct,wrong)], False),
            ([turn(True)], False), ([turn(True,('f '+leaf,8))], False)]
        for turns, expected in cases:
            with self.subTest(turns=turns):
                self.assertEqual(first_read_choice(turns, leaf)['selected_file'], expected)
        self.assertEqual(first_read_choice([turn(False),turn(True,bare)], leaf),
                         dict(first_read_turn=2,first_read_args=[leaf],selected_file=True))


if __name__ == '__main__':
    unittest.main()
