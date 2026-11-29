"""Read only whitelisted capacity and buffer figures from pinned b10938 diagnostics."""
import re
import socket
import subprocess


def buffer_profile(log):
    def number(pattern, cast=float):
        matches=re.findall(pattern,log,re.M)
        if len(matches)!=1:
            raise ValueError('missing or ambiguous reviewer memory diagnostic: '+pattern)
        return cast(matches[0])
    def final_compute(backend):
        sizes=re.findall(r'^~llama_context:\s+'+backend+r' compute buffer size (?:is|of)\s+([\d.]+) MiB',log,re.M)
        if not sizes:
            raise ValueError('missing final compute buffer size for '+backend)
        return sum(map(float,sizes))
    return dict(context_cells=number(r'^llama_context: n_ctx\s+= (\d+)$',int),
                sequences=number(r'^llama_context: n_seq_max\s+= (\d+)$',int),
                kv_mib=number(r'^llama_kv_cache:\s+MTL0 KV buffer size =\s+([\d.]+) MiB'),
                metal_compute_mib=final_compute('MTL0'),cpu_compute_mib=final_compute('CPU'),
                cpu_output_mib=number(r'^llama_context:\s+CPU\s+output buffer size =\s+([\d.]+) MiB'),
                metal_model_mapped_mib=number(r'^load_tensors:\s+MTL0_Mapped model buffer size =\s+([\d.]+) MiB'),
                cpu_model_mapped_mib=number(r'^load_tensors:\s+CPU_Mapped model buffer size =\s+([\d.]+) MiB'))


def historical_profiles(binary, args):
    profiles={}
    for slots in (1,2):
        local,child=socket.socketpair()
        with local,child:
            cmd=[str(binary),'--model',str(args.model),'--backend',str(args.backend),'--gpu-layers','99',
                 '--threads','4','--review-sse','adaptive','--review-resident']
            if slots==2:
                cmd+=['--review-slot-fd',str(child.fileno())]
            local.shutdown(socket.SHUT_WR)
            result=subprocess.run(cmd,pass_fds=(child.fileno(),),input='',capture_output=True,text=True,timeout=60,check=True)
            profiles[str(slots)]=buffer_profile(result.stderr)
    return profiles
