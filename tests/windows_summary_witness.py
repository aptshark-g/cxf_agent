"""Test-only entry on Windows. Stop before emitting any bytes on the run channel."""
from pathlib import Path
import json
import os
import sys
import time

root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import windows_summary as production


def emit(event,**fields):
    with (root/'witness.jsonl').open('ab') as f:
        f.write(production.wire(dict(event=event,**fields))+b'\n')
        f.flush()
        os.fsync(f.fileno())


def checkpoint_probe():
    from contextlib import contextmanager
    from time import perf_counter_ns as clock
    stdout=sys.stdout.buffer
    stdin=sys.stdin.buffer
    stdout.write(b'ready\n')
    stdout.flush()
    for _ in range(5):
        if stdin.readline(16)!=b'ping\n':
            raise ValueError('missing clock ping')
        stdout.write(str(clock()).encode()+b'\n')
        stdout.flush()
    line=stdin.readline(production.LIMIT+1)
    read=clock()
    req=json.loads(line)
    if len(line)>production.LIMIT or req['action']!='sync':
        raise ValueError('expected a single bounded checkpoint')
    emit('request',action='sync',op=req['op'])
    logged=clock()
    ledger=production.ledger
    marks=[]
    @contextmanager
    def timed(*args,**kwargs):
        marks.append(clock())
        with ledger(*args,**kwargs) as db:
            marks.append(clock())
            yield db
            marks.append(clock())
        marks.append(clock())
    production.ledger=timed
    try:
        ack=production.serve_one(root,req)
    finally:
        production.ledger=ledger
    opened,locked,modified,closed=marks
    send=clock()
    segments=dict(witness=logged-read,validate=opened-logged,db_open=locked-opened,
                  db_update=modified-locked,commit_close=closed-modified,ack_prepare=send-closed)
    stdout.write(production.wire(dict(ack=ack,read_ns=read,send_ns=send,segments_ns=segments))+b'\n')
    stdout.flush()


if __name__=='__main__':
    if sys.argv[1:]==['--probe-sync']:
        checkpoint_probe()
        sys.exit(0)
    req=json.loads(sys.stdin.buffer.read(production.LIMIT+1))
    case=(root/'case').read_text()
    emit('request',action=req['action'],op=req['op'])
    def observe(cfg,request):
        emit('model_request',op=request['op'],analysis_sha256=production.digest(request['analysis'].encode()))
        answer=production.generate(cfg,request)
        size={'answer_bytes':len(answer.encode())} if case=='auto-reconnect-both-unknown' else {}
        emit('model_reply',op=request['op'],answer_sha256=production.digest(answer.encode()),**size)
        if case in ('online-windows-precommit','auto-reconnect-both-unknown','standby-unknown'):
            # Reopen the database read-only while the generated text is still on this stack.
            intent=production.serve_one(root,dict(action='id',op=request['op'],deployment=request['deployment']))
            assert intent['status']=='unknown' and 'answer' not in intent and 'answer_sha256' not in intent
            emit('precommit_exit',op=request['op'],status=intent['status'],has_answer=False)
            os._exit(74)  # Abruptly end only this test's Windows worker before the UPDATE.
        if case=='windows-late-commit':
            op=request['op']
            intent=production.serve_one(root,dict(action='id',op=op,deployment=cfg['id']))
            assert intent['status']=='unknown' and 'answer' not in intent
            emit('commit_paused',op=op,pid=os.getpid(),status=intent['status'])
            gate=root/('release-'+op)
            deadline=time.monotonic()+55
            while not gate.is_file():
                if time.monotonic()>=deadline:
                    raise TimeoutError('no release for this operation')
                time.sleep(.05)
            emit('commit_released',op=op,pid=os.getpid())
        if case=='windows-unknown':
            raise ConnectionError('test interrupted before durable answer commit')
        return answer
    try:
        row=production.serve_one(root,req,observe)
    except ConnectionError:
        if req['action']!='run' or case!='windows-unknown': raise
    if case=='reuse-ack-lost' and req['action']=='sync':
        assert row['status']=='synced' and row['epoch']==1
        emit('checkpoint_committed_without_ack',op=req['op'])
        sys.exit(73)
    if req['action']=='run':
        # New connection to the same database before Mac cuts the actual SSH process.
        stored=production.serve_one(root,dict(action='id',op=req['op'],deployment=req['deployment']))
        if case in ('windows-late-commit','standby-confirmed'):
            assert stored==row and stored['status']=='confirmed'
            emit('committed_without_delivery',op=req['op'],pid=os.getpid(),status=stored['status'],
                 answer_sha256=stored['answer_sha256'])
            sys.exit(73)
        emit('before_output',op=req['op'],status=stored['status'],answer_sha256=stored.get('answer_sha256'))
        if case not in ('bench-on','bench-off','mac-summary-precommit','mac-committed-offline-display'):
            time.sleep(15)
            if case!='online-windows-committed':
                sys.exit(73)
    if case in ('mac-summary-precommit','windows-late-commit','standby-confirmed','standby-unknown') and req['action']=='id':
        emit('lookup_reply',op=row['op'],status=row['status'],answer_sha256=row.get('answer_sha256'))
    if case in ('online-windows-precommit','auto-reconnect-both-unknown') and req['action']=='id':
        emit('lookup_reply',op=row['op'],status=row['status'],has_answer='answer' in row or 'answer_sha256' in row)
    sys.stdout.buffer.write(production.wire(row))
