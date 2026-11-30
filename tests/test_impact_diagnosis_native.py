"""Accept both historical prompts on the final binary and reject a turn that cannot fit."""
import argparse
from contextlib import closing
import json
from pathlib import Path

from bench_impact_long import PROFILE, ROOT, pool, review, save
from native_launcher import digest
from impact_failure_excerpt import host_question
from time import monotonic_ns


def validate(args):
    archived=json.loads(args.evidence.read_bytes())
    with closing(pool(args,'wait-all','--review-host-question')) as engine:
        for case,cap in archived['cases'].items():
            parts=(part for _,part in cap['frames'])
            result=review(engine,host_question(parts,case),monotonic_ns())
            assert result['ids']==cap['question_reference']['ids']
            assert result['input_sha256']==cap['question_reference']['input_sha256']
        events=[]
        try:
            engine.review_local([' x'*1980],lambda _,e:events.append(e))
        except ValueError:
            pass
        else:
            raise AssertionError('prompt with insufficient generation room accepted')
        assert any(e['event']=='error' for e in events)
        assert not any(e['event'] in ('token','done') for e in events)
    with closing(pool(args,'wait-all',PROFILE)) as engine:
        for cap in archived['cases'].values():
            result=review(engine,(p for _,p in cap['frames']),monotonic_ns())
            assert result['ids']==cap['live']['ids'] and result['input_sha256']==cap['live']['input_sha256']
    if args.out:
        save(args.out,dict(checked_on='2026-11-29',experiment='E120',binary_sha256=digest(args.binary),
            model_sha256=digest(args.model),source_sha256=digest(ROOT/'tools/draftctl.c'),
            pass_cases=['same_full_log_prompt_and_tokens','same_host_question_prompt_and_tokens',
                        'oversize_output_reservation_refused_before_generation'],timing_remeasured=False))
    print('PASS full-log and host-question token parity, oversized final reservation rejected before generation')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for field in ('model','binary','backend','evidence'):
        parser.add_argument('--'+field,required=True,type=Path)
    parser.add_argument('--out',type=Path)
    validate(parser.parse_args())
