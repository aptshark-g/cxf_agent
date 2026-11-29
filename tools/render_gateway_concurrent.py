"""E114 throughput, task latency and native footprint."""
import argparse
import json
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor
from gateway_concurrent_report import summarize
from render_benchmark_figures import ROOT, label, save


def main(budget=False):
    folder=ROOT/'docs/evidence'
    stem='gateway-kv-budget' if budget else 'gateway-concurrent-review'
    data=json.loads((folder/(stem+'-20261129.json')).read_bytes())
    original=json.loads((folder/'gateway-live-lengths-20261129.json').read_bytes())
    rows=summarize(data,original,(('per-slot',2),('shared',2))) if budget else summarize(data,original)
    fig=Drawing(980,365)
    fig.add(Rect(0,0,980,365,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(fig,24,328,'One total KV budget for two Mac reviews' if budget else 'Two concurrent reviews on one Mac model',22,bold=True)
    label(fig,24,302,'Qwen3-0.6B / Metal / 20 completed CLI tasks per length and mode',13)
    modes=[('per-slot','#55677c'),('shared','#0c7660')] if budget else [('serial','#55677c'),('dual','#0c7660')]
    for i,(mode,color) in enumerate(modes):
        x=714+100*i
        fig.add(Rect(x,302,13,10,fillColor=HexColor(color),strokeColor=None))
        label(fig,x+17,302,mode.capitalize(),13)
    for j,(metric,title,digits) in enumerate([('rate','Throughput (tasks/s)',2),('p95','Task p95 (ms)',0),
                                               ('peak_mib','Peak footprint (MiB)',0)]):
        x=132+j*283
        label(fig,x,255,title,15,bold=True)
        top=max(r[name][metric] for r in rows for name,_ in modes)
        for i,r in enumerate(rows):
            y=208-i*65
            if not j:
                label(fig,24,y-8,f"{r['tokens']} tokens",13)
            for k,(name,color) in enumerate(modes):
                value=r[name][metric]
                width=185*value/top
                fig.add(Rect(x,y-18*k,width,11,fillColor=HexColor(color),strokeColor=None))
                label(fig,x+width+5,y-18*k,f'{value:.{digits}f}',11)
    label(fig,24,24,'Offline playback at recorded SSE timings. Footprint is the lifetime high-water mark of the native reviewer process.',12)
    save(fig,stem)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kv-budget',action='store_true')
    main(parser.parse_args().kv_budget)
