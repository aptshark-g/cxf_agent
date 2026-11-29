"""Switch to a pinned 1.7B GGUF through cxf.command and submit a real Agent task."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from bench_tool_model_tasks import GOAL, TOOL_SHA
from bench_qwen_original import ORIGINAL_SHA
from test_quantized_agent_tools import ROOT, digest


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--profiles', type=Path, required=True)
    ap.add_argument('--baseline', default='local-q3')
    ap.add_argument('--window', '--tool', dest='tool', default='tool-1.7b')
    ap.add_argument('--variant', choices=('Tool', 'Original'), default='Tool')
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    registered = json.loads(a.profiles.read_text())['profiles']
    profiles = {name: registered[name] for name in (a.baseline, a.tool)}
    assert all(p['kind'] == 'native' for p in profiles.values())
    expected_sha = ORIGINAL_SHA if a.variant == 'Original' else TOOL_SHA
    assert digest(Path(profiles[a.tool]['model'])) == expected_sha
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / 'workspace'
        inbox = root / 'inbox'
        inbox.mkdir(parents=True)
        (inbox / 'current-127.txt').write_text('ANSWER=ELM_5814\n')
        (inbox / 'archive.csv').write_text('ANSWER=OBSOLETE\n')
        state = Path(temp) / 'launcher'
        state.mkdir()
        config = state / 'windows.json'
        config.write_text(json.dumps(dict(default=a.baseline, profiles=profiles)))
        env = {k: v for k, v in os.environ.items() if not k.startswith('CXF_')}
        env.update(CXF_ROOT=str(root), CXF_LAUNCH_STATE=str(state))
        commands = [f'/use {a.tool}', '/agent', GOAL, f'/use {a.baseline}', '/windows', '/quit']
        result = subprocess.run([str(ROOT / 'cxf.command')], input='\n'.join(commands) + '\n',
                                capture_output=True, text=True, timeout=180, env=env, check=True)
        text = result.stdout
        for name, profile in profiles.items():
            assert f'── {name} · native · {Path(profile["model"]).name} ──' in text, text
        assert '未完成：' not in text and '启动未就绪：' not in text and '已切回独立 Agent 任务' in text, text
        task_output = text.split('已切回独立 Agent 任务\n', 1)[1].removeprefix(a.tool + '> ')
        match = re.match(r'(.*?)^(\[task\] #1 [^\n]+)', task_output, re.S | re.M)
        assert match and re.search(r'llm calls [1-9]\d*', match[2]), text
        assert f'* {a.baseline} · native · 已加载' in text and f'  {a.tool} · native · 已加载' in text
        assert json.loads(config.read_text())['default'] == a.baseline
        record = dict(entry='cxf.command', input='scripted TUI commands', window=a.tool,
                      model=Path(profiles[a.tool]['model']).name, model_sha256=expected_sha,
                      native_window_opened=True, agent_task_returned=True, switched_back=True,
                      expected='ELM_5814', answer=match[1].strip(), status=match[2],
                      scope='Real Native inference with two registered profiles in a temporary launcher state and synthetic workspace. Single-process memory is measured separately.')
        a.out.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
        print(record['model'], record['status'], flush=True)


if __name__ == '__main__':
    main()
