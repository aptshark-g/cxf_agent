"""Render E84 logical tensor storage, with tied input/output addresses counted once."""
import json
from reportlab.graphics.shapes import Drawing, Line, Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT, label, save


def main():
    rows = json.loads((ROOT/'docs/evidence/mac-weight-backing-20261126.json').read_text())['rows']
    d = Drawing(760, 267)
    d.add(Rect(0, 0, 760, 267, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(d, 24, 231, 'Live weight tensor storage on Mac Metal', 23, bold=True)
    label(d, 24, 205, 'Qwen3 0.6B Q8_0   /   Apple M5   /   after 8 generated tokens', 13)
    scale = 0.62
    for i, mode in enumerate(('auto', 'mmap', 'none')):
        points = {(r['payload_bytes'],r['extra_tied_address_bytes']) for r in rows if r['mode'] == mode}
        assert len(points) == 1
        payload, extra = (x / 2**20 for x in points.pop())
        y = 155 - 40*i
        label(d, 24, y+2, mode, 15, bold=True)
        d.add(Rect(100,y,payload*scale,18,fillColor=HexColor('#196c76'),strokeColor=None))
        if extra:
            d.add(Rect(100+payload*scale,y,extra*scale,18,fillColor=HexColor('#a75126'),strokeColor=None))
        label(d, 108+(payload+extra)*scale, y+3, f'{payload:.2f} + {extra:.2f} MiB', 13)
    d.add(Line(100,69,100,178,strokeColor=HexColor('#879098')))
    for x, color, name in ((24,'#196c76','Distinct GGUF tensor payload'),(320,'#a75126','Extra storage of tied input/output weights')):
        d.add(Rect(x,40,12,12,fillColor=HexColor(color),strokeColor=None))
        label(d,x+19,41,name,12)
    label(d,24,15,'Three runs per mode. Counts tensor data ranges only. KV, scratch and OS accounting are separate.',11)
    save(d, 'mac-weight-backing')


if __name__ == '__main__':
    main()
