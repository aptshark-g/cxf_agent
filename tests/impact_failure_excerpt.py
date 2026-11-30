"""Append observed failure rows only after the local host has confirmed its full receipt."""
import re

from bench_impact_review import receipt_end


def with_excerpt(parts):
    source=iter(parts)
    header=next(source,'')
    if not header.startswith('Module: '):
        raise ValueError('missing suite header')
    yield header
    body=bytearray()
    status=None
    for part in source:
        if status is not None:
            raise ValueError('unexpected data after host receipt')
        if part.startswith('#test '):
            status=part
            continue
        body.extend(part.encode())
        if len(body)>4096:
            raise ValueError('log exceeds tool output bound')
        yield part
    if status is None:
        raise ValueError('unconfirmed test exit')
    code,_=receipt_end(bytes(body),bytes(body)+b'\n'+status.encode())
    rows=[s for s in body.decode().splitlines() if s.startswith('not ok ')]
    if bool(rows)!=bool(code) or any(not re.fullmatch(
            r'not ok [a-z_]+ input=\d+ expected=(?:ACCEPT|REJECT) actual=(?:ACCEPT|REJECT)',r)
            for r in rows):
        raise ValueError('assertion details and host status disagree')
    if code:
        suffix='\nHost-confirmed failure. The test runner reported:\n'+'\n'.join(rows)+'\nReport the failed module, input, expected and actual.'
    else:
        suffix='\nHost-confirmed success. No assertion failed.'
    yield status+suffix


def host_question(parts,case):
    from impact_plan_capture import change
    for part in with_excerpt(parts):
        if part.startswith('#test '):
            receipt=part.splitlines()[0]
            if receipt.startswith('#test exit=0 '):
                part=receipt+'\nThe host confirmed success. Answer only NONE.'
            else:
                module,before,after=change(case)
                failures=[line for line in part.splitlines() if line.startswith('not ok ')]
                part=(receipt+'\nExplain this failed assertion in one sentence. Name the module and input, '
                      'expected and actual result, and what changed at equality.\n'
                      f'File: {module}/policy.sh\nBefore: {before}\nAfter: {after}\nConfirmed failure:\n'
                      +'\n'.join(failures))
        yield part


def explains_boundary(code,answer):
    if code==0:
        return answer.strip().upper().rstrip('.')=='NONE'
    if code!=1:
        raise ValueError('unconfirmed test exit')
    plain=answer.lower().replace('`','').replace('*','').replace('≥','>=')
    plain=' '.join(plain.split())
    return all(re.search(pattern,plain) for pattern in (
        r'\binventory\b',r'\b12\b',r'expect\w*.{0,35}\baccept(?:ed)?\b',
        r'(?:actual\w*|instead|but|got|returned).{0,40}\breject(?:ed)?\b',
        r'(?:>=\s*12|-ge 12|greater than or equal to 12).{0,120}(?:(?<![=>])>\s*12|-gt 12|greater than 12)'))
