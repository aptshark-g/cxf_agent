"""E88. Repeat E87's tool tasks against the local xLAM HTTP server and Qwen Native."""
import argparse
from contextlib import contextmanager
import datetime
import json
import os
from pathlib import Path
import platform
import re
import signal
import subprocess
from zoneinfo import ZoneInfo

from bench_qwen_original import directory_outcome, directory_turns, metadata
from bench_tool_model_tasks import GOAL, TOOL_SHA, TOOL_SOURCE, collect_rows
from test_quantized_agent_tools import FIXTURES, PROMPTS, ROOT, SYSTEM, digest, run_case
from test_xlam_service import ALIAS, health, wire_gate
from local_llama_server import announced_port, server_command

XLAM = 'xLAM 1B'
TOOL = 'Qwen 1.7B Tool'
XLAM_SHA = '03ece0ae0356971577c4c189aa2bd94946eb3479f9bbcf6be59d28ba9983e106'
SOURCE = ('https://huggingface.co/Salesforce/xLAM-2-1b-fc-r-gguf/blob/'
          '5c28181eb7be2575173dc18e54e09e3efaf2ed25/xLAM-2-1B-fc-r-Q3_K_L.gguf')


@contextmanager
def measured_server(profile, folder, *, template_file=None):
    # time must outlive the server to collect its final rusage. exec keeps the registered PID.
    pidfile, counters = folder/'server.pid', folder/'server.time'
    args = ['/usr/bin/time', '-l', '-o', str(counters), '/bin/sh', '-c',
            'echo "$$" > "$1" || exit 1; shift; exec "$@"', 'e88', str(pidfile),
            *server_command(profile)]
    if template_file is not None:
        args.extend(['--chat-template-file', str(template_file)])
    env = {k:v for k,v in os.environ.items() if not k.startswith(('CXF_', 'LLAMA_ARG_'))}
    with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, cwd=folder, env=env) as timer:
        try:
            port = announced_port(timer.stdout)
            health(port, ALIAS, False, require_model=True)
            yield port
        finally:
            if timer.poll() is None and pidfile.exists():
                pid = int(pidfile.read_text())
                try:
                    os.kill(pid, signal.SIGTERM)
                    timer.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            timer.wait(timeout=10)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ('profiles','native','out'):
        ap.add_argument('--'+k, required=True, type=Path)
    a = ap.parse_args()
    assert (platform.system(), platform.machine()) == ('Darwin','arm64')
    profiles = json.loads(a.profiles.read_text())['profiles']
    profile = profiles[ALIAS]
    runtime = Path(profiles['tool-1.7b']['runtime'])
    native = a.native.resolve()
    models = {XLAM:Path(profile['gguf']), TOOL:Path(profiles['tool-1.7b']['model'])}
    meta = {mode:metadata(p, runtime, SOURCE if mode==XLAM else TOOL_SOURCE) for mode,p in models.items()}
    assert meta[XLAM]['sha256'] == XLAM_SHA and meta[TOOL]['sha256'] == TOOL_SHA
    e87 = json.loads((ROOT/'docs/evidence/qwen-original-tool-20261126.json').read_text())
    prompts = {**PROMPTS, 'goal_only':GOAL}
    assert (prompts,SYSTEM,list(map(list,FIXTURES))) == (e87['prompts'],e87['system_prompt'],e87['fixtures'])
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    gate_root = out/'gate'
    gate_root.mkdir()
    (gate_root/'note.txt').write_text('ANSWER=ORCHID-294\n')
    gate = wire_gate(profile, gate_root)

    def measure(binary, runtime, model, case, seed, logdir, **kw):
        if model == models[TOOL]:
            return run_case(binary,runtime,model,case,seed,logdir,**kw)
        with measured_server(profile, logdir) as port:
            row = run_case(ROOT/'build/agentctl',runtime,model,case,seed,logdir,service=(port,ALIAS),**kw)
        failure = re.search(r'transport_status (\d+) \| rc (\d+)', (logdir/'stderr').read_text())
        if failure:
            row['provider_failure'] = dict(http_status=int(failure[1]), rc=int(failure[2]))
        readings = (logdir/'server.time').read_text()
        for key, label in [('max_rss_bytes','maximum resident set size'), ('peak_footprint_bytes','peak memory footprint')]:
            row['http_agent_'+key] = row[key]
            row[key] = int(re.search(r'^\s*(\d+)\s+'+label+'$', readings, re.M)[1])
        return row

    rows = collect_rows(models,native,runtime,out,prompts,runner=measure)
    for row in rows:
        row['tool_dispatched'] = bool(row['calls'])
        if row['case'] in ('list_read','goal_only'):
            code, leaf = FIXTURES[row['fixture']-1]
            trace = out/f'{row["case"]}-{row["fixture"]}-{row["mode"].replace(" ","-")}'/'trace'
            turns = directory_turns(trace.read_bytes(),leaf,code)
            row['turns'] = turns
            row['directory'] = directory_outcome(turns,leaf,row['exit']==0 and row['answer']==code)
    sources = ['tests/bench_xlam_service.py','tests/test_xlam_service.py','tests/bench_qwen_original.py',
               'tests/bench_tool_model_tasks.py','tests/test_quantized_agent_tools.py','tests/agent_llm.c',
               'tests/agent_native.cpp','tools/launch_tui.py','tools/local_llama_server.py','tools/build_xlam_server.sh']
    server_bin = Path(profile['runtime'])
    data = dict(experiment='E88',measured_on=str(datetime.datetime.now(ZoneInfo('Asia/Shanghai')).date()),
                hardware=subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'],text=True).strip(),
                system='macOS '+platform.mac_ver()[0],models=meta,prompts=prompts,fixtures=FIXTURES,
                system_prompt=SYSTEM,decoy=e87['decoy'],wire_gate=gate,
                sources_sha256={p:digest(ROOT/p) for p in sources},
                binaries_sha256={'http_agent':digest(ROOT/'build/agentctl'),'native_agent':digest(native),
                                 'native_libllama':digest(runtime/'libllama.dylib'),
                                 **{name:digest(server_bin/name) for name in
                                    ('llama-server','libllama-server-impl.dylib','libllama-common.dylib','libllama.dylib')}},
                upstream_revision='f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93',
                stock_preflight={'named_read_http':500,'dispatched':0,'error':'expected peg-native format'},
                scope='Same E87 prompts, fixtures, six rounds, greedy, 4096 context, 192 tokens per call. Each task starts fresh, alternating model order. xLAM uses its embedded template over the patched b10938 HTTP server; Qwen uses its deployed b10938 Native backend.',
                limits=['Two fixtures per case. Model, quantization, chat template and inference path differ.',
                        'Darwin time -l byte peaks include loading. xLAM primary process is llama-server; separate http_agent counters are for agentctl. Qwen primary process is agentctl-native. RSS and footprint overlap; independent process maxima cannot be added.'],
                rows=rows)
    (out/'results.json').write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n')


if __name__=='__main__':
    main()
