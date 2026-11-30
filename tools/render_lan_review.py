"""E107 paired p95s, using the same millisecond scale in both arms."""
import argparse
import json
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT, label, save


def main(live=False, gateway=False, repeat=False):
    live = live or repeat
    name = "bonsai-live-review" if live else "lan-review"
    if repeat:
        name = "bonsai-lan-repeat"
    if gateway:
        name = "agentctl-gateway-sse"
    evidence=json.loads((ROOT/f'docs/evidence/{name}-20261129.json').read_bytes())
    chart=Drawing(800,340)
    chart.add(Rect(0,0,800,340,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(chart,24,302,'Agentctl gateway streaming review' if gateway else 'Bonsai live generation and matched replay' if live else 'Two-host stable-prefix replay',23,bold=True)
    label(chart,24,276,('E78 replay, Mac Metal review. ' if gateway else 'Windows source, Mac CPU review. ') + 'Each bar is the p95 of 20 runs (milliseconds).',13)
    metrics=[('first_ms','Launch to first token' if gateway else 'Request to first token'),('after_end_ms','Body end to first token'),('task_ms','Launch to CLI exit' if gateway else 'Request to final token / done')]
    series=[]
    for key,title in metrics:
        values=[sorted(r[key] for r in evidence['rows'] if not r['warmup'] and r['mode']==mode)[18]
                for mode in ('wait-all','adaptive' if gateway else 'stable')]
        series.append((title,values))
    maximum=max(max(v) for _,v in series)
    for index,(title,values) in enumerate(series):
        y=241-index*75
        label(chart,24,y,title,14,bold=True)
        for i,(arm,value) in enumerate(zip(('Recorded / wait-all','Live / stable prefix') if live else ('Wait for complete body','Stable-prefix prefill'),values)):
            at=y-21-i*20
            label(chart,25,at,arm,12)
            chart.add(Rect(190,at-1,value/maximum*490,10,strokeColor=None,fillColor=HexColor(('#637489','#147557')[i])))
            label(chart,694,at,f'{value:.1f}',12)
    label(chart,24,15,'Same E78 output, cadence and token IDs. Fresh CLI and reviewer per request.' if gateway else 'Same replay cadence and token IDs. Warm connections and a ready native engine.',12)
    save(chart,name)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--live',action='store_true')
    ap.add_argument('--gateway',action='store_true')
    ap.add_argument('--repeat',action='store_true',help='Render E117 LAN rerun')
    args=ap.parse_args()
    main(args.live,args.gateway,args.repeat)
