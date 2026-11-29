#!/usr/bin/env python3
"""Compare six editable chats on a dedicated, single-slot llama-server via loopback."""
import argparse
from contextlib import closing
import http.client
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from launcher_context import WindowContext, decode_document
from launch_tui import Worker

BASE = [('system', 'Answer briefly.'), ('user', 'What is 2+2?'), ('assistant', '4'),
        ('user', 'What is 6+7?'), ('assistant', '13'), ('user', 'What is 3+5?')]
CASES = [('same', 4, None), ('append', 6, None), ('system', 4, (0, 'Reply briefly.')),
         ('middle', 4, (1, 'What is 2+3?')), ('tail', 4, (3, 'What is 6+8?')),
         ('shorten', 2, None)]


def messages(count, edit=None):
    rows = [dict(role=r, content=c) for r, c in BASE[:count]]
    if edit is not None:
        rows[edit[0]]['content'] = edit[1]
    return decode_document(json.dumps(rows).encode())


def run(port, model):
    def post(path, payload):
        with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=60)) as conn:
            conn.request('POST', path, json.dumps(payload), {'Content-Type': 'application/json'})
            with conn.getresponse() as response:
                data = json.load(response)
                if response.status != 200:
                    raise RuntimeError(f'{path} HTTP {response.status}: {data}')
                return data

    def prompt(rows):
        rendered = post('/apply-template', {'messages': rows})['prompt']
        return post('/tokenize', {'content': rendered, 'parse_special': True, 'add_special': True})['tokens']

    def generate(ids, reuse):
        return post('/completion', {'prompt': ids, 'id_slot': 0, 'cache_prompt': reuse,
                                    'return_tokens': True, 'temperature': 0, 'n_predict': 24,
                                    'seed': 1, 'stream': False})

    with tempfile.TemporaryDirectory() as folder:
        profile = {'kind': 'service', 'port': port, 'model': model}
        with closing(Worker(profile, Path(folder))) as worker:
            ctx = WindowContext(Path(folder), 'lan', profile)
            ctx.replace(messages(4))
            reply = ctx.submit(worker)
            if not reply.strip():
                raise ValueError('empty reply through the cxf service window')

    base = prompt(messages(4))
    results = []
    for case, count, edit in CASES:
        ids = prompt(messages(count, edit))
        generate(base, False)
        warm = generate(ids, True)
        cold = generate(ids, False)
        if not cold['tokens'] or cold['tokens'] != warm['tokens']:
            raise ValueError(f'{case}: cold and warm generated token IDs differ or are empty')
        cw, cc = warm['timings'], cold['timings']
        if cc['prompt_n'] != len(ids) or cc.get('cache_n', 0) != 0:
            raise ValueError(f'{case}: cold control evaluated {cc} on {len(ids)} prompt tokens')
        reused = len(ids) - cw['prompt_n']
        if not 0 < reused < len(ids) or cw.get('cache_n', reused) != reused:
            raise ValueError(f'{case}: unexpected warm counters {cw} on {len(ids)} prompt tokens')
        results.append(dict(case=case, retained=reused, prefilled=cw['prompt_n'], cold=len(ids),
                            generated=len(cold['tokens']), generated_ids_equal=True))
    return {'service_reply': reply, 'cases': results}


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--port', type=int, required=True)
    ap.add_argument('--model', required=True, help='service model alias')
    args = ap.parse_args()
    print(json.dumps(run(args.port, args.model), indent=2, ensure_ascii=False))
