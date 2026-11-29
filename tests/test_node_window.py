import json
import io
from contextlib import redirect_stdout
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from unittest.mock import Mock

from test_linux_worker import certificates
from test_agentctl_repl import Fixture
from test_segment_cli import clean_env
from test_tool_names_cli import calls

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from node_files import Source, operation
from node_window import NodeWindow

T='a'*32+'-1'
NEXT='a'*32+'-2'


class Nodes(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        for name in ('work','source','controller','owner'):
            (self.base/name).mkdir(mode=0o700)
        pin=certificates(self.base)
        self.content='source bytes: 47\n'
        self.file=self.base/'work'/'report.md'
        self.file.write_text(self.content)
        (self.base/'work'/'private.md').write_text('outside grant')
        (self.base/'work'/'link.md').symlink_to(self.file)
        self.source=Source(SimpleNamespace(root=self.file.parent,executor=ROOT/'build/cxf-worker-read',
                             state=self.base/'source',allow_file=['report.md','link.md'],allow_client_sha256=pin,
                             cert=self.base/'server.pem',key=self.base/'server.key',ca=self.base/'ca.pem'))
        cfg=dict(host='127.0.0.1',port=1,server_name='worker.example.com',state=str(self.base/'controller'),
                 source_policy=self.source.policy,analyzer='native',cert=str(self.base/'controller.pem'),
                 key=str(self.base/'controller.key'),ca=str(self.base/'ca.pem'))
        self.spec=self.base/'cfg.json'; self.spec.write_text(json.dumps(cfg))
        self.seen=[]
        self.grant=patch.dict(os.environ,CXF_LAUNCH_STATE=str(self.base/'owner'))
        self.grant.start(); self.addCleanup(self.grant.stop)
        self.window=self.open()

    def open(self):
        w=NodeWindow(json.loads(self.spec.read_text()),{'model':'fixture'},lambda s:self.seen.append(s) or '47 units')
        self.addCleanup(w.close)
        w.remote=self.source.invoke
        return w

    def test_real_name_snapshot_and_replay(self):
        dispatch=self.window.dispatch
        for args in [('R','windows/report.md'),('A','mac/report.md'),('L','mac')]:
            self.assertEqual(dispatch(T,*args)[0],b'F')
        self.assertEqual(dispatch(T,'L','windows')[1],b'#list windows\nf report.md')
        for name in ['link.md','private.md','../report.md','invented.md']:
            self.assertEqual(dispatch(T,'R','windows/'+name)[0],b'F')
        self.assertEqual(dispatch(T,'R','windows/report.md')[0],b'O')
        self.file.write_text('edited after snapshot')
        self.assertEqual(dispatch(NEXT,'A','mac/report.md')[0],b'F')
        self.assertEqual(dispatch(T,'A','mac/report.md')[0],b'O')
        self.assertEqual(self.open().dispatch(T,'A','mac/report.md')[0],b'O')
        self.assertEqual(self.seen,[self.content])
        self.assertEqual(self.window.history(operation(T,'read','report.md'))[0]['status'],'confirmed')
        rows=self.window.history(T)
        self.assertEqual(rows[-1]['sha256'],rows[1]['sha256'])
        self.assertEqual(rows[-1]['parent_op'],rows[1]['op'])
        self.assertEqual((self.base/'controller'/'deliveries'/rows[-1]['op']/'report.md').read_text(),self.content)

    def test_lost_reply_and_missing_intent(self):
        def lost(req):
            self.source.invoke(req)
            raise ConnectionError('reply lost')
        self.window.remote=lost
        with self.assertRaises(ConnectionError):
            self.window.dispatch(T,'L','windows')
        w=self.open()
        with self.assertRaises(RuntimeError):
            w.dispatch(NEXT,'L','windows')
        self.assertEqual(w.dispatch(T,'L','windows')[0],b'U')
        with patch.object(w,'remote',wraps=w.remote) as queries:
            self.assertEqual(w.history(T)[0]['status'],'confirmed')
            self.assertEqual(queries.call_args.args[0],{'action':'id','op':operation(T,'list','.')})
        self.assertEqual(w.dispatch(T,'L','windows')[0],b'O')
        def unavailable(_): raise ConnectionError('no proof of dispatch')
        w.remote=unavailable
        with self.assertRaises(ConnectionError): w.dispatch(T,'R','windows/report.md')
        reopened=self.open()
        self.assertEqual(reopened.history(T)[1]['status'],'unknown')
        self.assertEqual(reopened.dispatch(T,'R','windows/report.md')[0],b'U')
        self.assertEqual(len(self.source.book.history(T)),1)

    def test_local_analysis_commits_offline_and_lookup_only_after_reconnect(self):
        w=self.window
        read_op=operation(T,'read','report.md')
        analysis_op=operation(T,'analyze','report.md')

        def analyze_offline(content):
            delivered=self.base/'controller'/'deliveries'/analysis_op/'report.md'
            self.assertEqual(delivered.read_text(),content)
            self.assertEqual(w.book.lookup(analysis_op)['status'],'unknown')
            self.seen.append(content)
            w.remote=unreachable
            return '47 units'

        def unreachable(req):
            self.assertEqual(req,{'action':'id','op':read_op})
            raise ConnectionError('source offline')

        w.analyze=analyze_offline
        with patch('node_files.subprocess.run',wraps=subprocess.run) as executor:
            self.assertEqual(w.dispatch(T,'L','windows')[0],b'O')
            self.assertEqual(w.dispatch(T,'R','windows/report.md')[0],b'O')
            self.assertEqual(w.dispatch(T,'A','mac/report.md')[0],b'O')
            committed,=w.history(analysis_op)
            self.assertEqual((committed['status'],committed['analysis'],committed['parent_op']),
                             ('confirmed','47 units',read_op))
            self.assertEqual(w.history(read_op)[0]['peer_lookup'],'unavailable')
            with patch.object(w,'remote',wraps=self.source.invoke) as online:
                for _ in range(2):
                    self.assertEqual(w.history(read_op),[self.source.book.lookup(read_op)])
                    self.assertEqual(w.history(analysis_op),[committed])
                self.assertEqual([c.args[0] for c in online.call_args_list],[{'action':'id','op':read_op}]*2)
            self.assertEqual(executor.call_count,2)  # one listing and one read
        self.assertEqual(self.seen,[self.content])

    def test_unknown_mac_analysis_is_never_repeated(self):
        self.window.dispatch(T,'L','windows')
        self.window.dispatch(T,'R','windows/report.md')
        def interrupted(s):
            self.seen.append(s)
            raise RuntimeError('connection dropped during analysis')
        self.window.analyze=interrupted
        with self.assertRaises(RuntimeError):
            self.window.dispatch(T,'A','mac/report.md')
        w=self.open()
        op=operation(T,'analyze','report.md')
        delivery=self.base/'controller'/'deliveries'/op/'report.md'
        self.assertEqual(delivery.read_text(),self.content)
        with patch.object(w,'remote',side_effect=AssertionError('Mac lookup contacted source')):
            for _ in range(2):
                receipt,=w.history(op)
                self.assertEqual((receipt['op'],receipt['status']),(op,'unknown'))
        self.assertEqual(w.dispatch(T,'A','mac/report.md')[0],b'U')
        self.assertEqual(self.seen,[self.content])

    def prepare_deferred(self):
        self.window.primary_ready=lambda:False
        self.window.dispatch(T,'L','windows')
        self.window.dispatch(T,'R','windows/report.md')
        self.assertEqual(self.window.dispatch(T,'A','mac/report.md'),(b'P',b''))
        return operation(T,'analyze','report.md')

    def test_final_only_claim_concurrency_and_reopen(self):
        op=self.prepare_deferred()
        second=self.open()
        self.assertEqual(second.resume_final(op,lambda:False,None)['status'],'waiting')
        started,release=threading.Event(),threading.Event()
        inputs,results=[],[]
        def chat(payload):
            inputs.append(json.loads(payload))
            started.set()
            if not release.wait(5): raise TimeoutError('missing competing check')
            return '47 units.'
        t=threading.Thread(target=lambda:results.append(self.window.resume_final(op,lambda:True,chat)))
        t.start()
        try:
            self.assertTrue(started.wait(5))
            self.assertEqual(second.resume_final(op,None,None)['status'],'unknown')
        finally:
            release.set()
            t.join(6)
        final,=results
        self.assertEqual((final['status'],final['parent_op'],final['answer']),('confirmed',op,'47 units.'))
        self.assertEqual(json.loads(inputs[0][-1]['content']),dict(analysis_op=op,analysis='47 units'))
        self.assertEqual(second.resume_final(op,None,None),final)
        with patch.object(second,'remote',side_effect=AssertionError('wrong ledger')):
            self.assertEqual(second.history(final['op']),[final])
        self.assertEqual(self.seen,[self.content])

    def test_uncertain_final_cannot_be_resent(self):
        op=self.prepare_deferred()
        def lose_response(_):
            raise ConnectionResetError('reply dropped')
        unknown=self.window.resume_final(op,lambda:True,lose_response)
        self.assertEqual(unknown['status'],'unknown')
        reopened=self.open()
        self.assertEqual(reopened.resume_final(op,None,None),unknown)
        self.assertEqual(reopened.history(unknown['op']),[unknown])

    def test_offline_lookup_checks_binding_and_answer_before_display(self):
        from node_window import local_summary
        profile={'model':'fixture'}
        cfg=json.loads(self.spec.read_text())
        parent=self.prepare_deferred()
        final=self.window.resume_final(parent,lambda:True,lambda _: '47 units.')
        op=final['op']
        final.pop('answer_sha256')
        with sqlite3.connect(self.window.book.path) as db:
            db.execute('UPDATE ops SET receipt=? WHERE op=?',(json.dumps(final),op))
        self.assertEqual(local_summary(cfg,profile,op),final)  # Older controller-only receipt.
        self.assertIsNone(local_summary(cfg,profile,parent))
        with self.assertRaisesRegex(ValueError,'different deployment'):
            local_summary(dict(cfg,source_policy='changed'),profile,op)
        with self.assertRaisesRegex(ValueError,'无法读取'):
            local_summary(dict(cfg,state=str(self.base/'owner')),profile,op)
        self.assertFalse((self.base/'owner'/'node-receipts.sqlite3').exists())
        with sqlite3.connect(self.window.book.path) as db:
            invalid=dict(final,deployment='9'*32,answer_sha256='0'*64)
            db.execute('UPDATE ops SET receipt=? WHERE op=?',(json.dumps(invalid),op))
        with self.assertRaisesRegex(ValueError,'无法核实'):
            local_summary(cfg,profile,op)

    def test_automatic_history_scopes_by_origin_and_filters_before_limiting(self):
        from node_window import local_window_finals
        w=self.window
        w.primary_ready=lambda:False
        cfg=json.loads(self.spec.read_text())
        profile={'model':'fixture'}
        finals=[]
        for idx,owner in enumerate(('A','A',None,'B','A'),1):
            task='b'*32+'-'+str(idx)
            w.window=owner
            w.dispatch(task,'L','windows')
            w.dispatch(task,'R','windows/report.md')
            self.assertEqual(w.dispatch(task,'A','mac/report.md')[0],b'P')
            parent=operation(task,'analyze','report.md')
            answer='identical text' if idx<5 else ''
            finals.append(w.resume_final(parent,lambda:True,lambda _:answer))
        self.assertEqual(finals[-1]['status'],'unknown')
        self.assertEqual(local_window_finals(cfg,profile,'A',32),finals[:2])
        self.assertEqual(local_window_finals(cfg,profile,'A',1),[finals[1]])
        self.assertEqual(local_window_finals(cfg,profile,'B',32),[finals[3]])
        self.assertEqual(local_window_finals(cfg,profile,'unrelated',32),[])
        with self.assertRaisesRegex(ValueError,'different deployment'):
            local_window_finals(dict(cfg,source_policy='changed'),profile,'A',32)
        with sqlite3.connect(w.book.path) as db:
            corrupt=dict(finals[1],answer='different content')
            db.execute('UPDATE ops SET receipt=? WHERE op=?',(json.dumps(corrupt),corrupt['op']))
        with self.assertRaisesRegex(ValueError,'无法核实'):
            local_window_finals(cfg,profile,'A',32)

    def test_reopened_node_window_uses_local_confirmation_then_connects_on_demand(self):
        from launch_tui import Launcher
        from node_files import Book, json_bytes, sha
        from node_window import controller_identity
        profile=dict(kind='service',ssh_host='fixture',port=8091,model='fixture')
        profiles={'win-27b':profile,'native':dict(kind='native',model='fixture.gguf')}
        owner=self.base/'owner'
        (owner/'windows.json').write_text(json.dumps(dict(default='win-27b',profiles=profiles)))
        state=self.base/'reopened'
        state.mkdir(mode=0o700)
        cfg=dict(json.loads(self.spec.read_text()),state=str(state))
        self.spec.write_text(json.dumps(cfg))
        _,binding=controller_identity(cfg,profile)
        book=Book(state,binding)
        policy=sha(json_bytes(binding))
        _,analysis=book.begin(T,'analyze','report.md','mac',policy)
        parent=book.finish(dict(analysis,status='confirmed',window='win-27b'))['op']
        _,row=book.begin(T,'summary',parent,'windows',policy)
        final=book.finish(dict(row,status='confirmed',model='fixture',parent_op=parent,
                               deployment='9'*32,answer='47 units.',answer_sha256=sha(b'47 units.')))
        _,pending=book.begin(NEXT,'summary',operation(NEXT,'analyze','report.md'),'windows',policy)
        for _ in range(2):
            boot=Launcher(owner,node_tools=('win-27b',self.spec))
            output=io.StringIO()
            def first_prompt(prompt):
                self.assertEqual(prompt,'win-27b> ')
                self.assertEqual(len(boot.history['win-27b']),1)
                self.assertIn(final['op'],output.getvalue())
                self.assertIn(final['answer'],output.getvalue())
                self.assertNotIn(pending['op'],output.getvalue())
                return '/quit'
            with patch('launch_tui.Worker',side_effect=AssertionError('offline startup contacted a backend')), \
                    patch('builtins.input',side_effect=first_prompt), redirect_stdout(output):
                boot.run()
        app=Launcher(owner,node_tools=('win-27b',self.spec))
        with patch('launch_tui.Worker',side_effect=ConnectionError('offline')) as start:
            app.open('win-27b',profile,True)
            for _ in range(2):
                self.assertEqual(app.receipts(final['op']),[final])
            start.assert_not_called()
            self.assertEqual(app.receipts(pending['op']),[dict(pending,peer_lookup='unavailable')])
            self.assertEqual(book.lookup(pending['op']),pending)
            start.assert_called_once()
        with patch('launch_tui.Worker') as start:
            self.assertIs(app.current_worker(),start.return_value)
            self.assertIs(app.current_worker(),start.return_value)
            start.assert_called_once()

    def test_summary_checkpoint_must_ack_before_dispatch(self):
        w=self.window
        w.cfg['windows_standby']=True
        w.peer=Mock(id='8'*32)
        w.approve=lambda prompt:True
        parent=self.prepare_deferred()
        op=operation(T,'summary',parent)
        w.peer.exchange.side_effect=[dict(op=op,deployment=w.peer.id,epoch=2,status='fenced'),
            dict(op=op,deployment=w.peer.id,status='not_found'),
            dict(op=op,deployment=w.peer.id,status='not_found')]
        self.assertEqual(w.resume_final(parent,lambda:True,None)['status'],'unknown')
        self.assertEqual(w.resume_final(parent,None,None)['status'],'unknown')
        requests=[c.args[0] for c in w.peer.exchange.call_args_list]
        self.assertEqual([r['action'] for r in requests],['sync','id','id'])
        cp=requests[0]['checkpoint']
        self.assertEqual(cp['parent_op'],parent)
        self.assertEqual(cp['read_op'],operation(T,'read','report.md'))
        self.assertNotIn('analysis',cp)
        self.assertEqual(self.seen,[self.content])

    def test_lease_ttl_disagreement_only_queries_original_id(self):
        w=self.window
        w.cfg.update(windows_standby=True,windows_lease_seconds=12)
        w.peer=Mock(id='8'*32)
        w.approve=lambda _:True
        parent=self.prepare_deferred()
        op=operation(T,'summary',parent)
        w.peer.exchange.side_effect=[dict(op=op,deployment=w.peer.id,epoch=1,status='synced',lease_seconds=24),
            dict(op=op,deployment=w.peer.id,status='not_found')]
        self.assertEqual(w.resume_final(parent,lambda:True,None)['status'],'unknown')
        sync,lookup=(c.args[0] for c in w.peer.exchange.call_args_list)
        self.assertEqual((sync['action'],sync['op'],len(sync['primary_id'])),('sync',op,32))
        self.assertEqual(lookup,dict(action='id',op=op))
        w.peer.run_with_heartbeat.assert_not_called()

    def test_windows_confirmation_must_match_and_pass_policy(self):
        from windows_summary import digest
        w=self.window
        w.peer=Mock(id='9'*32)
        w.approve=lambda prompt:True
        parent=self.prepare_deferred()
        summary_op=operation(T,'summary',parent)
        valid=dict(deployment=w.peer.id,task=T,op=summary_op,action='summary',node='windows',
                   model=w.primary_model,parent_op=parent,policy=w.policy,analysis_sha256=digest(b'47 units'),
                   answer='47.',answer_sha256=digest(b'47.'),status='confirmed')
        w.peer.exchange.side_effect=[ConnectionError(),dict(valid,op='2'*64)]
        self.assertEqual(w.resume_final(parent,lambda:True,None)['status'],'unknown')
        self.assertEqual([c.args[0]['action'] for c in w.peer.exchange.call_args_list],['run','id'])
        w.peer.exchange.side_effect=None
        for field in ('parent_op','task','policy','model','deployment','analysis_sha256','answer_sha256'):
            w.peer.exchange.return_value=dict(valid,**{field:'wrong'})
            self.assertEqual(w.history(summary_op)[0]['status'],'unknown')
        w.peer.exchange.return_value=dict(op=summary_op,deployment=w.peer.id,status='not_found')
        self.assertEqual(w.resume_final(parent,None,None)['peer_lookup'],'not_found')
        w.peer.exchange.return_value=valid
        w.approve=lambda prompt:False
        self.assertEqual(w.history(summary_op)[0]['status'],'unknown')
        w.approve=lambda prompt:True
        self.assertEqual(w.history(summary_op)[0]['answer'],'47.')
        self.assertEqual(w.resume_final(parent,None,None)['status'],'confirmed')
        self.assertTrue(all(c.args[0]=={'action':'id','op':summary_op} for c in w.peer.exchange.call_args_list[1:]))
        self.assertEqual(self.seen,[self.content])

    def test_reconnected_window_queries_only_its_original_intent(self):
        from concurrent.futures import ThreadPoolExecutor
        from launch_tui import Launcher
        from node_files import Book,json_bytes,sha
        from node_window import controller_identity,local_window_finals,reconcile_window_summary
        cfg=dict(json.loads(self.spec.read_text()),windows_summary='8'*32,state=str(self.base/'recovery'))
        Path(cfg['state']).mkdir(mode=0o700)
        profile=dict(kind='service',port=8091,model='fixture',ssh_host='fixture')
        owner=self.base/'owner'
        profiles={'A':profile,'native':dict(kind='native',model='fixture.gguf')}
        (owner/'windows.json').write_text(json.dumps(dict(default='A',profiles=profiles)))
        self.spec.write_text(json.dumps(cfg))
        _,binding=controller_identity(cfg,profile)
        policy=sha(json_bytes(binding))
        book=Book(Path(cfg['state']),binding)
        _,analysis=book.begin(T,'analyze','report.md','mac',policy)
        parent=analysis['op']
        book.finish(dict(analysis,status='confirmed',window='A',summary_deployment=cfg['windows_summary'],analysis='47'))
        self.assertEqual(local_window_finals(cfg,profile,'A',32,status='unknown'),[])
        _,intent=book.begin(T,'summary',parent,'windows',policy)
        op=intent['op']
        self.assertEqual(local_window_finals(cfg,profile,'A',32,status='unknown'),[intent])
        self.assertEqual(local_window_finals(cfg,profile,'B',32,status='unknown'),[])
        confirmed=dict(op=op,task=T,action='summary',node='windows',parent_op=parent,policy=policy,
                       model='fixture',deployment=cfg['windows_summary'],analysis_sha256=sha(b'47'),
                       status='confirmed',answer='47 units',answer_sha256=sha(b'47 units'))
        def lookup():
            return reconcile_window_summary(cfg,profile,'A',op,lambda _:True)
        with patch('node_window.Peer.exchange') as exchange:
            for config,name in [(cfg,'B'),(dict(cfg,windows_summary='0'*32),'A')]:
                with self.assertRaisesRegex(ValueError,'部署不符'):
                    reconcile_window_summary(config,profile,name,op,lambda _:True)
            exchange.assert_not_called()
            unknown={k:v for k,v in confirmed.items() if k not in ('answer','answer_sha256')}
            def pending():
                return local_window_finals(cfg,profile,'A',32,status='unknown')
            for reply in [dict(confirmed,status='unknown'),dict(unknown,status='unknown',model='wrong'),
                          dict(confirmed,status='not_found'),dict(confirmed,status='unverifiable'),
                          dict(confirmed,answer_sha256='0'*64)]:
                exchange.return_value=reply
                self.assertEqual(lookup()['status'],'unknown')
                self.assertEqual(pending(),[intent])
            exchange.return_value=confirmed
            self.assertEqual(reconcile_window_summary(cfg,profile,'A',op,lambda _:False)['status'],'unknown')
            exchange.side_effect=ConnectionError('offline')
            self.assertEqual(lookup()['peer_lookup'],'unavailable')
            self.assertEqual(pending(),[intent])
            exchange.side_effect=None
            exchange.return_value=dict(unknown,status='unknown')
            approve=Mock(side_effect=AssertionError('no answer to approve'))
            for _ in range(2):
                self.assertEqual(reconcile_window_summary(cfg,profile,'A',op,approve),intent)
                self.assertEqual(pending(),[dict(intent,peer_lookup='unknown')])
            approve.assert_not_called()
            self.assertEqual(book.lookup(op),intent)
            with sqlite3.connect(book.path) as db:
                self.assertEqual(db.execute('SELECT op,deployment FROM summary_peer_unknown').fetchall(),
                                 [(op,cfg['windows_summary'])])
            # A reachable peer may have committed since the last observed unknown.
            exchange.reset_mock()
            app=Launcher(owner,node_tools=('A',self.spec))
            with redirect_stdout(io.StringIO()):
                app.open('A',profile,True)
            self.assertIsNone(app.recovery_thread)
            exchange.assert_not_called()
            # Race an explicit TUI lookup with a second reader of the same intent.
            both=threading.Barrier(2)
            def simultaneous(_):
                both.wait(timeout=5)
                return confirmed
            exchange.side_effect=simultaneous
            with patch('launch_tui.approve_recovered_summary',return_value=True) as approve_answer, \
                    ThreadPoolExecutor(max_workers=2) as pool:
                manual=pool.submit(app.receipts,op)
                parallel=pool.submit(lookup)
                first,=manual.result(timeout=8)
                second=parallel.result(timeout=8)
            approve_answer.assert_called_once()
            self.assertEqual(exchange.call_count,2)
            self.assertEqual(first,second)
            self.assertEqual(first,book.lookup(op))
            self.assertEqual(first['answer'],confirmed['answer'])
            self.assertTrue(all(c.args==({'action':'id','op':op},) for c in exchange.call_args_list))
            exchange.reset_mock()
            self.assertEqual(lookup(),first)
            offline=Launcher(owner,node_tools=('A',self.spec))
            with redirect_stdout(io.StringIO()), patch('launch_tui.Worker',side_effect=AssertionError('offline')):
                offline.open('A',profile,True)
                offline.restore_summaries('A',profile,cfg)
                self.assertEqual(offline.receipts(op),[first])
            self.assertIsNone(offline.recovery_thread)
            entry,=offline.history['A']
            self.assertIn(first['answer'],entry)
            self.assertIn(op,entry)
            exchange.assert_not_called()

    def test_final_needs_confirmed_unsent_analysis_from_this_deployment(self):
        self.window.dispatch(T,'L','windows')
        self.window.dispatch(T,'R','windows/report.md')
        self.window.dispatch(T,'A','mac/report.md')
        for op in (operation(T,'read','report.md'),operation(T,'analyze','report.md'),'f'*64):
            with self.assertRaises(ValueError):
                self.window.resume_final(op,None,None)

    def test_reopen_after_verified_answer_before_controller_commit(self):
        from windows_summary import digest
        w=self.window
        w.peer=Mock(id='9'*32)
        w.approve=lambda prompt:True
        parent=self.prepare_deferred()
        op=operation(T,'summary',parent)
        reply=dict(op=op,task=T,node='windows',action='summary',deployment=w.peer.id,parent_op=parent,
                   model=w.primary_model,policy=w.policy,analysis_sha256=digest(b'47 units'),
                   status='confirmed',answer='47.',answer_sha256=digest(b'47.'))
        w.peer.exchange.return_value=reply
        with patch.object(w.book,'finish',side_effect=InterruptedError) as finish:
            with self.assertRaises(InterruptedError):
                w.resume_final(parent,lambda:True,None)
            self.assertEqual(finish.call_args.args[0]['answer'],'47.')
        self.assertEqual(w.book.lookup(op)['status'],'unknown')
        reopened=self.open()
        reopened.peer=w.peer
        reopened.approve=w.approve
        reopened.peer.exchange.side_effect=[ConnectionError(),dict(reply,answer_sha256='0'*64),reply]
        for reason in ('unavailable','invalid'):
            receipt,=reopened.history(op)
            self.assertEqual((receipt['status'],receipt['peer_lookup']),('unknown',reason))
            self.assertNotIn('answer',reopened.book.lookup(op))
        final,=reopened.history(op)
        self.assertEqual((final['answer'],final['op'],final['status']),('47.',op,'confirmed'))
        self.assertEqual(reopened.history(op),[final])
        requests=[c.args[0] for c in reopened.peer.exchange.call_args_list]
        self.assertEqual((requests[0]['action'],requests[0]['op']),('run',op))
        self.assertEqual(requests[1:],[dict(action='id',op=op)]*3)
        self.assertEqual(self.seen,[self.content])

    def test_online_ledger_owns_final_after_three_real_c_tool_rounds(self):
        from windows_summary import digest
        w=self.window
        w.primary_ready=lambda:True
        w.peer=Mock(id='9'*32)
        w.approve=lambda prompt:True
        fixture=Fixture([calls((tool,arg)) for tool,arg in [
            ('fs_list','windows'),('fs_read','windows/report.md'),('llm_local','mac/report.md')]])
        self.addCleanup(fixture.close)
        cfg=self.base/'empty.json'
        cfg.write_text('{}')
        env=clean_env()
        env.update(CXF_LLM_URL=fixture.url,CXF_LLM_MODEL='fixture')
        run=subprocess.run([str(ROOT/'build/agentctl'),'--config',str(cfg),'--repl','--model-scope','local',
                            '--node-worker-socket',w.socket,'--rounds','8'],input='file task\n/quit\n',
                           capture_output=True,text=True,timeout=10,env=env,check=True)
        self.assertEqual(len(fixture.bodies),3)
        self.assertIn('failed 0',run.stderr)
        listing,read,analysis=w.book.history()
        self.assertEqual((analysis['final_dispatch'],analysis['summary_deployment']),('not_sent',w.peer.id))
        op=operation(listing['task'],'summary',analysis['op'])
        valid=dict(deployment=w.peer.id,task=listing['task'],op=op,action='summary',node='windows',
                   model=w.primary_model,parent_op=analysis['op'],policy=w.policy,analysis_sha256=digest(b'47 units'),
                   status='confirmed',answer='47.',answer_sha256=digest(b'47.'))
        def run_then_disconnect(req):
            self.assertEqual(w.book.lookup(op)['status'],'unknown')
            if req['action']=='run':
                self.assertEqual(req['analysis_op'],analysis['op'])
                raise ConnectionResetError()
            self.assertEqual(req,dict(action='id',op=op))
            return {**{k:v for k,v in valid.items() if k not in ('answer','answer_sha256')},'status':'unknown'}
        w.peer.exchange.side_effect=run_then_disconnect
        self.assertEqual(w.resume_final(analysis['op'],lambda:True,None)['status'],'unknown')
        self.assertEqual(w.history(op)[0]['status'],'unknown')
        with sqlite3.connect(w.book.path) as db:
            self.assertEqual(db.execute('SELECT op,deployment FROM summary_peer_unknown').fetchall(),[(op,w.peer.id)])
        w.peer.exchange.side_effect=None
        w.peer.exchange.return_value=valid
        self.assertEqual(w.resume_final(analysis['op'],None,None)['answer'],'47.')
        self.assertEqual(w.history(op)[0]['answer'],'47.')
        self.assertEqual([c.args[0]['action'] for c in w.peer.exchange.call_args_list],['run','id','id','id'])
        self.assertEqual(self.seen,[self.content])

    def test_committed_read_reconciles_by_original_id_without_reexecution(self):
        self.window.dispatch(T,'L','windows')
        op=operation(T,'read','report.md')

        def drop_reply(req):
            self.assertEqual(self.source.invoke(req)['status'],'confirmed')
            raise ConnectionError('read reply lost after commit')

        with patch('node_files.subprocess.run',wraps=subprocess.run) as executor:
            self.window.remote=drop_reply
            with self.assertRaises(ConnectionError):
                self.window.dispatch(T,'R','windows/report.md')
            w=self.open()
            self.assertEqual(w.book.lookup(op)['status'],'unknown')
            with patch.object(w,'remote',wraps=self.source.invoke) as queries:
                for _ in range(2):
                    self.assertEqual(w.history(op),[self.source.book.lookup(op)])
                self.assertEqual([c.args[0] for c in queries.call_args_list],[{'action':'id','op':op}]*2)
            self.assertEqual(w.book.lookup(op)['status'],'confirmed')
            executor.assert_called_once()
        self.assertEqual(self.seen,[])

    def test_c_dispatch_catalog_and_no_batch_or_hidden_call(self):
        for response in [calls(('fs_list','windows'),('fs_read','windows/report.md')),
                         calls(('agent_step','x')),calls(('fs_write_apply','mac/output.txt\nx'))]:
            fixture=Fixture([response]); self.addCleanup(fixture.close)
            env=clean_env()
            env.update(CXF_LLM_URL=fixture.url,CXF_LLM_MODEL='fixture')
            cfg=self.base/'empty.json';cfg.write_text('{}')
            r=subprocess.run([str(ROOT/'build/agentctl'),'--config',str(cfg),'--model-scope','local',
                              '--node-worker-socket',self.window.socket],input='file task\n',text=True,
                             env=env,capture_output=True,timeout=8)
            self.assertEqual(r.returncode,1,r.stderr)
            self.assertEqual({t['function']['name'] for t in fixture.bodies[0]['tools']},{'fs_read','fs_list','llm_local'})
            self.assertEqual(self.window.book.history(),[])

    def test_summary_policy_preflight_is_local_and_rejects_protected_text(self):
        fixture=Fixture([]); self.addCleanup(fixture.close)
        env=clean_env()
        env.update(CXF_LLM_URL=fixture.url,CXF_LLM_MODEL='fixture')
        cfg=self.base/'empty.json';cfg.write_text('{}')
        texts=['47 units','sk-'+'x'*24]
        commands=['/check-chat-json '+json.dumps([dict(role='user',content=s)]) for s in texts]
        with open(os.devnull,'wb') as notified:
            result=subprocess.run([str(ROOT/'build/agentctl'),'--config',str(cfg),'--repl','--repl-notify-fd',
                                   str(notified.fileno()),'--model-scope','cloud','--cloud-egress','workspace',
                                   '--node-worker-socket',self.window.socket],input='\n'.join(commands+['/quit','']),
                                  text=True,capture_output=True,env=env,pass_fds=(notified.fileno(),),check=True,timeout=8)
        responses=[json.loads(line) for line in result.stdout.splitlines() if line.startswith('{')]
        self.assertEqual(responses[0],{'allowed':True})
        self.assertIn('error',responses[1])
        from launch_tui import approve_recovered_summary
        self.assertEqual([approve_recovered_summary('fixture',[dict(role='user',content=t)]) for t in texts],
                         [True,False])
        self.assertFalse(fixture.bodies)

    def test_changed_or_partial_input_refused(self):
        self.window.dispatch(T,'L','windows')
        self.file.write_text('x'*5000)
        self.assertEqual(self.window.dispatch(T,'R','windows/report.md')[0],b'F')
        self.assertEqual(self.window.dispatch(T,'A','mac/report.md')[0],b'F')
        self.assertFalse(self.seen)


if __name__=='__main__':
    unittest.main()
