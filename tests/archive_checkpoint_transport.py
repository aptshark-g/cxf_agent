"""Archive checked E105 LAN runs with no endpoint, request text, private logs or keys."""
import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import sqlite3
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def load(path):
    return json.loads(path.read_bytes())


def samples(folder,modes,pairs):
    raw=load(folder/'samples.json')
    assert len(raw)==len({r['op'] for r in raw})==len(modes)*pairs
    assert {(r['pair'],r['mode']) for r in raw}=={(p,m) for p in range(pairs) for m in modes}
    return raw


def collect(clean,probe,failover,lost):
    rows=[]
    seen=set()
    models=set()
    for folder,diagnostic in ((clean,False),(probe,True)):
        modes=('on','reuse') if diagnostic else ('off','on','reuse')
        file_log=[json.loads(line) for line in (folder/'windows-witness.jsonl').read_bytes().splitlines()]
        executed=Counter((e['action'],e['op']) for e in file_log if e['event']=='executor')
        for sample in samples(folder,modes,5 if diagnostic else 21):
            mode,pair,op=sample['mode'],sample['pair'],sample['op']
            assert op not in seen
            seen.add(op)
            window=folder/f'{pair:02}-{mode}'
            with closing(sqlite3.connect((window/'state/node-receipts.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)) as db:
                receipts=[json.loads(b) for b, in db.execute('SELECT receipt FROM ops ORDER BY rowid')]
            assert [r['action'] for r in receipts]==['list','read','analyze','summary']
            assert all(r['status']=='confirmed' for r in receipts)
            models.add((receipts[-1]['model'],receipts[-2]['analysis_model']))
            assert receipts[-1]['op']==op and receipts[-1]['answer_sha256']==sample['answer_sha256']
            assert all(executed[(r['action'],r['op'])]==1 for r in receipts[:2])
            mac=Counter(json.loads(line)['event'] for line in (window/'mac-witness.jsonl').read_bytes().splitlines())
            assert mac['native_sent']==mac['native_reply']==1
            record=dict(kind='diagnostic' if diagnostic else 'timing',pair=pair,mode=mode,
                        warmup=pair==0,task_ms=sample['ms'])
            if diagnostic:
                details=load(folder/f'{pair:02}-{mode}'/'probe.json')
                assert details['op']==op and details['route']==('mux' if mode=='reuse' else 'fresh')
                ns=details['ns']
                assert sum(ns.values())==details['total_ns'] and details['clock_error_ns']>=0
                record.update(segments_ns=ns,total_ns=details['total_ns'],clock_error_ns=details['clock_error_ns'])
            rows.append(record)
    fault=load(failover/'verified.json')
    with closing(sqlite3.connect((failover/'state/node-receipts.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)) as db:
        final=json.loads(db.execute("SELECT receipt FROM ops ORDER BY rowid DESC LIMIT 1").fetchone()[0])
    assert final['action']=='summary' and final['status']=='confirmed'
    assert final['op']+' confirmed' in (failover/'restart-tui.log').read_text()
    fault.update(summary_op=final['op'],answer_sha256=final['answer_sha256'])
    late=load(lost/'verified.json')
    assert fault['case']=='reuse-fault' and fault['short_election']=='waiting'
    assert (fault['contenders'],fault['owners'],fault['losers'],fault['epoch'],fault['admissions'])==(2,1,1,2,1)
    assert fault['mac_after']=='confirmed' and fault['lookup_by_original_id']
    assert late['case']=='reuse-ack-lost' and late['requests']==['sync','id'] and late['windows_summary_requests']==0
    assert late['mac_status']=='unknown'
    (planner,analyst),=models
    sources=['tools/launch_tui.py','tools/node_window.py','tools/windows_summary.py','tools/ssh_service.py']
    return dict(experiment='E105',measured_on='2026-11-28',scope='Same LAN win-27b task as E104. Only checkpoint transport changes between the two standby arms.',
        limits=['20 evaluation operations per clean arm and one warm-up each. Standby off still uses the worker receipt ledger.',
                'Four evaluation probes per transport and one warm-up. Diagnostic tasks are separate. Authentication includes Mac process launch; worker startup includes SSH channel and Windows Python startup.',
                'Return is estimated from five ping exchanges on the same channel. The offset interval assumes negligible clock drift over the probed sync. Return includes framing and buffering. Individual medians and p95 differences are not additive.',
                'All windows start with the same pre-authenticated model connection. This measures latency after the prompt becomes available.'],
        input='去 Windows 找一份文件，交给 Mac 分析',
        acceptance='Every clean and diagnostic task confirmed list/read/analyze/summary; file executor and native analysis each once. The live harness separately required exactly one Windows final generation per original operation ID.',
        planner=planner,analyst=analyst,clean_per_arm=20,diagnostic_per_arm=4,lease_seconds=12,
        runtime_sha256={p:sha256((ROOT/p).read_bytes()).hexdigest() for p in sources},
        rows=rows),dict(verified_on='2026-11-28',failover=fault,missing_ack=late)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('clean','probe','failover','lost','evidence','validation'):
        parser.add_argument('--'+name,required=True,type=Path)
    args=parser.parse_args()
    timing,validation=collect(args.clean,args.probe,args.failover,args.lost)
    for path,data in ((args.evidence,timing),(args.validation,validation)):
        with path.open('x') as stream:
            json.dump(data,stream,ensure_ascii=False,indent=2)
            stream.write('\n')
