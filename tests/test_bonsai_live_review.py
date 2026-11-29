"""Regression checks for live SSE, confirmed-only replay, and window-local views."""
import io
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from bonsai_stream import chunks
from inspect_lan_review import window_view
from lan_review import Source
from resident_checkpoint import receive

OP='a'*64
MODEL='bonsai2-27b'


def event(delta,reason=None):
    obj=dict(model=MODEL,choices=[dict(delta=delta,finish_reason=reason,index=0)])
    return b'data: '+json.dumps(obj).encode()+b'\r\n\r\n'


class StreamTests(unittest.TestCase):
    def test_content_only_and_termination(self):
        body=event(dict(reasoning_content='private'))+event(dict(content='12 cups'))+event({},'stop')
        self.assertEqual(list(chunks(io.BytesIO(body+b'data: [DONE]\n\n'),MODEL)),['12 cups'])
        for raw in (body, event({},'length'), event(dict(tool_calls=['unexpected'])),
                    b'data: [DONE]\n\n', event(dict(content='x')).replace(b'bonsai2-27b',b'other')):
            with self.assertRaises((EOFError,ValueError)):
                list(chunks(io.BytesIO(raw),MODEL))

    def test_no_second_generation_even_after_restart(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            args=dict(model=MODEL,port=1)
            original=dict(op=OP,action='generate',prompt='warehouse')
            tx,rx=socket.socketpair()
            with tx,rx,patch('bonsai_stream.generate',return_value=iter([(0,'one'),(1,' two'),(2,None)])) as model:
                source=Source(root,None,args)
                source.transmit(tx,original)
                first=[receive(rx) for _ in range(4)]
                self.assertEqual(first[-1]['type'],'end')
                restarted=Source(root,None,args)
                restarted.transmit(tx,original)
                self.assertEqual(receive(rx)['status'],'confirmed')
                for parent in (OP,'c'*64):
                    req=dict(action='replay',parent=parent,op=('b' if parent==OP else 'd')*64)
                    if parent==OP:
                        restarted.transmit(tx,req)
                        replay=[receive(rx) for _ in range(4)]
                        self.assertEqual([f.get('text') for f in first],[f.get('text') for f in replay])
                        self.assertEqual(replay[-1]['sha256'],first[-1]['sha256'])
                    else:
                        with self.assertRaises(ValueError): restarted.transmit(tx,req)
                        self.assertEqual(source.control(dict(action='id',op=req['op']))['status'],'unknown')
                model.assert_called_once()

    def test_tui_reads_saved_revision_without_model(self):
        import builtins
        import contextlib
        from launch_tui import Launcher
        with tempfile.TemporaryDirectory() as name:
            root=Path(name); directory=root/'reviews'/'win-27b'/'saved'
            directory.mkdir(parents=True)
            events=[dict(event='claimed',prefix='P',suffix='S',policy='stable'),
                    dict(event='received',version=1,text='two crates')]
            (directory/(OP+'.jsonl')).write_text(''.join(json.dumps(e)+'\n' for e in events))
            app=Launcher(root); app.current='win-27b'; app.default='win-27b'
            from types import SimpleNamespace
            app.profiles['win-27b']={}
            app.contexts['win-27b']=SimpleNamespace(active=False)
            screen=io.StringIO()
            with patch.object(app,'open'),patch.object(builtins,'input',side_effect=['/review-view '+OP+' 1','/quit']),contextlib.redirect_stdout(screen):
                app.run()
            self.assertIn('"mac_received": "two crates"',screen.getvalue())
            self.assertFalse(app.workers)

    def test_window_view_uses_observed_prefix(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name); session=root/'one'; session.mkdir()
            events=[dict(event='claimed',prefix='P',suffix='S',policy='stable'),
                    dict(event='received',version=1,text='12'),dict(event='draft_input',version=1),
                    dict(event='received',version=2,text='30'),dict(event='commit_input',body_version=2,version=3)]
            (session/(OP+'.jsonl')).write_text(''.join(json.dumps(e)+'\n' for e in events))
            first=window_view(root,OP,1)
            self.assertEqual(first['mac_received'],'12')
            self.assertEqual(first['mac_model_inputs'],[dict(version=1,action='draft',text='P12')])
            self.assertIsNone(first['windows_emitted'])
            with self.assertRaises(ValueError):window_view(root,'../elsewhere')

if __name__=='__main__':
    unittest.main()
