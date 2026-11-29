import json
import random
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from archive_bonsai_host_states import allocations
from bonsai_weight_residency import SIZE, count_matches, tensor_signatures


class HostStates(unittest.TestCase):
    def test_zero_allocation_needs_effective_zero(self):
        zero='context cache | 1 active + 1 cached device states | host 0 states, 0 B KV | private 2'
        self.assertEqual(allocations([zero],0),(zero,None))
        for lines,slots in [([zero],4),([zero.replace('0 B KV','512 MiB KV')],0),
                            ([zero.replace('0 states','4 states')],4)]:
            with self.assertRaises(ValueError):
                allocations(lines,slots)

    def test_only_tensor_literals_match_including_at_unaligned_chunk_boundary(self):
        rng=random.Random(45)
        tensor=b'Sq'+bytes(rng.randrange(256) for _ in range(SIZE-2))
        other=b'Sq'+bytes(rng.randrange(256) for _ in range(SIZE-2))
        meta=dict(objects=[dict(kind='resource',offset=0,bytes=SIZE,id='text'),
                           dict(kind='tensor',offset=SIZE,bytes=SIZE,id='w')],files=[dict(path=None,payload_bytes=2*SIZE)])
        header=json.dumps(meta).encode()
        pre=b'NINFER\x00\x03'+len(header).to_bytes(8,'little')+bytes(16)+header
        with tempfile.TemporaryDirectory() as tmp:
            weight=Path(tmp)/'model'
            weight.write_bytes(pre+bytes(-len(pre)%64)+other+tensor)
            index,n,selected=tensor_signatures(weight)
        self.assertEqual((n,selected),(1,1))
        hits=Counter()
        first=other+b'abc'+tensor[:90]
        count_matches(first,0,index,hits)
        self.assertFalse(hits)
        leftover=first[-(SIZE-1):]
        count_matches(leftover+tensor[90:]+tensor[:-1]+b'!',len(leftover),index,hits)
        self.assertEqual(hits,{'w':1})


if __name__=='__main__':
    unittest.main()
