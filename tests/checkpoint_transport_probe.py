"""Test-only timing of one real sync. Absolute clocks are never subtracted without calibration."""
import json
import subprocess
import threading
from time import perf_counter_ns as clock


def measure(peer, request):
    from windows_summary import LIMIT, wire
    cmd=peer.command_for('sync')
    # Keep diagnostics in memory. Retain only the authentication/mux event, no host details.
    start=clock()
    with subprocess.Popen([cmd[0],'-vv',*cmd[1:],'--probe-sync'],stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
        transport=[]
        def trace():
            for line in proc.stderr:
                if not transport:
                    if b'Authenticated to ' in line:
                        transport.append(('fresh',clock()))
                    elif b'mux_client_hello_exchange: master version' in line:
                        transport.append(('mux',clock()))
        stderr=threading.Thread(target=trace,daemon=True)
        stderr.start()
        # A dead test deployment must not strand an ambiguous operation or issue another sync.
        timer=threading.Timer(14,proc.kill)
        timer.start()
        try:
            if proc.stdout.readline()!=b'ready\n':
                raise ValueError('missing checkpoint timing channel')
            ready=clock()
            bounds=[]
            for _ in range(5):
                t0=clock()
                proc.stdin.write(b'ping\n')
                proc.stdin.flush()
                stamp=int(proc.stdout.readline(48))
                t1=clock()
                bounds.append((stamp-t1,stamp-t0))
            sent=clock()
            proc.stdin.write(wire(dict(request,deployment=peer.id))+b'\n')
            proc.stdin.close()
            frame=proc.stdout.readline(LIMIT+1)
            received=clock()
            if len(frame)>LIMIT or proc.wait(5)!=0:
                raise ValueError('unconfirmed checkpoint probe')
            end=clock()
            stderr.join(2)
        finally:
            timer.cancel()
    (route,authenticated),=transport
    value=json.loads(frame)
    low=max(v[0] for v in bounds)
    high=min(v[1] for v in bounds)
    if low>high or not start<=authenticated<=ready<=sent<=received<=end:
        raise ValueError('invalid probe clock bounds')
    offset=(low+high)//2
    segments=value['segments_ns']
    # Map the Windows send counter to the Mac clock using the intersection of five RTT bounds.
    back=received-(value['send_ns']-offset)
    outbound=(value['read_ns']-offset)-sent
    elapsed={'ssh_ready':authenticated-start,'worker_startup':ready-authenticated,'calibration':sent-ready,
             'outbound_est':outbound,**segments,'return_est':back,'exit':end-received}
    assert sum(elapsed.values())==end-start
    error=(high-low+1)//2
    assert back>=-error and outbound>=-error
    return value['ack'],dict(route=route,op=request['op'],ns=elapsed,
                             clock_error_ns=error,total_ns=end-start)


