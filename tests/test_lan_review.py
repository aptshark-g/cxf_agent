"""Repeatable regression for version checks, durable source receipts and no resubmission."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import socket
import sqlite3
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from lan_review import BodyView, Source
from lan_review_sink import review
from resident_checkpoint import receive

OP = 'a' * 64
DELTA = dict(type='delta', op=OP, version=1, text='蓝杯')
END = dict(type='end', op=OP, version=1, sha256=sha256('蓝杯'.encode()).hexdigest())


class ReviewTests(unittest.TestCase):
    def test_versions(self):
        view = BodyView(OP)
        for frame in (END, dict(DELTA,op='b'*64),dict(DELTA,version=2),dict(DELTA,version=True)):
            with self.assertRaises(ValueError):
                view.accept(frame)
        view.accept(DELTA)
        for frame in (DELTA, dict(END,sha256='0'*64)):
            with self.assertRaises(ValueError):
                view.accept(frame)
        view.accept(END)
        with self.assertRaises(ValueError):
            view.accept(DELTA)
        self.assertEqual(view.text,'蓝杯')

    def test_restart_lookup_and_duplicate(self):
        for fault in (None, 'partial','lost-end'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as name:
                root=Path(name)
                replay=dict(frames=[[0,'blue'],[0,' cup']],end_ns=0)
                source=Source(root,replay)
                req=dict(action='body',op=OP)
                tx,rx=socket.socketpair()
                with tx,rx:
                    if fault:
                        with self.assertRaises(ConnectionError):
                            source.transmit(tx,req,fault)
                    else:
                        source.transmit(tx,req)
                    self.assertEqual([receive(rx)['version'] for _ in range(2)],[1,2])
                    if not fault:
                        self.assertEqual(receive(rx)['type'],'end')
                    restored=Source(root,replay)
                    status=restored.control(dict(action='id',op=OP))
                    self.assertEqual(status['status'],'unknown' if fault=='partial' else 'confirmed')
                    restored.transmit(tx,req)
                    self.assertEqual(receive(rx),status)
                    self.assertEqual(len((root/(OP+'.jsonl')).read_text().splitlines()),2)
                    with closing(sqlite3.connect(source.db)) as db,db:
                        db.execute('UPDATE ops SET beat=?',(time.monotonic_ns()-3_000_000_000,))
                    self.assertEqual(restored.control(dict(action='heartbeat',op=OP))['status'],'expired')

    def test_mac_claim_survives_restart(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/(OP+'.jsonl')
            path.write_text(json.dumps(dict(event='claimed',op=OP))+'\n')
            with self.assertRaises(FileExistsError):
                review(None,None,None,None,name,OP,'stable')

if __name__=='__main__':
    unittest.main()
