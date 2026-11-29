#!/usr/bin/env python3
"""Opt-in PTY acceptance using three configured, real inference windows."""
import argparse
import json
import os
from pathlib import Path
import re

from test_launch_native import terminal


def exercise(state, names):
    config = json.loads((state / 'windows.json').read_text())
    if len(set(names)) != 3 or any(n not in config['profiles'] for n in names):
        raise ValueError('supply three distinct configured window names')
    codes = dict(zip(names, ('7319', '2648', '5803')))
    histories = {}
    recall = '本窗口原先的号码是什么？只回复数字。'
    with terminal(dict(os.environ, CXF_LAUNCH_STATE=str(state))) as (until, line):
        until(config['default'] + '> ')

        def switch(name):
            line('/use ' + name)
            until(name + ('·chat> ' if name in histories else '> '))

        def context(name):
            line('/ctx')
            output = until(name + '·chat> ')
            return json.loads(output[output.index('['):])

        def turn(name, question):
            line(question)
            until(name + '·chat> ')
            current = context(name)
            assert current[:-2] == histories[name], (name, current)
            assert current[-2] == {'role': 'user', 'content': question}, (name, current)
            reply = current[-1]
            assert reply['role'] == 'assistant' and reply['content'].strip(), (name, reply)
            print(json.dumps({'window': name, 'turn': len(current)//2, 'reply': reply['content']},
                             ensure_ascii=False), flush=True)
            assert re.findall(r'\d+', reply['content']) == [codes[name]], (name, reply)
            histories[name] = current

        for i, name in enumerate(names):
            switch(name)
            line('/chat')
            until(name + '·chat> ')
            histories[name] = context(name)
            assert [m['role'] for m in histories[name]] == ['system']
            turn(name, f'请记住本窗口的号码是 {codes[name]}，只回复这个号码。')
            if i == 0:
                turn(name, recall)
        line('/windows')
        listing = until(names[-1] + '·chat> ')
        for name in names:
            assert f"{name} · {config['profiles'][name]['kind']} · 已加载" in listing, listing
        for name in names:
            switch(name)
            assert context(name) == histories[name], f'context changed while {name} was inactive'
            turn(name, recall)
    return {name: (len(history)-1)//2 for name, history in histories.items()}


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--state', type=Path, required=True, help='launcher state directory; last window becomes default')
    ap.add_argument('windows', nargs=3, help='first window chats twice before switching to the second and third')
    args = ap.parse_args()
    print(json.dumps({'retained_turns': exercise(args.state.resolve(), args.windows)}, ensure_ascii=False))
