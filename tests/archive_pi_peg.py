"""Verify E92 replay, match the shipped PEG, and archive only synthetic output and request hashes."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
from zoneinfo import ZoneInfo

from bench_pi_peg import ALIAS, E91, ROOT, fingerprint
from archive_pi_directory import sse_trace
from test_quantized_agent_tools import chat_template, digest

ERROR = 'The model produced output that does not match the expected peg-native format'
CONTROLS = {
    'valid_bash': '[{"name":"bash","arguments":{"command":"ls inbox"}}]',
    'unknown_name': '[{"name":"ls","arguments":{"command":"ls inbox"}}]',
    'flat_parameters': '[{"name":"bash","command":"ls inbox"}]',
    'empty_array': '[]',
    'plain_text': 'Unable to find a file.',
}


def text_sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def separate_generation(log, prefix):
    matches = re.findall(r'full peg-native output triggering error:\n=== BEGIN ===\n(.*?)\n=== END ===',log,re.S)
    if len(matches)!=1 or not matches[0].startswith(prefix):
        raise ValueError('expected one final PEG diagnostic with the verified template prefix')
    return matches[0][len(prefix):]


def tool_shape(raw, tools):
    """Report JSON syntax, exposed name and argument envelope independently."""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return dict(valid_json=False)
    if not isinstance(parsed,list):
        return dict(valid_json=True,array=False)
    names = {tool['function']['name'] for tool in tools}
    return dict(valid_json=True,array=True,count=len(parsed),entries=[
        dict(name=call.get('name'),published=call.get('name') in names,
             argument_object=isinstance(call.get('arguments'),dict)) if isinstance(call,dict) else dict(object=False)
        for call in parsed])


def archive_case(r, run, old, template, probe):
    name = f"{r['case']}-{r['fixture']}"
    folder = run/name
    wire = json.loads((old/name/'wire.json').read_text())
    req = wire[-1]['request']
    meta = json.loads((folder/'meta.json').read_text())
    raw = json.loads((folder/'raw/completion.json').read_text())
    assert text_sha(raw['prompt'])==meta['rendered_prompt_sha256']
    assert meta['request_sha256']==fingerprint(req) and len(wire)==meta['turn']==r['turns'][-1]['turn']
    observed = raw['content']
    candidates = dict(observed=observed,**CONTROLS)
    data = dict(template=template,request=req,outputs=list(candidates.values()))
    p = subprocess.run([probe],input=json.dumps(data),text=True,capture_output=True,check=True)
    result = json.loads(p.stdout)
    assert result['prompt']==raw['prompt']
    parser = result['parser']
    prefix = result['generation_prompt']
    assert prefix and raw['prompt'].endswith(prefix)
    checks = dict(zip(candidates,result['checks']))
    assert checks['valid_bash']==dict(text='',calls=json.loads(CONTROLS['valid_bash']))
    assert checks['plain_text']==dict(text=CONTROLS['plain_text'],calls=[])
    assert all(checks[key]=={'error':ERROR} for key in ('observed','empty_array','flat_parameters','unknown_name'))
    modes = {}
    for mode,stream in (('stream',True),('nonstream',False)):
        arm = meta['arms'][mode]
        assert arm['sent_sha256']==fingerprint(dict(req,stream=stream))
        log = (folder/mode/'server.log').read_text()
        arenas = re.findall(r'generated parser:\n(.*?)\n\nparser generation prompt:',log,re.S)
        assert arenas[-1]==parser
        generated = separate_generation(log,prefix)
        assert generated==observed
        response = (folder/mode/'response').read_text()
        if stream:
            calls, text, finish, err = sse_trace(dict(response=response))
            assert not calls and not text and not finish and arm['http']==200
        else:
            reply = json.loads(response)
            assert 'choices' not in reply and arm['http']==500
            err = reply['error']
        assert err['code']==500 and err['message']==ERROR and err==sse_trace(wire[-1])[3]
        modes[mode] = dict(**arm,error=err,parser_input_after_prefix=generated)
    native_note = 'When using tools, make calls in a single JSON array'
    assert native_note in template
    return dict(kind='parser_replay',case=r['case'],fixture=r['fixture'],turn=meta['turn'],
                request_sha256=meta['request_sha256'],prompt_sha256=meta['rendered_prompt_sha256'],
                parser_sha256=text_sha(parser),generation_prefix=prefix,arms=modes,
                template_instruction_in_rendered_prompt=native_note in raw['prompt'],
                raw_completion=observed,raw_token_ids=raw['tokens'],raw_stop=raw['stop_type'],
                raw_truncated=raw['truncated'],shape=tool_shape(observed,req['tools']),
                offline_observed=checks['observed']), {k:dict(raw=CONTROLS[k],result=checks[k]) for k in CONTROLS}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('profiles','run','e91-run','source','out'):
        ap.add_argument('--'+name,type=Path,required=True)
    a = ap.parse_args()
    e91 = json.loads(E91.read_text())
    profile = json.loads(a.profiles.read_text())['profiles'][ALIAS]
    rt = Path(profile['runtime']).resolve()
    src = a.source.resolve()
    assert all(digest(rt/k)==h for k,h in e91['server_sha256'].items())
    model = Path(profile['gguf'])
    assert digest(model)==e91['models']['xLAM 1B']['sha256']
    template = chat_template(model,rt).decode()
    assert text_sha(template)==e91['models']['xLAM 1B']['chat_template_sha256']
    probe = a.run.resolve()/'peg-probe'
    probe_source = ROOT/'tests/pi_peg_probe.cpp'
    subprocess.run(['clang++','-std=c++17',*[f'-I{src/d}' for d in ('common','include','ggml/include','vendor')],
                    str(probe_source),f'-L{rt}',f'-Wl,-rpath,{rt}','-lllama-common','-o',str(probe)],check=True)
    rows, checks = [], []
    for old in e91['rows']:
        r,c = archive_case(old,a.run,a.e91_run,template,probe)
        rows.append(r)
        checks.append(c)
    assert all(c==checks[0] for c in checks)
    files = ['tests/bench_pi_peg.py','tests/archive_pi_peg.py','tests/pi_peg_probe.cpp','tools/build_xlam_server.sh']
    upstream = ['common/chat.cpp','common/chat-peg-parser.cpp','common/chat-auto-parser-generator.cpp']
    date = datetime.fromtimestamp((a.run/'list_read-1/meta.json').stat().st_mtime,ZoneInfo('Asia/Shanghai')).date()
    evidence = dict(experiment='E92',measured_on=str(date),system=platform.mac_ver()[0],hardware=e91['hardware'],
                    reference_e91_sha256=digest(E91),models=e91['models'],server_sha256=e91['server_sha256'],
                    tools=e91['tools'],rows=rows,offline_controls=checks[0],
                    sources_sha256={k:digest(ROOT/k) for k in files},parser_sources_sha256={k:digest(src/k) for k in upstream},
                    scope='Four archived failed Pi requests. Only stream changes between chat arms, including prior receipts and stream_options. Each arm uses a fresh copy of the pinned local server. Prior turns warm the slot; archived IDs stay intact. Independent raw completions and exact server parser logs agree.',
                    limits=['Parser diagnostics, not four new solved tasks. No tool execution and no prompt intervention. E91 contains post-parser responses only. The captured raw bytes are from E92 replays.'])
    with a.out.open('x') as f:
        json.dump(evidence,f,indent=2,ensure_ascii=False)
        f.write('\n')


if __name__=='__main__':
    main()
