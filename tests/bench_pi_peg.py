"""E92: paired stream/nonstream replay of E91 failing chat turns with native parser logs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from archive_pi_directory import sse_trace
from bench_pi_directory import ALIAS, DEFAULT_TOOLS, ROOT, digest
from test_xlam_service import post
from local_llama_server import announced_port, server_command, stop

ROUTE = '/v1/chat/completions'
E91 = ROOT/'docs/evidence/pi-xlam-directory-20261126.json'


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def run_arm(profile, records, folder, stream):
    folder.mkdir()
    logfile = folder/'server.log'
    args = server_command(profile)+['--verbosity','5','--log-file',str(logfile)]
    with subprocess.Popen(args,cwd=folder,env={'PATH':'/usr/bin:/bin'},stdout=subprocess.PIPE,
                          stdin=subprocess.DEVNULL,stderr=subprocess.STDOUT) as proc:
        try:
            port = announced_port(proc.stdout)
            for i, old in enumerate(records[:-1]):
                status, data = post(port,ROUTE,old['request'])
                replay = dict(response=data.decode())
                calls, _, _, error = sse_trace(replay)
                prior = sse_trace(old)[0]
                assert status==200 and not error and calls and [(c['name'],c['arguments']) for c in calls]==[
                    (c['name'],c['arguments']) for c in prior]
            req = dict(records[-1]['request'],stream=stream)
            status, data = post(port,ROUTE,req)
            (folder/'response').write_bytes(data)
        finally:
            stop(proc)
    return status, req


def raw_control(profile, request, folder):
    folder.mkdir()
    with subprocess.Popen(server_command(profile),cwd=folder,env={'PATH':'/usr/bin:/bin'},stdout=subprocess.PIPE,
                          stdin=subprocess.DEVNULL,stderr=subprocess.STDOUT) as proc:
        try:
            port = announced_port(proc.stdout)
            status, data = post(port,'/apply-template',request)
            assert status==200
            prompt = json.loads(data)['prompt']
            status, data = post(port,'/completion',dict(prompt=prompt,temperature=request['temperature'],
                              n_predict=request['max_tokens'],return_tokens=True,cache_prompt=False))
            assert status==200
            (folder/'completion.json').write_bytes(data)
            return hashlib.sha256(prompt.encode()).hexdigest()
        finally:
            stop(proc)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('profiles','e91-run','out'):
        ap.add_argument('--'+name,type=Path,required=True)
    args = ap.parse_args()
    e91 = json.loads(E91.read_text())
    profile = json.loads(args.profiles.read_text())['profiles'][ALIAS]
    assert digest(Path(profile['gguf']))==e91['models']['xLAM 1B']['sha256']
    assert all(digest(Path(profile['runtime'])/k)==h for k,h in e91['server_sha256'].items())
    out = args.out.resolve()
    out.mkdir(parents=True,exist_ok=False,mode=0o700)
    for index,row in enumerate(e91['rows']):
        case = f"{row['case']}-{row['fixture']}"
        records = json.loads((args.e91_run/case/'wire.json').read_text())
        req = records[-1]['request']
        assert len(records)==len(row['turns']) and row['turns'][-1]['stream_error']==sse_trace(records[-1])[3]
        assert hashlib.sha256(req['messages'][0]['content'].encode()).hexdigest()==row['turns'][-1]['system_sha256']
        assert hashlib.sha256(json.dumps(req['tools'],sort_keys=True).encode()).hexdigest()==row['turns'][-1]['tools_sha256']
        assert {t['function']['name'] for t in req['tools']}==DEFAULT_TOOLS
        assert req['model']==ALIAS and req['stream'] and req['temperature']==0 and req['max_tokens']==192
        folder = out/case
        folder.mkdir()
        meta = dict(case=row['case'],fixture=row['fixture'],turn=len(records),request_sha256=fingerprint(req),arms={})
        for stream in ((True,False) if index%2==0 else (False,True)):
            arm = 'stream' if stream else 'nonstream'
            status, sent = run_arm(profile,records,folder/arm,stream)
            assert dict(sent,stream=True)==req
            meta['arms'][arm] = dict(http=status,sent_sha256=fingerprint(sent))
        meta['rendered_prompt_sha256'] = raw_control(profile,req,folder/'raw')
        (folder/'meta.json').write_text(json.dumps(meta))
        print(case,meta['arms']['stream']['http'],meta['arms']['nonstream']['http'],flush=True)


if __name__=='__main__':
    main()
