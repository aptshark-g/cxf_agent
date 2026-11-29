"""E100. Compare known tensor literals to the working set of the benchmark-owned NInfer child."""
from bisect import bisect_left
from collections import Counter, defaultdict
import ctypes as c
import json
import mmap
from pathlib import Path

MODEL = 'Ternary-Bonsai-2-27B-ninfer-v3-mtponly.ninfer'
SIZE = 256
# Searching a few shared byte pairs locates candidate literals without requiring page or tensor alignment.
ANCHORS = (b'Sq', b'6B', b'\x80\x3f', b'\xe1\x3b', b'\x01\x3c', b'\x91\x71', b'\x10\xbf', b'\x88\x37')


def signature(probe):
    for anchor in ANCHORS:
        pos=probe.find(anchor)
        if pos>=0:
            sample=probe[pos:pos+SIZE]
            if len(sample)==SIZE and len(set(sample))>=12 and len(set(sample[:32]))>=5:
                return sample
    for pos in range(0,len(probe)-SIZE+1,17):
        sample=probe[pos:pos+SIZE]
        if 0 not in sample[:2] and sample[0]!=sample[1] and len(set(sample))>=12 and len(set(sample[:32]))>=5:
            return sample
    return None


def tensor_signatures(weight):
    with weight.open('rb') as f:
        if f.read(8)!=b'NINFER\x00\x03':
            raise ValueError('expected NInfer v3 artifact')
        length=int.from_bytes(f.read(8),'little')
        if not 0<length<=8*2**20:
            raise ValueError('unexpected NInfer header length')
        f.read(16)
        meta=json.loads(f.read(length))
        files=meta['files']
        if len(files)!=1 or files[0]['path'] is not None:
            raise ValueError('expected a single embedded payload')
        base=weight.stat().st_size-files[0]['payload_bytes']
        if base!=((32+length+63)//64)*64:
            raise ValueError('unexpected payload origin')
        batches=defaultdict(lambda:defaultdict(list))
        tensors=[o for o in meta['objects'] if o['kind']=='tensor']
        selected=0
        for obj in tensors:
            size=obj['bytes']
            if not (0<=obj['offset']<=files[0]['payload_bytes']-size):
                raise ValueError('invalid tensor range')
            window=min(size,16384)
            for offset in ((size-window)//2,0,size-window):
                f.seek(base+obj['offset']+offset)
                probe=f.read(window)
                sample=signature(probe)
                if sample:
                    position=offset+probe.index(sample)
                    batches[sample[:2]][sample[:32]].append((sample,obj['id'],base+obj['offset'],size,position))
                    selected+=1
                    break
        if not selected:
            raise ValueError('no distinctive tensor samples')
        return batches,len(tensors),selected


def count_matches(block,overlap,index,hits,confirm=None):
    for anchor,prefixes in index.items():
        pos=block.find(anchor)
        while pos>=0:
            if pos+SIZE>overlap:
                for sample,ident,start,size,position in prefixes.get(block[pos:pos+32],()):
                    if block.startswith(sample,pos):
                        if confirm and not hits[ident]:
                            confirm(ident,block,pos,start,size,position)
                        hits[ident]+=1
            pos=block.find(anchor,pos+1)


def audit_owned_weights(child,weight):
    # The observer inherits this handle from Popen. It accepts no PID, arbitrary address or output buffer.
    if (Path(child.args[0]).name.lower()!='ninfer-serve-86.exe' or Path(child.args[1])!=weight
            or weight.name!=MODEL or child.poll() is not None or c.sizeof(c.c_void_p)!=8 or mmap.PAGESIZE!=4096):
        raise ValueError('expected the live benchmark-owned Windows x64 Bonsai child')
    index,total,selected=tensor_signatures(weight)
    k=c.WinDLL('kernel32',use_last_error=True)
    handle=c.c_void_p(int(child._handle))
    cap=65536
    while True:
        ws=(c.c_size_t*cap)()
        if k.K32QueryWorkingSet(handle,ws,c.sizeof(ws)):
            break
        if c.get_last_error()!=24 or cap>=2**23:
            raise c.WinError(c.get_last_error())
        cap=max(cap*2,int(ws[0])+1024)
    pages=sorted(ws[i]&~4095 for i in range(1,ws[0]+1))
    class Region(c.Structure):
        _fields_=[('base',c.c_void_p),('allocation',c.c_void_p),('initial_protection',c.c_uint32),
                  ('partition',c.c_uint16),('size',c.c_size_t),('state',c.c_uint32),
                  ('protect',c.c_uint32),('kind',c.c_uint32)]
    residency=Counter()
    scanned=Counter()
    eligible=Counter()
    images=Counter()
    hits=Counter()
    verified={}
    def confirm(ident,block,pos,start,size,position):
        left=min(pos,position)
        right=min(len(block)-pos,size-position)
        with weight.open('rb') as f:
            f.seek(start+position-left)
            expected=f.read(left+right)
        # Extend the first exact match only within this already-read block and this tensor.
        a=left
        while a and expected[a-1]==block[pos-left+a-1]:
            a-=1
        b=left+SIZE
        while b<len(expected) and expected[b]==block[pos-left+b]:
            b+=1
        verified[ident]=b-a
    run_end=None
    tail=b''
    buf=c.create_string_buffer(2**20)
    i=0
    while i<len(pages):
        reg=Region()
        if k.VirtualQueryEx(handle,c.c_void_p(pages[i]),c.byref(reg),c.sizeof(reg))!=c.sizeof(reg):
            raise c.WinError(c.get_last_error())
        end=bisect_left(pages,reg.base+reg.size,lo=i)
        if end<=i:
            raise ValueError('invalid region extent')
        kind={0x20000:'private',0x40000:'mapped',0x1000000:'image'}.get(reg.kind,'other')
        resident_bytes=(end-i)*4096
        residency[kind]+=resident_bytes
        if kind=='image':
            name=c.create_unicode_buffer(1024)
            k.K32GetMappedFileNameW(handle,c.c_void_p(pages[i]),name,len(name))
            dll=Path(name.value).name.lower()
            group=('engine' if dll=='ninfer-serve-86.exe' else 'nvidia_cuda' if dll.startswith(('nv','cublas','cudart')) else 'other_images')
            images[group]+=resident_bytes
        # Exclude image sections, inaccessible pages, guard pages and special driver mappings.
        if kind not in ('private','mapped') or reg.state!=0x1000 or reg.protect not in (2,4,8,32,64,128):
            i=end
            run_end=None
            continue
        eligible[kind]+=resident_bytes
        while i<end:
            first=pages[i]
            j=i+1
            while j<end and j-i<256 and pages[j]==pages[j-1]+4096:
                j+=1
            size=(j-i)*4096
            used=c.c_size_t()
            ok=k.ReadProcessMemory(handle,c.c_void_p(first),buf,size,c.byref(used))
            if ok and used.value==size:
                if first!=run_end:
                    tail=b''
                block=tail+buf[:size]
                count_matches(block,len(tail),index,hits,confirm)
                tail=block[-(SIZE-1):]
                run_end=first+size
                scanned[kind]+=size
            else:
                run_end=None
            i=j
    return dict(tensors=total,sampled_tensors=selected,marker_bytes=SIZE,anchor_count=len(index),
                matched_tensor_ids=dict(hits),verified_first_span_bytes=verified,
                resident_by_type_bytes=dict(residency),image_group_bytes=dict(images),
                eligible_by_type_bytes=dict(eligible),scanned_by_type_bytes=dict(scanned),
                working_set_snapshot_bytes=len(pages)*4096)
