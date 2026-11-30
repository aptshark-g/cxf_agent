"""Check the planner boundary, terminal receipt and cancellation of a local review."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import tempfile
from threading import Event
from time import monotonic_ns
import unittest

from bench_impact_review import fixture, receipt_end, tool_stream
from gateway_review_slots import TwoSessionReviewer
from impact_plan_capture import CASES, validate
from test_gateway_resident import stub_reviewer


class ImpactReview(unittest.TestCase):
    def test_allowlist(self):
        plan=dict(affected_module='checkout',suite='checkout_boundary',reason='inclusive threshold')
        self.assertEqual(validate(plan),'checkout_boundary')
        for update in ({'suite':'unknown'},{'affected_module':'billing'},{'command':'pwd'},
                       {'suite':'checkout_boundary;exit'},{'reason':''}):
            with self.subTest(update=update),self.assertRaises(ValueError):
                validate(dict(plan,**update))

    def test_unconfirmed_receipt(self):
        body=b'line\n'
        status=b'\n#test exit=1 signal=0 timeout=0 io_error=0 bytes=5\n'
        self.assertEqual(receipt_end(body,body+status)[0],1)
        for unconfirmed in (b'',status,body+status.replace(b'bytes=5',b'bytes=9'),
                            body+status.replace(b'timeout=0',b'timeout=1'),
                            body+status.replace(b'signal=0',b'signal=9')):
            with self.assertRaises(ValueError):
                receipt_end(body,unconfirmed)

    def test_deployed_suites(self):
        with tempfile.TemporaryDirectory() as tmp:
            for case in CASES:
                root=Path(tmp)/case
                root.mkdir()
                fixture(root,case)
                for module,suite,*_ in CASES.values():
                    info={}
                    parts=list(tool_stream(root,dict(affected_module=module,suite=suite,reason='test'),[],info))
                    self.assertEqual(info['checks'],33)
                    self.assertEqual(info['exit'],int(case=='allocation' and module=='inventory'))
                    self.assertTrue(parts[-1].startswith('#test exit='))

    def test_local_abort_is_isolated(self):
        with tempfile.TemporaryDirectory() as tmp, closing(TwoSessionReviewer(
                [str(stub_reviewer(Path(tmp)))],monotonic_ns)) as pool, ThreadPoolExecutor(2) as workers:
            entered,release=Event(),Event()
            def unfinished():
                yield 'unfinished draft'
                entered.set()
                if not release.wait(5):
                    raise TimeoutError('peer did not finish')
                raise EOFError('lost tool receipt')
            def run(parts):
                events=[]
                pool.review_local(parts,lambda _,row:events.append(row))
                return events[-1]['input_sha256']
            lost=workers.submit(run,unfinished())
            self.assertTrue(entered.wait(5))
            try:
                survivor=run(['other confirmed receipt'])
            finally:
                release.set()
            with self.assertRaises(EOFError):
                lost.result()
            self.assertEqual(run(['other confirmed receipt']),survivor)
            self.assertEqual(pool.loads,1)


if __name__=='__main__':
    unittest.main()
