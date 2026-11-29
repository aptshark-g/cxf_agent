"""Check the E93 treatment and the audits that make its two arms comparable."""
import copy
import unittest

from bench_xlam_path_hint import BASELINE, FIXTURES, HINT, PATH_HINT, check_pair


class PathHintTests(unittest.TestCase):
    def test_one_path_instruction_without_fixture_or_answer_hints(self):
        self.assertEqual(PATH_HINT.count('。'),1)
        for word in ('fs_list','fs_read','args','/','回执'):
            self.assertIn(word,PATH_HINT)
        for word in ['inbox','ANSWER','只答','只回复',*(word for fixture in FIXTURES for word in fixture)]:
            self.assertNotIn(word,PATH_HINT)

    def test_pairs_compare_receipts_and_actual_native_render(self):
        audit = dict(native_instructions_sha256='native',native_render_sha256='bare',effective_render_sha256='bare')
        receipt = dict(tool='fs.list',arg='dir',sha256='listing')
        base = dict(arm=BASELINE,masked_first_request_sha256='wire',renders=[audit],receipts=[receipt])
        hint = copy.deepcopy(base)
        hint['arm'] = HINT
        hint['renders'][0]['effective_render_sha256'] = 'extended'
        hint['receipts'].append(dict(tool='fs.read',arg='dir/file',sha256='file'))
        check_pair([base,hint],base)
        for field in ('receipts','renders','masked_first_request_sha256'):
            with self.subTest(field=field), self.assertRaises(AssertionError):
                drift = copy.deepcopy(hint)
                if field=='receipts':
                    drift[field][0]['sha256'] = 'rewritten'
                elif field=='renders':
                    drift[field][0]['native_instructions_sha256'] = 'different'
                else:
                    drift[field] = 'different'
                check_pair([base,drift],base)


if __name__=='__main__':
    unittest.main()
