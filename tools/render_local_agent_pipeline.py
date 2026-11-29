#!/usr/bin/env python3
"""Render the live E80 policies in both local transport arms."""
import json

import reportlab
from render_benchmark_figures import ROOT, OUT, MUTED, canvas, label, legend, panel, save, sha

STEM = 'local-agent-pipeline'


def main():
    path = ROOT / f'docs/evidence/{STEM}-20261125.json'
    data = json.loads(path.read_text())
    rows = {(r['profile'], r['transport'], r['policy']): r for r in data['summary']}
    order = [(length, wire) for length in ('live-short', 'live-long') for wire in ('pipe', 'mtls')]
    categories = ['Pipe / 128', 'mTLS / 128', 'Pipe / 512', 'mTLS / 512']
    chart = canvas('Two local models overlap generation and prefill',
                   'E80 | Same Mac, A on Metal and B on CPU | 12 trials per policy and path',
                   height=660, date=data['measured_on'])
    legend(chart, 526, ['Wait for full draft', 'Fixed prefill', 'Adaptive prefill'])
    for x, field, title, unit in ((85, 'handoff_p95_ns', 'A ends to B first token', 'p95, milliseconds'),
                                  (670, 'complete_p50_ns', 'A starts to B finishes', 'Median, milliseconds')):
        series = []
        for policy in ('wait-all', 'overlap', 'adaptive'):
            values = [rows[length, wire, policy][field] / 1e6 for length, wire in order]
            series.append([dict(median=value, min=value, max=value) for value in values])
        panel(chart, 144, title, categories, series, unit, height=267, width=475, x=x, digits=0)
    label(chart, 56, 78, 'Labels show source output tokens. Task p95 and all outliers are in the report table.',
          13, MUTED)
    save(chart, STEM)
    figures = OUT / 'figures'
    (figures / (STEM + '-provenance.json')).write_text(json.dumps({
        'renderer': f'ReportLab {reportlab.Version}',
        'renderer_source_sha256': sha(ROOT / 'tools/render_local_agent_pipeline.py'),
        'evidence_sha256': sha(path),
        'figures': {f'{STEM}.{ext}': sha(figures / f'{STEM}.{ext}') for ext in ('png', 'svg')},
    }, indent=2) + '\n')


if __name__ == '__main__':
    main()
