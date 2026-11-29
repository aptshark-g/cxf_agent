"""E112 end-to-end p95 and disjoint costs of the long restart p95 sample."""
import json
from reportlab.graphics.shapes import Drawing,Rect
from reportlab.lib.colors import HexColor
from gateway_tail_report import summarize
from render_benchmark_figures import ROOT,label,save


def main():
    data=json.loads((ROOT/'docs/evidence/gateway-review-tail-20261129.json').read_bytes())
    stats=summarize(data)
    fig=Drawing(900,585)
    fig.add(Rect(0,0,900,585,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(fig,24,550,'Mac reviewer lifetime and the first-token tail',24,bold=True)
    label(fig,24,522,'Offline E111 replay / Mac Metal / measured with the host monotonic clock',14)
    label(fig,24,481,'Launch to CLI exit, p95 (ms)',17,bold=True)
    for x,name,color in [(340,'Restart','#5e7085'),(465,'Resident','#147557')]:
        fig.add(Rect(x,480,14,9,strokeColor=None,fillColor=HexColor(color)))
        label(fig,x+19,478,name,12)
    top=max(t[m]['task_ms'] for t in stats['tasks'] for m in ('restart','resident'))
    for i,t in enumerate(stats['tasks']):
        y=444-i*52
        label(fig,24,y-5,f"{t['tokens']} tokens",13)
        for j,(m,color) in enumerate([('restart','#5e7085'),('resident','#147557')]):
            v=t[m]['task_ms']
            width=580*v/top
            fig.add(Rect(134,y-j*17,width,10,strokeColor=None,fillColor=HexColor(color)))
            label(fig,142+width,y-j*17,f'{v:.0f}',11)
    row=next(p for p in stats['profiles'] if p['which']=='trace_p95' and p['mode']=='restart')
    parts=row['parts_ms']
    label(fig,24,270,f"954 tokens: what filled the {row['total']:.1f} ms tail?",17,bold=True)
    values=[('Remaining prompt: decode call',parts['suffix_decode']),('Explicit device synchronization',parts['explicit_sync']),
            ('First token: logits and selection',parts['first_select']),
            ('Delivery and owner wait',sum(parts[k] for k in ('gateway_bridge','native_input','owner_wait'))),
            ('Other prompt and output work',sum(parts[k] for k in ('prompt_other','first_other','output')))]
    for i,(name,v) in enumerate(values):
        y=234-i*34
        label(fig,24,y,name,13)
        fig.add(Rect(252,y,440*v/row['total'],11,strokeColor=None,fillColor=HexColor('#42758b')))
        label(fig,710,y,f"{v:.2f} ms   ({100*v/row['total']:.1f}%)",12)
    label(fig,24,38,'Top: probes off, 19 pairs per length. Bottom: one profiled restart sample at p95 (same clock, disjoint intervals).',12)
    save(fig,'gateway-review-tail')


if __name__=='__main__': main()
