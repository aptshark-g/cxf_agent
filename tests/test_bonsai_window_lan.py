"""Run the two-turn PTY and capture Windows resource peaks. Requires an existing SSH profile."""
import argparse
import base64
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import zipfile

from test_launch_native import terminal
from test_quantized_agent_tools import received
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from launch_tui import XLAM_EDIT_TEST_SYSTEM

BOOT = """import base64,json,pathlib,sys,tempfile
with tempfile.TemporaryDirectory() as d:
    spec=json.loads(sys.stdin.readline())
    bundle=pathlib.Path(d)/'monitor.zip'
    bundle.write_bytes(base64.b64decode(spec['bundle']))
    sys.path.insert(0,str(bundle))
    from bonsai_window_monitor import monitor
    monitor(spec['install'],spec['port'],spec['host_kv_mib'],spec['split_gpu'],spec.get('host_state_slots'),spec.get('inspect_weights',False))
"""
FIRST='把 answer.txt 的内容改为 BLUE，只写四个字节。'
SECOND='给刚才改的文件跑测试'
OTHER='请只回复 ORANGE。'


def select_window(until,line,name,previous,*,initial=False):
    target=name+'> '
    for attempt in range(3):
        if not initial or attempt:
            line('/use '+name)
        output=until((target,previous+'> '))
        if output.endswith(target): return output
        if attempt<2: time.sleep(.5)
    raise RuntimeError('SSH model readiness: '+output[-350:])


@contextmanager
def windows(profile, install, out, host_kv_mib=1024, split_gpu=False, host_state_slots=None,inspect_weights=False):
    host=profile['ssh_host']
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,252}',host): raise ValueError('invalid SSH alias')
    bundle=io.BytesIO()
    with zipfile.ZipFile(bundle,'w',zipfile.ZIP_DEFLATED) as z:
        for name in ('check_bonsai_residency.py','bonsai_window_monitor.py','bonsai_gpu_probe.py'):
            z.write(ROOT/'tests'/name,name)
        if inspect_weights:
            z.write(ROOT/'tests/bonsai_weight_residency.py','bonsai_weight_residency.py')
    bootstrap=base64.b64encode(BOOT.encode()).decode()
    cmd='python -u -c "import base64;exec(base64.b64decode(\''+bootstrap+'\'))"'
    with (out/'monitor.stderr').open('wb') as err:
        p=subprocess.Popen(['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
                            '-o','ConnectTimeout=8','-o','ServerAliveInterval=10','-o','ServerAliveCountMax=4',host,cmd],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                           stderr=err,text=True,encoding='utf-8')
        def send(line):
            p.stdin.write(line+'\n')
            p.stdin.flush()
        def receive():
            raw=p.stdout.readline()
            if not raw: raise RuntimeError('Windows monitor closed; see monitor.stderr')
            return json.loads(raw)
        try:
            send(json.dumps(dict(bundle=base64.b64encode(bundle.getvalue()).decode(),install=install,port=profile['port'],host_kv_mib=host_kv_mib,split_gpu=split_gpu,host_state_slots=host_state_slots,inspect_weights=inspect_weights)))
            ready=receive()
            def phase(key):
                send(key)
                assert receive()=={'phase':key}
            if split_gpu:
                phase('ready')
            yield ready['observer_port'],phase
        finally:
            p.stdin.close()  # EOF always unloads the process owned by this run.
            output=p.stdout.read()
            code=p.wait(timeout=30)
            if output.strip():
                (out/'monitor.json').write_text(output)
            if code: raise RuntimeError(f'Windows monitor exited {code}; see monitor.stderr')


def assess(turns, wire, switched, disk):
    # The current task's user frame includes a separator LF after the first tool return.
    groups={key:[r for r in wire if [m['content'].removesuffix('\n') for m in r['messages'] if m['role']=='user'][-1:]==[key]]
            for key in (FIRST,SECOND,OTHER)}
    prior=groups[SECOND][0]['messages'] if groups[SECOND] else []
    def paired(history,name,args,match):
        for i,msg in enumerate(history[:-1]):
            for call in msg.get('tool_calls',[]):
                result=history[i+1]
                if (call['function']['name']==name and json.loads(call['function']['arguments']).get('args')==args
                        and result.get('role')=='tool' and result.get('tool_call_id')==call['id']
                        and match in result['content']):
                    return True
        return False
    writes={'impl/fs.write_apply.fs','impl/fs.write_new.fs','impl/fs.append.fs','impl/fs.replace_line.fs','impl/fs.edit.fs'}
    committed=sum(row['name'] in writes and row['rc']==0 for turn in turns for row in turn['dispatch'])
    tests=sum(row['name']=='impl/test.run.process' and row['rc']==0 for row in turns[1]['dispatch'])
    return dict(first_wrote_blue=turns[0]['file']=='BLUE' and any('wrote 4' in body for _,_,body in turns[0]['receipts']),
                switched_back=switched, first_request_retained=any(m.get('content')==FIRST for m in prior),
                paired_write_in_second=paired(prior,'fs_write_apply','answer.txt\nBLUE','wrote 4'),
                window_isolation=bool(groups[OTHER] and groups[SECOND]) and all(
                    not any(m['role']=='tool' or (m.get('content') or '').removesuffix('\n')==FIRST for m in r['messages'])
                    and not r['tools'] for r in groups[OTHER]) and all(
                    not any((m.get('content') or '').removesuffix('\n')==OTHER for m in r['messages']) for r in groups[SECOND]),
                successful_writes=committed,second_write_attempts=sum(
                    (c.get('function') or {}).get('name','').replace('.','_') in
                    ('fs_write_apply','fs_write_new','fs_append','fs_replace_line','fs_edit')
                    for r in groups[SECOND] for c in r.get('calls') or []),
                second_test_dispatches=tests,paired_test_receipt=any(
                    paired(r['messages'],'test_run','','#test exit=0 signal=0 timeout=0 io_error=0 bytes=11\nTESTED_BLUE')
                    for r in groups[SECOND]),final_bytes=disk)


def exercise(profile, out, install, host_kv_mib=1024, split_gpu=False, host_state_slots=None, inspect_weights=False):
    out.mkdir(parents=True,exist_ok=False)
    with windows(profile,install,out,host_kv_mib,split_gpu,host_state_slots,inspect_weights) as (port, phase), tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        work=base/'work'
        work.mkdir()
        target=work/'answer.txt'
        target.write_bytes(b'RED')
        state=base/'state'
        state.mkdir()
        observed=dict(profile,port=port)
        (state/'windows.json').write_text(json.dumps(dict(default='win-27b',profiles={'win-27b':observed,'other':observed})))
        env=dict(os.environ,CXF_ROOT=str(work),CXF_LAUNCH_STATE=str(state),CXF_LLM_SYSTEM=XLAM_EDIT_TEST_SYSTEM)
        command='test "$(cat answer.txt)" = BLUE && printf TESTED_BLUE'
        with terminal(env,timeout=180,args=('--ssh-workspace','win-27b',str(work),'--write',str(work),'--test-command',command)) as (until,line):
            select_window(until,line,'win-27b','选择后端',initial=True)
            turns=[]
            for i,question in enumerate((FIRST,SECOND),1):
                if i==2:
                    phase('switch')
                    select_window(until,line,'other','win-27b')
                    line(OTHER)
                    until('other> ')
                    restored=select_window(until,line,'win-27b','other')
                trace=out.resolve()/f'turn-{i}.trace'
                line('/trace '+str(trace))
                until('win-27b> ')
                phase('turn'+str(i))
                line(question)
                reply=until('win-27b> ')
                line('/trace off')
                until('win-27b> ')
                raw=trace.read_bytes()
                timing=[json.loads(s[9:]) for s in raw.splitlines() if s.startswith(b'[timing] ')]
                turns.append(dict(file=target.read_text(),output=reply.strip(),receipts=received(raw),
                                  dispatch=[dict(name=r['name'],rc=r['rc']) for r in timing if r['kind']=='tool'],
                                  trace_sha256=hashlib.sha256(raw).hexdigest()))
            phase('after')
            disk=target.read_text()
    result=dict(turns=turns,switched_back=FIRST in restored,final_bytes=disk)
    (out/'workflow.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    return recheck(out)


def recheck(out):
    monitor=json.loads((out/'monitor.json').read_text())
    result=json.loads((out/'workflow.json').read_text())
    observed=result.get('checks',result)
    disk=observed['final_bytes']
    checks=assess(result['turns'],monitor['wire'],observed['switched_back'],disk)
    print(json.dumps(checks,ensure_ascii=False))
    return (all(checks[k] for k in ('first_wrote_blue','switched_back','first_request_retained','paired_write_in_second',
                                    'window_isolation','paired_test_receipt')) and checks['successful_writes']==1
            and checks['second_write_attempts']==0 and checks['second_test_dispatches']==1 and disk=='BLUE')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--profiles',type=Path)
    ap.add_argument('--install',help='NInfer deployment root on Windows')
    ap.add_argument('--host-kv-mib',type=int,default=1024)
    ap.add_argument('--host-state-slots',type=int,help='override the host checkpoint count')
    ap.add_argument('--inspect-weights',action='store_true',help='compare resident pages of the owned zero-slot process to model tensor samples after the test')
    ap.add_argument('--split-gpu',action='store_true',help='sample loading in independent NVML and WDDM processes')
    ap.add_argument('--recheck',action='store_true',help='grade an existing capture offline')
    ap.add_argument('--out',type=Path,required=True)
    opts=ap.parse_args()
    if opts.recheck:
        sys.exit(0 if recheck(opts.out) else 1)
    if not opts.profiles or not opts.install:
        ap.error('live acceptance requires --profiles and --install')
    selected=json.loads(opts.profiles.read_text())['profiles']['win-27b']
    if selected.get('model')!='bonsai2-27b' or not selected.get('ssh_host'): ap.error('expected the saved Bonsai SSH profile')
    sys.exit(0 if exercise(selected,opts.out,opts.install,opts.host_kv_mib,opts.split_gpu,opts.host_state_slots,opts.inspect_weights) else 1)
