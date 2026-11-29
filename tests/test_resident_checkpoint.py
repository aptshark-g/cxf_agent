import json
from pathlib import Path
import socket
import struct
import sys
import tempfile
import threading
import unittest

from test_linux_worker import certificates
import test_windows_summary
from resident_checkpoint import Controller,dial,receive,send,LIMIT
from windows_summary import serve_one


class Resident(unittest.TestCase):
    def test_bounded_frames(self):
        a,b=socket.socketpair()
        with a,b:
            send(a,{'tag':'完整'})
            self.assertEqual(receive(b),{'tag':'完整'})
            with self.assertRaises(ValueError):
                send(a,{'x':'a'*LIMIT})
            a.sendall(struct.pack('!I',LIMIT+1))
            with self.assertRaises(ValueError):
                receive(b)

    def test_authenticated_session_and_refused_dispatch(self):
        fixture=test_windows_summary.RemoteLedger()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        root,sync,run=fixture.standby_setup(lease_seconds=12)
        sync['primary_id']='1'*32
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            fp=certificates(p)
            with socket.socket() as s:
                s.bind(('127.0.0.1',0))
                port=s.getsockname()[1]
            client=dict(bind='127.0.0.1',port=port,server_name='worker.example.com',
                ca=str(p/'ca.pem'),cert=str(p/'controller.pem'),key=str(p/'controller.key'))
            server=dict(ca=client['ca'],cert=str(p/'server.pem'),key=str(p/'server.key'),client_sha256=fp)
            stop=threading.Event()
            seen=[]
            worker=threading.Thread(target=dial,args=(root,server,('127.0.0.1',port),stop,seen.append,
                                    lambda *args:None),daemon=True)
            worker.start()
            try:
                other=dict(client,cert=str(p/'other.pem'),key=str(p/'other.key'))
                from contextlib import closing
                with closing(Controller(other)) as denied:
                    with self.assertRaises(ConnectionError):
                        denied.exchange(sync)
                self.assertFalse(seen)
                with closing(Controller(client)) as control:
                    self.assertEqual(control.exchange(sync)['status'],'synced')
                    heartbeat=dict(action='heartbeat',op=sync['op'],deployment=sync['deployment'],
                                   primary_id=sync['primary_id'],epoch=1)
                    self.assertEqual(control.exchange(heartbeat)['status'],'renewed')
                    with self.assertRaises(ConnectionError):
                        control.exchange(run)
                self.assertEqual([r['action'] for r in seen],['sync','heartbeat'])
                self.assertEqual(serve_one(root,fixture.query)['status'],'not_found')
            finally:
                stop.set()
                worker.join(4)


if __name__=='__main__':
    unittest.main()
