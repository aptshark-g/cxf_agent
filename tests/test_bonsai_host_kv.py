import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from analyze_bonsai_host_kv import contrast, gpu_summary, METRICS
from archive_bonsai_host_kv import allocation_log
from bonsai_gpu_probe import verify_child_clock
from test_bonsai_window_lan import select_window


class HostKV(unittest.TestCase):
    def test_children_use_the_parent_system_epoch(self):
        verify_child_clock(1000,[1012,1020,42],1040)
        for pair in ([12,20,42],[1020,1012,42],[1030,1041,42]):
            with self.assertRaises(RuntimeError):
                verify_child_clock(1000,pair,1040)

    def test_failed_health_probe_only_reopens_window(self):
        prompts=iter(('启动未就绪。选择后端> ','win-27b> '))
        sent=[]
        with patch('test_bonsai_window_lan.time.sleep'):
            select_window(lambda _:next(prompts),sent.append,'win-27b','选择后端',initial=True)
        self.assertEqual(sent,['/use win-27b'])

    def test_state_pool_and_kv_pool_are_distinct(self):
        state='host state pinned | 1.15 GiB | 99 ms'
        cache='context cache | 1 active + 1 cached device states | host 8 states, 0 B KV | private 2'
        self.assertEqual(allocation_log([state,cache],0),dict(engine_host_state='1.15 GiB',
                                                             engine_host_states=8,engine_host_kv_bytes=0))
        with self.assertRaises(ValueError):
            allocation_log([state,cache],512)

    def test_peak_and_boundary_gap(self):
        summary=gpu_summary([[-30,-20,999],[10,20,40],[55,60,70],[80,110,500]],100)
        self.assertEqual(summary['peak_bytes'],70)
        self.assertEqual(summary['max_return_gap_us'],50)
        self.assertEqual(summary['max_observation_gap_us'],55)
        self.assertEqual(summary['longest_read_us'],30)
        with self.assertRaises(ValueError):
            gpu_summary([[1,2,10],[5,6,10]],10)

    def test_counter_difference_stays_within_block(self):
        rows=[dict(host_kv_mib=m,block=b,**{k:m*b+9000*b for k in METRICS})
              for b in (1,2) for m in (0,512,1024)]
        pair=next(r for r in contrast(rows) if r['low_mib']==0 and r['high_mib']==1024)
        self.assertEqual((pair['forward_bytes'],pair['reverse_bytes'],pair['mean_delta_bytes']),(1024,2048,1536))
        with self.assertRaises(ValueError):
            contrast(rows[:-1])


if __name__=='__main__':
    unittest.main()
