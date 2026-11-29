import copy
import unittest

from archive_review_content import verify
from bench_review_content import HASHES, NOTE, PREFIX, SUFFIX, digest, load, materials, prompt


class ContentReview(unittest.TestCase):
    def setUp(self):
        self.data=load('docs/evidence/review-content-20261129.json')
        self.grades={'/'.join(r[k] for k in ('case','arm','model')):r['assessment'] for r in self.data['rows']}

    def test_only_requested_sentence_changes(self):
        for case,body in materials().items():
            self.assertEqual(digest(body.encode()), HASHES[case])
            baseline=prompt(body,'original')
            changed=prompt(body,'quantity')
            self.assertEqual(baseline, PREFIX+body+SUFFIX)
            self.assertEqual(changed.replace(NOTE+'\n','',1),baseline)
            self.assertEqual(changed.count(NOTE),1)
            self.assertNotRegex(NOTE,r'\d|箱|杯')

    def test_complete_result_and_original_tokens(self):
        result=verify(self.data,self.grades)
        self.assertEqual(len(result['rows']),8)
        for r in result['rows']:
            self.assertEqual(r['assessment']['passed'],all(r['assessment']['facts'].values()))

    def test_reject_duplicate_or_stale_evidence(self):
        for field in ('case','answer','ids','prompt_sha256'):
            with self.subTest(field=field):
                d=copy.deepcopy(self.data)
                d['rows'][0][field]='E108' if field=='case' else []
                if field=='answer':d['rows'][0][field]='24 and 30'
                with self.assertRaises(ValueError):verify(d,self.grades)


if __name__=='__main__':
    unittest.main()
