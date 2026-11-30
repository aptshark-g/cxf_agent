"""Exercise disjoint timing attribution and check each real emitted-token join."""
import json
import unittest

from archive_metal_tail import PARENT, ROOT, digest
from metal_tail_report import MODES, PARTS, comparisons, split_sync, summaries


class MetalTail(unittest.TestCase):
    def test_overlapping_queue_and_known_notification(self):
        turn=dict(interval_ns=30,sync=[2,29],commands=[
            [1,1,0,1,4,10,11,12], [2,1,5,6,12,20,23,24]],waits=[[2,2,3,27]])
        v=split_sync(turn)
        self.assertEqual([v[k] for k in PARTS],[14,4,3,1,3,2,0])
        self.assertEqual(v['sync'],27)
        self.assertEqual(v['full_gpu'],14)
        self.assertEqual(v['full_queue_only'],6)
        turn['commands'][-1][-2:]=[None,None]
        self.assertEqual(split_sync(turn)['post_other'],9)

    def test_measured_timeline(self):
        data=json.loads((ROOT/'docs/evidence/metal-tail-20261130.json').read_bytes())
        parent=json.loads(PARENT.read_bytes())
        self.assertEqual(data['parent_sha256'],digest(PARENT))
        originals={r['sample_id']:r for r in parent['rows']}
        self.assertEqual({r['sample_id'] for r in data['rows']},set(originals))
        for r in data['rows']:
            for mode in MODES:
                x=r['probe'][mode]
                self.assertEqual(x['ids'],originals[r['sample_id']]['e123'][mode]['ids'])
                self.assertEqual(x['input_sha256'],r['stock'][mode]['input_sha256'])
                self.assertEqual(x['ids'],r['stock'][mode]['ids'])
                self.assertEqual(len(x['timeline']),len(x['ids'])-1)
                measured=0
                for i,t in enumerate(x['timeline'],1):
                    self.assertEqual(t['ordinal'],i)
                    self.assertEqual([t['emitted_id'],t['next_id']],x['ids'][i-1:i+1])
                    self.assertLessEqual(t['batch_start_ns'],t['sync'][0])
                    v=split_sync(t)
                    measured+=v['sync']
                    self.assertEqual(sum(v[k] for k in PARTS),v['sync'])
                    self.assertGreaterEqual(v['full_gpu'],v['gpu'])
                # The independent native counter also includes its timestamp wrapper.
                self.assertLess(abs(measured-x['native_tail_sync_ns']),.01*measured)
        for s in summaries(data):
            self.assertEqual((s['correct'],s['matches']),(20,20))
        self.assertEqual(len(comparisons(data)),40)


if __name__=='__main__':
    unittest.main()
