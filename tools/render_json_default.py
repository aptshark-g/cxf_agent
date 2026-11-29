#!/usr/bin/env python3
"""E67-only chart. Preserve all previous evidence and figures."""
import hashlib,json,subprocess,tempfile
from pathlib import Path
import reportlab
from reportlab.graphics import renderPDF,renderSVG
from reportlab.graphics.shapes import Drawing,Rect,Line,String,Circle
from reportlab.lib.colors import HexColor
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'docs/benchmarks/figures'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def text(d,x,y,s,size=12,color='#334155',anchor='start'):
    d.add(String(x,y,s,fontName='Helvetica',fontSize=size,fillColor=HexColor(color),textAnchor=anchor))
def main():
    name='yyjson-default-20261113.json';e=json.loads((ROOT/'docs/evidence'/name).read_text());d=Drawing(1240,1240);d.add(Rect(0,0,1240,1240,fillColor=HexColor('#ffffff'),strokeColor=None))
    text(d,40,1198,'Default parser: complete validation with pure-C yyjson',26,'#0f172a')
    text(d,40,1168,'E67 | same pure-C core / O2 / Apple arm64 | default migration completed | no model or KV change',12)
    text(d,40,1122,'A. Correctness / atomic admission / recovery',18,'#0f172a')
    text(d,60,1090,'Independent oracle: old27/50 -> default50/50; normal and full ASan/UBSan builds.',14,'#0f766e')
    text(d,60,1061,'181 assertions/build; all22 allocation-failure points release DOM; unchanged output on failure.',13)
    text(d,60,1032,'40 actual CLI security cases/build, including11 same-REPL malformed-response -> good-task recoveries.',13)
    text(d,60,1003,'Full make test passes. Existing protected-file, egress and OS limits retained; no permissive fallback.',13)
    text(d,40,956,'B. Parse + complete canonical projection: wall microseconds',18,'#0f172a')
    text(d,40,929,'272 blocks;15 evaluation block means x200 operations/arm/shape; full validation differs from permissive old C',12)
    x=lambda v:242+v/28*730
    for tick in [0,5,10,15,20,25]:d.add(Line(x(tick),622,x(tick),898,strokeColor=HexColor('#e2e8f0')));text(d,x(tick),603,str(tick),11,anchor='middle')
    for i,case in enumerate(['text_ascii','one_call','eight_calls','metadata8k','metadata48k']):
        base=873-i*51;text(d,226,base-4,case,13,anchor='end')
        for j,(mode,color) in enumerate([('before','#64748b'),('current','#0f766e')]):
            v=next(r['wall_us'] for r in e['micro_summary'] if (r['case'],r['mode'])==(case,mode));y=base+8-j*17
            d.add(Line(x(v['min']),y,x(v['max']),y,strokeColor=HexColor(color),strokeWidth=2));d.add(Circle(x(v['median']),y,3,fillColor=HexColor(color),strokeColor=None));text(d,1000,y-4,f"{mode}: {v['median']:.3f}",12,color)
    text(d,40,560,'C. Costs retained: transient allocation and executable size',18,'#0f172a')
    for i,case in enumerate(['one_call','eight_calls','metadata48k']):
        v=next(r['peak_bytes'] for r in e['diagnostics'] if (r['case'],r['mode'])==(case,'current'));text(d,60,529-i*26,f'{case}: temporary requested peak {v:,} B; live after return0 B',13)
    a=e['binary_footprint']['before']['binary_bytes_debug_stripped'];b=e['binary_footprint']['current']['binary_bytes_debug_stripped']
    text(d,60,443,f'Debug-stripped agentctl file: {a:,} -> {b:,} B (+{b-a:,} B); no C++ runtime linked.',13)
    text(d,60,415,'Heap snapshots miss short DOM allocations; RSS, requested peak and file/virtual-segment sizes are distinct.',12,'#92400e')
    text(d,40,369,'D. Real CLI: paired current - before milliseconds (all negative pairs retained)',18,'#0f172a')
    for i,r in enumerate(e['cli_summary']):
        v=r['full_cli_ms_delta'];text(d,60,335-i*27,f"run{r['run']+1} /{r['case']}: {v['median']:+.3f} [{v['min']:+.3f}, {v['max']:+.3f}] ms; slower {r['slower']}/9",13)
    text(d,40,139,'132 tasks pass, byte-identical requests within each pair. Provider/tool spans overlap;9 evaluation pairs/cell.',12)
    text(d,40,110,'+101.195ms segment regression remains. Launch/tool/scheduler noise prevents a stable causal E2E speed claim.',12,'#92400e')
    text(d,40,81,'18 separate system-time CLI RSS tasks, normal/SAN gates and every warmup remain in evidence/CSV.',12)
    text(d,40,52,'No model-quality, Native inference, Windows/MSVC/WSL or streaming-SSE acceptance this round.',12)
    stem=OUT/'yyjson-default';renderSVG.drawToFile(d,str(stem.with_suffix('.svg')))
    with tempfile.TemporaryDirectory(prefix='cxf-yyjson-chart-') as td:
        pdf=Path(td)/'chart.pdf';renderPDF.drawToFile(d,str(pdf));subprocess.run(['/usr/bin/sips','-s','format','png',str(pdf),'--out',str(stem.with_suffix('.png'))],capture_output=True,check=True)
    (OUT/'yyjson-default-provenance.json').write_text(json.dumps(dict(renderer='ReportLab '+reportlab.Version,renderer_source_sha256=sha(Path(__file__)),evidence_sha256={name:sha(ROOT/'docs/evidence'/name)},figures={p.name:sha(p) for p in [stem.with_suffix('.svg'),stem.with_suffix('.png')]}),indent=2)+'\n')
    print('Rendered E67 yyjson-default.svg/png')
if __name__=='__main__':main()
