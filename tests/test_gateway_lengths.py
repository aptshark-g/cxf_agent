"""Offline boundaries and reconciliation for the live gateway length comparison."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench_gateway_lengths import MeasuredUpstream, Upstream, band, verify, measured_arm
from gateway_sse import DONE, LIMIT, PROVIDER_LIMIT, chunks, event
from inference_gateway import strict_json
from gateway_length_report import p95, summaries


class LengthTests(unittest.TestCase):
    def test_actual_usage_boundaries(self):
        self.assertEqual([band(n) for n in (1,199,200,549,550)], ['1–199','1–199','200–549','200–549','550+'])
        for missing in (None, True, 0, -1, 1.2):
            with self.assertRaises(ValueError):
                band(missing)

    def test_provider_envelopes_have_a_separate_bounded_budget(self):
        # Wire metadata consumes a budget even when it contributes no text.
        comment=b':'+b'x'*1022+b'\n'
        end=event({'content':'ok'},'stop')+DONE
        wire=comment*(LIMIT//len(comment))+end
        self.assertEqual(list(chunks(BytesIO(wire),strict_json,limit=PROVIDER_LIMIT)),[('text','ok')])
        with self.assertRaises(ValueError):
            list(chunks(BytesIO(wire),strict_json))
        with self.assertRaises(ValueError):
            list(chunks(BytesIO(comment*(PROVIDER_LIMIT//len(comment))+end),strict_json,limit=PROVIDER_LIMIT))
        with self.assertRaises(ValueError):
            list(chunks(BytesIO(event({'content':'x'*8193},'stop')+DONE),strict_json,limit=PROVIDER_LIMIT))

    def test_online_once_replay_exact_bytes_and_never_reissue(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'p').mkdir()
            source=MeasuredUpstream('mock-credential',root,1)
            def mode(value):
                (root/'active.json').write_text(json.dumps(dict(pair='p',mode=value)))
            frames=[event({'content':'é'}),event({},'stop')+DONE]
            def generate(*_):
                source.decode_frame(b'{"choices":[],"model":"mock","usage":{"completion_tokens":1}}')
                yield from frames
            with patch.object(Upstream,'stream',autospec=True,side_effect=generate) as upstream:
                mode('adaptive')
                self.assertEqual(list(source.stream(b'{}')),frames)
                with self.assertRaises(FileExistsError):
                    list(source.stream(b'{}'))
                mode('wait-all')
                self.assertEqual(list(source.stream(b'{}')),frames)
                self.assertEqual(upstream.call_count,1)

    def test_missing_usage_never_seals_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/'p').mkdir()
            (folder/'active.json').write_text('{"pair":"p","mode":"adaptive"}')
            with patch.object(Upstream,'stream',return_value=iter([event({'content':'x'},'stop')+DONE])):
                source=MeasuredUpstream('fixture',folder,1)
                with self.assertRaises(ValueError):
                    list(source.stream(b'{}'))
                self.assertFalse((folder/'p/capture.json').exists())
                with self.assertRaises(FileExistsError):
                    list(source.stream(b'{}'))

    def test_resuming_unknown_never_calls_or_discards_a_completed_arm(self):
        with tempfile.TemporaryDirectory() as tmp:
            pair=Path(tmp)
            (pair/'adaptive.started').write_text('{}')
            with patch('bench_gateway_lengths.run_arm',side_effect=AssertionError):
                self.assertIsNone(measured_arm(None,None,None,pair,'adaptive','task'))
                (pair/'wait-all.json').write_text('{"mode":"wait-all"}')
                self.assertEqual(measured_arm(None,None,None,pair,'wait-all','task'),{'mode':'wait-all'})

    def test_report_uses_provider_counts_and_excludes_warmups(self):
        rows=[]
        for block in (0,1):
            for length in (100,400,900):
                for mode in ('adaptive','wait-all'):
                    rows.append(dict(block=block,requested_lines=length+1,mode=mode,warmup=block==0,
                        band=band(length),provider_tokens=length,first_ms=900 if block==0 else 10,
                        task_ms=1000 if block==0 else 12,after_end_ms=1,early=0,reused=0,evaluated=10,
                        capture_sha256='c',input_sha256='p',answer_sha256='a',body_sha256='b',
                        output_ids=[1],frames=3,max_replay_jitter_ms=.1))
        result=summaries(dict(upstream='DeepSeek Flash HTTPS',rows=rows))
        self.assertEqual([(g['tokens'],g['n'],g['adaptive']['first_ms']) for g in result],
                         [(100,1,10),(400,1,10),(900,1,10)])
        self.assertEqual(p95(range(1,21)),19)
        self.assertEqual(p95(range(1,20)),19)

    def test_token_parity_and_prefill_accounting(self):
        replay=dict(input_sha256='p',answer_sha256='a',frames=5,output_ids=[1,2],early=0,reused=0,evaluated=100)
        live=dict(replay,early=1,reused=64,evaluated=36)
        verify(live,replay)
        for changed in (dict(output_ids=[1,3]),dict(frames=6),dict(early=1),dict(evaluated=99)):
            with self.assertRaises(ValueError):
                verify(live,dict(replay,**changed))


if __name__=='__main__':
    unittest.main()
