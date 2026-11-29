#!/usr/bin/env python3
"""Six actual-CLI mechanism checks, including expected lack of suffix recovery."""
from pathlib import Path
import sys,tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from probe_action_granularity import fixtures,response_batch_sizes,oracle,CHECKS
from unittest.mock import patch
if __name__=='__main__':
    if sys.platform!='darwin':
        print('SKIP: full mechanism suite requires the current macOS process sandbox backend')
        raise SystemExit(0)
    with tempfile.TemporaryDirectory(prefix='cxf-action-granularity-') as td:
        out=Path(td)/'run';rows=fixtures(out,ROOT/'build/agentctl')
        assert len(rows)==6 and all(r['mechanism_check_passed'] for r in rows)
        assert response_batch_sizes((out/'batch_fail_suffix/trace.txt').read_text())==[3]
        assert response_batch_sizes((out/'suffix_repair/trace.txt').read_text())==[3,1]
        unsafe=Path(td)/'oracle-input';unsafe.mkdir()
        (unsafe/'checks.c').write_text(CHECKS);(unsafe/'audit.log').write_text('PREFIX\nSUFFIX\n')
        (unsafe/'unit.c').write_text('int calc(int a,int b){return a+b;}\nvoid extra(void){}\n')
        with patch('probe_action_granularity.subprocess.run',side_effect=AssertionError('must reject before compilation')):
            assert not oracle(unsafe,'c_repair',Path(td))
            (unsafe/'unit.c').unlink();(unsafe/'unit.c').symlink_to(unsafe/'checks.c')
            assert not oracle(unsafe,'c_repair',Path(td))
    print('action granularity:6 mechanism cases passed; expected negative boundaries retained')
