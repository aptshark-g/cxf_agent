"""Independent Windows GPU samplers for the Bonsai load-budget comparison."""
from contextlib import contextmanager, ExitStack
import ctypes as c
import json
from pathlib import Path
import subprocess
import sys
import time


def system_qpc_ns():
    """Return a reader using the same Windows counter epoch in every process."""
    kernel=c.WinDLL('kernel32',use_last_error=True)
    frequency=c.c_int64()
    tick=c.c_int64()
    if not kernel.QueryPerformanceFrequency(c.byref(frequency)) or frequency.value<=0:
        raise c.WinError(c.get_last_error())
    def read():
        if not kernel.QueryPerformanceCounter(c.byref(tick)):
            raise c.WinError(c.get_last_error())
        return tick.value*1_000_000_000//frequency.value
    return read


def verify_child_clock(parent_start,first_read,parent_end):
    begin,end,_=first_read
    if not parent_start<=begin<=end<=parent_end:
        raise RuntimeError('GPU probe clock is outside parent startup interval')


def nvidia_instance():
    """Used only in a short-lived discovery process, before either sampler starts."""
    cuda=c.WinDLL('nvcuda.dll')
    dev=c.c_int()
    count=c.c_int()
    luid=c.create_string_buffer(8)
    node=c.c_uint()
    if cuda.cuInit(0) or cuda.cuDeviceGetCount(c.byref(count)) or count.value!=1:
        raise RuntimeError('expected one NVIDIA device')
    if cuda.cuDeviceGet(c.byref(dev),0) or cuda.cuDeviceGetLuid(luid,c.byref(node),dev) or node.value!=1:
        raise RuntimeError('cannot identify the WDDM adapter')
    value=int.from_bytes(luid.raw,'little')
    return f'luid_0x{value>>32:08X}_0x{value & 0xffffffff:08X}_phys_0'


@contextmanager
def dedicated_counter(instance):
    def ok(rc):
        if rc:
            raise OSError(f'GPU counter status {rc & 0xffffffff:#x}')
    pdh=c.WinDLL('pdh.dll')
    query=c.c_void_p()
    counter=c.c_void_p()
    class Value(c.Structure):
        _fields_=[('status',c.c_uint32),('large',c.c_int64)]
    ok(pdh.PdhOpenQueryW(None,0,c.byref(query)))
    try:
        path=f'\\GPU Adapter Memory({instance})\\Dedicated Usage'
        ok(pdh.PdhAddEnglishCounterW(query,path,0,c.byref(counter)))
        def read():
            ok(pdh.PdhCollectQueryData(query))
            v=Value()
            ok(pdh.PdhGetFormattedCounterValue(counter,0x400|0x1000,None,c.byref(v)))
            if v.status not in (0,1):
                raise OSError(f'WDDM counter has no valid reading ({v.status:#x})')
            return v.large
        yield read
    finally:
        pdh.PdhCloseQuery(query)


def collect(kind,folder,instance):
    from bonsai_window_monitor import gpu_counter
    folder=Path(folder)
    now=system_qpc_ns()
    with (dedicated_counter(instance) if kind=='wddm' else gpu_counter()) as read, (folder/(kind+'.jsonl')).open('x') as records:
        while not (folder/'stop').exists():
            begin=now()
            value=read()
            end=now()
            print(json.dumps((begin,end,value)),file=records,flush=True)
            time.sleep(.04)


@contextmanager
def gpu_probes(folder,gpu,baseline):
    """Each process owns its counter and timestamps both sides of the driver call."""
    folder=Path(folder)
    lookup='import sys;sys.path.insert(0,sys.argv[1]);from bonsai_gpu_probe import nvidia_instance;print(nvidia_instance())'
    instance=subprocess.check_output([sys.executable,'-c',lookup,sys.path[0]],stdin=subprocess.DEVNULL,
                                     text=True,timeout=30).strip()
    deadline=time.monotonic()+20
    while gpu()>baseline+16*2**20:
        if time.monotonic()>deadline:
            raise RuntimeError('GPU usage did not settle after adapter discovery')
        time.sleep(.15)
    processes={}
    data={}
    now=system_qpc_ns()
    parent_start=now()
    with ExitStack() as stack:
        try:
            for kind in ('wddm','nvml'):
                err=stack.enter_context((folder/(kind+'.err')).open('w'))
                script='import sys;sys.path.insert(0,sys.argv[1]);from bonsai_gpu_probe import collect;collect(sys.argv[2],sys.argv[3],sys.argv[4])'
                processes[kind]=subprocess.Popen([sys.executable,'-c',script,sys.path[0],kind,str(folder),instance],
                        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=err)
            deadline=time.monotonic()+25
            for kind,proc in processes.items():
                path=folder/(kind+'.jsonl')
                while not (path.exists() and path.stat().st_size):
                    if proc.poll() is not None or time.monotonic()>deadline:
                        raise RuntimeError(f'{kind} GPU sampler startup: '+(folder/(kind+'.err')).read_text()[-1200:])
                    time.sleep(.03)
                with path.open() as stream:
                    first=json.loads(stream.readline())
                verify_child_clock(parent_start,first,now())
            yield data
        finally:
            (folder/'stop').touch()
            for proc in processes.values():
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        for kind,proc in processes.items():
            if proc.returncode:
                raise RuntimeError(f'{kind} GPU sampler failed: '+(folder/(kind+'.err')).read_text()[-1200:])
            data[kind]=[json.loads(s) for s in (folder/(kind+'.jsonl')).read_text().splitlines()]
