"""E91: run Pi's default agent against the local E90 xLAM service on Mac."""
import argparse
from contextlib import contextmanager
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import platform
import shutil
import secrets
import subprocess
import tempfile
from threading import Thread

from bench_directory_prompts import CASES
from bench_xlam_service import ALIAS, XLAM, measured_server
from test_quantized_agent_tools import FIXTURES, ROOT, case_workspace, digest
from test_xlam_service import post

REFERENCE = ROOT/'docs/evidence/directory-prompt-forms-20261126.json'
DEFAULT_TOOLS = {'bash','read','edit','write'}
MAX_CALLS = 6


@contextmanager
def capture(port):
    """Buffer each SSE response verbatim. This experiment does not measure latency."""
    records = []
    class Proxy(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != '/v1/chat/completions':
                self.send_error(404)
                return
            body = self.rfile.read(int(self.headers['Content-Length']))
            request = json.loads(body)
            if len(records) >= MAX_CALLS:
                status = 400
                response = b'{"error":{"message":"E91 six model calls used"}}'
            else:
                status, response = post(port, self.path, request)
            records.append(dict(request=request,status=status,response=response.decode()))
            self.send_response(status)
            self.send_header('Content-Type','text/event-stream' if response.startswith(b'data:') else 'application/json')
            self.send_header('Content-Length',str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, *_):
            pass

    with HTTPServer(('127.0.0.1',0),Proxy) as server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            yield server.server_port, records
        finally:
            server.shutdown()
            worker.join()


def pi_args(node, cli, workspace, state, port, prompt):
    # All four default tools run as shipped. Restrict this fixture at the OS boundary.
    package_root = next(p for p in cli.parents if p.name=='node_modules')
    seatbelt = ['(version 1)','(deny default)','(import "dyld-support.sb")',
                '(allow process-exec process-fork file-read-metadata sysctl-read)',
                '(allow mach-lookup (global-name "com.apple.system.logger"))',
                f'(allow network-outbound (remote tcp "localhost:{port}"))']
    for path in ('/System','/usr','/bin','/sbin','/private/etc',node,package_root,workspace):
        seatbelt.append('(allow file-read* file-map-executable (subpath '+json.dumps(str(path))+'))')
    seatbelt.extend(['(allow file-read* file-write* (subpath '+json.dumps(str(state))+'))',
                     '(allow file-read* file-write* (literal "/dev/null") (literal "/dev/urandom") (literal "/dev/random"))'])
    return ['/usr/bin/sandbox-exec','-p','\n'.join(seatbelt),str(node),str(cli),
            '--mode','json','--offline','--no-session','--provider','e91','--model',ALIAS,prompt]


def run_pi(cli, node, workspace, folder, profile, prompt):
    with tempfile.TemporaryDirectory(prefix='e91-pi-',dir='/private/tmp') as raw_state:
        state = Path(raw_state).resolve()
        agent = state/'agent'
        agent.mkdir()
        env = dict(HOME=str(state),TMPDIR=str(state),PATH='/usr/bin:/bin:/usr/sbin:/sbin',
                   PI_CODING_AGENT_DIR=str(agent),SHELL='/bin/bash',LANG='en_US.UTF-8',TERM='dumb')
        with measured_server(profile,folder) as upstream, capture(upstream) as (port,wire):
            model = dict(id=ALIAS,contextWindow=4096,maxTokens=192,samplingParams={'temperature':0,'max_tokens':192})
            # Pi requires an authentication field for a custom provider. The loopback recorder ignores it.
            provider = dict(baseUrl=f'http://127.0.0.1:{port}/v1',api='openai-completions',apiKey=secrets.token_hex(16),
                            compat=dict(supportsDeveloperRole=False,maxTokensField='max_tokens'),models=[model])
            (agent/'models.json').write_text(json.dumps({'providers':{'e91':provider}}))
            (agent/'settings.json').write_text(json.dumps({'compaction':{'enabled':False},'retry':{'enabled':False}}))
            proc = subprocess.run(pi_args(node,cli,workspace.resolve(),state,port,prompt),cwd=workspace,
                                  env=env,capture_output=True,text=True,timeout=120,stdin=subprocess.DEVNULL)
        (folder/'events.jsonl').write_text(proc.stdout)
        (folder/'stderr').write_text(proc.stderr)
        (folder/'wire.json').write_text(json.dumps(wire,ensure_ascii=False))
        meta = dict(workspace=str(workspace.resolve()),state=str(state),exit=proc.returncode)
        (folder/'meta.json').write_text(json.dumps(meta))
        if not wire:
            raise RuntimeError(f'Pi sent no model request. Inspect {folder}/stderr and events.jsonl.')
        for rec in wire:
            req = rec['request']
            assert req['model']==ALIAS and req['stream'] and req['temperature']==0 and req['max_tokens']==192
            assert {t['function']['name'] for t in req['tools']}==DEFAULT_TOOLS
            assert req['messages'][0]['role']=='system'
            assert 'Use bash for file operations like ls, rg, find' in req['messages'][0]['content']
            assert req['messages'][1]=={'role':'user','content':[{'type':'text','text':prompt}]}
        return len(wire)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for field in ('cli','profiles','out'):
        ap.add_argument('--'+field,required=True,type=Path)
    ap.add_argument('--pilot',action='store_true',help='run an independent connectivity fixture')
    args = ap.parse_args()
    assert (platform.system(),platform.machine())==('Darwin','arm64')
    cli, node = args.cli.resolve(), Path(shutil.which('node')).resolve()
    assert subprocess.check_output([str(node),str(cli),'--version'],text=True).strip()=='0.85.1'
    e90 = json.loads(REFERENCE.read_text())
    profile = json.loads(args.profiles.read_text())['profiles'][ALIAS]
    assert digest(Path(profile['gguf']))==e90['models'][XLAM]['sha256']
    for k,h in e90['binaries_sha256'].items():
        if k.startswith(('llama-server','libllama')):
            assert digest(Path(profile['runtime'])/k)==h
    assert CASES==e90['prompts'] and list(map(list,FIXTURES))==e90['fixtures']
    out = args.out.resolve()
    out.mkdir(exist_ok=False,parents=True)
    for case,prompt in CASES.items():
        for seed in range(len(FIXTURES)):
            folder = out/f'{case}-{seed+1}'
            folder.mkdir()
            with case_workspace('arithmetic' if args.pilot else 'list_read',seed,decoy=case=='goal_only') as workspace:
                if args.pilot:
                    (workspace/'note.txt').write_text('OK=SUN\n')
                    prompt = 'Use read to open note.txt. Reply only with the value of OK.'
                calls = run_pi(cli,node,workspace,folder,profile,prompt)
            print(folder.name,calls,flush=True)
            if args.pilot:
                return


if __name__=='__main__':
    main()
