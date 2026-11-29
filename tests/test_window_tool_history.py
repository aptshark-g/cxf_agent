"""Window-level acceptance through the actual launcher, files and sandboxed test command."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import unittest

from test_agentctl_repl import tool_call
from test_agent_foundation import Local, execute, response

ROOT = Path(__file__).resolve().parents[1]


class WindowHistory(unittest.TestCase):
    def test_second_turn_receipt_requires_matching_wire_id(self):
        from test_bonsai_window_lan import assess, SECOND
        turns=[dict(file='RED',dispatch=[],receipts=[]) for _ in range(2)]
        result={'role':'tool','tool_call_id':'c2','content':'#test exit=0 signal=0 timeout=0 io_error=0 bytes=11\nTESTED_BLUE'}
        msg={'role':'assistant',**tool_call('test_run')}
        msg['tool_calls'][0]['id']='c2'
        wire=[dict(messages=[{'role':'user','content':SECOND+'\n'},msg,result],calls=[],tools=['test_run'])]
        self.assertTrue(assess(turns,wire,True,'BLUE')['paired_test_receipt'])
        result['tool_call_id']='c1'
        self.assertFalse(assess(turns,wire,True,'BLUE')['paired_test_receipt'])

    def test_provider_failure_after_commit_and_later_edit(self):
        def write(value):
            return 200, {'choices':[{'message':{'role':'assistant',**tool_call('fs_write_apply','unit.txt\n'+value)}}]}
        model = Local([write('BLUE'), (503,b'provider unavailable'),
                       write('GREEN'), (200,response('已更新')), write('BLUE'), (200,response('已查回执'))])
        try:
            with tempfile.TemporaryDirectory() as work:
                target = Path(work,'unit.txt')
                target.write_text('RED')
                proc = execute(model,work,'改为蓝色\n继续改为绿色\n核查之前的写入\n/quit\n',
                               ['--model-scope','local','--agent-history','--write',work],repl=True)
                self.assertEqual(proc.returncode,0,proc.stderr)
                self.assertEqual(target.read_bytes(),b'GREEN')
                self.assertIn('skipped already committed write',proc.stderr)
                self.assertEqual(len(model.bodies),6)
                prior = model.bodies[2]['messages']
                self.assertEqual(prior[-2]['content'],'wrote 4\n')
                self.assertEqual(prior[-2]['tool_call_id'],prior[-3]['tool_calls'][0]['id'])
                self.assertIn('#fail',model.bodies[-1]['messages'][-1]['content'])
        finally:
            model.close()

    @unittest.skipUnless(sys.platform=='darwin','requires the macOS test.run kernel sandbox')
    def test_edit_switch_test_duplicate_and_reset(self):
        first = '把 answer.txt 改为 BLUE'
        second = '给刚才改的文件跑测试'
        different_window = '另一个窗口的独立任务'
        edit = tool_call('fs_write_apply', 'answer.txt\nBLUE')
        check = tool_call('test_run')
        answers = [edit, '已修改', '其他窗口回复', check, '检查完成',
                   edit, '沿用先前回执', '全新回复']
        records = []

        class Provider(BaseHTTPRequestHandler):
            def send_json(self, data):
                payload = json.dumps(data).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def do_GET(self):
                self.send_json({'status':'ready'})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                answer = answers[len(records)]
                records.append(body['messages'])
                message = answer if isinstance(answer,dict) else {'content':answer}
                self.send_json({'choices':[{'message':{'role':'assistant',**message}}]})

            def log_message(self,*args):
                pass

        with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(('127.0.0.1',0),Provider) as server:
            t = Thread(target=server.serve_forever,daemon=True)
            t.start()
            try:
                base = Path(tmp)
                work = base/'work'
                work.mkdir()
                target = work/'answer.txt'
                target.write_text('RED')
                profile = {'kind':'service','port':server.server_port,'model':'fixture'}
                (base/'windows.json').write_text(json.dumps({'profiles':{'A':profile,'B':profile},'default':'A'}))
                command = 'test "$(cat answer.txt)" = BLUE && printf TESTED_BLUE'
                lines = [first,'/use B',different_window,'/use A',second,'再次提出相同写入','/reset','新任务','/quit']
                proc = subprocess.run([str(ROOT/'cxf.command'),'--write',str(work),'--test-command',command],
                                      input='\n'.join(lines)+'\n',text=True,capture_output=True,timeout=40,
                                      env=dict(os.environ,CXF_ROOT=str(work),CXF_LAUNCH_STATE=str(base)))
                self.assertEqual(proc.returncode,0,proc.stderr)
                self.assertIn('skipped already committed write',proc.stdout)
                self.assertEqual(target.read_bytes(),b'BLUE')
                audit = subprocess.check_output([str(ROOT/'cxf.sh'),'gc','--dry-run','--registered','--json'],
                                                env=dict(os.environ,CXF_LAUNCH_STATE=str(base)),text=True)
                book = json.loads(audit)
                self.assertFalse(book['issues'])
                receipts = {Path(r['path']):r['status'] for r in book['entries']}
                self.assertEqual(receipts[target.resolve()], 'retained')
                self.assertIn('宿主保留的工作区路径', [r['reason'] for r in book['entries'] if Path(r['path'])==target.resolve()])
                for prefix in ('cxf-window-', 'cxf-exec-'):
                    private = [v for p,v in receipts.items() if p.name.startswith(prefix)]
                    self.assertTrue(private)
                    self.assertEqual(set(private), {'absent'})
            finally:
                server.shutdown()
                t.join()
        self.assertEqual(len(records),len(answers))
        def history(i):
            return [m for m in records[i] if m['role']!='system']
        self.assertEqual(history(2),[{'role':'user','content':different_window}])
        prior = history(3)
        self.assertEqual([m['role'] for m in prior],['user','assistant','tool','assistant','user'])
        self.assertEqual([prior[0]['content'],prior[3]['content'],prior[4]['content']],[first,'已修改',second])
        call = prior[1]['tool_calls'][0]
        self.assertEqual(call['function']['name'],'fs_write_apply')
        self.assertEqual(json.loads(call['function']['arguments']),{'args':'answer.txt\nBLUE'})
        self.assertEqual(prior[2],{'role':'tool','tool_call_id':call['id'],'content':'wrote 4\n'})
        tested = history(4)
        self.assertEqual(tested[-2]['tool_calls'][0]['function']['name'],'test_run')
        self.assertNotEqual(tested[-1]['tool_call_id'],call['id'])
        self.assertEqual(tested[-1]['tool_call_id'],tested[-2]['tool_calls'][0]['id'])
        self.assertIn('#test exit=0 signal=0 timeout=0 io_error=0',tested[-1]['content'])
        self.assertIn('TESTED_BLUE',tested[-1]['content'])
        self.assertIn('#fail',history(6)[-1]['content'])
        self.assertEqual(history(7),[{'role':'user','content':'新任务'}])


if __name__=='__main__':
    unittest.main()
