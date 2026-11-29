"""Export E106 sanitised sample times, supplemented by original-ID acceptance evidence."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from archive_checkpoint_transport import ROOT,load,samples
from test_node_window_disconnect import events,ledger,save


def archive(bench,load_run,fault,lost):
    bench,fault=bench.resolve(strict=True),fault.resolve(strict=True)
    modes=('reuse','tunnel','direct')
    timing=[]
    pins=set()
    executor=Counter((e['action'],e['op']) for e in events(bench/'windows-witness.jsonl') if e['event']=='executor')
    for sample in samples(bench,modes,21):
        mode,pair=sample['mode'],sample['pair']
        window=bench/f'{pair:02}-{mode}'
        cfg=load(window/'fault-config.json')
        pins.add(cfg['windows_summary'])
        ls,rd,analysis,final=ledger(window/'state')
        assert executor[('list',ls['op'])]==executor[('read',rd['op'])]==1
        assert analysis['parent_op']==rd['op'] and final['parent_op']==analysis['op']
        assert final['op']==sample['op'] and final['answer_sha256']==sample['answer_sha256']
        assert sum(r['event']=='native_sent' for r in events(window/'mac-witness.jsonl'))==1
        assert all(r['status']=='confirmed' for r in (ls,rd,analysis,final))
        assert cfg['windows_lease_seconds']==12 and ('windows_resident_checkpoint' in cfg)==(mode!='reuse')
        timing.append(dict(mode=mode,pair=pair,warmup=pair==0,task_ms=sample['ms'],sync_ms=sample['sync_ms']))
    assert len(pins)==1
    load_result=load(load_run/'verified.json')
    assert len(load_result['rows'])==80
    assert all(r['body_bytes']>0 for r in load_result['rows'] if r['busy'])
    race=load(fault/'verified.json')
    missing=load(lost/'verified.json')
    assert race['case']=='resident-fault' and (race['owners'],race['losers'],race['epoch'],race['admissions'])==(1,1,2,1)
    assert race['lookup_by_original_id'] and race['mac_after']=='confirmed' and race['short_election']=='waiting'
    summary=ledger(fault/'state')[-1]
    assert summary['op']+' confirmed' in (fault/'restart-tui.log').read_text()
    race.update(op=summary['op'],answer_sha256=summary['answer_sha256'])
    assert missing['case']=='resident-lost' and missing['mac_status']=='unknown' and missing['requests']==['sync','id']
    assert missing['windows_summary_requests']==0
    paths=('tools/windows_summary.py','tools/node_window.py','tools/resident_checkpoint.py','tests/resident_checkpoint_live.py')
    return (dict(experiment='E106',measured_on='2026-11-29',scope='One authorized file, Mac analysis and Windows Bonsai final; common Windows deployment, same 12-second lease and checkpoint.',
        rows=timing,load=load_result,model=final['model'],analyzer=analysis['analysis_model'],
        windows_benchmark_sha256=load(bench/'deployed-hashes.json'),
        sources_at_archive={k:sha256((ROOT/k).read_bytes()).hexdigest() for k in paths},
        limits=['Ready-window latency excludes session establishment; subsequent inference, file transport and original-ID lookup still use the E105 paths.',
        'The direct inbound Windows TCP probe timed out. Both resident arms use a Windows-initiated TCP connection; the worker presents its TLS server identity.',
        'One LAN topology, 20 interleaved measured tasks per arm. Control pressure uses paced synthetic text on a separate authenticated socket, not a saturated link.']),
        dict(verified_on='2026-11-29',failover=race,lost_checkpoint_ack=missing))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('bench','load_run','fault','lost','evidence','validation'):
        parser.add_argument('--'+name.replace('_','-'),type=Path,required=True)
    args=parser.parse_args()
    data,functional=archive(args.bench,args.load_run,args.fault,args.lost)
    if args.evidence.exists() or args.validation.exists():
        raise SystemExit('choose new evidence files')
    save(args.evidence,data)
    save(args.validation,functional)
