#!/usr/bin/env python3
"""Regression for independent A/B thread settings and per-task decode peaks."""
from collections import Counter
from contextlib import contextmanager
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import bench_agent_pipeline as pipeline
from bench_pipeline_threads import FIELDS, POLICIES, THREADS, TRANSPORTS, order
from analyze_pipeline_threads import groups, task_stats


class ThreadSweepTests(unittest.TestCase):
    def commands(self, **changes):
        opts = SimpleNamespace(draftctl=Path('draftctl'), model='model', backend='backend', threads=4,
                               a_gpu_layers=99, source_limit=512, gpu_layers=0)
        commands = []

        class CommandsCaptured(Exception):
            pass

        @contextmanager
        def capture(cmd):
            commands.append(cmd)
            if len(commands) == 2:
                raise CommandsCaptured()
            yield None, None

        with self.assertRaises(CommandsCaptured), patch.object(pipeline, 'native', capture):
            pipeline.measure(opts, None, 'live-long', 'pipe', 'adaptive', 512, **changes)
        return commands

    def test_only_reviewer_changes(self):
        original_a, original_b = self.commands()
        for n in THREADS:
            a, b = self.commands(b_threads=n)
            self.assertEqual(a, original_a)
            expected = original_b.copy()
            self.assertEqual(expected[expected.index('--threads')+1], '4')
            expected[expected.index('--threads')+1] = str(n)
            self.assertEqual(b, expected)
        a, b = self.commands(b_threads=2, token_trace=True)
        self.assertNotIn('--trace-review-tokens', a)
        self.assertIn('--trace-review-tokens', b)

    def test_rotation(self):
        for path in TRANSPORTS:
            for policy in POLICIES:
                rotations, first_on = Counter(), Counter()
                for case in range(1,13):
                    arms = [(n,t) for p,s,n,t in order(case) if (p,s) == (path,policy)]
                    self.assertEqual(len(set(arms)), 6)
                    self.assertEqual([n for n,_ in arms[::2]], [n for n,_ in arms[1::2]])
                    rotations[tuple(n for n,_ in arms[::2])] += 1
                    first_on.update(n for n,t in arms[::2] if t)
                self.assertEqual(rotations, {p:2 for p in permutations(THREADS)})
                self.assertEqual(first_on, {n:6 for n in THREADS})

    def test_task_peak_and_pairing(self):
        def token(decode, cpu, scan):
            fields = dict(wall_ns=decode+scan+1, decode_ns=decode, decode_cpu_ns=cpu, scan_ns=scan)
            return [fields.get(k,0) for k in FIELDS]
        rows = []
        for case in range(3):
            for path, policy, n, trace in order(case):
                # Warmup is deliberately the slowest. Peak decode and longest wall step differ.
                cost = 1000 if case == 0 else 10*n+case
                row = dict(case=case, transport=path, policy=policy, threads=n, trace=trace, matched=True,
                           source_done_ns=10, handoff_ns=1, complete_ns=100+cost, reused=0, wasted=0,
                           observer_gaps_ns=[5,7,1], token_profile={})
                if trace:
                    row['token_profile'] = dict(finish_ns=12,
                        tokens=[token(0,0,999),token(2,1,500),token(cost,3,1)])
                    s = task_stats(row)
                    self.assertEqual((s['peak_token'],s['peak_decode_ns'],s['peak_decode_offcpu_ns']),
                                     (3,cost,cost-3))
                rows.append(row)
        for g in groups({'rows':rows}):
            n = g['threads']
            self.assertEqual(g['complete_off_p95_ns'],102+10*n)
            self.assertEqual(g['peak_decode_on_p95_ns'],2+10*n)
            self.assertEqual(g['paired_minus_4_median_ns'],10*(n-4))
            self.assertEqual(g['pairs'],2)


if __name__ == '__main__':
    unittest.main()
