"""Offline regression for the long-session benchmark and default decision."""
import copy
import io
import unittest
from unittest.mock import patch
from archive_bonsai_switch import aggregate
from bench_bonsai_switch import FILL, RETURNS, ORDER, encoded, p95, pick_default, stream_reply


def fixture(slots):
    cap=dict(host_state_slots=slots,host_kv_bytes=0,device_state_slots=2,max_concurrency=1,
             max_context=16384,kv_capacity_tokens=16384)
    rows=[dict(kind='start',slots=slots),dict(kind='ready',capacity=cap)]
    counts={s:0 for s in FILL}
    reference=[]
    for s in FILL+RETURNS:
        turn=counts[s]
        counts[s]+=1
        row=dict(kind='switch' if turn else 'first',session=s,turn=turn,answer=s,
                 prompt=3000+20*turn,cached=2500,computed=500+20*turn,ttft_ms=800,
                 output=2,request_sha256=f'{s}-{turn}',occupancy={'host_state_slots':slots})
        rows.append(row)
        reference.append(dict(row,kind='reference',computed=20,cached=row['prompt']-20))
    rows.append(dict(kind='switched_memory',peak_ws=120,memory=dict(working_set_bytes=110,engine_processes=1,
                                                                    dedicated_gpu_bytes=100,shared_gpu_bytes=20)))
    return rows+sorted(reference,key=lambda r:(r['session'],r['turn']))+[dict(kind='finish',exited=True)]


class SwitchTests(unittest.TestCase):
    def test_rank_and_memory_tiebreak(self):
        self.assertEqual(p95(range(1,41)),38)
        cells=[dict(slots=0,p95_ms=112,mean_old=0),dict(slots=4,p95_ms=109,mean_old=15),
               dict(slots=8,p95_ms=100,mean_old=0)]
        self.assertEqual(pick_default(cells),4)
        cells[1]['mean_old']=17
        self.assertEqual(pick_default(cells),8)

    def test_paired_signed_compute_and_validation(self):
        trials=[fixture(slots) for slots in ORDER]
        rows,pairs,cells,choice=aggregate(trials)
        self.assertEqual((len(rows),len(pairs),[c['n'] for c in cells],choice),(6,120,[40]*3,0))
        self.assertEqual(pairs[0]['extra_tokens'],500)
        for key,val in [('answer','Z'),('request_sha256','changed'),('prompt',100)]:
            bad=copy.deepcopy(trials)
            next(r for r in bad[-1] if r['kind']=='reference')[key]=val
            with self.assertRaises(ValueError): aggregate(bad)
        with self.assertRaises(ValueError): aggregate(trials[:-1])

    def test_sse_role_skipped(self):
        values=[{'choices':[{'delta':{'role':'assistant'}}]},
                {'choices':[{'delta':{'content':'A'}}]},
                {'choices':[{'delta':{},'finish_reason':'stop'}]},
                {'choices':[],'usage':{'prompt_tokens':3000}}]
        response=io.BytesIO(b''.join(b'data: '+encoded(v)+b'\n\n' for v in values)+b'data: [DONE]\n\n')
        response.status=200
        class Connection:
            def request(self,*args): pass
            def getresponse(self): return response
        with patch('bench_bonsai_switch.time.perf_counter_ns',side_effect=[0,1,2000000,3000000,4000000,5000000]):
            reply,ms,usage=stream_reply(Connection(),{})
        self.assertEqual((reply,ms,usage['prompt_tokens']),('A',2,3000))


if __name__=='__main__':
    unittest.main()
