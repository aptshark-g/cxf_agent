"""Plot the correct-task rate and paired end-to-end latency of the E119 replays."""
import json
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor
from impact_review_report import summarize
from render_benchmark_figures import ROOT, label, save


def main():
    data=json.loads((ROOT/'docs/evidence/impact-review-20261129.json').read_bytes())
    groups=summarize(data)
    fig=Drawing(880,345)
    fig.add(Rect(0,0,880,345,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(fig,24,306,'Cloud plans and local test reviews',24,bold=True)
    label(fig,24,278,'20 timed replays per arm / 2 unique changes / same local model and shared KV budget',14)
    for x,key,title in [(155,'within_min','Correct tasks/min within 5 s'),(555,'task_ms','Whole-task p95 (ms)')]:
        label(fig,x,231,title,16,bold=True)
        maximum=max(g[key] for g in groups)
        for i,g in enumerate(groups):
            y=191-i*41
            if x==155:
                label(fig,24,y,f"{g['width']} x {g['policy']}",14)
            w=221*g[key]/maximum
            color=HexColor('#15796c' if g['policy']=='adaptive' else '#586c86')
            fig.add(Rect(x,y-3,w,19,fillColor=color,strokeColor=None))
            label(fig,x+w+9,y,f"{g[key]:.1f}",13)
    label(fig,24,18,'Model verdict accuracy and timing use the same denominator. Planner and log timings are replayed.',12)
    save(fig,'impact-review')


if __name__=='__main__':
    main()
