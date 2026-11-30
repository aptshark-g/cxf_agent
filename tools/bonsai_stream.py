"""Read one locally attached Bonsai chat response as bounded SSE text deltas."""
import http.client
import json
import time

WAREHOUSE = ('Write exactly eight short English bullets for a fictional warehouse handover, 14 to 20 words each. '
             'Each bullet records neutral inventory or packing facts about blue cups. State that each crate holds '
             '12 cups and introduce one inconsistency near the end by saying two such crates hold 30. '
             'Do not explain the inconsistency. Start immediately with the first bullet. No user information.')


def chunks(response, model, usage=None):
    finished = False
    size = 0
    data = []
    for raw in iter(lambda: response.readline(16385), b''):
        size += len(raw)
        if len(raw)>16384 or size>524288:
            raise ValueError('oversized Bonsai SSE')
        line = raw.rstrip(b'\r\n')
        if line.startswith(b'data:'):
            data.append(line[5:].lstrip())
        if line or not data:
            continue
        payload = b'\n'.join(data)
        data.clear()
        if payload == b'[DONE]':
            if not finished:
                raise ValueError('missing Bonsai stop')
            if usage is not None and 'completion_tokens' not in usage:
                raise ValueError('missing Bonsai output token count')
            return
        value = json.loads(payload)
        if 'error' in value or value.get('model', model) != model:
            raise ValueError('unexpected upstream response')
        if usage is not None and value.get('usage') is not None:
            count = value['usage'].get('completion_tokens')
            if type(count) is not int or count <= 0 or 'completion_tokens' in usage:
                raise ValueError('invalid Bonsai output token count')
            usage['completion_tokens'] = count
        for choice in value['choices']:
            delta = choice['delta']
            if choice.get('index',0)!=0 or finished or delta.get('tool_calls') or delta.get('function_call'):
                raise ValueError('unexpected Bonsai choice')
            if delta.get('content'):
                yield delta['content']
            reason = choice.get('finish_reason')
            if reason is not None:
                if reason != 'stop':
                    raise ValueError('Bonsai body did not finish normally')
                finished = True
    raise EOFError('incomplete Bonsai SSE')


def generate(config, prompt, started, usage=None):
    conn = http.client.HTTPConnection('127.0.0.1',config['port'],timeout=40)
    try:
        limit = config.get('generation_limit',384)
        if type(limit) is not int or not 1 <= limit <= 1536:
            raise ValueError('invalid Bonsai generation limit')
        payload = dict(model=config['model'],messages=[dict(role='user',content=prompt)],
                       temperature=0,max_tokens=limit,stream=True)
        if usage is not None:
            payload['stream_options'] = {'include_usage':True}
        conn.request('POST','/v1/chat/completions',json.dumps(payload).encode(),{'Content-Type':'application/json'})
        response = conn.getresponse()
        if response.status != 200 or response.getheader('Content-Type','').split(';')[0].strip()!='text/event-stream':
            raise ValueError('Bonsai streaming response unavailable')
        for piece in chunks(response,config['model'],usage):
            yield time.monotonic_ns()-started,piece
        if usage is not None and usage['completion_tokens'] > limit:
            raise ValueError('Bonsai usage exceeds generation limit')
        yield time.monotonic_ns()-started,None
    finally:
        conn.close()
