#!/usr/bin/env python3
"""Exercise startup, per-window routing/retention and cache invalidation."""
from contextlib import contextmanager, ExitStack, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import launch_tui as ui
import native_launcher as native
import ssh_service as transport
from run_inference_gateway import DEMO_REPLY
from test_launch_native import terminal


class LocalService(BaseHTTPRequestHandler):
    def reply(self, body):
        wire = json.dumps(body).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(wire)))
        self.end_headers()
        self.wfile.write(wire)

    def do_GET(self):
        if self.path == '/v1/models':
            self.reply({'data':[{'id':'test-model'}]})
        else:
            self.send_error(404)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.bodies.append(body)
        if body['messages'][-1]['content'] == 'HTTP_FAILURE':
            self.send_error(503)
            return
        self.reply({'choices':[{'message':{'role':'assistant','content':'SERVICE_ANSWER'}}]})

    def log_message(self,*args):
        pass


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.state = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(patch.dict(os.environ, CXF_LAUNCH_STATE=str(self.state)))
        self.server = self.stack.enter_context(ThreadingHTTPServer(('127.0.0.1',0),LocalService))
        self.server.bodies = []
        Thread(target=self.server.serve_forever,daemon=True).start()
        self.stack.callback(self.server.shutdown)

    def run_ui(self, lines):
        r = subprocess.run([str(ROOT/'cxf.command')], input='\n'.join(lines)+'\n',capture_output=True,
                           text=True,timeout=45,env=dict(os.environ,CXF_LAUNCH_STATE=str(self.state)))
        self.assertEqual(r.returncode,0,r.stderr)
        return r.stdout

    def test_switch_preload_resume_and_save(self):
        out = self.run_ui(['2','work',str(self.server.server_port),'test-model','LOCAL_ONLY',
                           '/preload','3','cloud','3','/windows','/use cloud','CLOUD_ONLY','/use work',
                           'second local task','/quit'])
        self.assertIn('cloud 已预加载，当前窗口 work',out)
        self.assertIn(DEMO_REPLY,out)
        returned = out.rsplit('── work',1)[1]
        self.assertIn('LOCAL_ONLY',returned)
        self.assertIn('#2 ticks',returned)
        self.assertNotIn('CLOUD_ONLY',returned)
        self.assertNotIn(DEMO_REPLY,returned)
        self.assertEqual(len(self.server.bodies),2)
        self.assertNotIn('CLOUD_ONLY',json.dumps(self.server.bodies))
        saved = (self.state/'windows.json').read_text()
        self.assertNotIn('LOCAL_ONLY',saved)
        self.assertEqual(json.loads(saved)['default'],'work')
        self.assertEqual((self.state/'windows.json').stat().st_mode & 0o777,0o600)
        out = self.run_ui(['/windows','/quit'])
        self.assertNotIn('选择后端 >',out)
        self.assertNotIn('SERVICE_ANSWER',out)
        self.assertIn('cloud · gateway · 未加载',out)

    def test_failure_keeps_current_and_recovers_at_startup(self):
        port = str(self.server.server_port)
        out = self.run_ui(['2','work',port,'test-model','/new','2','broken',port,'wrong','/windows','/quit'])
        self.assertIn('模型列表未找到 wrong',out)
        self.assertEqual(list(json.loads((self.state/'windows.json').read_text())['profiles']),['work'])
        self.server.shutdown()
        self.server.server_close()
        out = self.run_ui(['/new','3','cloud','3','hello','/quit'])
        self.assertIn('启动未就绪',out)
        self.assertIn('无法访问',out)
        self.assertIn(DEMO_REPLY,out)

    def test_three_chats_resume_with_only_their_own_messages(self):
        port = str(self.server.server_port)
        windows = ('first', 'second', 'third')
        steps = []
        for i, name in enumerate(windows):
            if i:
                steps.append('/new')
            steps.extend(['2', name, port, 'test-model', '/chat', name + ' only'])
            if i == 0:
                steps.append('second turn')
        for name in windows:
            steps.extend(['/use ' + name, 'recall'])
        self.run_ui([*steps, '/quit'])
        self.assertEqual(len(self.server.bodies), 7)
        for name, body in zip(windows, self.server.bodies[-3:]):
            turns = [(m['role'], m['content']) for m in body['messages'][1:]]
            expected = [('user', name + ' only'), ('assistant', 'SERVICE_ANSWER')]
            if name == 'first':
                expected.extend([('user','second turn'), ('assistant','SERVICE_ANSWER')])
            self.assertEqual(turns, [*expected, ('user', 'recall')])

    def test_owned_server_select_reuse_and_cleanup_on_mismatch(self):
        stops = []
        @contextmanager
        def owned(profile, env, wd):
            child = Mock()
            child.poll.return_value = None
            try:
                yield child, self.server.server_port
            finally:
                stops.append(profile['model'])

        model_file = self.state/'demo.gguf'
        model_file.touch()
        profile = dict(kind='llama-server', model='test-model', gguf=str(model_file), runtime=str(self.state))
        app = ui.Launcher(self.state)
        with patch.object(ui, 'local_server', side_effect=owned) as start:
            app.open('test', profile, True)
            try:
                app.open('test', profile, True)
                self.assertEqual(start.call_count, 1)
                with self.assertRaisesRegex(ValueError, '模型列表未找到'):
                    app.open('mismatch', dict(profile,model='wrong'), True)
                self.assertEqual(stops, ['wrong'])
                worker = app.workers['test']
                worker.server.poll.return_value = 1
                with self.assertRaisesRegex(RuntimeError, 'llama-server 已退出'):
                    worker.send('unsent')
                self.assertEqual(self.server.bodies, [])
            finally:
                app.workers['test'].close()
            self.assertEqual(stops, ['wrong','test-model'])

    def test_ssh_attach_checks_model_and_owns_only_transport(self):
        exits = []
        @contextmanager
        def forward(host, port, env):
            self.assertEqual((host, port), ('test-host', 8091))
            tunnel = Mock()
            tunnel.poll.return_value = None
            try:
                yield tunnel, self.server.server_port
            finally:
                exits.append(host)

        profile = {'kind':'service', 'ssh_host':'test-host', 'port':8091, 'model':'test-model'}
        app = ui.Launcher(self.state)
        with patch.object(ui, 'ssh_service', side_effect=forward) as attach:
            app.open('attached', profile, True)
            self.addCleanup(app.workers['attached'].close)
            self.assertEqual(self.server.bodies, [])
            app.open('attached', profile, True)
            self.assertEqual(attach.call_count, 1)
            with self.assertRaisesRegex(ValueError, '模型列表未找到'):
                app.open('wrong', dict(profile, model='wrong-model'), True)
            self.assertEqual(exits, ['test-host'])
            self.assertEqual(app.current, 'attached')
            old = app.workers['attached']
            self.assertRegex(old.send('/status'), r'model-scope 2, net-scope \d+, cloud-egress 1')
            ctx = app.contexts['attached']
            ctx.submit(old, 'first')
            old.tunnel.poll.return_value = 1
            with self.assertRaisesRegex(RuntimeError, 'SSH 转发已断开'):
                ctx.submit(old, 'unsent')
            app.open('attached', profile, True)
            try:
                ctx.submit(app.workers['attached'], 'second')
            finally:
                app.workers['attached'].close()
            self.assertIs(ctx, app.contexts['attached'])
            self.assertEqual(len(self.server.bodies), 2)
            self.assertEqual([m['content'] for m in self.server.bodies[-1]['messages'][1:]],
                             ['first', 'SERVICE_ANSWER', 'second'])
        self.assertEqual(len(exits), 3)

    def test_final_restores_owned_tunnel_on_original_port_before_text_post(self):
        ports=[]
        @contextmanager
        def forward(host,port,env,*,local_port=None):
            self.assertEqual((host,port),('test-host',8091))
            ports.append(local_port)
            tunnel=Mock()
            tunnel.poll.return_value=None
            yield tunnel,self.server.server_port
        profile=dict(kind='service',ssh_host='test-host',port=8091,model='test-model')
        op='a'*64
        def resume(original,ready,chat):
            self.assertEqual(original,op)
            self.assertTrue(ready())
            return chat(json.dumps([dict(role='user',content=original)]).encode())
        with patch.object(ui,'ssh_service',side_effect=forward):
            worker=ui.Worker(profile,self.state)
            try:
                pid=worker.process.pid
                worker.tunnel.poll.return_value=1
                worker.nodes=Mock()
                worker.nodes.resume_final.side_effect=resume
                self.assertEqual(worker.resume_final(op),'SERVICE_ANSWER')
                self.assertEqual(worker.process.pid,pid)
            finally:
                worker.close()
        self.assertEqual(ports,[None,self.server.server_port])
        body,=self.server.bodies
        self.assertNotIn('tools',body)
        self.assertEqual(body['messages'][-1]['content'],op)

    def test_online_summary_is_shown_before_next_window_command(self):
        profile=dict(kind='service',ssh_host='fixture',port=8091,model='test-model')
        (self.state/'windows.json').write_text(json.dumps(dict(default='A',profiles={'A':profile})))
        launcher=ui.Launcher(self.state)
        worker=Mock(profile=profile,gateway=False)
        def send(line):
            worker.nodes.last_task='task'
            return 'tool round complete'
        worker.send.side_effect=send
        worker.nodes.book.history.return_value=[dict(node='mac',action='analyze',status='confirmed',
                                                      final_dispatch='not_sent',op='analysis-id')]
        worker.resume_final.return_value=dict(status='confirmed',op='summary-id',answer='47 units.')
        output=io.StringIO()
        def commands():
            yield 'analyze a file'
            self.assertIn('[A 最终答复] 47 units.',output.getvalue())
            self.assertIn('[汇总回执] summary-id confirmed',output.getvalue())
            yield '/quit'
        with patch.object(ui,'Worker',return_value=worker), patch('builtins.input',side_effect=commands()), redirect_stdout(output):
            launcher.run()
        worker.resume_final.assert_called_once_with('analysis-id')
        worker.watch_final.assert_not_called()

    def test_receipt_lookup_restores_one_answer_to_the_named_window(self):
        profile=dict(kind='service',ssh_host='fixture',port=8091,model='test-model')
        (self.state/'windows.json').write_text(json.dumps(dict(default='A',profiles={'A':profile,'B':profile})))
        launcher=ui.Launcher(self.state)
        worker=Mock(profile=profile,gateway=False)
        op='9'*64
        pending=dict(op=op,action='summary',status='unknown')
        final=dict(pending,status='confirmed',answer='47 units.')
        worker.nodes.history.side_effect=[[pending],[final],[final]]
        out=io.StringIO()
        def commands():
            yield '/receipts '+op
            self.assertNotIn('最终答复]',out.getvalue())
            yield '/receipts '+op
            yield '/receipts '+op
            self.assertEqual(out.getvalue().count('[A 最终答复] 47 units.'),1)
            yield '/history A'
            self.assertEqual(out.getvalue().count('[A 最终答复] 47 units.'),2)
            yield '/history B'
            self.assertNotIn('47 units.',out.getvalue().rsplit('── B ·',1)[-1])
            yield '/quit'
        with patch.object(ui,'Worker',return_value=worker), patch('builtins.input',side_effect=commands()), redirect_stdout(out):
            launcher.run()
        self.assertEqual([c.args for c in worker.nodes.history.call_args_list],[(op,)]*3)
        worker.resume_final.assert_not_called()
        worker.send.assert_not_called()

    def test_recovery_stops_on_unconfirmed_reply_and_on_window_shutdown(self):
        launcher=ui.Launcher(self.state)
        launcher.current='A'
        self.addCleanup(launcher.stop_recovery)
        row=dict(op='9'*64,status='unknown')
        with patch('node_window.local_window_finals',side_effect=[[],[row],[],[row]]), \
                patch('node_window.reconcile_window_summary',return_value=row) as lookup, \
                patch.object(ui,'Worker',side_effect=AssertionError('unexpected model attachment')), redirect_stdout(io.StringIO()):
            launcher.restore_summaries('A',dict(model='fixture'),{})
            launcher.recovery_thread.join(5)
            self.assertFalse(launcher.recovery_thread.is_alive())
            lookup.assert_called_once()
            self.assertFalse(launcher.history)
            launcher.restore_summaries('A',dict(model='fixture'),{})
            launcher.stop_recovery()
            lookup.assert_called_once()

    def test_reconnect_records_peer_unknown_and_next_boot_skips_the_watcher(self):
        intent=dict(op='7'*64,status='unknown')
        with patch('node_window.local_window_finals',side_effect=[
                    [],[intent],[],[dict(intent,peer_lookup='unknown')]]), \
                patch('node_window.reconcile_window_summary',side_effect=[
                    dict(intent,peer_lookup='unavailable'),intent]) as lookup, \
                patch.object(ui,'Worker',side_effect=AssertionError('unexpected model attachment')):
            for boot in (1,2):
                launcher=ui.Launcher(self.state)
                launcher.current='win-27b'
                self.addCleanup(launcher.stop_recovery)
                screen=io.StringIO()
                with redirect_stdout(screen):
                    launcher.restore_summaries('win-27b',dict(model='fixture'),{})
                    if boot==1:
                        launcher.recovery_thread.join(8)
                        self.assertFalse(launcher.recovery_thread.is_alive())
                        self.assertIn('等待自动查账',screen.getvalue())
                    else:
                        self.assertIsNone(launcher.recovery_thread)
                        self.assertIn('/receipts '+intent['op'],screen.getvalue())
                        self.assertNotIn('等待自动查账',screen.getvalue())
                self.assertEqual(lookup.call_count,2)
                self.assertTrue(all(call.args[3]==intent['op'] for call in lookup.call_args_list))
                self.assertNotIn('最终答复]',screen.getvalue())
                self.assertFalse(launcher.history)

    def test_workspace_grant_pins_one_ssh_window_and_directory(self):
        profile = dict(kind='service',ssh_host='fixture',port=8091,model='test-model')
        (self.state/'windows.json').write_text(json.dumps(dict(default='A',profiles={'A':profile,'B':profile})))
        workspace = self.state/'project'
        workspace.mkdir()
        flags = ['--write',str(workspace),'--test-command','true']
        app = ui.Launcher(self.state,flags,ssh_workspace=('A',workspace))
        with self.assertRaisesRegex(ValueError,'写目录'):
            ui.Launcher(self.state,['--write',str(self.state)],ssh_workspace=('A',workspace))
        with self.assertRaisesRegex(ValueError,'SSH 服务窗口'):
            ui.Launcher(self.state,ssh_workspace=('missing',workspace))
        @contextmanager
        def forward(*_):
            t=Mock()
            t.poll.return_value=None
            yield t,self.server.server_port
        with patch.object(ui,'ssh_service',side_effect=forward):
            try:
                app.open('A',profile,True)
                app.workers['A'].send('first')
                names=[t['function']['name'] for t in self.server.bodies[-1]['tools']]
                self.assertIn('fs_write_apply',names)
                self.assertIn('test_run',names)
                app.open('B',profile,True)
                app.workers['B'].send('other')
                self.assertFalse(self.server.bodies[-1].get('tools'))
                app.open('A',dict(profile,port=8092),True)
                app.workers['A'].send('changed deployment')
                self.assertFalse(self.server.bodies[-1].get('tools'))
                app.open('local',dict(kind='service',port=self.server.server_port,model='test-model'),True)
                app.workers['local'].send('separate local window')
                local_names=[t['function']['name'] for t in self.server.bodies[-1].get('tools',[])]
                self.assertNotIn('fs_write_apply',local_names)
                self.assertNotIn('test_run',local_names)
            finally:
                for w in app.workers.values():
                    w.close()

    def test_ssh_alias_and_port_are_validated_before_connecting(self):
        for host, port in [('-V',8091), ('bad alias',8091), ('ok',0), ('ok',65536)]:
            with self.subTest(host=host, port=port), self.assertRaises(ValueError):
                with ui.ssh_service(host, port, {}):
                    self.fail('unexpected SSH connection')

    def test_ssh_failed_bind_never_attaches_to_port(self):
        master = Mock()
        master.poll.return_value = None
        refused = subprocess.CompletedProcess([], 1, stderr=b'bind: Address already in use')
        with patch.object(transport.subprocess, 'Popen', return_value=master), \
             patch.object(transport.Path, 'is_socket', return_value=True), \
             patch.object(transport.subprocess, 'run', return_value=refused):
            with self.assertRaisesRegex(RuntimeError, 'SSH 转发失败'):
                with ui.ssh_service('test-host', 8091, {}):
                    self.fail('port collision exposed another listener')
        master.terminate.assert_called_once_with()

    def test_gateway_first_run_and_wrong_bridge(self):
        out = self.run_ui(['3','bad','1',str(self.server.server_port),'/new','3','demo','3','hello','/quit'])
        self.assertIn('HTTP 404',out)
        self.assertEqual(len(self.server.bodies),0)
        self.assertIn(DEMO_REPLY,out)
        self.assertEqual(json.loads((self.state/'windows.json').read_text())['default'],'demo')

    def test_edit_send_snapshot_reset_and_restart(self):
        seeded = [{'role':'user','content':'first\nline'}, {'role':'assistant','content':'old "reply"'},
                  {'role':'user','content':'follow\u200dup'}]
        messages = [{'role':'system','content':'只用中文'}, *seeded]
        port = str(self.server.server_port)
        out = self.run_ui(['2','work',port,'test-model','/ctx set '+json.dumps(seeded),
                           '/prompt 只用中文','/context','/snapshot 基线','/send','second','/snapshot 基线',
                           '/ctx set [{"role":"tool","content":"bad"}]','/snapshot','/reset',
                           'agent-only','/restore 基线','/send','/quit'])
        self.assertIn('同名快照已存在',out)
        self.assertIn('system 只能放在开头',out)
        self.assertIn('快照：基线',out)
        self.assertIn('"role": "assistant"',out)
        first, follow, agent, restored = self.server.bodies
        self.assertEqual(first['messages'],messages)
        self.assertNotIn('tools',first)
        self.assertEqual(follow['messages'],[*messages,{'role':'assistant','content':'SERVICE_ANSWER'},
                                            {'role':'user','content':'second'}])
        self.assertEqual(agent['messages'][-1],{'role':'user','content':'agent-only'})
        self.assertNotIn('first',json.dumps(agent['messages']))
        self.assertIn('tools',agent)
        self.assertEqual(first,restored)
        snap, = self.state.rglob('基线.local.json')
        self.assertEqual(snap.stat().st_mode & 0o777,0o600)
        self.assertNotIn('first',(self.state/'windows.json').read_text())
        self.run_ui(['/restore 基线','/send','/quit'])
        self.assertEqual(self.server.bodies[-1],first)

    def test_chat_isolation_and_policy(self):
        port = str(self.server.server_port)
        secret = 'sk-'+'x'*24
        out = self.run_ui(['2','work',port,'test-model','/prompt 私有提示','local only','/snapshot 本地',
                           '/new','3','demo','3','/restore 本地','/chat','gateway only','/use work',
                           '/ctx','/ctx set [{"role":"user","content":"'+secret+'"}]','/send',
                           '/ctx set [{"role":"system","content":"'+secret+'"},{"role":"user","content":"ok"}]',
                           '/send','/reset','/chat','fresh','/quit'])
        self.assertIn('当前窗口没有该快照',out)
        self.assertIn(DEMO_REPLY,out)
        self.assertEqual(out.count('消息未通过数据策略'),2)
        self.assertEqual(len(self.server.bodies),2)
        self.assertNotIn('gateway only',str(self.server.bodies))
        self.assertNotIn('私有提示',str(self.server.bodies[-1]))

    def test_editor_and_invalid_edit_preserve_draft(self):
        c = ui.WindowContext(self.state,'work',{'kind':'service'})
        expected = [{'role':'user','content':'多行\n草稿'}]
        editor = self.state/'editor.py'
        editor.write_text('import sys\nfrom pathlib import Path\nPath(sys.argv[1]).write_bytes('+
                          repr(json.dumps(expected).encode())+')')
        with patch.dict(os.environ, {'VISUAL':f'{sys.executable} {editor}'}):
            c.command('/ctx','external')
            self.assertEqual(c.messages,expected)
            editor.write_text('import sys\nfrom pathlib import Path\nPath(sys.argv[1]).write_text("broken")')
            with self.assertRaises(ValueError):
                c.command('/ctx','external')
        self.assertEqual(c.messages,expected)

    def test_failed_or_oversize_send_leaves_history_intact(self):
        out = self.run_ui(['2','work',str(self.server.server_port),'test-model','/chat',
                           'HTTP_FAILURE','x'*17000,'  preserve spaces  ','/quit'])
        self.assertIn('HTTP 503',out)
        self.assertIn('请先编辑精简上下文',out)
        first, second = self.server.bodies
        self.assertEqual(first['messages'][-1]['content'],'HTTP_FAILURE')
        self.assertEqual(second['messages'],[first['messages'][0],{'role':'user','content':'  preserve spaces  '}])

    def test_builtin_editor_pty(self):
        self.run_ui(['2','work',str(self.server.server_port),'test-model','/quit'])
        env = dict(os.environ,CXF_LAUNCH_STATE=str(self.state),VISUAL='/missing-editor',EDITOR='/missing-editor')
        with terminal(env,raw_keys=True,timeout=10) as (until,line,keys):
            until('work> ')
            line('');until('上下文编辑器')
            keys('\r');until('回车换行')
            keys('应当丢弃');keys('\x1b')
            until('上下文编辑器')
            keys('\x1b');until('work> ')
            self.assertFalse(self.server.bodies)
            line('');until('上下文编辑器')
            keys('\r');until('回车换行')
            body = '中文首行\n\n/send\n\t末行  '
            keys('\x1b[200~'+body+'\x1b[201~')
            keys('\t\r');until('上下文编辑器')
            keys('\r');until('确认发送到')
            keys('\x1b');until('上下文编辑器')
            self.assertFalse(self.server.bodies)
            keys('\r');until('确认发送到')
            keys('\r');until('work·chat> ')
            self.assertEqual(len(self.server.bodies),1)
            self.assertEqual(self.server.bodies[0]['messages'][-1],{'role':'user','content':body})

    def test_raw_json_repair_preview_and_send(self):
        self.run_ui(['2','work',str(self.server.server_port),'test-model','/quit'])
        env = dict(os.environ,CXF_LAUNCH_STATE=str(self.state))
        with terminal(env,raw_keys=True,timeout=10) as (until,line,keys):
            until('work> ');line('/ctx json');until('原始 JSON')
            incomplete = '[\n{"content":"中\\n文","role":"user"}'
            keys('\x01\x1b[200~'+incomplete+'\x1b[201~\t\r')
            until('JSON 第 2 行')
            self.assertFalse(self.server.bodies)
            # Fix the missing delimiter in-place, without re-entering the rest.
            keys(']\t\r');until('首改第 1 条')
            keys('\r');until('确认发送到')
            self.assertFalse(self.server.bodies)
            keys('\r');output=until('work·chat> ')
            self.assertNotIn('[Native KV]',output)
            self.assertEqual(len(self.server.bodies),1)
            self.assertEqual(self.server.bodies[0]['messages'],[{'role':'user','content':'中\n文'}])
            line('/ctx');self.assertIn('SERVICE_ANSWER',until('work·chat> '))

    def test_editor_arrow_keys_replace_undo_and_save(self):
        self.run_ui(['2','work',str(self.server.server_port),'test-model','/quit'])
        env = dict(os.environ,CXF_LAUNCH_STATE=str(self.state))
        with terminal(env,raw_keys=True,timeout=10) as (until,line,keys):
            until('work> ');line('');until('上下文编辑器')
            keys('\x1b[B\x1bOB\r');until('回车换行')
            # Select all, replace by paste, delete the last character, undo.
            keys('\x01\x1b[200~新的提示\n请简短。\x1b[201~\x7f\x1a\t\r')
            until('上下文编辑器')
            keys('\x1bOB'*3+'\r')
            until('work·chat> ')
            self.assertFalse(self.server.bodies)
            line('test');until('work·chat> ')
            self.assertEqual(self.server.bodies[0]['messages'][0],
                             {'role':'system','content':'新的提示\n请简短。'})


class EditorDraftTests(unittest.TestCase):
    def test_json_format_and_semantic_prefix(self):
        from launcher_context import decode_document
        ctx = ui.WindowContext(Path('.'),'work',{'kind':'service'})
        question = {'role':'user','content':'中 文\n'}
        ctx.replace([ctx.messages[0],question])
        worker = Mock()
        worker.chat.return_value = 'answer'
        ctx.submit(worker)
        raw = json.dumps([dict(reversed(list(m.items()))) for m in ctx.last_sent],indent=2,ensure_ascii=True)
        self.assertIn('全部消息相同',ctx.prefix_note(decode_document(raw.encode())))
        self.assertIn('首改第 2 条',ctx.prefix_note([ctx.last_sent[0],dict(question,content='中文\n')]))
        self.assertIn('尾部删除 1 条',ctx.prefix_note(ctx.last_sent[:1]))
        self.assertIn('尾部新增 1 条',ctx.prefix_note(ctx.messages))
        for doc in ('[{"role":"user","role":"assistant","content":"x"}]',
                    '{"model":"test","messages":[]}', '[{"role":"tool","content":"x"}]'):
            with self.assertRaises(ValueError):
                decode_document(doc.encode())

    def test_menu_edits_undo_snapshots_and_discard(self):
        from context_editor import compose
        with tempfile.TemporaryDirectory() as d:
            ctx = ui.WindowContext(Path(d),'work',{'kind':'service'})
            original = list(ctx.messages)
            changes = iter(['写消息','修改已有消息',1,'编辑正文','撤销上一步','保存快照',
                            '修改已有消息',1,'删除消息','删除','恢复快照',0,'保存草稿并返回'])
            screen = Mock()
            def choose(title, options, selected=0):
                value = next(changes)
                return options.index(value) if isinstance(value,str) else value
            screen.choose.side_effect = choose
            screen.text.side_effect = ['第一版','第二版','基线']
            action, messages = compose(screen,ctx,'work')
            self.assertEqual(action,'save')
            self.assertEqual(messages,[*original,{'role':'user','content':'第一版'}])
            self.assertEqual(messages,ctx.load_snapshot('基线'))
            self.assertEqual(ctx.messages,original)
            self.assertFalse(ctx.active)
            changes = iter(['恢复快照',0,None,'继续编辑',None,'放弃修改'])
            self.assertIsNone(compose(screen,ctx,'work'))
            self.assertFalse(ctx.active)
            self.assertEqual(ctx.messages,original)


class CacheTests(unittest.TestCase):
    def test_inputs_failure_and_corrupt_binary(self):
        with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
            root = Path(td); sdk=root/'sdk'; rt=root/'runtime'; inc=sdk/'include/llama.h'
            stack.enter_context(patch.dict(os.environ, CXF_LAUNCH_STATE=str(root/'state')))
            inc.parent.mkdir(parents=True);inc.touch();rt.mkdir()
            for p in (rt/'llama-server', rt/'libllama.dylib',root/'model.gguf'):
                p.touch()
            builder=root/'builder.py'
            builder.write_text('''from pathlib import Path
import sys
out=Path(sys.argv[sys.argv.index('--out')+1])
sdk=Path(sys.argv[sys.argv.index('--sdk')+1])
p=out/'agentctl-native'
p.write_text('binary')
p.chmod(0o700)
(out/'a.d').write_text(f'a.o: {sdk}/include/llama.h\\n')
''')
            subprocess.run(['git','init','-q',str(sdk)],check=True)
            subprocess.run(['git','-C',str(sdk),'-c','user.name=test','-c','user.email=test@example.com',
                            '-c','commit.gpgSign=false','commit','-q','--allow-empty','-m','fixture'],check=True)
            stack.enter_context(patch.object(native,'ROOT',root))
            stack.enter_context(patch.object(native,'BUILDER',builder))
            args=(sdk,rt,root/'model.gguf')
            def run():
                with redirect_stdout(io.StringIO()) as log:
                    binary=native.native_binary(*args)
                return binary,log.getvalue()
            binary,log=run()
            self.assertIn('正在构建',log)
            first=binary.stat().st_ino
            self.assertIn('缓存命中',run()[1])
            self.assertEqual(binary.stat().st_ino,first)
            from file_gc import inventory
            from file_ownership import Owner, state_dir
            with Owner('second-window') as consumer:
                self.assertEqual(native.native_binary(*args, owner=consumer), binary)
                rows = {r['path']:r for r in inventory(binary.parent,state_dir())['entries']}
                self.assertEqual(rows[binary.name]['references'], [consumer.name])
            rows = {r['path']:r for r in inventory(binary.parent,state_dir())['entries']}
            self.assertEqual(rows[binary.name]['status'], 'reclaimable')
            self.assertEqual(rows['inputs.json']['status'], 'reclaimable')
            inc.write_text('changed header')
            self.assertIn('正在构建',run()[1])
            (rt/'libllama.dylib').write_text('changed runtime')
            self.assertIn('正在构建',run()[1])
            binary.write_text('broken')
            self.assertIn('正在构建',run()[1])
            builder.write_text('raise SystemExit(1)')
            with self.assertRaises(subprocess.CalledProcessError):
                run()
            self.assertEqual(binary.read_text(),'binary')


if __name__=='__main__':
    unittest.main()
