"""Compare Windows cold in one chunk, cold with a split, and imported Mac KV."""
import argparse
import json
from pathlib import Path
import tempfile
from bench_resident_prefix import UNIT, SUFFIXES, canonical_request, engine


def diagnose(args):
    rows = [json.loads(s) for s in args.rows.read_text().splitlines()]
    result = []
    with tempfile.TemporaryDirectory(prefix='cxf-split-') as tmp, engine(args, Path(tmp)) as slot:
        length = rows[0]['prefix_tokens']
        text = UNIT * (length // 10)
        prefix = slot.tokens(text)
        for session, suffix in enumerate(SUFFIXES):
            sample = {r['mode']:r['ids'] for r in rows if r['session']==session and r['block']==0}
            if sample['resident'] == sample['cold']:
                continue
            full = canonical_request(slot, text, suffix, prefix, args.predict)
            slot.action('erase')
            cold = slot.generate(full, args.predict)
            slot.action('erase')
            slot.call('/completion', dict(prompt=prefix, id_slot=0, cache_prompt=True, n_predict=0))
            split = slot.generate(full, args.predict)
            assert cold['cached'] == 0 and split['cached'] == length
            slot.action('erase')
            slot.call('/completion', dict(prompt=prefix, id_slot=0, cache_prompt=True, n_predict=0))
            assert slot.action('save')['n_saved'] == length
            slot.action('erase')
            assert slot.action('restore')['n_restored'] == length
            own_image = slot.generate(full, args.predict)
            assert own_image['cached'] == length
            result.append(dict(local_image=own_image['ids'], prefix_tokens=length, session=session, cold=cold['ids'],
                               split=split['ids'], imported=sample['resident'], original_cold=sample['cold']))
    return result


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--server', type=Path, required=True)
    ap.add_argument('--model', type=Path, required=True)
    ap.add_argument('--rows', type=Path, required=True)
    ap.add_argument('--engine-log', type=argparse.FileType('w'))
    ap.set_defaults(predict=8, device='gpu')
    print(json.dumps(diagnose(ap.parse_args())))
