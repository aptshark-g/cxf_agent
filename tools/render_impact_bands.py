"""Plot the E123 marginal effect of enabling Windows text during Mac prefill."""
import json
from reportlab.graphics.shapes import Drawing, Line, Rect
from reportlab.lib.colors import HexColor
from impact_band_report import aggregate
from render_benchmark_figures import ROOT, label, save


def main():
    data = json.loads((ROOT/'docs/evidence/impact-bands-20261130.json').read_bytes())
    groups = aggregate(data)
    series = [g for g in groups if g['mode']=='stream']
    fig = Drawing(990,408)
    fig.add(Rect(0,0,990,408,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(fig,26,366,'What does streaming the Windows explanation add?',23,bold=True)
    label(fig,26,338,'Known evidence prefill vs. known evidence + Windows text / 20 matched tasks per row',14)
    label(fig,26,299,'Sessions / Windows tokens',13,bold=True)
    columns = [(265,'incremental_ms','Paired time saved (ms)'),(620,'new_kv','New Mac tokens before EOF')]
    for x,field,title in columns:
        label(fig,x,299,title,14,bold=True)
        low = min(0,min(g[field] for g in series))
        high = max(0,max(g[field] for g in series))
        scale = 177/(high-low or 1)
        baseline = x+24-low*scale
        fig.add(Line(baseline,62,baseline,277,strokeColor=HexColor('#abb5bd')))
        for i,g in enumerate(series):
            y = 258-i*35
            if field=='incremental_ms':
                length = str(g['windows_min']) if g['windows_min']==g['windows_max'] else f"{g['windows_min']}-{g['windows_max']}"
                label(fig,26,y,f"{g['width']} / {length}",13)
            value = g[field]
            size = scale*abs(value)
            left = baseline if value>=0 else baseline-size
            fig.add(Rect(left,y-2,size,14,fillColor=HexColor('#137e70' if value>=0 else '#b94936'),strokeColor=None))
            label(fig,baseline+size+5 if value>=0 else left-5,y,f'{value:.0f}',13,anchor='start' if value>=0 else 'end')
    label(fig,26,25,'Both panels show medians. A positive time saving means an earlier completed Mac summary.',12)
    save(fig,'impact-bands')


if __name__=='__main__':
    main()
