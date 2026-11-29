"""Real xLAM acceptance: structured response, actual host execution, rendered receipt, TUI switch."""
import argparse
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread

from test_quantized_agent_tools import ROOT, PROMPTS, SYSTEM, received, run_case
from bench_tool_model_tasks import GOAL
sys.path.insert(0, str(ROOT / 'tools'))
from launch_tui import Launcher, health
from local_llama_server import local_server

ALIAS = 'xlam-1b'


def post(port, route, data):
    conn = HTTPConnection('127.0.0.1', port, timeout=90)
    try:
        conn.request('POST', route, body=json.dumps(data).encode(), headers={'Content-Type':'application/json'})
        reply = conn.getresponse()
        return reply.status, reply.read()
    finally:
        conn.close()


@contextmanager
def recorded_requests(port, *, prepare=None):
    records = []
    errors = []

    class Recorder(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == '/v1/chat/completions'
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            if prepare is not None:
                try:
                    body = prepare(body)
                except Exception as exc:
                    errors.append(exc)
                    self.send_error(500, 'test request verification failed')
                    return
            status, response = post(port, self.path, body)
            records.append((body, status, json.loads(response)))
            self.send_response(status)
            self.send_header('Content-Length', str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, *_):
            pass

    with HTTPServer(('127.0.0.1', 0), Recorder) as recorder:
        thread = Thread(target=recorder.serve_forever)
        thread.start()
        try:
            yield recorder.server_port, records
        finally:
            recorder.shutdown()
            thread.join()
        if errors:
            raise errors[0]


def wire_gate(profile, root):
    env = {k:v for k,v in os.environ.items() if not k.startswith(('CXF_', 'LLAMA_ARG_'))}
    with local_server(profile, env, root) as (proc, port):
        health(port, ALIAS, False, require_model=True)
        with recorded_requests(port) as (relay, records):
            env.update(CXF_LLM_SYSTEM=SYSTEM, CXF_LLM_MODEL=ALIAS,
                       CXF_LLM_URL=f'http://127.0.0.1:{relay}/v1/chat/completions')
            trace = root / 'trace'
            p = subprocess.run([str(ROOT/'build/agentctl'),'--root',str(root),'--trace',str(trace),
                                '--model-scope','local','--rounds','6'], cwd=root, env=env,
                               input=PROMPTS['named_read']+'\n',capture_output=True,text=True,timeout=120,check=True)
        assert all(status == 200 for _, status, _ in records) and len(records) >= 2
        first = records[0][2]['choices'][0]['message']['tool_calls'][0]['function']
        assert first['name']=='fs_read' and json.loads(first['arguments']) == {'args':'note.txt'}
        second = records[1][0]
        previous, receipt = second['messages'][-2:]
        call = previous['tool_calls'][0]
        assert previous['role']=='assistant' and call['function']['name']==first['name']
        assert receipt['role']=='tool' and receipt['tool_call_id']==call['id']
        assert any(name=='fs.read' and arg=='note.txt' and value==receipt['content']
                   for name,arg,value in received(trace.read_bytes()))
        status, body = post(port, '/apply-template', second)
        assert status == 200
        rendered = json.loads(body)['prompt']
        token = 'ORCHID-294'
        assert token not in str(records[0][0]) and token in p.stdout
        assert '<|im_start|>tool\n'+receipt['content'].rstrip() in rendered
    assert proc.poll() is not None
    return dict(structured_tool=first['name'], host_tool='fs.read', real_file_read=True,
                paired_receipt=True, rendered_tool_role=True, answer_contains_value=True,
                server_reaped=True, model_requests=len(records))


def directory_diagnostics(profile, root):
    # Re-generate the first raw completion from the exact prompt, without dispatch.
    cases = {}
    with local_server(profile, {}, root) as (_, port):
        for case, prompt in [('list_read', PROMPTS['list_read']), ('goal_only', GOAL)]:
            with tempfile.TemporaryDirectory() as temp, recorded_requests(port) as (relay, records):
                row = run_case(ROOT/'build/agentctl',None,None,'list_read',0,Path(temp),
                               service=(relay,ALIAS),prompt=prompt,decoy=case=='goal_only')
            request, status, _ = records[0]
            code, body = post(port, '/apply-template', request)
            assert code == 200
            code, body = post(port, '/completion', {'prompt':json.loads(body)['prompt'],
                              'temperature':0,'n_predict':192,'cache_prompt':False})
            assert code == 200
            raw = json.loads(body)['content'].strip()
            cases[case] = dict(fixture=1, first_http_status=status, host_calls=row['calls'],
                               raw_completion=raw)
    return cases


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--profiles', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    profiles = json.loads(a.profiles.read_text())['profiles']
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        root = folder/'workspace'
        root.mkdir()
        (root/'note.txt').write_text('ANSWER=ORCHID-294\n')
        gate = wire_gate(profiles[ALIAS], root)
        gate['directory_diagnostics'] = directory_diagnostics(profiles[ALIAS], root)
        state = Launcher(folder/'state')
        state.save('tool-1.7b', profiles['tool-1.7b'], True)
        state.save(ALIAS, profiles[ALIAS], False)
        commands = ['/use '+ALIAS, '/agent', PROMPTS['named_read'], '/use tool-1.7b',
                    '/close '+ALIAS, '/windows', '/quit']
        env = {k:v for k,v in os.environ.items() if not k.startswith('CXF_')}
        p = subprocess.run([str(ROOT/'cxf.command')], input='\n'.join(commands)+'\n',
                           env=dict(env,CXF_ROOT=str(root),CXF_LAUNCH_STATE=str(state.folder)),
                           text=True,capture_output=True,timeout=180,check=True)
        assert 'ORCHID-294' in p.stdout and 'failed 0' in p.stdout and '未完成：' not in p.stdout, p.stdout
        assert '* tool-1.7b · native · 已加载' in p.stdout and '  xlam-1b · llama-server · 未加载' in p.stdout, p.stdout
        gate.update(tui_entry='cxf.command', switched_back=True, tui_answer_contains_value=True,
                    window_unloaded=True)
    a.out.write_text(json.dumps(gate, indent=2)+'\n')
    print(gate)


if __name__ == '__main__':
    main()
