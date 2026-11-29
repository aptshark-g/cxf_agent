"""Plot both arms at the median measured provider tokens of each E111 bin."""
import json
from math import ceil
from reportlab.graphics.shapes import Drawing, Rect, Line, Circle
from reportlab.lib.colors import HexColor
from gateway_length_report import summaries
from render_benchmark_figures import ROOT, label, save

NAME='gateway-live-lengths'
COLORS={'adaptive':HexColor('#15704e'),'wait-all':HexColor('#5c6c8c')}


def render():
    data=json.loads((ROOT/f'docs/evidence/{NAME}-20261129.json').read_bytes())
    groups=summaries(data)
    plot=Drawing(980,445)
    plot.add(Rect(0,0,980,445,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(plot,28,409,'How local review latency changes with cloud output length',23,bold=True)
    label(plot,28,383,'DeepSeek Flash over HTTPS / Mac Metal reviewer / paired p95 in milliseconds',14)
    for pos,(key,title) in enumerate((('adaptive','Live: stable-prefix prefill'),('wait-all','Replay: wait for full text'))):
        x=30+pos*235
        plot.add(Line(x,355,x+22,355,strokeWidth=3,strokeColor=COLORS[key]))
        label(plot,x+29,350,title,13)
    peak=max(g[m][k] for g in groups for m in COLORS for k in ('first_ms','task_ms'))
    step=max(250,ceil(peak/4/250)*250)
    scale=4*step
    xmax=max(g['tokens'] for g in groups)*1.09
    for idx,(metric,title) in enumerate((('first_ms','Launch to first local token'),('task_ms','Launch to CLI exit'))):
        left=63+idx*483
        bottom=101
        width,height=390,181
        label(plot,left-33,310,title,17,bold=True)
        for i in range(5):
            y=bottom+i*height/4
            plot.add(Line(left,y,left+width,y,strokeColor=HexColor('#dce2e8')))
            label(plot,left-8,y-4,str(i*step),11,anchor='end')
        for g in groups:
            x=left+width*g['tokens']/xmax
            label(plot,x,bottom-19,f"{g['tokens']:.0f}",12,anchor='middle')
        for mode,color in reversed(list(COLORS.items())):
            last=None
            for g in groups:
                x=left+width*g['tokens']/xmax
                y=bottom+height*g[mode][metric]/scale
                if last:
                    segment=Line(*last,x,y,strokeColor=color,strokeWidth=2.5)
                    if mode=='wait-all':
                        segment.strokeDashArray=[5,3]
                    plot.add(segment)
                plot.add(Circle(x,y,4,strokeColor=color,fillColor=color if mode=='adaptive' else HexColor('#ffffff')))
                last=(x,y)
        label(plot,left+width/2,58,'Actual Flash completion tokens (bin median)',12,anchor='middle')
    counts=' / '.join(str(g['n']) for g in groups)
    label(plot,28,20,f'Completed pairs by length: {counts}. Warmups excluded. Each replay includes the original first-frame wait.',12)
    save(plot,NAME)


if __name__=='__main__':
    render()
