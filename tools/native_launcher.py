"""Build and atomically refresh the interactive Native binary using compiler dependencies."""
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys

from file_ownership import Owner, exec_owned

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / 'tools/build_agent_native.py'


def digest(path):
    h = sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def signature(sdk, runtime, deps):
    files = {Path(name) for name in deps}
    files.update((ROOT / 'src').glob('*.c'))
    files.update((BUILDER, Path(__file__).resolve(), runtime / 'llama-server'))
    files.update(p for p in runtime.iterdir() if p.is_file() and ('.so' in p.suffixes or p.suffix == '.dylib'))
    hashed = {}
    paths = []
    for p in sorted(files):
        real = p.resolve()
        if real not in hashed:
            hashed[real] = digest(real)
        paths.append((str(p), str(real), hashed[real]))
    toolchain = []
    for tool in ('cc', 'c++'):
        toolchain.append((shutil.which(tool), subprocess.check_output([tool, '--version'], text=True)))
    env = {k: os.getenv(k) for k in ('SDKROOT', 'DEVELOPER_DIR', 'MACOSX_DEPLOYMENT_TARGET',
           'CPATH', 'C_INCLUDE_PATH', 'CPLUS_INCLUDE_PATH', 'LIBRARY_PATH', 'COMPILER_PATH')}
    head = subprocess.check_output(['git','-C',str(sdk),'rev-parse','HEAD'], text=True).strip()
    data = [paths, str(sdk), str(runtime), head, platform.machine(), platform.release(), toolchain, env]
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def native_binary(sdk, runtime, model, owner=None):
    if owner is None:
        with Owner("build") as transient:
            return native_binary(sdk, runtime, model, owner=transient)
    sdk, runtime, model = (Path(p).expanduser().resolve() for p in (sdk, runtime, model))
    for p in (model, sdk/'include/llama.h', runtime/'llama-server'):
        if not p.is_file():
            raise ValueError(f'缺少本地文件 {p}')
    for dependency in (sdk, runtime, model):
        owner.record("ref", dependency)
    slot = sha256(os.fsencode(str(sdk)+'\n'+str(runtime))).hexdigest()[:24]
    cache = ROOT/'build/cxf-native-cache'/slot
    cache.mkdir(parents=True, exist_ok=True)
    binary, stamp = cache/'agentctl-native', cache/'inputs.json'
    with (cache/'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            record = json.loads(stamp.read_text())
            hit = (os.access(binary, os.X_OK) and record['binary'] == digest(binary)
                   and record['signature'] == signature(sdk, runtime, record['deps']))
        except (OSError, KeyError, ValueError):
            hit = False
        if hit:
            owner.record('ref', binary)
            owner.record('ref', stamp)
            print('Native 构建缓存命中', flush=True)
            return binary
        print('正在构建 Native …', flush=True)
        with owner.temporary_directory(dir=cache) as folder:
            subprocess.run([sys.executable, str(BUILDER), '--sdk', str(sdk), '--runtime', str(runtime),
                            '--model', str(model), '--out', str(folder), '--launcher-deps'], cwd=ROOT, check=True)
            deps = set()
            for depfile in folder.glob('*.d'):
                values = depfile.read_text().replace('\\\n', ' ').split(': ', 1)[1]
                deps.update(str((ROOT/p).absolute()) for p in shlex.split(values.replace('$$', '$')))
            if not deps:
                raise RuntimeError('编译器未报告依赖')
            built = folder/'agentctl-native'
            record = dict(deps=sorted(deps), signature=signature(sdk,runtime,deps), binary=digest(built))
            new_stamp = folder/'inputs.json'
            new_stamp.write_text(json.dumps(record))
            os.replace(built, binary)
            owner.record("cache", binary)
            os.replace(new_stamp, stamp)
            owner.record("cache", stamp)
    return binary


if __name__ == '__main__':
    sdk, runtime, model, root, *args = sys.argv[1:]
    try:
        owner = Owner("native")
        binary = native_binary(sdk, runtime, model, owner=owner)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(f'Native 启动失败：{exc}')
    exec_owned(owner, [str(binary), '--repl', '--root', root, '--llama-model', model,
                           '--llama-backend', runtime, *args])
