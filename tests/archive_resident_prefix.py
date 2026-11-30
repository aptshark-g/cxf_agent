"""Archive E126 after checking both GPU witnesses and paired caller/source receipts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from resident_prefix_report import summaries


def lines(path):
    return [json.loads(s) for s in path.read_text().splitlines()]


def archive(work):
    rows, publishers = [], {}
    for length in (80, 320):
        records = lines(work/f'rows-{length}.jsonl')
        assert all(r['prefix_tokens'] == length for r in records)
        rows.extend(records)
        events = lines(work/f'sender-{length}.jsonl')[1:]
        assert len({json.dumps(e['identity'], sort_keys=True) for e in events}) == 1
        assert all(e['identity']['count'] == length and e['identity']['gguf'] ==
                   '710d7b1aa4e2ae03238a9e65e82f48cfa70edf501becae8979c35acf5830e1ed' for e in events)
        publishers[str(length)] = [dict(sent=e['sent'], bytes=e['bytes']) for e in events]
        for host, device in [('mac', 'MTL0'), ('win', 'CUDA0')]:
            log = (work/f'{host}-{length}.log').read_text(errors='replace')
            assert 'offloaded 29/29 layers' in log and device+' KV buffer size' in log
    files = ['tools/kv_handoff.py','tools/resident_checkpoint.py','tools/windows_summary.py','tests/bench_resident_prefix.py']
    data = dict(experiment='E126', measured_on='2026-11-30', scope='Mac M5 Metal to Windows RTX 3080 Laptop CUDA; Qwen3-0.6B-Q8_0, b10938; serial independent suffixes',
                limits=['Direct LAN. Models loaded and source exported before measurement. Target tokenization through final SSE. Cold/transfer baseline slot erasure before timer.',
                        'Three rotated blocks of 11 suffixes following one two-request warmup per mode and length. Nearest-rank p95. Single private slot, no concurrent execution or restart persistence.'],
                source_sha256={s:sha256((ROOT/s).read_bytes()).hexdigest() for s in files},
                publishers=publishers, rows=rows)
    data['split_diagnosis'] = sum((json.loads((work/f'diag-{n}.json').read_bytes()) for n in (80,320)), [])
    different = {(r['prefix_tokens'],r['session']) for r in rows if r['mode']=='resident' and r['block']==0
                 and r['ids'] != next(c['ids'] for c in rows if c['mode']=='cold' and c['block']==0
                                      and (c['prefix_tokens'],c['session'])==(r['prefix_tokens'],r['session']))}
    assert {(r['prefix_tokens'],r['session']) for r in data['split_diagnosis']} == different
    assert all(r['cold']==r['original_cold'] and len(r['local_image']) for r in data['split_diagnosis'])
    cli=json.loads((work/'cli.json').read_bytes())
    assert cli[0]['ready'] and cli[0]['identity']['count']==80
    for i,req in enumerate(cli[1:]):
        ref=next(r for r in rows if r['prefix_tokens']==80 and r['mode']=='cold' and r['block']==0 and r['session']==i)
        assert req['ids']==ref['ids'] and req['session']==('a','b')[i] and req['cached']==80
        assert (req['transfers'],req['imports'],req['hit'])==(int(i==0),int(i==0),i>0)
    assert len(cli)==3
    data['single_publisher_cli']=cli
    data['diagnostic_sha256']=sha256((ROOT/'tests/diagnose_resident_prefix.py').read_bytes()).hexdigest()
    data['summary'] = summaries(data)
    return data


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('work', type=Path)
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    data = archive(args.work)
    with args.output.open('x') as f:
        json.dump(data, f, indent=2)
        f.write('\n')
