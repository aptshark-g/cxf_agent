"""Render E103 task-level affinity and independent-forecast coverage."""
import json
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT,label,save


def main():
    d=json.loads((ROOT/'docs/evidence/affinity-loop-20261127.json').read_text())
    chart=Drawing(975,360)
    chart.add(Rect(0,0,975,360,strokeColor=None,fillColor=HexColor('#ffffff')))
    label(chart,25,320,'Anonymous sessions | Forecasts before the reveal',22,bold=True)
    label(chart,25,292,'10 paired cases, DeepSeek Flash. Session attribution uses the designated speaker; forecasts pool both agents.',13)
    panes=[('Session attribution','Correct cases / 10','parent_correct',10),
           ('Held-out events forecast','Distinct case-events / 30','confirmed_facts',30)]
    for j,(title,units,metric,limit) in enumerate(panes):
        x=25+472*j
        label(chart,x,245,title,17,bold=True);label(chart,x,222,units,12)
        for i,(arm,stage,name) in enumerate((('shared','first','Shared / initial'),('shared','final','Shared / revised'),
                                             ('masked','first','Partial / initial'),('masked','final','Partial / revised'))):
            y=183-i*34
            v=d['summary'][arm][stage][metric]
            label(chart,x,y,name,13)
            chart.add(Rect(x+120,y-2,255,10,fillColor=HexColor('#edf1f2'),strokeColor=None))
            chart.add(Rect(x+120,y-2,255*v/limit,10,fillColor=HexColor('#166d73' if arm=='shared' else '#995629'),strokeColor=None))
            label(chart,x+386,y,str(v),13,bold=True)
    label(chart,25,25,'Two cases have identical observable inputs and different hidden origins. Event counts use the primary blind review.',12)
    save(chart,'affinity-loop')


if __name__=='__main__': main()
