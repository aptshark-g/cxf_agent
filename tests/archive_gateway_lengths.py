"""Validate private per-pair captures, then export measurements without requests or credentials."""
import argparse
import base64
from io import BytesIO
import json
from pathlib import Path
from bench_gateway_lengths import BINARY, ROOT, band, digest, fingerprint
from gateway_sse import chunks
from gateway_length_report import summaries
from inference_gateway import strict_json


def archive(folder):
    evidence=json.loads((folder/'result.json').read_bytes())
    assert evidence['requested_model']=='deepseek-flash' and evidence['upstream']=='DeepSeek Flash HTTPS'
    failures=evidence['failures']
    assert len(evidence['rows'])//2+len(failures)==63
    assert len(list(folder.glob('b*/adaptive.started')))==63
    assert len(list(folder.glob('b*/wait-all.started')))==len(list(folder.glob('b*/capture.json')))
    for row in failures:
        pair=folder/f"b{row['block']:02d}-n{row['requested_lines']:02d}"
        assert row['status']=='unknown' and (pair/'adaptive.started').is_file()
        assert row['capture_confirmed']==(pair/'capture.json').exists()
        diag=pair/'gateway-error.json'
        if diag.exists():
            row['gateway_error']=json.loads(diag.read_bytes())
    evidence['online_requests']=63
    evidence['replay_requests']=len(list(folder.glob('b*/wait-all.started')))
    evidence['capture_boundary']='Normalized authorized SSE frames immediately before the gateway mTLS write; provider usage from real decoded SSE.'
    evidence['run_note']=('Gateway and controller timestamps use the shared host CLOCK_MONOTONIC.'
                          if evidence.get('clock')=='CLOCK_MONOTONIC'
                          else 'Historical E111 terminal-to-first and early-prefill measurements mixed process clock origins; see E112. Controller-only first-token and task times remain valid.')
    for row in evidence['rows']:
        pair=folder/f"b{row['block']:02d}-n{row['requested_lines']:02d}"
        path=pair/'capture.json'
        cap=json.loads(path.read_bytes())
        arm=json.loads((pair/(row['mode']+'.json')).read_bytes())
        assert all(row[k]==v for k,v in arm.items())
        assert digest(path)==row['capture_sha256'] and cap['model']==evidence['provider_model']
        assert cap['completion_tokens']==row['provider_tokens'] and band(cap['completion_tokens'])==row['band']
        offsets=[offset for offset,_ in cap['frames']]
        assert len(offsets)==row['frames'] and offsets==sorted(offsets) and offsets[0]>=0
        data=b''.join(base64.b64decode(b,validate=True) for _,b in cap['frames'])
        parsed=list(chunks(BytesIO(data),strict_json))
        assert parsed and all(kind=='text' for kind,_ in parsed)
        body=''.join(value for _,value in parsed).encode()
        row.update(body_sha256=fingerprint(body),body_bytes=len(body),source_first_frame_ms=offsets[0]/1e6,
                   source_last_frame_ms=offsets[-1]/1e6)
        assert json.loads((pair/(row['mode']+'.started')).read_bytes())['request_sha256']==cap['request_sha256']
    evidence.update(engine='Qwen3-0.6B Q8_0, libllama b10938, Metal, 4 threads, 99 GPU layers, 32 review tokens maximum',
                    timing='Monotonic on one Mac. Fresh CLI and native process. Native first token and CLI exit. Gateway egress replay includes time to first frame.',
                    order='Each live input is followed by its own wait-all replay. Requested lengths rotate by block. Block zero is warmup.',
                    limitations='One synthetic copying task, model, region and time window. Live-first order. Source replay reproduces timing without a second provider request.')
    assert evidence['agentctl_sha256']==digest(BINARY)
    assert all(digest(ROOT/p)==sha for p,sha in evidence['source_sha256'].items())
    assert evidence['model_sha256']==json.loads((ROOT/'docs/evidence/agentctl-gateway-sse-20261129.json').read_bytes())['model_sha256']
    evidence['length_summary']=summaries(evidence)
    return evidence


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    result=archive(args.private)
    with args.output.open('x') as f:
        json.dump(result,f,indent=2,ensure_ascii=False)
        f.write('\n')
