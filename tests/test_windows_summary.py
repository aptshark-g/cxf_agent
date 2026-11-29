import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from windows_summary import digest, provision, serve_one, standby_takeover, summary_identity, wire


class RemoteLedger(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.cfg=dict(model='bonsai',port=8091,id='7'*32)
        (self.root/'deployment.json').write_bytes(wire(self.cfg))
        provision(self.root)
        task='a'*32+'-1'
        parent='1'*64
        self.req=dict(deployment=self.cfg['id'],op=digest(wire([task,'summary',parent])),task=task,
                      analysis_op=parent,action='run',policy='b'*64,model='bonsai',analysis='8 units')
        self.query={k:self.req[k] for k in ('deployment','op')}
        self.query['action']='id'

    def test_reuse_is_scoped_to_sync_and_current_window(self):
        from windows_summary import Peer
        path=['/tmp/fixture-master-1']
        peer=Peer('fixture',self.cfg['id'],checkpoint_socket=lambda:path[0])
        for action in ('run','heartbeat','id'):
            self.assertEqual(peer.command_for(action),peer.command)
        command=peer.command_for('sync')
        self.assertEqual(command[-5:],peer.command[-5:])
        self.assertEqual(command[command.index('-S')+1],path[0])
        self.assertIn('ProxyCommand=false',command)
        path[0]='/tmp/fixture-master-2'
        self.assertIn(path[0],peer.command_for('sync'))
        path[0]=None
        with self.assertRaises(ConnectionError):
            peer.command_for('sync')
        self.assertEqual(peer.command_for('id'),peer.command)

    def test_concurrent_claim_duplicate_and_changed_input(self):
        start,release=threading.Event(),threading.Event()
        result=[]
        def infer(cfg,req):
            start.set()
            if not release.wait(5): raise TimeoutError()
            return 'Order 8 units.'
        thread=threading.Thread(target=lambda:result.append(serve_one(self.root,self.req,infer)))
        thread.start()
        try:
            self.assertTrue(start.wait(5))
            self.assertEqual(serve_one(self.root,self.query,None)['status'],'unknown')
            self.assertEqual(serve_one(self.root,self.req,None)['status'],'unknown')
        finally:
            release.set()
            thread.join(6)
        committed,=result
        self.assertEqual(serve_one(self.root,self.query,None),committed)
        self.assertEqual(serve_one(self.root,self.req,None),committed)
        self.assertEqual(committed['answer_sha256'],digest(b'Order 8 units.'))
        for field in ('analysis','policy'):
            with self.assertRaises(ValueError):
                serve_one(self.root,dict(self.req,**{field:'c'*64}),None)

    def test_uncertain_inference_stays_unknown(self):
        def interrupted(*args):
            raise ConnectionError('unconfirmed reply')
        with self.assertRaises(ConnectionError):
            serve_one(self.root,self.req,interrupted)
        self.assertEqual(serve_one(self.root,self.req,None)['status'],'unknown')
        self.assertNotIn('answer',serve_one(self.root,self.query,None))

    def test_online_precommit_exit_then_fresh_readers(self):
        tests=Path(__file__).resolve().parent
        worker=self.root/'worker.py'
        shutil.copyfile(tests/'windows_summary_witness.py',worker)
        shutil.copyfile(tests.parent/'tools/windows_summary.py',self.root/'windows_summary.py')
        (self.root/'case').write_text('online-windows-precommit')
        # Replace only the upstream reply; use the live witness and real database in each child.
        fake_model=("import runpy, windows_summary\n"
                    "windows_summary.generate=lambda cfg,req:'Order 8 units.'\n"
                    "runpy.run_path('worker.py',run_name='__main__')\n")
        cut=subprocess.run([sys.executable,'-B','-c',fake_model],input=wire(self.req),cwd=self.root,
                           capture_output=True,timeout=8)
        self.assertEqual((cut.returncode,cut.stdout),(74,b''),cut.stderr)
        for _ in range(2):
            query=subprocess.run([sys.executable,'-IB',str(worker)],input=wire(self.query),
                                 capture_output=True,check=True,timeout=8)
            row=json.loads(query.stdout)
            self.assertEqual((row['op'],row['status']),(self.req['op'],'unknown'))
            self.assertNotIn('answer',row)
            self.assertNotIn('answer_sha256',row)
        audit=[json.loads(line) for line in (self.root/'witness.jsonl').read_bytes().splitlines()]
        self.assertEqual([e['event'] for e in audit],['request','model_request','model_reply','precommit_exit',
                                                      'request','lookup_reply','request','lookup_reply'])
        self.assertEqual([e['action'] for e in audit if e['event']=='request'],['run','id','id'])

    def standby_setup(self,**options):
        root=self.root/'standby'
        root.mkdir()
        cfg=dict(self.cfg,standby=True,**options)
        (root/'deployment.json').write_bytes(wire(cfg))
        provision(root)
        cp=dict(summary_identity(cfg,self.req),read_op='3'*64,file_sha256='4'*64)
        sync=dict(self.query,action='sync',checkpoint=cp)
        run=dict(self.req,epoch=1)
        return root,sync,run

    def test_lease_renewal_deadline_and_contenders(self):
        from concurrent.futures import ThreadPoolExecutor
        from unittest.mock import patch
        root,sync,run=self.standby_setup(lease_seconds=12)
        primary='e'*32
        op=run['op']
        sync.update(primary_id=primary)
        run.update(primary_id=primary)
        beat=dict(self.query,action='heartbeat',primary_id=primary,epoch=1)
        tick=1_000_000_000
        with patch('windows_summary.time.monotonic_ns',return_value=tick) as clock:
            self.assertEqual(serve_one(root,sync)['lease_seconds'],12)
            clock.return_value=7*tick
            self.assertEqual(serve_one(root,dict(beat,primary_id='f'*32))['status'],'fenced')
            self.assertEqual(serve_one(root,beat)['status'],'renewed')
            with self.assertRaises(ValueError):
                serve_one(root,dict(beat,epoch=True))
            with self.assertRaises(ValueError):
                serve_one(root,dict(run,primary_id='f'*32),None)
            clock.return_value=19*tick-1
            self.assertEqual(serve_one(root,sync)['status'],'synced')
            self.assertEqual(standby_takeover(root,op,'a'*32)['election'],'waiting')
            clock.return_value+=1
            self.assertEqual(serve_one(root,beat)['status'],'fenced')
            self.assertEqual(serve_one(root,sync)['status'],'fenced')
            with self.assertRaises(ValueError):
                serve_one(root,run,None)
            with ThreadPoolExecutor(2) as pool:
                results=list(pool.map(lambda c: standby_takeover(root,op,c*32),'ab'))
            self.assertEqual(sorted(r['election'] for r in results),['lost','owner'])
            self.assertTrue(all(r['epoch']==2 and r['status']=='unknown' and 'receipt' not in r for r in results))
            winner=next(r for r in results if r['election']=='owner')
            self.assertEqual(standby_takeover(root,op,winner['candidate']),winner)
            self.assertEqual(serve_one(root,beat)['status'],'fenced')

    def test_takeover_before_admission_fences_delayed_primary(self):
        root,sync,run=self.standby_setup()
        op=run['op']
        def forbidden(*args):
            self.fail('fenced command reached inference')
        self.assertNotIn('owner',standby_takeover(root,op))
        for req in (run,self.req):
            with self.assertRaises(ValueError):
                serve_one(root,req,forbidden)
        self.assertEqual(serve_one(root,sync)['epoch'],1)
        with self.assertRaises(ValueError):
            serve_one(root,dict(sync,checkpoint=dict(sync['checkpoint'],file_sha256='5'*64)))
        result=standby_takeover(root,op)
        self.assertEqual((result['owner'],result['epoch'],result['status']),('windows-standby',2,'unknown'))
        self.assertEqual(serve_one(root,sync)['status'],'fenced')
        for req in (run,dict(run,epoch=2),self.req):
            with self.assertRaises(ValueError):
                serve_one(root,req,forbidden)
        self.assertEqual(standby_takeover(root,op),result)
        self.assertEqual(serve_one(root,self.query)['status'],'not_found')

    def test_standby_reconciles_admitted_worker_and_keeps_confirmed_copy(self):
        from concurrent.futures import ThreadPoolExecutor
        root,sync,run=self.standby_setup()
        serve_one(root,sync)
        op=run['op']
        started,release=threading.Event(),threading.Event()
        calls=[]
        def infer(cfg,request):
            calls.append(request['op'])
            started.set()
            if not release.wait(5):
                raise TimeoutError()
            return 'Order 8 units.'
        with ThreadPoolExecutor(3) as pool:
            primary=pool.submit(serve_one,root,run,infer)
            try:
                self.assertTrue(started.wait(5))
                self.assertEqual(serve_one(root,run,infer)['status'],'unknown')
                readers=[pool.submit(standby_takeover,root,op) for _ in range(2)]
                for f in readers:
                    row=f.result(timeout=5)
                    self.assertEqual((row['epoch'],row['status']),(2,'unknown'))
                with self.assertRaises(ValueError):
                    serve_one(root,run,infer)
            finally:
                release.set()
            final=primary.result(timeout=5)
        self.assertEqual(standby_takeover(root,op)['receipt'],final)
        (root/'receipts.sqlite3').rename(root/'worker-offline')
        self.assertEqual(standby_takeover(root,op)['receipt'],final)
        self.assertEqual(serve_one(root,self.query),final)
        self.assertFalse((root/'receipts.sqlite3').exists())
        self.assertEqual(calls,[op])

    def test_unverifiable_worker_cannot_confirm_standby(self):
        root,sync,run=self.standby_setup()
        serve_one(root,sync)
        row=serve_one(root,run,lambda *_:'Ready.')
        for damaged in (17,wire(dict(row,answer='different')),wire(dict(row,policy='8'*64))):
            with sqlite3.connect(root/'receipts.sqlite3') as db:
                db.execute('UPDATE ops SET receipt=? WHERE op=?',(damaged,run['op']))
            seen=standby_takeover(root,run['op'])
            self.assertEqual((seen['status'],seen['epoch']),('unknown',2))
            self.assertEqual(serve_one(root,sync)['status'],'fenced')
            self.assertNotIn('receipt',seen)
        (root/'receipts.sqlite3').rename(root/'worker-offline')
        self.assertEqual(standby_takeover(root,run['op'])['status'],'unknown')
        self.assertFalse((root/'receipts.sqlite3').exists())

    def test_installed_standby_cli_uses_local_checkpoint(self):
        root,sync,run=self.standby_setup()
        entry=root/'worker.py'
        shutil.copyfile(Path(__file__).resolve().parents[1]/'tools/windows_summary.py',entry)
        def cli(*args):
            return json.loads(subprocess.check_output([sys.executable,'-IB',str(entry),*args],timeout=8))
        serve_one(root,sync)
        self.assertEqual(cli('standby-list'),[dict(op=run['op'],epoch=1,status='unknown')])
        rejected=subprocess.run([sys.executable,'-IB',str(entry),'watch',run['op']],capture_output=True,timeout=5)
        self.assertEqual(rejected.returncode,2)
        self.assertEqual(cli('standby-list')[0]['epoch'],1)
        final=serve_one(root,run,lambda *_:'Ready.')
        self.assertEqual(cli('takeover',run['op'])['receipt'],final)
        self.assertEqual(cli('standby-list'),[dict(op=run['op'],epoch=2,status='confirmed')])
        self.assertEqual(cli('takeover','9'*64),dict(op='9'*64,deployment=self.cfg['id'],status='unknown'))

    def test_lookup_cannot_create_lost_ledger_or_change_identity(self):
        self.assertEqual(serve_one(self.root,self.query,None)['status'],'not_found')
        with self.assertRaises(ValueError):
            serve_one(self.root,dict(self.query,deployment='0'*32),None)
        db=self.root/'receipts.sqlite3'
        db.rename(self.root/'detached.sqlite3')
        for req in (self.query,self.req):
            with self.assertRaises(sqlite3.OperationalError):
                serve_one(self.root,req,None)
        self.assertFalse(db.exists())


if __name__=='__main__':
    unittest.main()
