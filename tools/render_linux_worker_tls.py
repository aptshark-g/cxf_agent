#!/usr/bin/env python3
"""Render the archived E72 transport timings as SVG and PNG."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile

from reportlab import Version
from reportlab.graphics import renderPDF, renderSVG
from reportlab.graphics.shapes import Drawing, Line, Rect
from reportlab.lib.colors import HexColor

from render_benchmark_figures import label, MUTED

ROOT = Path(__file__).resolve().parents[1]


def main():
    source = ROOT / "docs/evidence/linux-worker-tls-20261124.json"
    evidence = json.loads(source.read_text())
    drawing = Drawing(900, 455)
    drawing.add(Rect(0, 0, 900, 455, fillColor=HexColor("#ffffff"), strokeColor=None))
    label(drawing, 44, 409, "TLS connection reuse lowers worker latency", 26, bold=True)
    label(drawing, 44, 381, "E72  |  Debian arm64 loopback  |  Serial reads with durable receipts", 14, MUTED)

    left, right, bottom, top = 102, 840, 106, 331
    maximum = 8
    label(drawing, 56, top + 16, "ms", 13, MUTED)
    for tick in range(0, maximum + 1, 2):
        y = bottom + (top - bottom) * tick / maximum
        drawing.add(Line(left, y, right, y, strokeColor=HexColor("#d5e0ea")))
        label(drawing, left - 12, y - 4, str(tick), 13, MUTED, "end")
    colors = {"fresh": HexColor("#365f88"), "reuse": HexColor("#087d76")}
    for center, metric in ((302, "p50"), (636, "p95")):
        for x, mode in ((center - 88, "fresh"), (center + 8, "reuse")):
            value = evidence["summary"][mode][metric + "_ns"] / 1e6
            height = (top - bottom) * value / maximum
            drawing.add(Rect(x, bottom, 80, height, fillColor=colors[mode], strokeColor=None))
            label(drawing, x + 40, bottom + height + 8, f"{value:.2f}", 15, colors[mode], "middle", True)
        label(drawing, center, bottom - 24, metric, 15, MUTED, "middle")
    for x, mode, name in ((205, "fresh", "Fresh connection"), (520, "reuse", "Reused connection")):
        drawing.add(Rect(x, 46, 12, 12, fillColor=colors[mode], strokeColor=None))
        label(drawing, x + 22, 46, name + " (" + str(evidence["summary"][mode]["handshakes"]) + " handshakes)", 14, MUTED)
    label(drawing, 44, 18, "400 measured operations per mode. Timing covers the request through its receipt.", 12, MUTED)

    stem = ROOT / "docs/benchmarks/figures/linux-worker-tls"
    svg, png = stem.with_suffix(".svg"), stem.with_suffix(".png")
    renderSVG.drawToFile(drawing, str(svg))
    with tempfile.TemporaryDirectory(prefix="cxf-worker-chart-") as folder:
        pdf = Path(folder) / "figure.pdf"
        renderPDF.drawToFile(drawing, str(pdf))
        subprocess.run(["sips", "-s", "format", "png", pdf, "--out", png],
                       check=True, capture_output=True)
    provenance = {
        "renderer": f"ReportLab {Version}",
        "renderer_source_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "evidence_sha256": sha256(source.read_bytes()).hexdigest(),
        "figures": {p.name: sha256(p.read_bytes()).hexdigest() for p in (svg, png)},
    }
    stem.with_name(stem.name + "-provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")


if __name__ == "__main__":
    main()
