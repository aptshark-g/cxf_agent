"""E102. Show which paired tasks changed when the available evidence changed."""
import json
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT, label, save


def main():
    data=json.loads((ROOT/'docs/evidence/shared-evidence-20261127.json').read_text())
    chart=Drawing(915,300)
    chart.add(Rect(0,0,915,300,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(chart,22,264,'DeepSeek Flash | Eight shared-evidence tasks',23,bold=True)
    label(chart,22,239,'Preassigned final speaker, strict JSON and exact answer, 512 output tokens available per policy and task.',13)
    keys=[c['case'] for c in data['fixtures']]
    names={'ledger':'Ledger','diagnosis':'Diag.'}
    for i,k in enumerate(keys):
        family,n=k.split('-')
        label(chart,258+74*i,201,names[family]+' '+n,12,anchor='middle')
    label(chart,863,201,'Score',12,anchor='middle')
    colors={'ok':'#09776f','wrong':'#943d2c','length':'#b07828'}
    for i,(arm,name) in enumerate((('solo','Solo / full evidence'),('shared','Pair / full evidence'),
                                   ('masked','Pair / masked then shared'),('reveal_only','Pair / reveal without peer note'))):
        y=172-i*34
        label(chart,22,y,name,13)
        for j,k in enumerate(keys):
            row=next(r for r in data['rows'] if (r['arm'],r['case'])==(arm,k))
            state='length' if row['chair_invalid'] else 'ok' if row['correct'] else 'wrong'
            chart.add(Rect(232+j*74,y-4,52,18,fillColor=HexColor(colors[state]),strokeColor=None))
            label(chart,258+j*74,y,{'ok':'PASS','wrong':'MISS','length':'LIMIT'}[state],9,color=HexColor('#ffffff'),anchor='middle',bold=True)
        label(chart,863,y,str(data['summary'][arm]['passed'])+'/8',14,anchor='middle',bold=True)
    label(chart,22,24,'LIMIT = reply reached its token cap. Reveal-only reuses the exact initial drafts of the masked pair.',12)
    save(chart,'shared-evidence')


if __name__=='__main__': main()
