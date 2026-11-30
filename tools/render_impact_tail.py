"""Show the paired components for every historical E123 slowdown."""
import json
from reportlab.graphics.shapes import Drawing, Line, Rect
from reportlab.lib.colors import HexColor
from impact_tail_report import per_sample
from render_benchmark_figures import ROOT, label, save


def main():
    data=json.loads((ROOT/'docs/evidence/impact-tail-20261130.json').read_bytes())
    slow=[r for r in per_sample(data) if r['run']=='e123' and r['task_ms']>0]
    fig=Drawing(1000,440)
    fig.add(Rect(0,0,1000,440,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(fig,30,399,'Where the original eight slower tasks spent time',24,bold=True)
    label(fig,30,372,'E123 dual sessions, 147 Windows tokens / stream minus known, milliseconds',15)
    label(fig,30,327,'Task',14,bold=True)
    label(fig,160,327,'Before first token',14,bold=True)
    label(fig,455,327,'After first token',14,bold=True)
    label(fig,812,327,'Net change',14,bold=True)
    x0=430
    fig.add(Line(x0,57,x0,310,strokeColor=HexColor('#8b969c')))
    for i,r in enumerate(slow):
        y=290-31*i
        before=r['terminal_ms']+r['to_first_ms']
        after=r['after_first_ms']
        label(fig,30,y,r['sample_id']+(' *' if r['sample_id'].endswith('-11') else ''),14)
        for v,color in ((before,'#197e73'),(after,'#ba5e27')):
            left=min(x0,x0+v*.50)
            fig.add(Rect(left,y-2,abs(v)*.50,13,fillColor=HexColor(color),strokeColor=None))
            label(fig,left-5 if v<0 else x0+v*.50+5,y,f'{v:+.0f}',12,anchor='end' if v<0 else 'start')
        label(fig,812,y,f"{r['task_ms']:+.1f} ms",14)
    label(fig,30,30,'* 19th of 20 in both arms. Bars are paired wall-clock durations from the archived run.',13)
    save(fig,'impact-tail')


if __name__=='__main__':
    main()
