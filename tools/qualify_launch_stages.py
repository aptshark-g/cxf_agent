#!/usr/bin/env python3
"""Finite fail-closed, CPU-clock and output checks for E70 stage diagnostics."""
import argparse,json,shutil,subprocess
from pathlib import Path
from bench_launch_stages import setup,probe,env_for,write
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--build',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=False);w=a.out/'workspace';setup(w,a.build);rows=[]
 for mode in ['plain','staged','inner_direct','inner_shell']:
  r=probe(a.build,a.out/mode,w,mode);rows.append(dict(case=mode,passed=r['passed']))
 r=probe(a.build,a.out/'missing-launcher',w,'missing',command='./payload scan',launcher=str((w/'does-not-exist').resolve()),expect_exit=126);rows.append(dict(case='missing_launcher_no_payload',passed=r['passed'] and 'payload' not in r['profiles']))
 p=subprocess.run([str((a.build/'sandbox-stage').resolve()),'-p','INVALID_PROFILE','/usr/bin/true'],capture_output=True,text=True,env=env_for('heap_event'));rows.append(dict(case='invalid_profile_fail_closed',passed=p.returncode==125));(a.out/'invalid-profile.log').write_text(p.stdout+p.stderr)
 clocks=[]
 if (a.build/'clock').exists():
  shutil.copy2(a.build/'clock',w/'clock');p=subprocess.run([str((a.build/'probe').resolve()),str(w.resolve()),'./clock; ./payload scan','-'],capture_output=True,text=True,env=env_for('heap_event'),timeout=30);(a.out/'clock.log').write_text(p.stdout+p.stderr)
  clocks=[json.loads(s) for s in p.stdout.splitlines() if s.startswith('{"kind":"clock_calibration"')];rows.append(dict(case='own_pid_clock_under_original_sandbox',passed=p.returncode==0 and len(clocks)==2 and all(r['wall_ns']>0 for r in clocks)))
 assert all(r['passed'] for r in rows),rows;write(a.out/'summary.json',dict(cases=rows,clock_rows=clocks));print('Qualified',len(rows),'stage cases')
if __name__=='__main__':main()
