"""Draw the six paired E85 task outcomes, including unsuccessful attempts."""
import json
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT, label, save


def main():
    e = json.loads((ROOT/'docs/evidence/qwen-06b-agent-tools-20261126.json').read_text())
    d = Drawing(704, 334)
    d.add(Rect(0,0,704,334,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(d,20,302,'Qwen3 0.6B on Mac Metal',22,bold=True)
    label(d,20,278,'Completed tasks / two fixtures per column and case',13)
    columns = ['Q3_K_M','Q8_0','Q3_Q8_template']
    for i,title in enumerate(('Q3','Q8','Q3 + Q8 template')):
        label(d,336+i*129,243,title,12,bold=True,anchor='middle')
    labels = ['Arithmetic (same question)','Read, tool named','Read, tool unspecified',
              'List directory, then read','Follow a file reference','Read and create a file']
    for j,(case,name) in enumerate(zip(e['prompts'],labels)):
        y = 208-j*30
        label(d,20,y+4,name,13)
        for i,mode in enumerate(columns):
            group = [r for r in e['rows'] if r['case']==case and r['mode']==mode]
            passed = sum(r['passed'] for r in group)
            x = 282+i*129
            color = '#c5e5dc' if passed == 2 else '#f3e6de' if not passed else '#eee5bc'
            d.add(Rect(x,y,108,22,fillColor=HexColor(color),strokeColor=None))
            label(d,x+54,y+5,f'{passed} / {len(group)}',12,anchor='middle',bold=True)
    label(d,20,20,'Tool tasks require a real receipt and the expected answer. The create task also checks the resulting file.',11)
    save(d,'qwen-06b-agent-tools')


if __name__ == '__main__':
    main()
