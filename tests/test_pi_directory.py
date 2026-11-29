"""E91 scorer regressions and an optional real Pi CLI wiring control."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from archive_pi_directory import body, extract, sse_trace, stage_scores
from bench_pi_directory import CASES, FIXTURES, case_workspace, run_pi


def action(i,name,args,result,error=False):
    return dict(id=str(i), name=name, arguments=args, receipt=result, is_error=error)


def turn(i,acts=(),seen=(),text='',stop='toolUse'):
    return dict(turn=i,actions=acts,input_receipts=[dict(id=str(k)) for k in seen],text=text,stop=stop)


class ScoringTests(unittest.TestCase):
    def test_same_batch_has_no_listing_in_input(self):
        listing = action(1,'bash',{'command':'ls inbox'},'note.txt\n')
        read = action(2,'read',{'path':'inbox/note.txt'},'ANSWER=CODE\n')
        row = stage_scores([turn(1,[listing,read]),turn(2,seen=[1,2],text='CODE',stop='stop')],'CODE','note.txt')
        self.assertTrue(row['full_path_read'] and row['exact_answer'])
        self.assertFalse(row['waited_for_listing'] or row['passed'])

    def test_wrong_path_and_explanatory_reply(self):
        read = action(1,'read',{'path':'inbox/unique.txt'},'ENOENT',True)
        row = stage_scores([turn(1,[read]),turn(2,seen=[1],text='Value is CODE',stop='stop')],'CODE','note.txt')
        self.assertTrue(row['contains_value'])
        self.assertFalse(row['exact_answer'] or row['full_path_read'] or row['first_full_path'])

    def test_sse_error_is_not_assistant_text(self):
        error = {'code':500,'message':'parser error','type':'server_error'}
        calls,text,finish,err = sse_trace({'response':'data: '+json.dumps({'error':error})+'\n\n'})
        self.assertEqual((calls,text,finish,err),([],'',None,error))
        self.assertFalse(stage_scores([turn(1,text='CODE',stop='error')],'CODE','note.txt')['contains_value'])


def wire_control(cli):
    def fixture_reply(_port,_route,req):
        receipts = [m for m in req['messages'] if m['role']=='tool']
        n = len(receipts)
        if n==0:
            name,args = 'bash',{'command':'ls inbox'}
        elif n==1:
            leaf = body(receipts[0]['content']).strip()
            assert leaf==FIXTURES[0][1]
            name,args = 'read',{'path':'inbox/'+leaf}
        if n<2:
            call = dict(index=0,id=f'control{n}',type='function',function=dict(name=name,arguments=json.dumps(args)))
            delta,finish = {'tool_calls':[call]},'tool_calls'
        else:
            assert n==2 and body(receipts[-1]['content']).strip()=='ANSWER='+FIXTURES[0][0]
            delta,finish = {'content':body(receipts[-1]['content']).strip().split('=')[1]},'stop'
        def chunk(payload,stop=None):
            return 'data: '+json.dumps(dict(id='control',object='chat.completion.chunk',model='xlam-1b',
                         choices=[dict(index=0,delta=payload,finish_reason=stop)]))+'\n\n'
        return 200,(chunk({'role':'assistant'})+chunk(delta)+chunk({},finish)+'data: [DONE]\n\n').encode()

    with tempfile.TemporaryDirectory() as temp, case_workspace('list_read',0) as workspace:
        folder = Path(temp)
        with patch('bench_pi_directory.measured_server',return_value=nullcontext(0)),patch('bench_pi_directory.post',fixture_reply):
            run_pi(cli.resolve(),Path(shutil.which('node')).resolve(),workspace,folder,{},CASES['list_read'])
        row = extract(folder,'list_read',0)
        assert row['passed'] and row['exact_answer'] and row['full_path_read'] and row['contains_value']
        assert row['first_full_path']==dict(turn=2,source='arguments',tool='read')
        print('PASS: real Pi bash ls, read, and paired receipts using directed SSE; three turns.')


if __name__=='__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--cli',type=Path)
    args = ap.parse_args()
    result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(ScoringTests))
    if not result.wasSuccessful():
        sys.exit(1)
    if args.cli:
        wire_control(args.cli)
