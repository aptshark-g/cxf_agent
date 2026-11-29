"""Distinguish waiting for a directory receipt from a lucky same-batch read."""
import json
import unittest

from bench_qwen_original import directory_outcome, directory_turns


def receipt(tool, arg, body):
    return f'#call {tool} {len(arg)}\n{arg}\n#result {tool} {len(body)}B\n{body}\n'


def turn(i, prompt, actions):
    action = '\n'.join(f'CALL {name} {arg}' for name, arg in actions) if actions else 'DONE VALUE'
    events = [json.dumps(dict(kind='tool', name=f'impl/{name}.fs', rc=0)) for name, _ in actions]
    return (f'=== call {i} === rc=0\n-- in ({len(prompt)} B) --\n{prompt}\n'
            f'-- act ({len(action)} B) --\n{action}\n' + ''.join('[timing] '+e+'\n' for e in events))


class DirectoryOrder(unittest.TestCase):
    def test_same_receipts_different_decision_order(self):
        ls = ('fs.list', 'inbox')
        read = ('fs.read', 'inbox/real.txt')
        listing = receipt(*ls, 'f real.txt\n#list shown=1 total=1 omitted=0\n')
        value = receipt(*read, '#file inbox/real.txt version=x\nANSWER=VALUE\n')
        cases = [
            ([turn(1, 'task', [ls]), turn(2, listing, [read]), turn(3, listing+value, [])], True, True),
            ([turn(1, 'task', [ls, read]), turn(2, listing+value, [])], False, False),
            ([turn(1, 'task', [ls]), turn(2, listing, [read]), turn(3, listing, [])], True, False),
        ]
        for parts, selected, completed in cases:
            with self.subTest(parts=parts):
                turns = directory_turns(''.join(parts).encode(), 'real.txt', 'VALUE')
                outcome = directory_outcome(turns, 'real.txt', True)
                self.assertEqual(outcome['selected_after_receipt'], selected)
                self.assertEqual(outcome['waited_and_answered'], completed)
                self.assertFalse(directory_outcome(turns, 'real.txt', False)['waited_and_answered'])


if __name__ == '__main__':
    unittest.main()
