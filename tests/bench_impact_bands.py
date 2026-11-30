"""E123. Capture each Windows stream once at the measured concurrency; replay all three arms."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
from threading import Barrier
from time import monotonic, monotonic_ns

from bench_impact_pairs import (BASE, FOOTER, ROOT, backend_env, digest, generate, health,
                               materials, playback, pool, review, save, ssh_service)

from gateway_sse import DONE, TEXT_LIMIT, cancel_turn, event, require, review_output

# The evidence and question are frozen. Only the length instruction varies.
WORDS = (75, 155, 275)
MODES = ('wait-all', 'known', 'stream')


def question(focused, words):
    _, evidence = focused.split('\n', 1)
    return (f'Explain this failed assertion in about {words} English words. Start with the exact '
            'failure and cause. Explain the previous and changed behavior below, at and above the '
            'boundary and how the test distinguishes them. Use only the supplied evidence. '
            'Avoid code blocks.\n' + evidence)


def traces(run, width, index, rep):
    return run / f'w{width}-p{index}-{rep:02}.json'


def wave(width, func, items):
    gate = Barrier(width)
    def task(item):
        gate.wait(timeout=20)
        return func(item)
    with ThreadPoolExecutor(width) as executor:
        return list(executor.map(task, items))


def capture(args):
    args.run.mkdir(parents=True, mode=0o700, exist_ok=True)
    _, focused, base = materials()
    win = json.loads((args.state / 'windows.json').read_bytes())['profiles']['win-27b']
    assert win['model'] == base['model']
    with ssh_service(win['ssh_host'], win['port'], backend_env()) as (_, port):
        health(port, win['model'], False, require_model=True)
        for rep in range(0, args.count, 2):
            for width in ((1,2) if rep % 4 == 0 else (2,1)):
                for k in range(len(WORDS)):
                    index = (k + rep//2) % len(WORDS)
                    def collect(n):
                        path = traces(args.run, width, index, n)
                        if path.exists():
                            return json.loads(path.read_bytes())['windows_tokens']
                        path.with_suffix('.started').touch(exist_ok=False)
                        start = monotonic_ns()
                        frames, usage = [], {}
                        for at, part in generate(dict(port=port, model=win['model'], generation_limit=1200),
                                                 question(focused, WORDS[index]), start, usage):
                            if part is None:
                                done = at
                            else:
                                frames.append([at, part])
                        save(path, dict(frames=frames, done_ns=done, windows_tokens=usage['completion_tokens']))
                        return usage['completion_tokens']
                    for n in range(rep, rep+2, width):
                        print('capture', width, index, n, wave(width, collect, range(n,n+width)), flush=True)


class ReplayInput:
    """Replay every received frame; publish withheld text atomically with stop."""
    def __init__(self, engine, mode, prefix):
        self.engine = engine
        self.mode = mode
        self.prefix = prefix

    def review_local(self, parts, observe):
        with self.engine.slot() as ((worker, receive), idle):
            deadline = monotonic()+90
            worker.stdin.write(b'BEGIN\n')
            worker.stdin.flush()
            pending = []
            size = len((self.prefix+FOOTER).encode())
            try:
                worker.stdin.write(event({'content': self.prefix}))
                worker.stdin.flush()
                for part in parts:
                    size += len(part.encode())
                    require(size <= TEXT_LIMIT and '\0' not in part)
                    if self.mode == 'known':
                        pending.append(part)
                    else:
                        worker.stdin.write(event({'content': part}))
                        worker.stdin.flush()
                worker.stdin.write(event({'content': ''.join(pending)+FOOTER}, 'stop')+DONE)
                worker.stdin.flush()
            except BaseException:
                cancel_turn(worker, receive, idle)
                raise
            for _ in review_output(worker, receive, deadline, observe, True, idle):
                pass


def measured(engine, mode, prefix, source):
    clock = {}
    start = monotonic_ns()
    result = review(ReplayInput(engine, mode, prefix), playback(source, start, clock), start, clock)
    return start, result


def measure(args):
    prefix, _, base = materials()
    assert digest(args.binary) == base['mac_binary_sha256']
    assert digest(args.model) == base['mac_model_sha256']
    seed = dict(frames=base['pair']['frames'], done_ns=round(base['pair']['windows_done_ms']*1e6))
    # Complete a rotating, balanced block before taking subsequent repetitions.
    for block, first in enumerate(range(0, args.count, 4)):
        for width in ((1,2) if block%2 == 0 else (2,1)):
            for j in range(3):
                mode = MODES[(block+j+width-1)%3]
                policy = 'wait-all' if mode=='wait-all' else 'adaptive'
                with closing(pool(args, policy, '--review-host-question')) as engine:
                    wave(width, lambda _: measured(engine, mode, prefix, seed), range(width))
                    for k in range(3):
                        index = (k+block)%3
                        for n in range(first, min(first+4,args.count), width):
                            output = args.run / f'{mode}-w{width}-p{index}-{n:02}.wave.json'
                            if output.exists():
                                continue
                            samples = [traces(args.run,width,index,i) for i in range(n,n+width)]
                            inputs = [json.loads(path.read_bytes()) for path in samples]
                            jobs = wave(width, lambda source: measured(engine,mode,prefix,source), inputs)
                            span = max(t+round(r['task_ms']*1e6) for t,r in jobs)-min(t for t,_ in jobs)
                            save(output, dict(span_ns=span, rows={p.stem:r for p,(_,r) in zip(samples,jobs)}))
                    print('confirmed block', block, 'width', width, mode, flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=('capture','review'))
    cli.add_argument('--run', type=Path, required=True)
    cli.add_argument('--count', type=int, default=20)
    cli.add_argument('--model', type=Path)
    cli.add_argument('--backend', type=Path)
    cli.add_argument('--binary', type=Path, default=ROOT/'build/draftctl-impact-final')
    cli.add_argument('--state', type=Path, default=ROOT/'.cxf-launcher')
    args = cli.parse_args()
    if args.count < 2 or args.count%2:
        cli.error('count must be positive and even')
    if args.action == 'capture':
        capture(args)
    else:
        measure(args)


if __name__ == '__main__':
    main()
