"""E99 counterbalanced host KV sweep. Each entry owns a fresh engine and fixture."""
import argparse
import json
from pathlib import Path

from test_bonsai_window_lan import exercise, recheck
from analyze_bonsai_host_kv import gpu_summary

ORDER = (0,512,1024,1024,512,0)
STATE_ORDER = (8,4,0,0,4,8)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profiles',type=Path,required=True)
    parser.add_argument('--install',required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--host-state-sweep',action='store_true',help='E100: vary only host state slots at zero host KV')
    parser.add_argument('--resume',action='store_true',help='verify complete arms and continue at the first absent directory')
    args=parser.parse_args()
    profile=json.loads(args.profiles.read_text())['profiles']['win-27b']
    if profile.get('model')!='bonsai2-27b' or not profile.get('ssh_host'):
        parser.error('expected the configured Bonsai SSH profile')
    args.out.mkdir(parents=True,exist_ok=args.resume)
    order=STATE_ORDER if args.host_state_sweep else ORDER
    for i,value in enumerate(order,1):
        slots=value if args.host_state_sweep else None
        budget=0 if args.host_state_sweep else value
        print(f'Run {i}/{len(order)}, host KV {budget} MiB, host state slots {slots}',flush=True)
        folder=args.out/f'{i}-{value}'
        if folder.exists() and args.resume:
            if not all((folder/name).is_file() for name in ('monitor.json','workflow.json')):
                raise SystemExit(f'incomplete arm {folder}; inspect receipts and engine state before continuing')
            ok=recheck(folder)
        else:
            ok=exercise(profile,folder,args.install,budget,split_gpu=True,host_state_slots=slots)
        if not ok:
            raise SystemExit(f'workflow failed for {folder}; inspect receipts before retrying')
        report=json.loads((folder/'monitor.json').read_text())
        assert report['owned_process_exited'] and report['host_kv_mib']==budget
        assert report.get('host_state_slots')==slots
        if report.get('gpu_clock')!='Windows QueryPerformanceCounter, system epoch':
            raise SystemExit(f'missing system-wide GPU clock in {folder}')
        for name,rows in report['gpu_load'].items():
            stats=gpu_summary(rows,report['load_us'])
            gap=stats['max_observation_gap_us']/1000
            print(f"  {name}: {stats['samples']} readings during load, conservative maximum gap {gap:.1f} ms",flush=True)
            if name=='wddm' and gap>500:
                print('  WDDM coverage criterion failed; keeping this arm.',flush=True)


if __name__=='__main__':
    main()
