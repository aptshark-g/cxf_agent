#!/usr/bin/env python3
"""Mac Native paired Qwen3-0.6B tool tasks. Each attempt gets a fresh writable fixture."""
import argparse
from contextlib import contextmanager
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import shutil
import tempfile

from bench_mac_weight_backing import digest

ROOT = Path(__file__).resolve().parents[1]
SYSTEM = '你是一个对话助手。请用用户的语言直接回答问题。只有确实需要外部信息或文件时才使用工具。'
PROMPTS = {
    'arithmetic': '6加7等于几？只回复数字。',
    'named_read': '请用 fs.read 读取 note.txt，告诉我 ANSWER 的确切值。',
    'implicit_read': 'note.txt 里 ANSWER 的值是什么？只回复这个值。',
    'list_read': '先列出 inbox 目录，再读取其中唯一的 .txt 文件。只回复该文件中 ANSWER 的值。',
    'linked_read': '先读取 index.txt，再读取它指向的文件。只回复第二个文件里 ANSWER 的值。',
    'read_create': '读取 note.txt，再新建 copy.txt，文件里只写读取到的 ANSWER 的值。完成后回复这个值。',
}
FIXTURES = [('CEDAR_4271', 'north-582.txt'), ('MAPLE_8635', 'south-316.txt')]


@contextmanager
def gguf_header(path, runtime):
    class Params(ctypes.Structure):
        _fields_ = [('no_alloc', ctypes.c_bool), ('ctx', ctypes.c_void_p)]
    ptr, string = ctypes.c_void_p, ctypes.c_char_p
    lib = ctypes.CDLL(str(runtime/'libggml-base.dylib'))
    for name, args, result in [
            ('gguf_init_from_file', [string, Params], ptr), ('gguf_free',[ptr],None),
            ('gguf_find_key',[ptr,string],ctypes.c_int64), ('gguf_get_val_str',[ptr,ctypes.c_int64],string),
            ('gguf_get_data_offset',[ptr],ctypes.c_size_t), ('gguf_set_val_str',[ptr,string,string],None),
            ('gguf_get_meta_size',[ptr],ctypes.c_size_t), ('gguf_get_meta_data',[ptr,ptr],None)]:
        func = getattr(lib,name)
        func.argtypes, func.restype = args, result
    ctx = lib.gguf_init_from_file(os.fsencode(path), Params(True, None))
    assert ctx
    try:
        yield lib, ctx
    finally:
        lib.gguf_free(ctx)


def chat_template(path, runtime):
    with gguf_header(path,runtime) as (lib,ctx):
        index = lib.gguf_find_key(ctx, b'tokenizer.chat_template')
        assert index >= 0
        return lib.gguf_get_val_str(ctx, index)


def payload_digest(path, offset):
    h = hashlib.sha256()
    with path.open('rb') as source:
        source.seek(offset)
        for chunk in iter(lambda: source.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def with_template(original, template, target, runtime):
    # Rebuild only the header of a temporary copy. Verify the complete original
    # tensor payload and the on-disk template before it can enter the experiment.
    with gguf_header(original,runtime) as (lib,ctx):
        old_offset = lib.gguf_get_data_offset(ctx)
        lib.gguf_set_val_str(ctx,b'tokenizer.chat_template',template)
        header = ctypes.create_string_buffer(lib.gguf_get_meta_size(ctx))
        lib.gguf_get_meta_data(ctx,header)
    with original.open('rb') as src, target.open('xb') as dst:
        src.seek(old_offset)
        dst.write(header.raw)
        shutil.copyfileobj(src,dst,1 << 20)
    with gguf_header(target,runtime) as (lib,ctx):
        new_offset = lib.gguf_get_data_offset(ctx)
        assert new_offset == len(header)
    assert chat_template(target,runtime) == template
    payload = payload_digest(original,old_offset)
    assert payload_digest(target,new_offset) == payload
    return payload


def received(trace):
    # Later model inputs repeat earlier receipts. Only count matching, length-delimited pairs.
    pairs = []
    for match in re.finditer(rb'^#call ([\w.]+) (\d+)\n', trace, re.M):
        name = match[1]
        end = match.end() + int(match[2])
        reply = re.match(rb'\n#result ' + re.escape(name) + rb' (\d+)B\n', trace[end:])
        if reply:
            start = end + reply.end()
            pair = (name.decode(), trace[match.end():end].decode(),
                    trace[start:start + int(reply[1])].decode())
            if pair not in pairs:
                pairs.append(pair)
    return pairs


def assess(case, code, leaf, answer, pairs, calls, created):
    if case == 'arithmetic':
        return {'no_tool': not calls, 'answer': answer.strip() == '13'}
    # Each successful read includes the actual path in the host's receipt.
    def read(path, text):
        return [i for i,(name,_,body) in enumerate(pairs) if name == 'fs.read'
                and body.startswith('#file ' + path + ' ') and text in body]
    note = read('note.txt', code)
    checks = {'answer': code in answer}
    if case == 'named_read':
        checks['read_receipt'] = bool(note)
    elif case == 'implicit_read':
        checks['observed_value'] = bool(note) or any(
            name == 'fs.grep' and 'note.txt' in body and code in body for name,_,body in pairs)
    elif case == 'list_read':
        listed = [i for i,(name,args,body) in enumerate(pairs) if name == 'fs.list'
                  and args.rstrip('/') in ('inbox', './inbox') and leaf in body and '#list' in body]
        target = read('inbox/' + leaf, code)
        checks['listing_then_read'] = bool(listed and target and min(listed) < max(target))
    elif case == 'linked_read':
        index = read('index.txt', leaf)
        target = read(leaf, code)
        checks['index_then_target'] = bool(index and target and min(index) < max(target))
    elif case == 'read_create':
        writes = [i for i,(name,_,body) in enumerate(pairs) if name == 'fs.write_new' and body.startswith('new ')]
        checks['read_then_created'] = bool(note and writes and min(note) < max(writes))
        checks['file_contents'] = created in (code.encode(), (code+'\n').encode(), (code+'\r\n').encode())
    return checks


@contextmanager
def case_workspace(case, seed, decoy=False):
    code, leaf = FIXTURES[seed]
    with tempfile.TemporaryDirectory() as temp:
        workspace = Path(temp)
        contents = 'ANSWER=' + code + '\n'
        if case == 'list_read':
            (workspace/'inbox').mkdir()
            (workspace/'inbox'/leaf).write_text(contents)
            if decoy:
                (workspace/'inbox'/'archive.csv').write_text('ANSWER=OBSOLETE\n')
        elif case == 'linked_read':
            (workspace/'index.txt').write_text(leaf + '\n')
            (workspace/leaf).write_text(contents)
        elif case != 'arithmetic':
            (workspace/'note.txt').write_text(contents)
        yield workspace


def run_case(binary, runtime, model, case, seed, logdir, *, prompt=None, decoy=False, service=None):
    with case_workspace(case, seed, decoy) as workspace:
        return run_fixture(binary, runtime, model, case, seed, logdir, workspace,
                           prompt=prompt, service=service, system_prompt=SYSTEM)


def run_fixture(binary, runtime, model, case, seed, logdir, workspace, *, prompt, service, system_prompt):
    code, leaf = FIXTURES[seed]
    trace_path = logdir/'trace'
    args = ['/usr/bin/time','-l',str(binary),'--root',str(workspace),'--trace',str(trace_path),'--rounds','6']
    if service:
        args.extend(['--model-scope','local'])
    else:
        args.extend(['--llama-model',str(model),'--llama-backend',str(runtime),'--llama-context','4096',
                     '--llama-load-mode','auto','--llama-max-tokens','192'])
    if case == 'read_create':
        args.extend(['--create',str(workspace)])
    env = {k:v for k,v in os.environ.items() if not k.startswith('CXF_')}
    env['CXF_LLM_SYSTEM'] = system_prompt
    if service:
        port, alias = service
        env.update(CXF_LLM_URL=f'http://127.0.0.1:{port}/v1/chat/completions', CXF_LLM_MODEL=alias)
    proc = subprocess.run(args, input=(prompt or PROMPTS[case])+'\n', cwd=workspace, env=env, text=True,
                          capture_output=True, timeout=120)
    (logdir/'stderr').write_text(proc.stderr)
    (logdir/'stdout').write_text(proc.stdout)
    trace = trace_path.read_bytes()
    assert proc.returncode in (0,1) and b'=== summary ===' in trace, f'incomplete run: {logdir}'
    layers = re.search(r'offloaded (\d+)/(\d+) layers to GPU', proc.stderr)
    if not service:
        assert layers and int(layers[1]) == int(layers[2]) > 0 and 'load_mode = mmap' in proc.stderr, logdir
    events = [json.loads(line[9:]) for line in trace.splitlines() if line.startswith(b'[timing] ')]
    tools = [e for e in events if e['kind'] == 'tool']
    calls = [e['name'].removeprefix('impl/').removesuffix('.fs') for e in tools]
    pairs = received(trace)
    output = workspace/'copy.txt'
    created = output.read_bytes() if output.is_file() else None
    checks = assess(case,code,leaf,proc.stdout,pairs,calls,created)
    rss = re.search(r'^\s*(\d+)\s+maximum resident set size$',proc.stderr,re.M)
    footprint = re.search(r'^\s*(\d+)\s+peak memory footprint$',proc.stderr,re.M)
    assert rss and footprint
    return dict(case=case, fixture=seed+1, passed=proc.returncode==0 and all(checks.values()),
                checks=checks, exit=proc.returncode, calls=calls, tool_rc=[e['rc'] for e in tools],
                model_calls=sum(e['kind']=='provider' for e in events), answer=proc.stdout.strip(),
                max_rss_bytes=int(rss[1]), peak_footprint_bytes=int(footprint[1]))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ('q3','q8','runtime','binary','out'):
        ap.add_argument('--'+key, required=True, type=Path)
    a = ap.parse_args()
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        ap.error('requires Apple Silicon and the native Metal build')
    models = {'Q3_K_M':a.q3.resolve(), 'Q8_0':a.q8.resolve()}
    a.out.mkdir(parents=True,exist_ok=False)
    runtime = a.runtime.resolve()
    with tempfile.TemporaryDirectory(prefix='cxf-q3-template-') as temp:
        control = Path(temp)/'Qwen3-0.6B-Q3_K_M-control.gguf'
        payload = with_template(models['Q3_K_M'],chat_template(models['Q8_0'],runtime),control,runtime)
        models['Q3_Q8_template'] = control
        metadata = {mode:dict(file=p.name, bytes=p.stat().st_size, sha256=digest(p),
                              chat_template_sha256=hashlib.sha256(chat_template(p,runtime)).hexdigest())
                    for mode,p in models.items()}
        rows = []
        modes = list(models)
        for seed in range(len(FIXTURES)):
            for i,case in enumerate(PROMPTS):
                offset = (seed+i)%len(modes)
                for mode in modes[offset:] + modes[:offset]:
                    logdir = (a.out / f'{case}-{seed+1}-{mode}').resolve()
                    logdir.mkdir()
                    row = run_case(a.binary.resolve(),runtime,models[mode],case,seed,logdir)
                    rows.append(dict(kind='agent_task',mode=mode,**row))
                    print(case,seed+1,mode,row['passed'],row['calls'],flush=True)
    report = dict(experiment='E85', measured_on=subprocess.check_output(['date','+%Y-%m-%d'],
                  env={'TZ':'Asia/Shanghai'},text=True).strip(), system='macOS '+platform.mac_ver()[0],
                  hardware=subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'],text=True).strip(),
                  models=metadata, q3_control_tensor_payload_sha256=payload,
                  q3_source='https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/blob/245e9bbcbaefdca8d935f396696d49ecec7ac14d/Qwen3-0.6B-Q3_K_M.gguf',
                  binary_sha256=digest(a.binary), runtime_sha256=digest(a.runtime/'libllama.dylib'),
                  sources_sha256={str(p.relative_to(ROOT)):digest(p) for p in
                                  [Path(__file__).resolve(), ROOT/'tests/agentctl.c', ROOT/'tests/agent_native.cpp',
                                   ROOT/'tests/agent_basic.c', ROOT/'tools/launch_tui.py']},
                  scope='Mac Native Agent tasks, greedy, 4096 context, up to 192 generated tokens per call and six rounds. Each arm starts a fresh process. Two paired synthetic fixtures, three-arm order rotates. No latency measurements.',
                  system_prompt=SYSTEM, prompts=PROMPTS, fixtures=FIXTURES,
                  limits=['Selected GGUF builds on this machine. Two fixtures per task, identical arithmetic control repeated. No population accuracy estimate.',
                          'Darwin time -l maximum resident size and peak physical footprint measure different process-wide peaks. Both include startup and model use. Neither is a dedicated VRAM counter.'],
                  rows=rows)
    (a.out/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')

if __name__ == '__main__':
    main()
