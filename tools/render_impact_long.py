"""Draw the measured four arms for the full-log and verified-excerpt conditions."""
import json
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor
from impact_long_report import summarize
from render_benchmark_figures import ROOT,label,save


def main():
    groups=summarize(json.loads((ROOT/'docs/evidence/impact-long-20261129.json').read_bytes()))
    fig=Drawing(1020,616)
    fig.add(Rect(0,0,1020,616,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(fig,24,578,'Local diagnosis while 576 boundary checks run',22,bold=True)
    label(fig,24,552,'Same two tool logs and archived Flash planning delays; 20 timed replays per row.',14)
    fields=[('early','KV ready before receipt¹'),('task_ms','Whole-task p95 (s)'),('correct_min','Correct diagnoses/min')]
    for j,(key,title) in enumerate(fields):
        x=210+265*j
        label(fig,x,505,title,15,bold=True)
        peak=max(g[key] for g in groups) or 1
        for i,g in enumerate(groups):
            y=470-i*32-10*(i//4)
            if j==0:
                name={'whole':'Full log','excerpt':'With failure rows','question':'Question + patch'}[g['condition']]
                label(fig,24,y,f"{name} / {g['width']} / {g['policy']}",12)
            value=g[key]
            width=143*value/peak
            color=HexColor('#147767' if g['policy']=='adaptive' else '#576d85')
            if width:
                fig.add(Rect(x,y-2,width,12,strokeColor=None,fillColor=color))
            text=f'{value/1000:.3f}' if key=='task_ms' else (f'{value:g}' if key=='early' else f'{value:.1f}')
            label(fig,x+width+7,y,text,12)
    label(fig,24,29,'¹ Median prefill tokens confirmed before the final host receipt. Row labels show condition / concurrent sessions / policy.',12)
    save(fig,'impact-long')


if __name__=='__main__':
    main()
