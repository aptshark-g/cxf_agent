"""Check the full factorial and bind a human assessment to each exact answer."""
import argparse
from itertools import product
import json
from pathlib import Path

from bench_review_content import HASHES, LIMIT, NOTE, PREFIX, SUFFIX, digest, load, materials, prompt, wire

MODELS = ('Mac-1.7B','Windows-27B')
ARMS = ('original','quantity')
FACETS = ('per_crate_12_cups','two_crates_expect_24_cups','two_crates_report_30_cups','explains_conflict')


def verify(data, grades):
    texts = materials()
    if (data['bodies']!=texts or data['original_prefix']!=PREFIX or data['suffix']!=SUFFIX or
            data['added_sentence']!=NOTE or data['output_limit']!=LIMIT):
        raise ValueError('materials or prompt contract changed')
    rows = data['rows']
    cells = {(r['case'],r['arm'],r['model']) for r in rows}
    if len(rows)!=8 or cells!=set(product(texts,ARMS,MODELS)):
        raise ValueError('missing or duplicated condition')
    reference = load('docs/evidence/bonsai-live-review-20261129.json')
    baselines = {'E107': reference['e107']['ids'], 'E108': reference['example']['extended_ids']}
    if set(grades)!={'/'.join(cell) for cell in cells}:
        raise ValueError('one assessment per answer is required')
    for r in rows:
        case,arm,model = r['case'],r['arm'],r['model']
        if r['body_sha256']!=HASHES[case] or r['prompt_sha256']!=digest(prompt(texts[case],arm).encode()):
            raise ValueError('input mismatch')
        grade = grades['/'.join((case,arm,model))]
        if grade['answer_sha256']!=digest(r['answer'].encode()) or not grade['rationale'].strip():
            raise ValueError('assessment does not describe this answer')
        if set(grade['facts'])!=set(FACETS) or any(type(v)!=bool for v in grade['facts'].values()):
            raise ValueError('incomplete assessment')
        if (model=='Mac-1.7B' and arm=='original' and r['ids']!=baselines[case]):
            raise ValueError('native original did not reproduce archived tokens')
        if not 0 < r['tokens'] <= LIMIT:
            raise ValueError('unexpected output length')
        r['assessment']=dict(grade,passed=all(grade['facts'].values()))
    return data


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('responses','grades','output'): ap.add_argument(name,type=Path)
    args=ap.parse_args()
    result=verify(json.loads(args.responses.read_bytes()),json.loads(args.grades.read_bytes()))
    with args.output.open('x') as f:
        json.dump(result,f,ensure_ascii=False,indent=2); f.write('\n')
