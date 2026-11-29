"""Opt-in two-host acceptance. Each output directory runs exactly one natural-language task."""
import argparse
from contextlib import closing, contextmanager, ExitStack
import errno
from hashlib import sha256
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
from test_node_window_live import QUESTION
import node_windows_receipt_live as native_receipt

PEER_CASES = ('windows-committed','windows-unknown')
ONLINE = 'online-windows-committed'
PRECOMMIT = 'online-windows-precommit'
MAC_PRECOMMIT = 'mac-summary-precommit'
MAC_PREDISPLAY = 'mac-committed-offline-display'
MAC_AUTO = 'mac-auto-offline-display'
MAC_RECONNECT = 'mac-auto-reconnect-summary'
BOTH_UNKNOWN = 'auto-reconnect-both-unknown'
LATE_COMMIT = 'windows-late-commit'
TAKEOVERS = ('standby-confirmed','standby-unknown')


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n')


def events(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_bytes().splitlines(keepends=True) if line.endswith(b'\n')]


def log_event(path, event, **fields):
    with path.open('a') as stream:
        print(json.dumps(dict(event=event, **fields)), file=stream, flush=True)
        os.fsync(stream.fileno())


def controller():
    # Observe the actual Native binary's flushed /chat-json request and parsed response.
    # The fault barrier exists only in the original analysis test process.
    folder, phase, window, config = sys.argv[2:]
    standby_test=phase in TAKEOVERS
    restart_after_exit=phase in (BOTH_UNKNOWN,LATE_COMMIT,*TAKEOVERS)
    if restart_after_exit:
        phase=PRECOMMIT
    unknown_boot=phase in ('unknown-first-lookup','unknown-manual-lookup')
    sys.path.insert(0, str(ROOT/'tools'))
    import launch_tui
    journal = Path(folder)/'mac-witness.jsonl'
    receive = launch_tui.Worker.receive
    submit = launch_tui.Worker.chat
    link_cut = phase in ('link-only','summary-lost',*PEER_CASES)
    pin=json.loads(Path(config).read_text()).get('windows_summary')
    if phase=='resident-time':
        from windows_summary import Peer
        exchange=Peer.exchange
        def timed(peer,req):
            begin=time.monotonic_ns()
            result=exchange(peer,req)
            if req['action']=='sync':
                save(Path(folder)/'sync.json',dict(ns=time.monotonic_ns()-begin,op=req['op']))
            return result
        Peer.exchange=timed
    if phase=='sync-probe':
        import windows_summary
        from checkpoint_transport_probe import measure
        exchange=windows_summary.Peer.exchange
        def timed_sync(peer,request):
            if request['action']!='sync':
                return exchange(peer,request)
            ack,record=measure(peer,request)
            save(Path(folder)/'probe.json',record)
            return ack
        windows_summary.Peer.exchange=timed_sync
    if phase=='offline-lookup':
        activity=Path(folder)/'offline-activity.jsonl'
        def audit(event,values):
            if event in ('socket.connect','subprocess.Popen'):
                log_event(activity,event)
        sys.addaudithook(audit)
        log_event(activity,'start')
    if phase==MAC_PREDISPLAY:
        def pause_before_display(app,name,row,**kwargs):
            stored=ledger(Path(folder)/'state')[-1]
            assert name==window and stored==row and row['status']=='confirmed'
            log_event(journal,'before_mac_display',op=row['op'],mac_status=stored['status'],parent_op=row['parent_op'],
                      received_answer_sha256=sha256(row['answer'].encode()).hexdigest(),
                      receipt_answer_sha256=stored['answer_sha256'])
            threading.Event().wait(120)
            raise TimeoutError('controller fault was not injected')
        launch_tui.Launcher.show_final=pause_before_display
    if phase==MAC_PRECOMMIT:
        from node_files import Book
        finish=Book.finish
        def pause_before_commit(book,row,*args,**kwargs):
            if row['action']=='summary' and row['status']=='confirmed':
                durable=book.lookup(row['op'])
                assert durable['status']=='unknown' and 'answer' not in durable
                # accept_summary has already checked the envelope and approved the answer.
                log_event(journal,'before_mac_summary_commit',op=row['op'],mac_status=durable['status'],
                          received_answer_sha256=sha256(row['answer'].encode()).hexdigest(),
                          receipt_answer_sha256=row['answer_sha256'],parent_op=row['parent_op'])
                threading.Event().wait(120)
                raise TimeoutError('controller fault was not injected')
            return finish(book,row,*args,**kwargs)
        Book.finish=pause_before_commit
    if phase==PRECOMMIT:
        import windows_summary
        exchange=windows_summary.Peer.exchange
        def observe_exit(peer,request):
            try:
                return exchange(peer,request)
            except subprocess.CalledProcessError as exc:
                pending=ledger(Path(folder)/'state')[-1]
                assert pending['op']==request['op']
                log_event(journal,'worker_exit',op=request['op'],action=request['action'],
                          code=exc.returncode,stdout_bytes=len(exc.stdout),mac_status=pending['status'])
                if standby_test and request['action']=='run':
                    threading.Event().wait(80)  # Harness isolates this TUI before its fallback lookup.
                    raise TimeoutError('Mac controller was not stopped')
                if restart_after_exit and request['action']=='run':
                    raise KeyboardInterrupt from None  # Close the original TUI before it can query.
                raise
        windows_summary.Peer.exchange=observe_exit
    if unknown_boot or phase in (ONLINE,'lease-fault','reconnect-lookup'):
        # Route only this window's real SSH summary exchanges through the test master.
        # Prohibit OpenSSH's fallback connection while that master is disconnected.
        import windows_summary
        original_ssh=windows_summary.ssh
        def dedicated_ssh(host):
            args=original_ssh(host)
            args[args.index('-S')+1]=os.environ['CXF_TEST_SUMMARY_SOCKET']
            return args[:-1]+['-o','ProxyCommand=false',host]
        windows_summary.ssh=dedicated_ssh
    if phase=='lease-fault':
        exchange=windows_summary.Peer.exchange
        def staged_dispatch(peer,request):
            if request['action']=='run':
                if peer.resident is not None:
                    peer.resident.close()  # Sync has completed; include its data link in the fault.
                log_event(journal,'dispatch_ready',op=request['op'])
                deadline=time.monotonic()+45
                while not (Path(folder)/'release-dispatch').exists():
                    if time.monotonic()>deadline:
                        raise TimeoutError('short disconnect was not released')
                    time.sleep(.04)
            try:
                reply=exchange(peer,request)
            except subprocess.SubprocessError:
                if request['action']=='heartbeat':
                    log_event(journal,'heartbeat_down',ns=time.monotonic_ns())
                raise
            if request['action']=='heartbeat':
                log_event(journal,'heartbeat_reply',status=reply['status'],ns=time.monotonic_ns())
            return reply
        windows_summary.Peer.exchange=staged_dispatch
    if unknown_boot or phase=='reconnect-lookup':
        attempts=Path(folder)/'reconnect-attempts.jsonl'
        exchange=windows_summary.Peer.exchange
        def observed_lookup(peer,req):
            assert req.get('action')=='id'
            try:
                result=exchange(peer,req)
            except (OSError,subprocess.SubprocessError):
                log_event(attempts,'unavailable',**req)
                raise
            if unknown_boot:
                analysis,pending=ledger(Path(folder)/'state')[-2:]
                model=json.loads((Path(folder)/'windows.json').read_bytes())['profiles'][window]['model']
                assert result==dict(status='unknown',deployment=pin,op=pending['op'],task=pending['task'],
                    action='summary',node='windows',parent_op=analysis['op'],policy=pending['policy'],
                    analysis_sha256=sha256(analysis['analysis'].encode()).hexdigest(),model=model)
            log_event(attempts,'reply',status=result['status'],**req)
            return result
        windows_summary.Peer.exchange=observed_lookup
        def audit_recovery(event,values):
            if event=='subprocess.Popen':
                log_event(Path(folder)/'reconnect-processes.jsonl','spawn',binary=Path(values[0]).name,
                          policy_only='--check-summary-messages' in values[1])
        sys.addaudithook(audit_recovery)
    if unknown_boot or phase=='late-manual':
        restore=launch_tui.Launcher.restore_summaries
        def observe_recovery(app,*args):
            restore(app,*args)
            watcher=app.recovery_thread
            if phase in ('unknown-manual-lookup','late-manual'):
                assert watcher is None
                log_event(Path(folder)/'watcher-exits.jsonl','no_watcher',phase=phase)
                return
            assert watcher is not None
            def observe_exit():
                watcher.join()
                log_event(Path(folder)/'watcher-exits.jsonl','watcher_ended',phase=phase,
                          stopped_by_shutdown=app.recovery_stop.is_set())
            threading.Thread(target=observe_exit,daemon=True).start()
        launch_tui.Launcher.restore_summaries=observe_recovery
    if phase in (*PEER_CASES,ONLINE):
        class ObservedProcess(subprocess.Popen):
            def __init__(self,args,*pos,**kwargs):
                super().__init__(args,*pos,**kwargs)
                if isinstance(args,list) and args[-1]=='.cxf/summary-'+pin+'/worker.py':
                    log_event(journal,'peer_transport',pid=self.pid)
        subprocess.Popen=ObservedProcess

    def observed_chat(self, payload):
        if self.profile['kind'] == 'service':
            messages = json.loads(payload)
            record = json.loads(messages[-1]['content'])
            log_event(journal,'summary_input',fields=sorted(record),analysis_op=record['analysis_op'],
                      analysis_sha256=sha256(record['analysis'].encode()).hexdigest())
        return submit(self,payload)

    def observed(self, timeout, *, chat=False):
        if (link_cut or phase in ('lease-fault',ONLINE,PRECOMMIT,MAC_PRECOMMIT,MAC_PREDISPLAY)) and self.tunnel is not None and not (Path(folder)/'model-forward.json').exists():
            master_args = self.tunnel.args
            save(Path(folder)/'model-forward.json', dict(control=master_args[master_args.index('-S')+1],
                 host=self.profile['ssh_host'], remote_port=self.profile['port'], port=self.port,
                 controller_pid=self.process.pid, model=self.model))
        if chat and self.profile['kind']=='service' and not pin:
            log_event(journal,'summary_sent')
            result = receive(self,timeout,chat=True)
            if result.get('reply'):
                log_event(journal,'summary_reply',answer=result['reply'])
                if phase=='summary-lost':
                    raise ConnectionError('test dropped returned summary before controller commit')
            return result
        if not chat or self.profile['kind'] != 'native':
            return receive(self, timeout, chat=chat)
        log_event(journal, 'native_sent', pid=self.process.pid, model=Path(self.model).name, ns=time.monotonic_ns())
        if phase in ('lease-fault',ONLINE,PRECOMMIT,MAC_PRECOMMIT,MAC_PREDISPLAY):
            route=json.loads((Path(folder)/'model-forward.json').read_bytes())
            assert active(route['port']) and active(json.loads(Path(config).read_bytes())['port'])
            log_event(journal,'routes_open_during_analysis')
        if link_cut:
            # Observe the binary's existing reply-ready pipe. Never pause the inference process.
            flag = Path(folder)/'both-links-down'
            until = time.monotonic()+8
            while time.monotonic()<until and not flag.exists() and not select.select([self.ready], [], [], .01)[0]:
                pass
            log_event(journal, 'ready_check', offline=flag.exists(),
                      reply_ready=bool(select.select([self.ready], [], [], 0)[0]), ns=time.monotonic_ns())
        result = receive(self, timeout, chat=True)
        answer = result.get('reply')
        if isinstance(answer, str) and answer.strip():
            log_event(journal, 'native_reply', sha256=sha256(answer.encode()).hexdigest(), bytes=len(answer.encode()),
                      ns=time.monotonic_ns())
            if phase in (PRECOMMIT,MAC_PRECOMMIT,MAC_PREDISPLAY):
                assert active(route['port']) and active(json.loads(Path(config).read_bytes())['port'])
                log_event(journal,'routes_open_after_analysis')
            if phase == 'analysis':
                threading.Event().wait(120)
                raise TimeoutError('harness did not interrupt the window')
        return result

    launch_tui.Worker.receive = observed
    launch_tui.Worker.chat = observed_chat
    sys.argv = ['launch_tui', '--node-tools', window, config]
    launch_tui.main()
    if phase=='offline-lookup':
        log_event(activity,'end')


def wait_for(check, proc, description, timeout=120):
    end = time.monotonic()+timeout
    while time.monotonic() < end:
        value = check()
        if value:
            return value
        if proc.poll() is not None:
            raise RuntimeError(f'{description}: process exited {proc.returncode}; inspect private logs')
        time.sleep(.08)
    raise TimeoutError(description+'; inspect the original ledger before any further action')


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(5)


def interrupt_window(proc):
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(8)


def ledger(state):
    with closing(sqlite3.connect((state/'node-receipts.sqlite3').as_uri()+'?mode=ro', uri=True)) as db:
        return [json.loads(row[0]) for row in db.execute('SELECT receipt FROM ops ORDER BY rowid')]


def active(port):
    with socket.socket() as sock:
        sock.settimeout(.3)
        return sock.connect_ex(('127.0.0.1', port)) == 0


def counts(windows, mac):
    return dict(windows_lists=sum(e.get('action')=='list' and e['event']=='executor' for e in windows),
                windows_reads=sum(e.get('action')=='read' and e['event']=='executor' for e in windows),
                snapshot_fetches=sum(e.get('action')=='fetch' and e['event']=='request' for e in windows),
                mac_native_requests=sum(e['event']=='native_sent' for e in mac),
                mac_native_replies=sum(e['event']=='native_reply' for e in mac))


def lookup_only(out, window):
    """Use the ordinary launcher and existing worker, including after the fault listener has exited."""
    out = out.resolve(strict=True)
    rows = ledger(out/'state')
    if not rows or len({r['task'] for r in rows}) != 1:
        raise ValueError('expected one original task in this private controller directory')
    ops = [row['op'] for row in rows if row['action'] in ('read', 'analyze','summary')]
    if not ops:
        raise ValueError('no original read or analysis ID')
    with tempfile.TemporaryDirectory(prefix='lookup-', dir=out) as work:
        trace = Path(work)/'model.trace'
        commands = ['/trace '+str(trace), *('/receipts '+op for op in ops), '/trace off', '/quit']
        result = subprocess.run([str(ROOT/'cxf.sh'), 'launch', '--node-tools', window, str(out/'normal-config.json')],
                                cwd=ROOT, input='\n'.join(commands)+'\n', capture_output=True, text=True,
                                env=dict(os.environ, CXF_LAUNCH_STATE=str(out)), timeout=90, check=True)
        receipt_lists = json_arrays(result.stdout)
        if [len(items) for items in receipt_lists] != [1]*len(ops):
            raise RuntimeError('normal TUI did not return one receipt per original ID')
        receipts = [items[0] for items in receipt_lists]
        if [r['op'] for r in receipts] != ops or any('peer_lookup' in r for r in receipts):
            raise RuntimeError('original source receipt unavailable; keep the operation pending')
        if 'trace = off' not in result.stdout or trace.stat().st_size:
            raise RuntimeError('unexpected model activity during lookup')
        return dict(operations=[dict(op=r['op'], status=r['status']) for r in receipts],
                    primary_model_trace_bytes=trace.stat().st_size)


def json_arrays(transcript):
    return [json.loads(x) for x in re.findall(r'(?:^|> )(\[\n.*?\n\])', transcript, re.S|re.M)]


def process_cpu_seconds(pid):
    value = subprocess.check_output(['ps', '-p', str(pid), '-o', 'time='], text=True, timeout=3).strip()
    seconds = 0.
    for field in value.split(':'):
        seconds = 60*seconds + float(field)
    return seconds


def change_model_forward(route, action):
    spec = '127.0.0.1:{port}:127.0.0.1:{remote_port}'.format(**route)
    subprocess.run(['ssh', '-F', '/dev/null', '-S', route['control'], '-O', action, '-L', spec, route['host']],
                   capture_output=True, check=True, timeout=8)


def verify_link_only(out, tui, file_tunnel, reconnect, file_port, worker, case, window):
    state, mac, windows = out/'state', out/'mac-witness.jsonl', out/'windows-witness.jsonl'
    trace_file, screen = out/'tools.trace', out/'first-tui.log'
    sent = wait_for(lambda: next((e for e in events(mac) if e['event']=='native_sent'), None),
                    tui, 'Native /chat-json request', 300)
    route = json.loads((out/'model-forward.json').read_text())
    initial_cpu = process_cpu_seconds(sent['pid'])
    cpu_progress = wait_for(lambda: max(0., process_cpu_seconds(sent['pid'])-initial_cpu),
                            tui, 'Native CPU progress after request', 6)
    rows = ledger(state)
    listing, read, analysis = rows
    assert [r['action'] for r in rows] == ['list','read','analyze']
    assert [r['status'] for r in rows] == ['confirmed','confirmed','unknown']
    assert listing['task']==read['task']==analysis['task'] and read['path'] in listing['files']
    assert analysis['path']==read['path']
    data = (state/'deliveries'/analysis['op']/read['path']).read_bytes()
    assert sha256(data).hexdigest()==read['sha256'] and len(data)==read['bytes']
    save(out/'original-ops.json', rows)
    # The primary uses Connection: close. Its third HTTP request has already returned
    # before llm.local can be dispatched; cancelling this listener blocks its next request.
    stop(file_tunnel)
    change_model_forward(route, 'cancel')
    assert not active(file_port) and not active(route['port'])
    cut_ns = time.monotonic_ns()
    (out/'both-links-down').touch(exist_ok=False)
    ready = wait_for(lambda: next((e for e in events(mac) if e['event']=='ready_check'), None),
                     tui, 'reply-ready pipe after loss of both routes')
    assert ready['offline'] and not ready['reply_ready'], 'cut missed Native inference; do not resubmit'

    def completed():
        row = ledger(state)[-1]
        return row if row['status']=='confirmed' else None

    committed = wait_for(completed, tui, 'offline durable commit', 180)
    observed_commit_ns = time.monotonic_ns()
    reply, = [e for e in events(mac) if e['event']=='native_reply']
    # Darwin's system Python 3.9 has process-relative monotonic epochs.
    # The flag, reply-ready pipe and committed row establish the order across processes.
    assert sent['ns'] <= ready['ns'] < reply['ns'] and cut_ns <= observed_commit_ns
    assert committed['op']==analysis['op'] and committed['parent_op']==read['op']
    assert committed['sha256']==read['sha256'] and committed['bytes']==len(data)
    raw = committed['analysis'].encode()
    assert sha256(raw).hexdigest()==reply['sha256'] and len(raw)==reply['bytes']
    assert committed['analysis_model']==sent['model']
    save(out/'offline-commit.json', committed)

    # Let the original C task finish while both application paths are still down.
    wait_for(lambda: '[节点回执]' in screen.read_text(), tui, 'offline end of original turn', 180)
    before_lookup_trace = trace_file.read_bytes()
    trace = before_lookup_trace.decode()
    calls = re.findall(r'^CALL (\S+) (.+)$', trace, re.M)
    assert calls==[('fs.list','windows'),('fs.read','windows/'+read['path']),('llm.local','mac/'+read['path'])]
    rounds = [int(x) for x in re.findall(r'^=== call \d+ === rc=(-?\d+)$', trace, re.M)]
    assert rounds==[0,0,0] and committed['final_dispatch']=='not_sent'
    task_summary = re.search(r'\[task\] #\d+ ticks \d+ final (\d+)B', screen.read_text())
    assert task_summary
    task_final_bytes = int(task_summary[1])
    query = ''.join('/receipts '+r['op']+'\n' for r in (read,analysis))

    def query_same_window(repeats):
        already = len(json_arrays(screen.read_text()))
        tui.stdin.write((query*repeats).encode())
        tui.stdin.flush()
        wait_for(lambda: len(json_arrays(screen.read_text())) == already+2*repeats, tui, 'original ID lookups', 25)
        return json_arrays(screen.read_text())[already:]

    expected = dict(windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
    before = counts(events(windows), events(mac))
    assert before==expected
    boundary = len(events(windows))
    assert query_same_window(1)==[[dict(read,peer_lookup='unavailable')],[committed]]
    assert not active(file_port) and not active(route['port'])
    os.kill(sent['pid'], 0)
    os.kill(route['controller_pid'], 0)
    assert not any(e['event']=='summary_sent' for e in events(mac))
    reconnect()
    change_model_forward(route, 'forward')
    with urlopen(f"http://127.0.0.1:{route['port']}/v1/models", timeout=5) as response:
        assert route['model'] in [x['id'] for x in json.load(response)['data']]
    peer_case = case in PEER_CASES
    expected_state = 'unknown' if case in ('summary-lost','windows-unknown') else 'confirmed'
    if peer_case:
        pin=json.loads((out/'fault-config.json').read_text())['windows_summary']
        def boundary_record():
            return next((e for e in native_receipt.journal(route['host'],pin) if e['event']=='before_output'),None)
        at_cut=wait_for(boundary_record,tui,'Windows ledger inspected before any response bytes',100)
        assert at_cut['status']==expected_state and ledger(state)[-1]['status']=='unknown'
        transport,=[e for e in events(mac) if e['event']=='peer_transport']
        os.kill(transport['pid'],signal.SIGTERM)
    else:
        wait_for(lambda: any(e['event']=='summary_reply' for e in events(mac)),tui,'Windows text-only reply',120)
    def reported():
        return re.search(r'\[.*?汇总回执\] [0-9a-f]{64} '+expected_state,screen.read_text())
    wait_for(reported,tui,'original window summary status')
    summary = ledger(state)[-1]
    assert summary['action']=='summary' and summary['path']==analysis['op'] and summary['status']==expected_state
    answer = summary.get('answer') if peer_case else next(e['answer'] for e in events(mac) if e['event']=='summary_reply')
    if expected_state=='confirmed':
        assert summary['parent_op']==analysis['op'] and summary['answer']==answer
        assert f'[{window} 最终答复] '+answer in screen.read_text()
        if peer_case:
            assert at_cut['answer_sha256']==sha256(answer.encode()).hexdigest()==summary['answer_sha256']
    else:
        assert 'answer' not in summary and f'[{window} 最终答复]' not in screen.read_text()
    assert query_same_window(2)==[[read],[committed]]*2
    check = '/resume-final '+analysis['op']+'\n/receipts '+summary['op']+'\n'
    prior_arrays = len(json_arrays(screen.read_text()))
    tui.stdin.write((check*2).encode())
    tui.stdin.flush()
    wait_for(lambda: len(json_arrays(screen.read_text()))==prior_arrays+2,tui,'repeat original summary lookup')
    assert json_arrays(screen.read_text())[-2:]==[[summary]]*2
    assert trace_file.read_bytes()==before_lookup_trace
    os.kill(sent['pid'], 0)
    os.kill(route['controller_pid'], 0)
    remote = events(windows)
    assert [(e['action'],e['op']) for e in remote if e['event']=='executor']==[
        ('list',listing['op']),('read',read['op'])]
    assert [(e['action'],e['op']) for e in remote[boundary:] if e['event']=='request']==[('id',read['op'])]*2
    after = counts(remote,events(mac))
    assert before==after and ledger(state)==[listing,read,committed,summary]
    tui.stdin.write(b'/quit\n')
    tui.stdin.close()
    assert tui.wait(30)==0
    # A new process also sees the same claim and cannot issue another completion.
    reopened = subprocess.run([sys.executable,'-Bu',str(Path(__file__).resolve()),'--controller',str(out),
                               'lookup',window,str(out/'fault-config.json')],input=check+'/quit\n',text=True,
                              capture_output=True,check=True,timeout=45,env=dict(os.environ,CXF_LAUNCH_STATE=str(out)))
    assert json_arrays(reopened.stdout)==[[summary]]
    journal = events(mac)
    assert counts(events(windows),journal)==before
    if peer_case:
        audit=native_receipt.journal(route['host'],pin)
        save(out/'native-windows-witness.json',audit)
        requests=[e for e in audit if e['event']=='request']
        assert requests[0]['action']=='run' and len(requests)>=2
        assert all(e['action']=='id' for e in requests[1:]) and all(e['op']==summary['op'] for e in requests)
        model_request,=[e for e in audit if e['event']=='model_request']
        model_reply,=[e for e in audit if e['event']=='model_reply']
        assert model_request['analysis_sha256']==reply['sha256'] and model_request['op']==model_reply['op']==summary['op']
        assert not any(e['event']=='summary_input' for e in journal)
    else:
        assert sum(e['event']=='summary_sent' for e in journal)==1
        witness, = [e for e in journal if e['event']=='summary_input']
        assert witness['fields']==['analysis','analysis_op'] and witness['analysis_op']==analysis['op']
        assert witness['analysis_sha256']==reply['sha256']
    result = dict(case=case,question=QUESTION,primary=route['model'],analyzer=sent['model'],
                  summary_op=summary['op'],summary_status=expected_state,confirmed_answer=summary.get('answer'),
                  windows_summary_requests=1,windows_summary_replies=1,reopened_receipt_matches=True,
                  task=read['task'],read_op=read['op'],analysis_op=analysis['op'],parent_op=committed['parent_op'],
                  model_calls=calls,primary_round_rc=rounds,task_final_bytes=task_final_bytes,
                  delivery_sha256=read['sha256'],delivery_bytes=len(data),analysis_reply_sha256=reply['sha256'],
                  analysis_reply_bytes=len(raw),cpu_progress_before_cut_seconds=round(cpu_progress, 3),
                  native_sent_to_offline_pipe_check_ms=round((ready['ns']-sent['ns'])/1e6,2),
                  offline_pipe_check_to_native_reply_ms=round((reply['ns']-ready['ns'])/1e6,2),
                  confirmed_cut_to_observed_commit_ms=round((observed_commit_ns-cut_ns)/1e6,2),
                  offline_status={'read':read['status'],'peer_lookup':'unavailable','analysis':committed['status']},
                  online_status={'read':read['status'],'analysis':committed['status']},
                  both_routes_closed=True,same_tui_and_native_alive=True,online_queries_per_id=2,
                  windows_queries_after_cut=['id','id'],primary_trace_unchanged_during_lookups=True,
                  before_lookup_counts=before,after_lookup_counts=after,worker_executor_sha256=worker['executor_sha256'])
    if peer_case:
        result.update(windows_status_at_cut=at_cut['status'],mac_status_at_cut='unknown',
                      windows_id_queries=len(requests)-1,windows_reply_sha256=model_reply['answer_sha256'])
    save(out/'verified.json', result)
    print(json.dumps(result, ensure_ascii=False), flush=True)


def verify_online(out,tui,file_tunnel,connect_file,file_port,summary_link,connect_summary,worker,args):
    state, mac, windows = out/'state', out/'mac-witness.jsonl', out/'windows-witness.jsonl'
    screen,trace=out/'first-tui.log',out/'tools.trace'
    transport=wait_for(lambda: next((e for e in events(mac) if e['event']=='peer_transport'),None),
                       tui,'first Windows summary dispatch after online analysis',300)
    route=json.loads((out/'model-forward.json').read_bytes())
    pin=json.loads((out/'fault-config.json').read_bytes())['windows_summary']
    def boundary():
        audit=native_receipt.journal(args.host,pin)
        return audit if any(e['event']=='before_output' for e in audit) else None
    audit=wait_for(boundary,tui,'Windows confirmed answer before first response byte',100)
    listing,read,analysis,pending=ledger(state)
    task,op=pending['task'],pending['op']
    assert all(r['task']==task for r in (listing,read,analysis))
    assert [r['action'] for r in (listing,read,analysis,pending)]==['list','read','analyze','summary']
    assert listing['status']==read['status']==analysis['status']=='confirmed' and pending['status']=='unknown'
    assert read['path'] in listing['files'] and read['op']==analysis['parent_op']
    assert analysis['final_dispatch']=='not_sent' and analysis['summary_deployment']==pin
    assert pending['path']==analysis['op'] and 'answer' not in pending
    assert [e['event'] for e in audit]==['request','model_request','model_reply','before_output']
    assert audit[0]['action']=='run' and all(e['op']==op for e in audit)
    assert audit[-1]['status']=='confirmed' and audit[2]['answer_sha256']==audit[-1]['answer_sha256']
    native_reply,=[e for e in events(mac) if e['event']=='native_reply']
    assert native_reply['sha256']==sha256(analysis['analysis'].encode()).hexdigest()==audit[1]['analysis_sha256']
    assert any(e['event']=='routes_open_during_analysis' for e in events(mac))
    data=(state/'deliveries'/analysis['op']/read['path']).read_bytes()
    assert sha256(data).hexdigest()==read['sha256']==analysis['sha256']
    before=counts(events(windows),events(mac))
    expected=dict(windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
    assert before==expected
    original_trace=trace.read_bytes()
    calls=re.findall(r'^CALL (\S+) (.+)$',original_trace.decode(),re.M)
    assert calls==[('fs.list','windows'),('fs.read','windows/'+read['path']),('llm.local','mac/'+read['path'])]
    assert re.findall(rb'^=== call \d+ === rc=(-?\d+)$',original_trace,re.M)==[b'0']*3
    assert active(file_port) and active(route['port']) and summary_link.poll() is None
    assert '最终答复]' not in screen.read_text()
    os.kill(transport['pid'],0)
    save(out/'original-ops.json',[listing,read,analysis,pending])
    stop(file_tunnel)
    change_model_forward(route,'cancel')
    stop(summary_link)
    assert not active(file_port) and not active(route['port'])
    wait_for(lambda: op+' unknown' in screen.read_text(),tui,'original window reports unavailable receipt')
    assert ledger(state)[-1]==pending and '最终答复]' not in screen.read_text()

    connect_file()
    change_model_forward(route,'forward')
    connect_summary()
    wait_for(lambda: op+' confirmed' in screen.read_text(),tui,'automatic original-ID reconciliation')
    summary=ledger(state)[-1]
    answer=summary['answer']
    assert f'[{args.window} 最终答复] '+answer in screen.read_text()
    assert summary['op']==op and summary['status']=='confirmed' and summary['parent_op']==analysis['op']
    assert sha256(answer.encode()).hexdigest()==summary['answer_sha256']==audit[-1]['answer_sha256']
    tui.stdin.write(('/receipts '+op+'\n/history '+args.window+'\n/quit\n').encode())
    tui.stdin.close()
    assert tui.wait(30)==0 and json_arrays(screen.read_text())==[[summary]]
    assert screen.read_text().count(f'[{args.window} 最终答复] '+answer)==2  # initial display and /history
    audit_after=native_receipt.journal(args.host,pin)
    save(out/'native-windows-witness.json',audit_after)
    queries=audit_after[len(audit):]
    assert audit_after[:len(audit)]==audit and queries and all(
        e==dict(event='request',action='id',op=op) for e in queries)
    after=counts(events(windows),events(mac))
    assert before==after and trace.read_bytes()==original_trace
    assert ledger(state)==[listing,read,analysis,summary]
    result=dict(case=args.case,question=QUESTION,window=args.window,task=task,read_op=read['op'],
                analysis_op=analysis['op'],summary_op=op,original_window_answer=answer,
                windows_committed_answer_sha256=audit[-1]['answer_sha256'],mac_answer_sha256=summary['answer_sha256'],
                file_sha256=read['sha256'],analysis_sha256=native_reply['sha256'],primary=route['model'],
                analyzer=analysis['analysis_model'],analysis_online=True,all_window_routes_cut_after_commit=True,
                states_at_cut=dict(mac=pending['status'],windows=audit[-1]['status']),mac_after=summary['status'],
                original_id_queries_at_windows=len(queries),same_window_history_matches=True,
                before_cut_counts=before,after_recovery_counts=after,primary_selection_calls=len(calls),
                windows_model_requests=sum(e['event']=='model_request' for e in audit_after),
                windows_model_replies=sum(e['event']=='model_reply' for e in audit_after),
                worker_executor_sha256=worker['executor_sha256'])
    save(out/'verified.json',result)
    print(json.dumps(result,ensure_ascii=False),flush=True)


def verify_online_precommit(out,args,tui=None):
    state=out/'state'
    screen=out/'first-tui.log'
    mac=out/'mac-witness.jsonl'
    windows=out/'windows-witness.jsonl'
    trace=out/'tools.trace'
    cfg=json.loads((out/'fault-config.json').read_bytes())
    automatic=args.case==BOTH_UNKNOWN
    if automatic:
        wait_for(lambda: any(e['event']=='worker_exit' for e in events(mac)),tui,'Windows worker exit',300)
        tui.stdin.close()
        assert tui.wait(30)==0
    elif tui is not None:
        wait_for(lambda: re.search(r'\[.*?汇总回执\] [0-9a-f]{64} unknown',screen.read_text()),
                 tui,'original window receives pending Windows receipt',300)
    rows=ledger(state)
    listing,read,analysis,summary=rows
    op=summary['op']
    assert [r['action'] for r in rows]==['list','read','analyze','summary']
    assert [r['status'] for r in rows]==['confirmed','confirmed','confirmed','unknown']
    assert all(r['task']==summary['task'] for r in rows)
    assert read['path'] in listing['files'] and analysis['parent_op']==read['op']
    assert summary['path']==analysis['op'] and analysis['summary_deployment']==cfg['windows_summary']
    assert 'answer' not in summary and 'answer_sha256' not in summary
    if not automatic:
        assert op+' unknown' in screen.read_text()
    if tui is not None:
        save(out/'original-ops.json',rows)
    else:
        assert json.loads((out/'original-ops.json').read_bytes())==rows
    route=json.loads((out/'model-forward.json').read_bytes())
    if tui is not None and not automatic:
        assert active(route['port']) and active(cfg['port'])
    local=events(mac)
    assert [e['event'] for e in local]==['native_sent','routes_open_during_analysis','native_reply',
                                         'routes_open_after_analysis','worker_exit']
    # Windows SSH shells may map the worker's nonzero exit to 1. The Windows
    # precommit witness, an empty run channel, and independent ID replies locate the fault.
    exit_event=local[-1]
    assert exit_event['code']!=0 and exit_event['action']=='run' and exit_event['op']==op
    assert exit_event['stdout_bytes']==0 and exit_event['mac_status']=='unknown'
    analysis_hash=sha256(analysis['analysis'].encode()).hexdigest()
    assert local[2]['sha256']==analysis_hash
    data=(state/'deliveries'/analysis['op']/read['path']).read_bytes()
    assert sha256(data).hexdigest()==analysis['sha256']==read['sha256']
    original_trace=trace.read_bytes()
    calls=re.findall(r'^CALL (\S+) (.+)$',original_trace.decode(),re.M)
    assert calls==[('fs.list','windows'),('fs.read','windows/'+read['path']),('llm.local','mac/'+read['path'])]
    assert re.findall(rb'^=== call \d+ === rc=(-?\d+)$',original_trace,re.M)==[b'0']*3
    expected=dict(windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
    snapshots={}
    lookup=dict(event='request',action='id',op=op)
    reply=dict(event='lookup_reply',op=op,status='unknown',has_answer=False)

    def verify_stage(stage,n):
        audit=native_receipt.journal(args.host,cfg['windows_summary'])
        assert [e['event'] for e in audit[:4]]==['request','model_request','model_reply','precommit_exit']
        assert all(e['op']==op for e in audit) and audit[0]['action']=='run'
        assert audit[1]['analysis_sha256']==analysis_hash and re.fullmatch('[0-9a-f]{64}',audit[2]['answer_sha256'])
        assert audit[3]==dict(event='precommit_exit',op=op,status='unknown',has_answer=False)
        assert audit[4:]==[lookup,reply]*n
        totals=counts(events(windows),events(mac))
        assert totals==expected and trace.read_bytes()==original_trace and ledger(state)==rows
        snapshots[stage]=dict(mac=summary['status'],windows=audit[-1]['status'],windows_id_queries=n,
                              counts=totals,primary_selection_calls=len(calls),
                              windows_model_requests=sum(e['event']=='model_request' for e in audit),
                              windows_model_replies=sum(e['event']=='model_reply' for e in audit))
        if automatic:
            seen=peer_unknown_observations(state)
            assert seen==([(op,cfg['windows_summary'])] if n else [])
            snapshots[stage]['peer_unknown_recorded']=bool(seen)
        return audit

    if automatic:
        audit=verify_stage('worker_exit_before_controller_restart',0)
        base=[sys.executable,'-Bu',str(Path(__file__).resolve()),'--controller',str(out)]
        env=dict(os.environ,CXF_LAUNCH_STATE=str(out))
        recovery=verify_unknown_reconnect(out,base,env,args,cfg,rows,expected,audit,verify_stage)
        audit=verify_stage('second_window_stopped',2)
    else:
        verify_stage('original_window_automatic_lookup',1)
        query='/receipts '+op+'\n'
        if tui is not None:
            tui.stdin.write(b'/quit\n')
            tui.stdin.close()
            assert tui.wait(30)==0
        assert '最终答复]' not in screen.read_text()

        restarted_trace=out/'restarted-primary.trace'
        reopened=subprocess.run([sys.executable,'-Bu',str(Path(__file__).resolve()),'--controller',str(out),
                                 'lookup',args.window,str(out/'fault-config.json')],cwd=ROOT,
                                env=dict(os.environ,CXF_LAUNCH_STATE=str(out)),
                                input=f'/trace {restarted_trace}\n'+query+'/trace off\n/quit\n',
                                capture_output=True,text=True,check=True,timeout=90)
        (out/'restart-tui.log').write_text(reopened.stdout+reopened.stderr)
        assert json_arrays(reopened.stdout)==[[summary]] and '最终答复]' not in reopened.stdout
        assert 'trace = off' in reopened.stdout and restarted_trace.read_bytes()==b''
        audit=verify_stage('restarted_window_explicit_lookup',2)
    save(out/'native-windows-witness.json',audit)
    result=dict(case=args.case,question=QUESTION,window=args.window,task=summary['task'],read_op=read['op'],
                analysis_op=analysis['op'],summary_op=op,primary=route['model'],analyzer=analysis['analysis_model'],
                file_sha256=read['sha256'],analysis_sha256=analysis_hash,analysis_online=True,
                worker_exit=local[-1],windows_events=audit,stages=snapshots,
                final_answer=None,worker_executor_sha256=events(windows)[0]['executor_sha256'])
    if automatic:
        result['recovery']=recovery
    else:
        result['restarted_primary_trace_bytes']=restarted_trace.stat().st_size
    save(out/'verified.json',result)
    print(json.dumps(result,ensure_ascii=False),flush=True)


@contextmanager
def restore_receipt_link(out,base,env,args,cfg,rows,before,audit,phase):
    """Restart with direct IP denied and resume the SSH receipt route after a witnessed transport failure."""
    op=rows[-1]['op']
    name=args.window
    state=out/'state'
    config=str(out/'fault-config.json')
    screen=out/'restart-tui.log'
    attempts=out/'reconnect-attempts.jsonl'
    sandbox=['/usr/bin/sandbox-exec','-p','(version 1)(allow default)(deny network-outbound (remote ip "*:*"))']
    probe="import socket,sys; print(socket.socket().connect_ex(('127.0.0.1',int(sys.argv[1]))))"
    assert active(cfg['port'])
    blocked=int(subprocess.check_output(sandbox+[sys.executable,'-Bc',probe,str(cfg['port'])],text=True,timeout=8))
    assert blocked in (errno.EACCES,errno.EPERM)
    offline_notice=f'[{name} 汇总回执] {op} unknown'
    with ExitStack() as stack:
        folder=stack.enter_context(tempfile.TemporaryDirectory(prefix='cxf-recover-',dir='/tmp'))
        control=Path(folder)/'control'
        log=stack.enter_context(screen.open('xb'))
        routed_env=dict(env,CXF_TEST_SUMMARY_SOCKET=str(control))
        proc=subprocess.Popen(sandbox+base+[phase,name,config],cwd=ROOT,
            env=routed_env,stdin=subprocess.PIPE,stdout=log,stderr=subprocess.STDOUT,
            start_new_session=True)
        stack.callback(interrupt_window,proc)
        wait_for(lambda: events(attempts),proc,'first offline ID lookup',45)
        offline_attempts=events(attempts)
        assert all(e==dict(event='unavailable',action='id',op=op) for e in offline_attempts)
        assert not control.exists() and ledger(state)==rows and not peer_unknown_observations(state)
        assert offline_notice in screen.read_text() and '最终答复]' not in screen.read_text()
        assert native_receipt.journal(args.host,cfg['windows_summary'])==audit
        assert counts(events(out/'windows-witness.jsonl'),events(out/'mac-witness.jsonl'))==before
        master=subprocess.Popen(['ssh','-nNTM','-S',str(control),'-o','ControlPersist=no',
            '-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ClearAllForwardings=yes',args.host],
            stdout=subprocess.DEVNULL,stderr=log)
        stack.callback(stop,master)
        wait_for(control.is_socket,master,'receipt transport restored',20)
        yield proc,blocked,sandbox,routed_env


def recover_on_reconnect(out,base,env,args,cfg,rows,before,audit,answer_hash):
    op=rows[-1]['op']
    name=args.window
    state=out/'state'
    config=str(out/'fault-config.json')
    screen=out/'restart-tui.log'
    attempts=out/'reconnect-attempts.jsonl'
    offline_notice=f'[{name} 汇总回执] {op} unknown'
    with restore_receipt_link(out,base,env,args,cfg,rows,before,audit,'reconnect-lookup') as (proc,blocked,_,_):
        wait_for(lambda: '最终答复]' in screen.read_text(),proc,'automatic confirmed display',60)
        final=ledger(state)[-1]
        assert ledger(state)==rows[:-1]+[final] and final['status']=='confirmed' and final['op']==op
        assert sha256(final['answer'].encode()).hexdigest()==answer_hash==final['answer_sha256']
        label=f"[{name} 最终答复] "+final['answer']+f"\n[汇总回执] {op} confirmed"
        assert screen.read_text().count(label)==1
        proc.stdin.write(f'/history {name}\n/quit\n'.encode())
        proc.stdin.flush()
        proc.stdin.close()
        assert proc.wait(20)==0
        history=screen.read_text().rsplit('── '+name+' ·',1)[1]
        assert history.count(label)==1 and history.count('最终答复]')==1 and offline_notice not in history
        after_link=native_receipt.journal(args.host,cfg['windows_summary'])
        assert after_link==audit+[dict(event='request',action='id',op=op),
            dict(event='lookup_reply',op=op,status='confirmed',answer_sha256=answer_hash)]
        assert counts(events(out/'windows-witness.jsonl'),events(out/'mac-witness.jsonl'))==before

    processes=events(out/'reconnect-processes.jsonl')
    assert all(e['binary'] in ('ssh','make','agentctl') for e in processes)
    assert [e['policy_only'] for e in processes if e['binary']=='agentctl']==[True]
    observed=events(attempts)
    assert observed[-1]==dict(event='reply',action='id',op=op,status='confirmed')
    assert observed[:-1] and all(e==dict(event='unavailable',action='id',op=op) for e in observed[:-1])
    second=subprocess.run(['/usr/bin/sandbox-exec','-p','(version 1)(allow default)(deny network*)',
        *base,'offline-lookup',name,config],cwd=ROOT,env=env,input=f'/history {name}\n/quit\n',
        capture_output=True,text=True,check=True,timeout=30)
    (out/'second-restart-tui.log').write_text(second.stdout+second.stderr)
    startup,history,end=second.stdout.split(name+'> ')
    assert startup.count(label)==history.count(label)==1 and history.count('最终答复]')==1 and label not in end
    assert ledger(state)==rows[:-1]+[final] and native_receipt.journal(args.host,cfg['windows_summary'])==after_link
    assert events(out/'offline-activity.jsonl')==[dict(event='start'),dict(event='end')]
    return dict(offline_notice_status='unknown',offline_windows_queries=0,direct_tcp_denial_errno=blocked,
                lookup_attempts=observed,recovery_processes=processes,commands_before_confirmation=[],
                history_entries_after_reconnect=1,history_entries_second_boot=1,
                second_boot_answer_sha256=answer_hash,second_boot_windows_queries=0,
                file_and_mac_counts_by_stage={k:before for k in ('offline','reconnected','second_boot')})


def peer_unknown_observations(state):
    with closing(sqlite3.connect((state/'node-receipts.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='summary_peer_unknown'").fetchone():
            return []
        return db.execute('SELECT op,deployment FROM summary_peer_unknown ORDER BY op').fetchall()


def verify_unknown_reconnect(out,base,env,args,cfg,rows,before,audit,verify_stage):
    name=args.window
    model_label=json.loads((out/'windows.json').read_text())['profiles'][name]['model']
    op=rows[-1]['op']
    assert rows[-2]['window']==name
    config=str(out/'fault-config.json')
    exits=out/'watcher-exits.jsonl'
    attempts=out/'reconnect-attempts.jsonl'
    stop_notice=f'[{name} 汇总回执] {op} unknown · 本轮查账未取得确认'
    generated=audit[2]
    size=generated['answer_bytes']
    assert size>0
    def check_no_answer(path):
        raw=path.read_bytes()
        assert '最终答复]'.encode() not in raw
        assert all(sha256(raw[i:i+size]).hexdigest()!=generated['answer_sha256'] for i in range(len(raw)-size+1))

    def inspect_stopped(proc,screen,phase,n):
        # stdin remains untouched until the real watcher has returned on its own.
        wait_for(lambda: len(events(exits))>=n,proc,'watcher ended after Windows unknown',55)
        assert events(exits)[-1]==dict(event='watcher_ended',phase=phase,stopped_by_shutdown=False)
        assert proc.poll() is None and screen.read_text().count(stop_notice)==1
        verify_stage(phase,n)
        proc.stdin.write(f'/history {name}\n/quit\n'.encode())
        proc.stdin.close()
        assert proc.wait(25)==0
        check_no_answer(screen)
        history=screen.read_text().split(f'── {name} ·')[-1]
        assert history.strip().splitlines()==[f"service · {model_label} ──",name+'>']

    check_no_answer(out/'first-tui.log')
    first='unknown-first-lookup'
    second='unknown-manual-lookup'
    with restore_receipt_link(out,base,env,args,cfg,rows,before,audit,first) as (proc,blocked,sandbox,routed_env):
        inspect_stopped(proc,out/'restart-tui.log',first,1)
        # The receipt channel stays up through startup and the explicit lookup.
        with (out/'second-restart-tui.log').open('xb') as log, ExitStack() as cleanup:
            again=subprocess.Popen(sandbox+base+[second,name,config],cwd=ROOT,env=routed_env,
                stdin=subprocess.PIPE,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            cleanup.callback(interrupt_window,again)
            wait_for(lambda: len(events(exits))==2,again,'second boot skipped automatic lookup',30)
            assert events(exits)[1]==dict(event='no_watcher',phase=second)
            second_log=out/'second-restart-tui.log'
            notice=f'Windows 已回过未知，可用 /receipts {op} 手动查账'
            assert notice in second_log.read_text()
            verify_stage('online_boot_before_manual_lookup',1)
            before_manual=len(events(attempts))
            again.stdin.write(f'/receipts {op}\n/history {name}\n/quit\n'.encode())
            again.stdin.close()
            assert again.wait(30)==0
            assert json_arrays(second_log.read_text())==[[rows[-1]]]
            assert len(events(attempts))==before_manual+1
            history=second_log.read_text().rsplit(f'── {name} ·',1)[1]
            assert history.strip().splitlines()==[f"service · {model_label} ──",name+'>']
            check_no_answer(second_log)
            verify_stage('after_manual_lookup',2)
    observed=events(attempts)
    unavailable=dict(event='unavailable',action='id',op=op)
    replied=dict(event='reply',action='id',op=op,status='unknown')
    assert observed[:-2] and all(e==unavailable for e in observed[:-2]) and observed[-2:]==[replied,replied]
    processes=events(out/'reconnect-processes.jsonl')
    assert len(processes)==len(observed) and all(e==dict(event='spawn',binary='ssh',policy_only=False) for e in processes)
    return dict(direct_tcp_denial_errno=blocked,offline_mac_status='unknown',offline_windows_id_queries=0,
                attempts=observed,watcher_exits=events(exits),explicit_id_queries=1,commands_before_watcher_exit=[],
                automatic_windows_queries_per_boot=[1,0],second_boot_online=True,history_final_entries=[0,0],
                generated_text_absent_from_all_transcripts=True,recovery_processes=processes)


def verify_late_commit(out,tui,base,env,args):
    state=out/'state'
    config=out/'fault-config.json'
    cfg=json.loads(config.read_bytes())
    name,pin=args.window,cfg['windows_summary']
    mac,windows=out/'mac-witness.jsonl',out/'windows-witness.jsonl'
    trace=out/'tools.trace'
    def journal():
        return native_receipt.journal(args.host,pin)

    wait_for(lambda: any(e['event']=='native_reply' for e in events(mac)),tui,'original Mac analysis',300)
    paused=wait_for(lambda: next((e for e in journal() if e['event']=='commit_paused'),None),
                    tui,'Windows generated answer awaiting permission to commit',70)
    rows=ledger(state)
    listing,read,analysis,pending=rows
    op=pending['op']
    assert [r['action'] for r in rows]==['list','read','analyze','summary']
    assert [r['status'] for r in rows]==['confirmed']*3+['unknown']
    assert all(r['task']==pending['task'] for r in rows) and pending['path']==analysis['op']
    assert analysis['window']==name and analysis['summary_deployment']==pin
    assert read['path'] in listing['files'] and analysis['parent_op']==read['op']
    delivered=(state/'deliveries'/analysis['op']/read['path']).read_bytes()
    assert sha256(delivered).hexdigest()==read['sha256']==analysis['sha256']
    assert paused['op']==op and paused['status']=='unknown' and not peer_unknown_observations(state)
    save(out/'original-ops.json',rows)
    original_trace=trace.read_bytes()
    calls=re.findall(r'^CALL (\S+) (.+)$',original_trace.decode(),re.M)
    assert calls==[('fs.list','windows'),('fs.read','windows/'+read['path']),('llm.local','mac/'+read['path'])]
    assert re.findall(rb'^=== call \d+ === rc=(-?\d+)$',original_trace,re.M)==[b'0']*3
    initial=journal()
    assert [e['event'] for e in initial]==['request','model_request','model_reply','commit_paused']
    answer_hash=initial[2]['answer_sha256']
    analysis_hash=sha256(analysis['analysis'].encode()).hexdigest()
    assert initial[1]['analysis_sha256']==analysis_hash and re.fullmatch('[0-9a-f]{64}',answer_hash)
    expected=dict(windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
    stages={}
    def stage(key,mac_status,audit,queries,marked):
        current=ledger(state)
        assert current[:-1]==rows[:-1] and current[-1]['op']==op and current[-1]['status']==mac_status
        if mac_status=='unknown':
            assert current==rows
        else:
            assert current[-1]['answer_sha256']==answer_hash==sha256(current[-1]['answer'].encode()).hexdigest()
        assert peer_unknown_observations(state)==([(op,pin)] if marked else [])
        totals=counts(events(windows),events(mac))
        assert totals==expected and trace.read_bytes()==original_trace
        assert all(e['op']==op for e in audit)
        assert [e['action'] for e in audit if e['event']=='request']==['run']+['id']*queries
        assert sum(e['event']=='model_request' for e in audit)==sum(e['event']=='model_reply' for e in audit)==1
        stages[key]=dict(mac=mac_status,windows_id_queries=queries,peer_unknown_recorded=marked,counts=totals,
                         primary_selection_calls=len(calls),windows_summary_requests=1,windows_summary_replies=1)
    stage('worker_paused', 'unknown',initial,0,False)

    def open_window(phase,log,stack):
        stream=stack.enter_context((out/log).open('xb'))
        proc=subprocess.Popen(base+[phase,name,str(config)],cwd=ROOT,env=env,stdin=subprocess.PIPE,
                              stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        stack.callback(interrupt_window,proc)
        return proc

    # A second TUI shares the original authorized ledger while the dispatching TUI awaits run.
    observer_log=out/'pending-lookup.log'
    with ExitStack() as stack:
        observer=open_window('lookup',observer_log.name,stack)
        wait_for(lambda: op+' unknown · 本轮查账未取得确认' in observer_log.read_text(),observer,
                 'Mac persisted authoritative unknown',20)
        observed=journal()
        assert observed==initial+[dict(event='request',action='id',op=op),
                                  dict(event='lookup_reply',op=op,status='unknown',answer_sha256=None)]
        stage('mac_observed_unknown','unknown',observed,1,True)
        observer.communicate(b'/quit\n',timeout=8)
        assert observer.returncode==0 and '最终答复]' not in observer_log.read_text()

    # Only the paused process holds the generated text. This one-use file carries no answer.
    native_receipt.native(args.host,"from pathlib import Path\n"+
        f"(Path.home()/'.cxf'/'summary-{pin}'/'release-{op}').touch(exist_ok=False)\n")
    wait_for(lambda: any(e['event']=='worker_exit' for e in events(mac)),tui,'lost original run response',20)
    tui.stdin.close()
    assert tui.wait(20)==0
    original_screen=(out/'first-tui.log').read_text()
    assert '最终答复]' not in original_screen
    exit_event=events(mac)[-1]
    assert (exit_event['op'],exit_event['action'],exit_event['stdout_bytes'],exit_event['mac_status'])==(op,'run',0,'unknown')
    assert exit_event['code']!=0
    committed=journal()
    assert committed==observed+[dict(event='commit_released',op=op,pid=paused['pid']),
        dict(event='committed_without_delivery',op=op,pid=paused['pid'],status='confirmed',answer_sha256=answer_hash)]
    stage('original_worker_committed','unknown',committed,1,True)
    with ExitStack() as stack:
        log=out/'restart-tui.log'
        online=open_window('late-manual',log.name,stack)
        wait_for(lambda: events(out/'watcher-exits.jsonl'),online,'online startup inspected pending ledger',15)
        assert events(out/'watcher-exits.jsonl')==[dict(event='no_watcher',phase='late-manual')]
        assert f'/receipts {op} 手动查账' in log.read_text() and '最终答复]' not in log.read_text()
        assert journal()==committed
        stage('online_before_manual','unknown',committed,1,True)
        online.communicate(f'/receipts {op}\n/history {name}\n/quit\n'.encode(),timeout=45)
        assert online.returncode==0
    final=ledger(state)[-1]
    assert final['parent_op']==analysis['op'] and final['deployment']==pin and final['analysis_sha256']==analysis_hash
    assert final['model']==json.loads((out/'model-forward.json').read_bytes())['model']
    text=log.read_text()
    assert json_arrays(text)==[[final]]
    label=f"[{name} 最终答复] "+final['answer']+f"\n[汇总回执] {op} confirmed"
    startup,manual,history,tail=text.split(name+'> ')
    assert label not in startup+tail and manual.count(label)==history.count(label)==1
    fetched=journal()
    assert fetched==committed+[dict(event='request',action='id',op=op),
                               dict(event='lookup_reply',op=op,status='confirmed',answer_sha256=answer_hash)]
    stage('after_manual','confirmed',fetched,2,True)

    sandbox=['/usr/bin/sandbox-exec','-p','(version 1)(allow default)(deny network*)']
    assert active(cfg['port'])
    probe="import socket,sys; print(socket.socket().connect_ex(('127.0.0.1',int(sys.argv[1]))))"
    denial=int(subprocess.check_output(sandbox+[sys.executable,'-Bc',probe,str(cfg['port'])],text=True,timeout=8))
    assert denial in (errno.EACCES,errno.EPERM)
    offline=subprocess.run(sandbox+base+['offline-lookup',name,str(config)],input=f'/history {name}\n/quit\n',
                           text=True,capture_output=True,env=env,cwd=ROOT,check=True,timeout=30)
    (out/'offline-tui.log').write_text(offline.stdout+offline.stderr)
    startup,history,tail=offline.stdout.split(name+'> ')
    assert startup.count(label)==history.count(label)==1 and history.count('最终答复]')==1 and label not in tail
    assert events(out/'offline-activity.jsonl')==[dict(event='start'),dict(event='end')]
    assert ledger(state)[-1]==final and journal()==fetched
    stage('offline_history','confirmed',fetched,2,True)
    save(out/'native-windows-witness.json',fetched)
    result=dict(case=LATE_COMMIT,question=QUESTION,window=name,task=pending['task'],read_op=read['op'],
                analysis_op=analysis['op'],summary_op=op,primary=final['model'],analyzer=analysis['analysis_model'],
                answer_sha256=answer_hash,analysis_sha256=analysis_hash,file_sha256=read['sha256'],
                windows_events=fetched,stages=stages,run_stdout_bytes=exit_event['stdout_bytes'],
                online_auto_queries=0,manual_queries=1,manual_history_entries=1,offline_history_entries=1,
                offline_network_denial_errno=denial,offline_activity=events(out/'offline-activity.jsonl'),
                worker_executor_sha256=events(windows)[0]['executor_sha256'])
    save(out/'verified.json',result)
    print(json.dumps(result,ensure_ascii=False),flush=True)


def verify_takeover(out,tui,base,env,args,tunnel,reconnect):
    name=args.window
    config=out/'fault-config.json'
    cfg=json.loads(config.read_bytes())
    pin=cfg['windows_summary']
    state=out/'state'
    mac,windows=out/'mac-witness.jsonl',out/'windows-witness.jsonl'
    def run_exit():
        return next((e for e in events(mac) if e['event']=='worker_exit'),None)
    cut=wait_for(run_exit,tui,'Windows run ended before any Mac fallback lookup',300) if tui else run_exit()
    assert cut is not None
    rows=ledger(state)
    listing,read,analysis,intent=rows
    op=intent['op']
    expected_status='confirmed' if args.case=='standby-confirmed' else 'unknown'
    assert [r['action'] for r in rows]==['list','read','analyze','summary']
    assert [r['status'] for r in rows]==['confirmed']*3+['unknown']
    assert all(r['task']==intent['task'] for r in rows)
    assert cut['action']=='run' and cut['op']==op and cut['stdout_bytes']==0
    assert read['path'] in listing['files'] and read['op']==analysis['parent_op'] and analysis['op']==intent['path']
    assert analysis['summary_standby'] and analysis['summary_deployment']==pin
    assert sha256((state/'deliveries'/analysis['op']/read['path']).read_bytes()).hexdigest()==read['sha256']==analysis['sha256']
    trace=out/'tools.trace'
    initial_trace=trace.read_bytes()
    calls=re.findall(r'^CALL (\S+) (.+)$',initial_trace.decode(),re.M)
    assert calls==[('fs.list','windows'),('fs.read','windows/'+read['path']),('llm.local','mac/'+read['path'])]
    route=json.loads((out/'model-forward.json').read_bytes())
    if tui is not None:
        interrupt_window(tui)
        tui.stdin.close()
        stop(tunnel)
        assert tui.returncode==-signal.SIGKILL
    assert not active(cfg['port']) and not active(route['port'])
    audit=native_receipt.journal(args.host,pin)
    assert [e['event'] for e in audit]==['request','request','model_request','model_reply',
        'committed_without_delivery' if expected_status=='confirmed' else 'precommit_exit']
    assert [e['action'] for e in audit[:2]]==['sync','run'] and all(e['op']==op for e in audit)
    assert audit[-1]['status']==expected_status and len(audit[3]['answer_sha256'])==64
    before=counts(events(windows),events(mac))
    assert before==dict(windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)

    # The management observer passes only the deployment. Windows discovers the ID locally.
    native_program=f"""from pathlib import Path
import json,sqlite3,subprocess,sys
root=Path.home()/'.cxf'/'summary-{pin}'
cmd=[sys.executable,'-IB',str(root/'windows_summary.py')]
items=json.loads(subprocess.check_output(cmd+['standby-list']))
[item]=items
op=item['op']
processes=[subprocess.Popen(cmd+['takeover',op],stdout=subprocess.PIPE) for _ in range(2)]
results=[json.loads(p.communicate(timeout=12)[0]) for p in processes]
assert all(p.returncode==0 for p in processes) and results[0]==results[1]
with sqlite3.connect((root/'standby.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
    cp,epoch,admitted,recovered=db.execute('SELECT checkpoint,epoch,admitted,recovered FROM checkpoints WHERE op=?',(op,)).fetchone()
print(json.dumps(dict(items=items,result=results[0],processes=len(processes),checkpoint=json.loads(cp),
    checkpoint_bytes=len(cp),epoch=epoch,admitted=admitted,recovered_bytes=len(recovered or b''))))
"""
    standby=json.loads(native_receipt.native(args.host,native_program))
    cp=standby['checkpoint']
    assert cp==dict(op=op,deployment=pin,task=intent['task'],action='summary',node='windows',
        parent_op=analysis['op'],policy=intent['policy'],model=route['model'],
        analysis_sha256=sha256(analysis['analysis'].encode()).hexdigest(),read_op=read['op'],file_sha256=read['sha256'])
    assert standby['items']==[dict(op=op,epoch=1,status='unknown')]
    assert (standby['processes'],standby['epoch'],standby['admitted'])==(2,2,1)
    take=standby['result']
    assert take['status']==expected_status and take['owner']=='windows-standby' and take['epoch']==2
    assert take['op']==op and take['task']==intent['task'] and take['deployment']==pin
    answer=take.get('receipt',{}).get('answer')
    if expected_status=='confirmed':
        assert sha256(answer.encode()).hexdigest()==audit[3]['answer_sha256']==take['receipt']['answer_sha256']
    else:
        assert 'receipt' not in take and not standby['recovered_bytes']
    assert ledger(state)==rows and native_receipt.journal(args.host,pin)==audit
    assert counts(events(windows),events(mac))==before and trace.read_bytes()==initial_trace

    if reconnect:
        reconnect()
    log=out/'restart-tui.log'
    with log.open('xb') as stream, ExitStack() as stack:
        back=subprocess.Popen(base+['lookup',name,str(config)],env=env,cwd=ROOT,stdin=subprocess.PIPE,
                              stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        stack.callback(interrupt_window,back)
        marker=(op+' confirmed' if answer else op+' unknown · 本轮查账未取得确认')
        wait_for(lambda: marker in log.read_text(),back,'returning original Mac window reconciled',45)
        back.communicate(f'/history {name}\n/quit\n'.encode(),timeout=15)
        assert back.returncode==0
    final=ledger(state)[-1]
    assert final['status']==expected_status and final['op']==op and ledger(state)[:-1]==rows[:-1]
    history=log.read_text().rsplit('── '+name+' ·',1)[1]
    if answer:
        assert final['answer']==answer and history.count(f'[{name} 最终答复] '+answer)==1
    else:
        assert final==intent and '最终答复]' not in log.read_text()
        assert peer_unknown_observations(state)==[(op,pin)]
    finished=native_receipt.journal(args.host,pin)
    assert finished==audit+[dict(event='request',action='id',op=op),
        dict(event='lookup_reply',op=op,status=expected_status,answer_sha256=final.get('answer_sha256'))]
    assert counts(events(windows),events(mac))==before and trace.read_bytes()==initial_trace
    save(out/'verified.json',dict(case=args.case,question=QUESTION,window=name,task=intent['task'],summary_op=op,
        analysis_op=analysis['op'],read_op=read['op'],primary=route['model'],analyzer=analysis['analysis_model'],
        checkpoint_bytes=standby['checkpoint_bytes'],recovered_bytes=standby['recovered_bytes'],
        checkpoint_fields=sorted(cp),admissions=standby['admitted'],windows_controllers=standby['processes'],
        epoch_before=1,epoch_after=take['epoch'],owner=take['owner'],mac_offline=dict(controller_stopped=True,
        file_route_closed=True,model_route_closed=True),mac_before='unknown',standby_status=take['status'],
        mac_after=final['status'],answer_sha256=final.get('answer_sha256'),windows_events=finished,
        primary_selection_calls=len(calls),counts=before,history_final_entries=history.count('最终答复]'),
        worker_executor_sha256=events(windows)[0]['executor_sha256']))
    print('PASS',args.case,op,expected_status,flush=True)


def verify_returned_primary_fence(out,host):
    """Probe the original checkpoint with sync only. Never send another run."""
    from windows_summary import Peer
    path=out/'verified.json'
    result=json.loads(path.read_bytes())
    assert result['case'] in TAKEOVERS and result['epoch_after']==2
    cfg=json.loads((out/'fault-config.json').read_bytes())
    pin=cfg['windows_summary']
    _,read,analysis,summary=ledger(out/'state')
    op=result['summary_op']
    assert op==summary['op'] and analysis['op']==result['analysis_op']
    cp=dict(op=op,deployment=pin,task=summary['task'],action='summary',node='windows',
            parent_op=analysis['op'],policy=summary['policy'],model=result['primary'],
            analysis_sha256=sha256(analysis['analysis'].encode()).hexdigest(),read_op=read['op'],file_sha256=read['sha256'])
    before=result['windows_events']
    assert 'primary_sync_after_return' not in result and native_receipt.journal(host,pin)==before
    ack=Peer(host,pin).exchange(dict(action='sync',op=op,checkpoint=cp))
    assert ack==dict(op=op,deployment=pin,epoch=2,status='fenced')
    assert native_receipt.journal(host,pin)==before+[dict(event='request',action='sync',op=op)]
    result['primary_sync_after_return']=dict(epoch=ack['epoch'],status=ack['status'],extra_runs=0)
    save(path,result)


def verify_mac_crash(out,tui,base,env,args):
    state=out/'state'
    mac=out/'mac-witness.jsonl'
    windows=out/'windows-witness.jsonl'
    trace=out/'tools.trace'
    screen=out/'first-tui.log'
    cfg=json.loads((out/'fault-config.json').read_bytes())
    automatic=args.case==MAC_AUTO
    offline=automatic or args.case==MAC_PREDISPLAY
    boundary='before_mac_display' if offline else 'before_mac_summary_commit'
    mac_status='confirmed' if offline else 'unknown'
    cut=wait_for(lambda: next((e for e in events(mac) if e['event']==boundary),None),
                 tui,boundary,300)
    rows=ledger(state)
    listing,read,analysis,pending=rows
    op=pending['op']
    assert [r['action'] for r in rows]==['list','read','analyze','summary']
    assert [r['status'] for r in rows]==['confirmed']*3+[mac_status]
    assert all(r['task']==pending['task'] for r in rows)
    assert pending['path']==analysis['op']==cut['parent_op'] and cut['op']==op
    assert read['path'] in listing['files'] and analysis['parent_op']==read['op']
    if offline:
        assert sha256(pending['answer'].encode()).hexdigest()==pending['answer_sha256']==cut['received_answer_sha256']
        assert pending['answer'] not in screen.read_text()
    else:
        assert 'answer' not in pending and 'answer_sha256' not in pending
    assert '最终答复]' not in screen.read_text() and cut['mac_status']==mac_status
    forwarded=events(mac)
    assert [e['event'] for e in forwarded]==['native_sent','routes_open_during_analysis','native_reply',
                                             'routes_open_after_analysis',boundary]
    audit=native_receipt.journal(args.host,cfg['windows_summary'])
    assert [e['event'] for e in audit]==['request','model_request','model_reply','before_output']
    assert all(e['op']==op for e in audit) and audit[0]['action']=='run' and audit[-1]['status']=='confirmed'
    answer_hash=cut['received_answer_sha256']
    assert cut['receipt_answer_sha256']==answer_hash==audit[2]['answer_sha256']==audit[-1]['answer_sha256']
    analysis_hash=sha256(analysis['analysis'].encode()).hexdigest()
    assert audit[1]['analysis_sha256']==analysis_hash==forwarded[2]['sha256']
    data=(state/'deliveries'/analysis['op']/read['path']).read_bytes()
    assert sha256(data).hexdigest()==analysis['sha256']==read['sha256']
    original_trace=trace.read_bytes()
    calls=re.findall(r'^CALL (\S+) (.+)$',original_trace.decode(),re.M)
    assert calls==[('fs.list','windows'),('fs.read','windows/'+read['path']),('llm.local','mac/'+read['path'])]
    assert re.findall(rb'^=== call \d+ === rc=(-?\d+)$',original_trace,re.M)==[b'0']*3
    before=counts(events(windows),forwarded)
    assert before==dict(windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
    save(out/'original-ops.json',rows)
    interrupt_window(tui)  # Only the isolated test TUI process group.
    tui.stdin.close()
    assert tui.returncode==-signal.SIGKILL and ledger(state)==rows

    if args.case==MAC_RECONNECT:
        reconnect=recover_on_reconnect(out,base,env,args,cfg,rows,before,audit,answer_hash)
        final=ledger(state)[-1]
        queries=[]
    else:
        restarted_trace=out/'restarted-primary.trace'
        config=str(out/'fault-config.json')
        queries=[] if automatic else [f'/receipts {op}']*2
        commands=[*queries,f'/history {args.window}']
        if offline:
            sandbox=['/usr/bin/sandbox-exec','-p','(version 1)(allow default)(deny network*)']
            # The same policy covers the fresh TUI and all children. Independently
            # demonstrate denial on the still-live file route before starting it.
            assert active(cfg['port'])
            probe="import socket,sys; print(socket.socket().connect_ex(('127.0.0.1',int(sys.argv[1]))))"
            blocked=int(subprocess.check_output(sandbox+[sys.executable,'-Bc',probe,str(cfg['port'])],text=True,timeout=8))
            assert blocked in (errno.EACCES,errno.EPERM)
            restart=sandbox+base+['offline-lookup',args.window,config]
        else:
            commands=[f'/trace {restarted_trace}',*commands,'/trace off']
            restart=base+['lookup',args.window,config]
        commands.append('/quit')
        boots=[]
        for boot in range(2 if automatic else 1):
            reopened=subprocess.run(restart,cwd=ROOT,env=env,input='\n'.join(commands)+'\n',
                                    text=True,capture_output=True,check=True,timeout=90)
            (out/('second-restart-tui.log' if boot else 'restart-tui.log')).write_text(reopened.stdout+reopened.stderr)
            if automatic:
                label=f"[{args.window} 最终答复] "+pending['answer']+f"\n[汇总回执] {op} confirmed"
                first,history,tail=reopened.stdout.split(args.window+'> ')
                assert first.count(label)==history.count(label)==1 and label not in tail
                assert not json_arrays(reopened.stdout) and ledger(state)==rows
                assert native_receipt.journal(args.host,cfg['windows_summary'])==audit
                observed=counts(events(windows),events(mac))
                assert observed==before and events(mac)==forwarded and trace.read_bytes()==original_trace
                boots.append(dict(startup_op=op,startup_answer_sha256=answer_hash,history_entries=history.count(label),
                                  commands=commands,counts=observed,windows_id_queries=0))
        final=ledger(state)[-1]
        assert final['op']==op and final['parent_op']==analysis['op'] and final['status']=='confirmed'
        assert final['answer_sha256']==answer_hash==sha256(final['answer'].encode()).hexdigest()
        assert ledger(state)==rows[:-1]+[final] and json_arrays(reopened.stdout)==[[final] for _ in queries]
        label=f"[{args.window} 最终答复] "+final['answer']
        assert reopened.stdout.count(label)==2  # once on recovery, once when viewing the window's history
        assert reopened.stdout.rfind(label)>reopened.stdout.rfind('── '+args.window+' ·')
        if offline:
            activity=events(out/'offline-activity.jsonl')
            assert activity==[dict(event='start'),dict(event='end')]*(2 if automatic else 1) and rows[-1]==final
        else:
            assert 'trace = off' in reopened.stdout and restarted_trace.read_bytes()==b''
    after=counts(events(windows),events(mac))
    assert before==after and trace.read_bytes()==original_trace and events(mac)==forwarded
    final_audit=native_receipt.journal(args.host,cfg['windows_summary'])
    expected_queries=[] if offline else [dict(event='request',action='id',op=op),
                            dict(event='lookup_reply',op=op,status='confirmed',answer_sha256=answer_hash)]
    assert final_audit==audit+expected_queries
    save(out/'native-windows-witness.json',final_audit)
    result=dict(case=args.case,question=QUESTION,window=args.window,task=pending['task'],read_op=read['op'],
                analysis_op=analysis['op'],summary_op=op,primary=final['model'],analyzer=analysis['analysis_model'],
                states_before_crash=dict(mac=pending['status'],windows=audit[-1]['status']),
                mac_exit_signal=-tui.returncode,mac_after_restart=final['status'],answer=final['answer'],
                mac_received_sha256=answer_hash,mac_committed_sha256=final['answer_sha256'],
                windows_events=final_audit,stages=dict(before_crash=before,after_recovery=after),
                primary_selection_calls=len(calls),explicit_summary_lookups=len(queries),
                windows_id_queries=sum(e.get('action')=='id' for e in final_audit),history_entries=1,file_sha256=read['sha256'],
                analysis_sha256=analysis_hash,worker_executor_sha256=events(windows)[0]['executor_sha256'])
    if offline:
        result.update(boundary=boundary,answer_visible_before_crash=False,network_denial_errno=blocked,
                      offline_activity=activity,mac_receipts_unchanged=rows==ledger(state))
        if automatic:
            assert analysis['window']==args.window
            result.update(origin_window=analysis['window'],offline_restarts=boots)
    elif args.case==MAC_RECONNECT:
        result.update(boundary=boundary,origin_window=analysis['window'],recovery=reconnect)
    else:
        result['restarted_primary_trace_bytes']=restarted_trace.stat().st_size
    save(out/'verified.json',result)
    print(json.dumps(result,ensure_ascii=False),flush=True)


def verify_lease_fault(out,tui,base,env,args,tunnel,connect,master,connect_summary):
    cfg=json.loads((out/'fault-config.json').read_bytes())
    pin=cfg['windows_summary']
    mac=out/'mac-witness.jsonl'
    state=out/'state'
    ready=wait_for(lambda: next((e for e in events(mac) if e['event']=='dispatch_ready'),None),tui,'lease sync',300)
    op=ready['op']
    route=json.loads((out/'model-forward.json').read_bytes())
    path=Path(env['CXF_TEST_SUMMARY_SOCKET'])
    def disconnect():
        stop(master)
        stop(tunnel)
        change_model_forward(route,'cancel')
        assert not path.exists() and not active(cfg['port']) and not active(route['port'])
    def renewals():
        return [e for e in events(mac) if e['event']=='heartbeat_reply' and e['status']=='renewed']
    wait_for(renewals,tui,'first renewal',15)
    disconnect()
    short_start=time.monotonic()
    wait_for(lambda:any(e['event']=='heartbeat_down' for e in events(mac)),tui,'missed renewal',8)
    prelude=f"""from pathlib import Path
import json,sys,subprocess,sqlite3
root=Path.home()/'.cxf'/'summary-{pin}'
cmd=[sys.executable,'-IB',str(root/'windows_summary.py')]
op={op!r}
"""
    short=json.loads(native_receipt.native(args.host,prelude+"print(subprocess.check_output(cmd+['takeover',op,'--candidate','a'*32]).decode())"))
    assert (short['epoch'],short['election'])==(1,'waiting')
    master=connect_summary()
    tunnel=connect()
    change_model_forward(route,'forward')
    short_ms=(time.monotonic()-short_start)*1000
    assert short_ms<12_000
    wait_for(lambda: len(renewals())>=2,tui,'same primary renewed after disconnect',12)
    (out/'release-dispatch').touch()
    def committed():
        return next((e for e in native_receipt.journal(args.host,pin) if e['event']=='before_output'),None)
    stored=wait_for(committed,tui,'Windows committed the original inference',55)
    assert stored['op']==op and stored['status']=='confirmed'
    interrupt_window(tui)
    tui.stdin.close()
    stop(master)
    stop(tunnel)
    assert not active(cfg['port']) and not active(route['port']) and not path.exists()
    assert ledger(state)[-1]['status']=='unknown'
    competition=prelude+"""import time
processes=[subprocess.Popen(cmd+['watch',op,'--candidate',c*32],stdout=subprocess.PIPE) for c in 'ab']
results=[json.loads(p.communicate(timeout=17)[0]) for p in processes]
assert all(p.returncode==0 for p in processes)
with sqlite3.connect((root/'standby.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 epoch,admitted,last_ns,winner=db.execute('SELECT epoch,admitted,last_ns,winner FROM checkpoints JOIN leases USING(op) WHERE op=?',(op,)).fetchone()
print(json.dumps(dict(results=results,epoch=epoch,admitted=admitted,winner=winner,
 elapsed_since_renewal_ms=(time.monotonic_ns()-last_ns)/1e6,pids=[p.pid for p in processes])))
"""
    race=json.loads(native_receipt.native(args.host,competition))
    owner,loser=sorted(race['results'],key=lambda row:row['election'],reverse=True)
    assert len(set(race['pids']))==2 and race['epoch']==2 and race['admitted']==1
    assert owner['election']=='owner' and loser['election']=='lost' and loser['status']=='unknown'
    assert owner['candidate']==race['winner'] and owner['receipt']['answer_sha256']==stored['answer_sha256']
    assert owner['op']==loser['op']==op and race['elapsed_since_renewal_ms']>=12_000
    connect()
    log=out/'restart-tui.log'
    with log.open('xb') as stream, ExitStack() as stack:
        back=subprocess.Popen(base+['lookup',args.window,str(out/'fault-config.json')],cwd=ROOT,env=env,
             stdin=subprocess.PIPE,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        stack.callback(interrupt_window,back)
        wait_for(lambda: op+' confirmed' in log.read_text(),back,'Mac recovered by original ID',45)
        back.communicate(('/history '+args.window+'\n/quit\n').encode(),timeout=15)
        assert back.returncode==0
    rows=ledger(state)
    assert [r['action'] for r in rows]==['list','read','analyze','summary'] and all(r['status']=='confirmed' for r in rows)
    assert rows[-1]['op']==op and rows[-1]['answer_sha256']==stored['answer_sha256']
    windows=native_receipt.journal(args.host,pin)
    assert all(e['op']==op for e in windows)
    assert [e['action'] for e in windows if e['event']=='request' and e['action']!='heartbeat']==['sync','run','id']
    assert sum(e['event']=='model_request' for e in windows)==sum(e['event']=='model_reply' for e in windows)==1
    execution=counts(events(out/'windows-witness.jsonl'),events(mac))
    assert execution==dict(windows_lists=1,windows_reads=1,snapshot_fetches=1,mac_native_requests=1,mac_native_replies=1)
    calls=re.findall(r'^CALL (\S+) ',(out/'tools.trace').read_text(),re.M)
    assert calls==['fs.list','fs.read','llm.local']
    save(out/'verified.json',dict(case=args.case,question=QUESTION,short_offline_ms=round(short_ms,2),
         short_election=short['election'],renewals=len(renewals()),ttl_seconds=12,epoch=race['epoch'],
         elapsed_since_last_renewal_ms=round(race['elapsed_since_renewal_ms'],2),contenders=2,
         owners=1,losers=1,admissions=race['admitted'],counts=execution,windows_summary_model_requests=1,
         planner_calls=len(calls),mac_before='unknown',mac_after='confirmed',lookup_by_original_id=True))
    print('PASS real lease failover',flush=True)


def start_benchmark_candidate(host,pin):
    # An independent Windows process observes only this benchmark deployment.
    # Registration precedes the timed prompt. Its last election probe must see epoch one.
    program=f"""from pathlib import Path
import json,sys,time,secrets
root=Path.home()/'.cxf'/'summary-{pin}'
sys.path.insert(0,str(root))
import windows_summary as w
cfg=json.loads((root/'deployment.json').read_bytes())
candidate=secrets.token_hex(16)
def head():
 with w.ledger(root,cfg,'standby.sqlite3') as db:
  return db.execute('SELECT rowid,op FROM checkpoints ORDER BY rowid DESC LIMIT 1').fetchone()
before=head()
print('ready',flush=True)
deadline=time.monotonic()+100
while time.monotonic()<deadline:
 current=head()
 if current!=before:
  op=current[1]
  result=w.standby_takeover(root,op,candidate)
  assert result.get('election')=='waiting'
  if w.worker_receipt(root,cfg,op).get('status')=='confirmed':
   print(json.dumps(dict(op=op,epoch=result['epoch'])),flush=True)
   break
 time.sleep(.1 if current==before else .4)
else: raise TimeoutError('no normal completion')
"""
    proc=subprocess.Popen(native_receipt.ssh(host)+['python','-I','-'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        proc.stdin.write(program.encode())
        proc.stdin.close()
        if not select.select([proc.stdout],[],[],16)[0] or proc.stdout.readline().strip()!=b'ready':
            raise RuntimeError('standby observer unavailable')
        return proc
    except BaseException:
        stop(proc)
        raise


def measure_lease_paths(out,base,env,args,cfg,routes=None,shared_pin=None):
    """Time from the ready window receiving the original text to its confirmed final."""
    profiles=json.loads((out/'windows.json').read_bytes())
    transport=args.case in ('lease-transport','lease-probe')
    probe=args.case=='lease-probe'
    modes=('on','reuse') if probe else (('off','on','reuse') if transport else ('off','on'))
    pins={} if routes else {mode:native_receipt.install(args.host,profiles['profiles'][args.window],
          'bench-off' if mode=='off' else 'bench-on') for mode in modes}
    if routes:
        modes=('reuse','tunnel','direct')
        pins={mode:shared_pin for mode in modes}
    samples=[]
    from itertools import permutations
    orders=list(permutations(modes))
    for pair in range(5 if probe else 21):
        for mode in orders[pair%len(orders)]:
            directory=out/f'{pair:02}-{mode}'
            directory.mkdir(mode=0o700)
            state=directory/'state'
            state.mkdir(mode=0o700)
            settings=dict(cfg,state=str(state),windows_summary=pins[mode])
            for key in ('windows_standby','windows_lease_seconds','windows_checkpoint_reuse'):
                settings.pop(key,None)
            if routes and mode in routes:
                settings['windows_resident_checkpoint']=routes[mode]
            if mode=='reuse':
                settings['windows_checkpoint_reuse']=True
            if mode!='off':
                settings.update(windows_standby=True,windows_lease_seconds=12)
            save(directory/'windows.json',profiles)
            save(directory/'fault-config.json',settings)
            screen=directory/'screen.log'
            with screen.open('xb') as stream, ExitStack() as stack:
                proc=subprocess.Popen(base[:-1]+[str(directory),'resident-time' if routes else ('sync-probe' if probe else 'lookup'),args.window,str(directory/'fault-config.json')],
                    cwd=ROOT,env=dict(env,CXF_LAUNCH_STATE=str(directory)),stdin=subprocess.PIPE,stdout=stream,
                    stderr=subprocess.STDOUT,start_new_session=True)
                stack.callback(interrupt_window,proc)
                wait_for(lambda: args.window+'> ' in screen.read_text(),proc,'ready benchmark TUI',90)
                observer=None
                if mode!='off':
                    observer=start_benchmark_candidate(args.host,pins[mode])
                    stack.callback(stop,observer)
                start=time.monotonic_ns()
                proc.stdin.write((QUESTION+'\n').encode());proc.stdin.flush()
                deadline=time.monotonic()+150
                while not re.search(r'\[汇总回执\] [0-9a-f]{64} confirmed',screen.read_text()):
                    if re.search(r'汇总回执\] [0-9a-f]{64} unknown',screen.read_text()):
                        # resume_final already attempted its ID lookup; preserve this original window.
                        raise RuntimeError('unknown summary; inspect original ID and stop benchmark')
                    if proc.poll() is not None or time.monotonic()>deadline:
                        raise RuntimeError('benchmark outcome uncertain; inspect ledger, do not resubmit')
                    time.sleep(.01)
                elapsed=(time.monotonic_ns()-start)/1e6
                proc.communicate(b'/quit\n',timeout=15)
                assert proc.returncode==0
                if observer:
                    assert observer.wait(12)==0
                    assert json.loads(observer.stdout.read())==dict(op=ledger(state)[-1]['op'],epoch=1)
                    observer.stdout.close()
            rows=ledger(state)
            assert [r['action'] for r in rows]==['list','read','analyze','summary'] and all(r['status']=='confirmed' for r in rows)
            samples.append(dict(pair=pair,mode=mode,ms=round(elapsed,3),op=rows[-1]['op'],answer_sha256=rows[-1]['answer_sha256']))
            if routes:
                sample=json.loads((directory/'sync.json').read_bytes())
                assert sample['op']==rows[-1]['op']
                samples[-1]['sync_ms']=sample['ns']/1e6
            save(out/'samples.json',samples)
    for mode,pin in pins.items():
        audit=native_receipt.journal(args.host,pin)
        for sample in (x for x in samples if x['mode']==mode):
            items=[e for e in audit if e['op']==sample['op']]
            assert [e['action'] for e in items if e['event']=='request' and e['action']!='heartbeat']==(['sync','run'] if mode!='off' else ['run'])
            assert sum(e['event']=='model_request' for e in items)==1
    print('PASS paired benchmark',len(samples),flush=True)


def run(args):
    os.umask(0o077)
    fault_case={'resident-fault':'lease-fault','resident-lost':'reuse-ack-lost','reuse-fault':'lease-fault',MAC_AUTO:MAC_PREDISPLAY,MAC_RECONNECT:MAC_PRECOMMIT}.get(args.case,args.case)
    out = args.out.resolve()
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    cfg = json.loads(args.config.read_text())
    shutil.copy2(Path(os.environ.get('CXF_LAUNCH_STATE', ROOT/'.cxf-launcher'))/'windows.json', out/'windows.json')
    state = out/'state'
    state.mkdir(mode=0o700)
    cfg['state'] = str(state)
    if fault_case in ('reuse-ack-lost','lease-fault',*PEER_CASES,ONLINE,PRECOMMIT,MAC_PRECOMMIT,MAC_PREDISPLAY,BOTH_UNKNOWN,LATE_COMMIT,*TAKEOVERS):
        profile=json.loads((out/'windows.json').read_text())['profiles'][args.window]
        assert profile['ssh_host']==args.host
        cfg['windows_summary']=native_receipt.install(args.host,profile,fault_case)
        if args.case in ('reuse-fault','reuse-ack-lost'):
            cfg['windows_checkpoint_reuse']=True
        if fault_case in ('lease-fault','reuse-ack-lost'):
            cfg.update(windows_standby=True,windows_lease_seconds=12)
        if fault_case in TAKEOVERS:
            cfg['windows_standby']=True
    else:
        cfg.pop('windows_summary',None)  # historical single-ledger controls
    # Users can query the dedicated controller state via the ordinary source service afterwards.
    save(out/'normal-config.json', cfg)
    mac_log, win_log = out/'mac-witness.jsonl', out/'windows-witness.jsonl'
    wsl_ip = str(IPv4Address(args.wsl_ip))
    ssh = ['ssh', '-T', '-S', 'none', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
           '-o', 'ConnectTimeout=6']
    if not all(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*', arg) for arg in
               [args.host, args.distro, args.user]) or not re.fullmatch(r'/[a-zA-Z0-9_./-]+', args.deployment):
        raise ValueError('expected SSH alias, WSL identities and a shell-safe absolute deployment path')
    wsl = ssh+[args.host, 'wsl.exe', '-d', args.distro, '-u', args.user, '--exec']
    folder = subprocess.check_output(wsl+['mktemp', '-d', args.deployment+'/fault-XXXXXXXX'], timeout=20).decode().strip()
    if not re.fullmatch(re.escape(args.deployment)+r'/fault-[A-Za-z0-9]{8}', folder):
        raise ValueError('unexpected temporary directory')
    (out/'remote-dir').write_text(folder+'\n')
    script = Path(__file__).with_name('node_disconnect_worker.py')
    subprocess.run(wsl+['tee', folder+'/witness.py'], input=script.read_bytes(), stdout=subprocess.DEVNULL,
                   timeout=20, check=True)
    env = dict(os.environ, CXF_LAUNCH_STATE=str(out))
    base = [sys.executable, '-Bu', str(Path(__file__).resolve()), '--controller', str(out)]
    cfg_path = out/'fault-config.json'
    with ExitStack() as resources:
        logger = resources.enter_context(win_log.open('xb'))
        errors = resources.enter_context((out/'worker.log').open('xb'))
        worker_case = 'link-only' if fault_case in ('resident-bench','lease-benchmark','lease-transport','lease-probe','reuse-ack-lost','lease-fault','summary-lost',*PEER_CASES,ONLINE,PRECOMMIT,MAC_PRECOMMIT,MAC_PREDISPLAY,BOTH_UNKNOWN,LATE_COMMIT,*TAKEOVERS) else fault_case
        worker = subprocess.Popen(wsl+['python3', '-Bu', folder+'/witness.py', args.deployment, wsl_ip, worker_case],
                                  stdin=subprocess.PIPE, stdout=logger, stderr=errors)

        def stop_worker():
            try:
                worker.communicate(b'stop\n', timeout=8)
            except subprocess.TimeoutExpired:
                stop(worker)
        resources.callback(stop_worker)
        ready = wait_for(lambda: next(iter(events(win_log)), None), worker, 'WSL worker readiness', 25)
        assert ready['event']=='ready' and ready['policy']==cfg['source_policy']
        assert all(sha256((ROOT/'tools'/name).read_bytes()).hexdigest()==h for name,h in ready['modules'].items())
        with socket.socket() as port_probe:
            port_probe.bind(('127.0.0.1', 0))
            port = port_probe.getsockname()[1]
        cfg.update(host='127.0.0.1', port=port)
        save(cfg_path, cfg)
        forwarding = ssh+['-N', '-o', 'ExitOnForwardFailure=yes', '-L',
                          f'127.0.0.1:{port}:{wsl_ip}:{ready["port"]}', args.host]

        def connect():
            tunnel = subprocess.Popen(forwarding, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors)
            resources.callback(stop, tunnel)
            wait_for(lambda: active(port), tunnel, 'dedicated LAN tunnel readiness', 18)
            return tunnel

        tunnel = connect()
        if args.case.startswith('resident-'):
            from resident_checkpoint_live import fixture
            if args.case=='resident-bench':
                profile=json.loads((out/'windows.json').read_bytes())['profiles'][args.window]
                pin=native_receipt.install(args.host,profile,'bench-on')
                routes=resources.enter_context(fixture(out,args.host,pin))
                measure_lease_paths(out,base,env,args,cfg,routes,pin)
                return
            routes=resources.enter_context(fixture(out,args.host,cfg['windows_summary'],lost=args.case=='resident-lost'))
            cfg['windows_resident_checkpoint']=routes['direct']
            save(cfg_path,cfg)
        if args.case in ('lease-benchmark','lease-transport','lease-probe'):
            measure_lease_paths(out,base,env,args,cfg)
            return
        if fault_case in (ONLINE,'lease-fault'):
            temp=resources.enter_context(tempfile.TemporaryDirectory(prefix='cxf-online-',dir='/tmp'))
            control=Path(temp)/'control'
            def connect_summary():
                master=subprocess.Popen(['ssh','-nNTM','-S',str(control),'-o','ControlPersist=no',
                    '-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ClearAllForwardings=yes',args.host],
                    stdout=subprocess.DEVNULL,stderr=errors)
                resources.callback(stop,master)
                wait_for(control.is_socket,master,'dedicated Windows summary connection',15)
                return master
            master=connect_summary()
            env['CXF_TEST_SUMMARY_SOCKET']=str(control)
        log = resources.enter_context((out/'first-tui.log').open('xb'))
        tui = subprocess.Popen(base+[fault_case, args.window, str(cfg_path)], cwd=ROOT, env=env,
                               stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        resources.callback(interrupt_window, tui)
        tui.stdin.write(('/trace '+str(out/'tools.trace')+'\n'+QUESTION+'\n').encode())
        tui.stdin.flush()
        if fault_case in (MAC_PRECOMMIT,MAC_PREDISPLAY):
            verify_mac_crash(out,tui,base,env,args)
            return
        if fault_case=='reuse-ack-lost':
            wait_for(lambda: re.search(r'汇总回执\] [0-9a-f]{64} unknown',(out/'first-tui.log').read_text()),
                     tui,'Mac retained ambiguous sync',120)
            tui.communicate(b'/quit\n',timeout=15)
            assert tui.returncode==0
            rows=ledger(state)
            assert [r['action'] for r in rows]==['list','read','analyze','summary']
            assert [r['status'] for r in rows]==['confirmed']*3+['unknown']
            op=rows[-1]['op']
            journal=native_receipt.journal(args.host,cfg['windows_summary'])
            assert [e['action'] for e in journal if e['event']=='request']==['sync','id']
            assert all(e['op']==op for e in journal)
            assert [e['event'] for e in journal]==['request','checkpoint_committed_without_ack','request']
            execution=counts(events(win_log),events(mac_log))
            assert all(v==1 for v in execution.values())
            save(out/'verified.json',dict(case=args.case,op=op,counts=execution,requests=['sync','id'],
                 checkpoint_committed=True,mac_status='unknown',windows_summary_requests=0))
            return
        if fault_case=='lease-fault':
            verify_lease_fault(out,tui,base,env,args,tunnel,connect,master,connect_summary)
            return
        if args.case in TAKEOVERS:
            verify_takeover(out,tui,base,env,args,tunnel,connect)
            verify_returned_primary_fence(out,args.host)
            return
        if args.case==LATE_COMMIT:
            verify_late_commit(out,tui,base,env,args)
            return
        if args.case in (PRECOMMIT,BOTH_UNKNOWN):
            verify_online_precommit(out,args,tui)
            return
        if args.case==ONLINE:
            verify_online(out,tui,tunnel,connect,port,master,connect_summary,ready,args)
            return
        if args.case in ('link-only','summary-lost',*PEER_CASES):
            verify_link_only(out, tui, tunnel, connect, port, ready,args.case,args.window)
            return
        witness, condition = (win_log, 'read_committed_before_reply') if args.case=='read' else (mac_log, 'native_reply')
        wait_for(lambda: any(e['event']==condition for e in events(witness)), tui, condition, 300)
        rows = ledger(state)
        pending = rows[-1]
        assert [r['action'] for r in rows] == (['list','read'] if args.case=='read' else ['list','read','analyze'])
        assert pending['status']=='unknown' and all(r['status']=='confirmed' for r in rows[:-1])
        task = pending['task']
        assert all(r['task']==task for r in rows)
        assert rows[1]['path'] in rows[0]['files']
        trace = re.findall(r'^CALL (\S+) (.+)$', (out/'tools.trace').read_text(), re.M)
        name = rows[1]['path']
        expected = [('fs.list','windows'), ('fs.read','windows/'+name)]
        if args.case=='analysis':
            expected.append(('llm.local','mac/'+name))
        assert trace==expected, trace
        delivery_sha = None
        if args.case=='analysis':
            data = (state/'deliveries'/pending['op']/name).read_bytes()
            delivery_sha = sha256(data).hexdigest()
            assert delivery_sha==rows[1]['sha256'] and len(data)==rows[1]['bytes']
        save(out/'original-ops.json', rows)
        stop(tunnel)
        assert not active(port), 'test tunnel did not disconnect'
        if args.case=='read':
            peer = wait_for(lambda: next((e for e in events(win_log) if e['event']=='peer_close'), None),
                            worker, 'source observes closed transport', 15)
            assert peer['detail'] in ('EOF','ConnectionResetError','BrokenPipeError')
            tui.stdin.write(b'/quit\n')
            tui.stdin.flush()
            assert tui.wait(30)==0
            assert 'windows/read unknown' in (out/'first-tui.log').read_text()
        else:
            interrupt_window(tui)
        tui.stdin.close()
        assert ledger(state)==rows
        first = counts(events(win_log), events(mac_log))
        win_cut = len(events(win_log))
        connect()
        # The restarted TUI only receives original operation IDs and then /quit.
        ops = [r['op'] for r in rows[1:]]
        queries = ''.join('/receipts '+op+'\n' for op in ops)*2+'/quit\n'
        output = subprocess.run(base+['lookup',args.window,str(cfg_path)], input=queries, text=True, cwd=ROOT,
                                env=env, capture_output=True, timeout=90, check=True)
        (out/'restart-tui.log').write_text(output.stdout+output.stderr)
        seen = json_arrays(output.stdout)
        expected_rows = ledger(state)[1:]
        assert seen==[[r] for r in expected_rows]*2 and [r['op'] for r in expected_rows]==ops
        assert expected_rows[0]['status']=='confirmed'
        if args.case=='analysis':
            assert expected_rows[1]['status']=='unknown'
        remote_events = events(win_log)
        assert [e['op'] for e in remote_events if e['event']=='executor']==[rows[0]['op'],rows[1]['op']]
        assert [(e['action'],e['op']) for e in remote_events[win_cut:] if e['event']=='request']==[('id',ops[0])]*2
        if args.case=='read':
            committed = next(e for e in remote_events if e['event']=='read_committed_before_reply')
            assert (committed['op'],committed['sha256'])==(ops[0],expected_rows[0]['sha256'])
        after = counts(remote_events,events(mac_log))
        n = int(args.case=='analysis')
        assert first==after==dict(windows_lists=1,windows_reads=1,snapshot_fetches=n,
                                  mac_native_requests=n,mac_native_replies=n)
        result = dict(case=args.case, task=task, model_calls=trace, read_op=ops[0],
                      analysis_op=ops[1] if n else None, before=[r['status'] for r in rows[1:]],
                      after=[r['status'] for r in expected_rows], before_lookup_counts=first, after_lookup_counts=after,
                      lookups_per_id=2, lookup_windows_requests=['id','id'], tunnel_closed=True,
                      delivery_sha256=delivery_sha, source_sha256=expected_rows[0]['sha256'],
                      native_witness=events(mac_log), worker_executor_sha256=ready['executor_sha256'])
        save(out/'verified.json',result)
        print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    if sys.argv[1:2]==['--controller']:
        controller()
    elif sys.argv[1:2]==['finish-precommit-lookup']:
        parser=argparse.ArgumentParser(description='Finish an interrupted pre-commit check using only the original receipt.')
        parser.add_argument('out',type=Path)
        parser.add_argument('--window',default='win-27b')
        args=parser.parse_args(sys.argv[2:])
        out=args.out.resolve(strict=True)
        profile=json.loads((out/'windows.json').read_bytes())['profiles'][args.window]
        args.host=profile['ssh_host']
        args.case=PRECOMMIT
        verify_online_precommit(out,args)
    elif sys.argv[1:2]==['finish-standby']:
        parser=argparse.ArgumentParser(description='Finish the standby check for an already dispatched test operation.')
        parser.add_argument('out',type=Path)
        parser.add_argument('--case',choices=TAKEOVERS,required=True)
        parser.add_argument('--window',default='win-27b')
        args=parser.parse_args(sys.argv[2:])
        out=args.out.resolve(strict=True)
        args.host=json.loads((out/'windows.json').read_bytes())['profiles'][args.window]['ssh_host']
        base=[sys.executable,'-Bu',str(Path(__file__).resolve()),'--controller',str(out)]
        verify_takeover(out,None,base,dict(os.environ,CXF_LAUNCH_STATE=str(out)),args,None,None)
        verify_returned_primary_fence(out,args.host)
    elif sys.argv[1:2]==['check-standby-fence']:
        parser=argparse.ArgumentParser(description=verify_returned_primary_fence.__doc__)
        parser.add_argument('out',type=Path)
        out=parser.parse_args(sys.argv[2:]).out.resolve(strict=True)
        name=json.loads((out/'verified.json').read_bytes())['window']
        host=json.loads((out/'windows.json').read_bytes())['profiles'][name]['ssh_host']
        verify_returned_primary_fence(out,host)
    elif sys.argv[1:2]==['lookup']:
        parser = argparse.ArgumentParser(description=lookup_only.__doc__)
        parser.add_argument('out', type=Path)
        parser.add_argument('--window', default='win-27b')
        lookup = parser.parse_args(sys.argv[2:])
        print(json.dumps(lookup_only(lookup.out, lookup.window)))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('--case', choices=['resident-bench','resident-fault','resident-lost','reuse-ack-lost','lease-transport','lease-probe','reuse-fault','lease-benchmark','lease-fault','read','analysis','link-only','summary-lost',*PEER_CASES,ONLINE,PRECOMMIT,MAC_PRECOMMIT,MAC_PREDISPLAY,MAC_AUTO,MAC_RECONNECT,BOTH_UNKNOWN,LATE_COMMIT,*TAKEOVERS], required=True)
        parser.add_argument('--config', type=Path, required=True)
        parser.add_argument('--out', type=Path, required=True)
        parser.add_argument('--deployment', required=True, help='Existing pinned WSL node-files deployment')
        parser.add_argument('--wsl-ip', required=True, help='WSL2 interface reachable by the Windows SSH server')
        parser.add_argument('--host', default='win-lan')
        parser.add_argument('--distro', default='cxf-wsl24')
        parser.add_argument('--user', default='cxfqa')
        parser.add_argument('--window', default='win-27b')
        run(parser.parse_args())
