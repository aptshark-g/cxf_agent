"""Render observed directory stages for the paired Mac tool experiments."""
import argparse
import json
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT, label, save


def render_prompt_pairs(data, figure, title):
    d = Drawing(740, 410)
    d.add(Rect(0, 0, 740, 410, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(d, 20, 374, title, 24, bold=True)
    label(d, 20, 351, 'Tasks out of two fixtures per row on Apple M5', 13)
    columns = [(315, 'Dispatched'), (423, 'Saw listing'), (535, 'Read full path'), (650, 'Strict pass')]
    for x, caption in columns:
        label(d, x, 322, caption, 13, anchor='middle', bold=True)
    for j, (case, caption) in enumerate([('list_read','Steps in user prompt'), ('goal_only','Goal only, with decoy')]):
        top = 297 - 140*j
        label(d, 20, top, caption, 14, bold=True)
        for i, mode in enumerate(data['models']):
            for k, arm in enumerate(data['system_prompts']):
                group = [r for r in data['rows'] if (r['case'],r['mode'],r['arm']) == (case,mode,arm)]
                y = top - 24 - (i*2+k)*25
                label(d, 30, y, mode, 12)
                label(d, 150, y, 'Original' if arm=='original' else 'Wait for receipt', 12)
                counts = [sum(r['tool_dispatched'] for r in group), sum(r['directory']['listed'] for r in group),
                          sum(r['directory']['selected_after_receipt'] for r in group), sum(r['passed'] for r in group)]
                for (x, _), n in zip(columns, counts):
                    d.add(Rect(x-45, y-5, 90, 21, strokeColor=None, fillColor=HexColor(('#eef0f2','#c6e3d9','#85c9ac')[n])))
                    label(d, x, y, f'{n} / {len(group)}', 12, anchor='middle')
    label(d, 20, 18, 'Strict pass requires a successful target read after the listing and an exact answer after the file receipt.', 11)
    save(d, figure)


def render_forms(data, figure, title):
    from build_benchmark_report import FORM_LABELS, prompt_form_groups
    d = Drawing(700, 440)
    d.add(Rect(0, 0, 700, 440, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(d,20,405,title,24,bold=True)
    label(d,20,380,'Tasks out of two fixtures per cell on Apple M5',13)
    for x, caption in ((410,'Steps in user prompt'),(585,'Goal only, with decoy')):
        label(d,x,345,caption,14,anchor='middle',bold=True)
        label(d,x-42,322,'Read path',12,anchor='middle')
        label(d,x+42,322,'Exact reply',12,anchor='middle')
    for i,(mode,arm,group) in enumerate(prompt_form_groups(data)):
        y = 292-i*28-(8 if mode!='xLAM 1B' else 0)
        if arm=='xlam_native' or (arm=='natural' and mode!='xLAM 1B'):
            label(d,20,y,mode,13,bold=True)
        label(d,145,y,FORM_LABELS[arm][0],12)
        for j,case in enumerate(('list_read','goal_only')):
            rows = [r for r in group if r['case']==case]
            for k,key in enumerate(('full_path_read','exact_answer')):
                x = 368+j*175+k*84
                n = sum(r[key] for r in rows)
                d.add(Rect(x-35,y-4,70,20,fillColor=HexColor(('#eef0f2','#c6e3d9','#85c9ac')[n]),strokeColor=None))
                label(d,x,y,f'{n} / 2',12,anchor='middle')
    label(d,20,19,'Read path requires host success. Exact reply counts the final value independently of the tool sequence.',11)
    save(d,figure)


def render_pi(data, figure, title):
    from build_benchmark_report import pi_baseline_groups
    forms = json.loads((ROOT/'docs/evidence/directory-prompt-forms-20261126.json').read_text())
    groups = pi_baseline_groups(data, forms)
    d = Drawing(640,255)
    d.add(Rect(0,0,640,255,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(d,20,222,title,22,bold=True)
    label(d,20,200,'Tasks reaching each stage, out of four per host',13)
    label(d,215,170,'0',12)
    label(d,462,170,'4',12)
    for i,(host,color) in enumerate((('Pi','#126580'),('cxf','#C26827'))):
        d.add(Rect(500,146-i*26,12,12,fillColor=HexColor(color),strokeColor=None))
        label(d,520,147-i*26,host,12)
    for j,(metric,name) in enumerate((('list_dispatched','Listed target directory'),('full_path_read','Read target file'),
                                      ('contains_value','Value in final reply'),('exact_answer','Only the value'))):
        y = 142-j*33
        label(d,20,y,name,13)
        for i,(_,rows) in enumerate(groups):
            count = sum(r[metric] for r in rows)
            base = y+5-i*11
            d.add(Rect(219,base,248,7,fillColor=HexColor('#E8ECEE'),strokeColor=None))
            if count:
                d.add(Rect(219,base,62*count,7,fillColor=HexColor(('#126580','#C26827')[i]),strokeColor=None))
            label(d,480,base-1,str(count),10,anchor='middle')
    label(d,20,15,'Pi 0.85.1 default tools (E91) and cxf native-instructions controls (E90) on Apple M5.',11)
    save(d,figure)


def render_peg(data, figure, title):
    d = Drawing(700,275)
    d.add(Rect(0,0,700,275,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(d,20,241,title,23,bold=True)
    label(d,20,216,'Generated text at parser failure on Apple M5; two fixtures per user prompt',13)
    for x,caption in ((20,'Failed turn'),(178,'Raw model output'),(479,'Stream'),(591,'Non-stream')):
        label(d,x,178,caption,14,bold=True)
    for i,(case,name) in enumerate((('list_read','Steps'),('goal_only','Goal only'))):
        rows = [r for r in data['rows'] if r['case']==case]
        first = rows[0]
        assert len(rows)==2 and all(r['raw_completion']==first['raw_completion'] for r in rows)
        y = 139-i*55
        label(d,20,y,f"{name}, turn {first['turn']}",13)
        label(d,178,y,first['raw_completion'],13)
        stream,sync = first['arms']['stream'],first['arms']['nonstream']
        label(d,479,y,f"SSE {stream['error']['code']}",13)
        label(d,591,y,f"HTTP {sync['http']}",13)
        d.add(Rect(20,y-14,660,1,fillColor=HexColor('#dde3e6'),strokeColor=None))
    label(d,20,29,'SSE returned HTTP 200 before the error event. Both chat modes match the independent raw completion.',12)
    save(d,figure)


def render_path_hint(data, figure, title, candidate):
    from build_benchmark_report import PATH_HINT_STAGES, SELECTION_STAGES
    choosing = data['experiment']=='E95'
    control = ('real_tool_example','E94 example') if choosing else ('xlam_native','Native')
    stages = SELECTION_STAGES if choosing else PATH_HINT_STAGES
    d = Drawing(710,300)
    d.add(Rect(0,0,710,300,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(d,20,265,title,23,bold=True)
    label(d,20,241,'Two fixtures per row, with the same xLAM and host tools on Mac',13)
    columns = [(355,'Selected file' if choosing else 'Waited to read'),(450,'Read full path'),(545,'Value in reply'),(640,'Only value')]
    for x,header in columns:
        label(d,x,207,header,12,anchor='middle',bold=True)
    for j,(case,case_name) in enumerate((('list_read','Steps in prompt'),('goal_only','Goal only'))):
        top = 178-j*77
        label(d,20,top,case_name,13,bold=True)
        for i,(arm,arm_name) in enumerate((control,candidate)):
            y = top-i*26
            label(d,144,y,arm_name,12)
            group = [r for r in data['rows'] if r['arm']==arm and r['case']==case]
            assert len(group)==2
            for (x,_),key in zip(columns,stages):
                n = sum(r[key] for r in group)
                d.add(Rect(x-37,y-4,74,20,fillColor=HexColor(('#eef0f2','#c6e3d9','#85c9ac')[n]),strokeColor=None))
                label(d,x,y,f'{n} / 2',12,anchor='middle')
    note = ('Only the goal-only tasks contain a decoy. Selection scores the first read after a listing.'
            if choosing else 'A search result can supply the value even when no target file read succeeds.')
    label(d,20,22,note,12)
    save(d,figure)


def render_teacher_skill(data, figure, title):
    from build_benchmark_report import SKILL_STAGES
    d = Drawing(740, 390)
    d.add(Rect(0, 0, 740, 390, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(d, 18, 357, title, 23, bold=True)
    label(d, 18, 332, 'xLAM 1B on Mac. Each row is one run with all 11 tools available.', 13)
    columns = list(zip((289, 390, 490, 590, 686), ('Read source', 'Exact file', 'Read back', 'Exact reply', 'Full pass')))
    label(d, 18, 300, 'Source file', 13, bold=True)
    label(d, 140, 300, 'Condition', 13, bold=True)
    for x, heading in columns:
        label(d, x, 300, heading, 13, anchor='middle', bold=True)
    for index, fixture in enumerate(sorted({r['fixture'] for r in data['rows']})):
        pair = {r['arm']: r for r in data['rows'] if r['fixture'] == fixture}
        y = 271 - index * 60
        label(d, 18, y, pair['skill']['source'], 13)
        for offset, (arm, caption) in enumerate((('no_skill', 'No skill'), ('skill', 'With skill'))):
            row_y = y - offset * 23
            label(d, 140, row_y, caption, 12)
            for (x, _), stage in zip(columns, SKILL_STAGES):
                hit = pair[arm][stage]
                d.add(Rect(x-39, row_y-4, 78, 18, fillColor=HexColor('#88c9af' if hit else '#eef1f4'), strokeColor=None))
                label(d, x, row_y, 'Yes' if hit else '–', 11, anchor='middle')
    label(d, 18, 22, 'Read back requires a separate read of the destination after the write receipt.', 12)
    save(d, figure)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--experiment', choices=('E86','E87','E88','E89','E90','E91','E92','E93','E94','E95','E96','E97'), default='E86')
    experiment = ap.parse_args().experiment
    strict = experiment != 'E86'
    stem, figure, title = {
        'E86': ('qwen-tool-agent-tasks','qwen-tool-discovery','From directory listing to a verified answer'),
        'E87': ('qwen-original-tool','qwen-original-discovery','Qwen3 1.7B and the directory receipt'),
        'E90': ('directory-prompt-forms','directory-prompt-forms','Directory reads by prompt form'),
        'E91': ('pi-xlam-directory','pi-xlam-directory','Pi and cxf with the same xLAM 1B'),
        'E92': ('pi-peg-replay','pi-peg-replay','xLAM output across both delivery modes'),
        'E94': ('xlam-tool-example','xlam-tool-example','Replacing the xLAM placeholder with real calls'),
        'E95': ('xlam-file-selection','xlam-file-selection','How xLAM selects a file from a listing'),
        'E96': ('xlam-full-agent','xlam-full-agent','Where each named tool task stopped'),
        'E97': ('xlam-teacher-skill','xlam-teacher-skill','Transferring a verified file workflow to xLAM'),
        'E93': ('xlam-path-hint','xlam-path-hint','Adding one sentence on file paths'),
        'E89': ('directory-system-prompts','directory-system-prompts','System prompts and directory reads'),
        'E88': ('xlam-server-tool','xlam-server-discovery','xLAM and Qwen Tool on directory reads'),
    }[experiment]
    evidence = json.loads((ROOT / f'docs/evidence/{stem}-20261126.json').read_text())
    if experiment == 'E97':
        render_teacher_skill(evidence, figure, title)
        return
    if experiment=='E96':
        from build_benchmark_report import probe_stages
        d=Drawing(790,452)
        d.add(Rect(0,0,790,452,fillColor=HexColor('#ffffff'),strokeColor=None))
        label(d,18,424,title,23,bold=True)
        label(d,18,401,'Mac xLAM 1B, one run per tool and prompt. A filled cell means the stage passed.',13)
        for start,caption in [(185,'cxf deployment prompt'),(492,'cxf + E95 tool example')]:
            label(d,start,365,caption,16,bold=True)
            for i,key in enumerate(('Named','Sent','Effect','Exact')):
                label(d,start+26+i*69,343,key,12,anchor='middle')
        names=sorted(set().union(*evidence['profiles'].values()))
        for index,name in enumerate(names):
            y=318-index*22
            label(d,18,y,name,13)
            for start,arm in ((185,'cxf'),(492,'both')):
                row,=[r for r in evidence['rows'] if (r['arm'],r['case'])==(arm,name)]
                for i,hit in enumerate(probe_stages(row)):
                    x=start+i*69
                    d.add(Rect(x,y-4,52,16,fillColor=HexColor('#48967b' if hit else '#e9eef1'),strokeColor=None))
                    label(d,x+26,y,'Yes' if hit else '–',10,anchor='middle',color=HexColor('#11352b' if hit else '#53636f'))
        label(d,18,18,'Sent = dispatched by host. Effect = verified receipt and state. Exact = full task including final text.',12)
        save(d,figure)
        return
    if experiment in ('E93','E94','E95'):
        candidate = {'E93': ('path_hint','Native + path sentence'), 'E94': ('real_tool_example','Real tool example'),
                     'E95': ('extension_example','Extension example')}[experiment]
        render_path_hint(evidence, figure, title, candidate)
        return
    if experiment == 'E92':
        render_peg(evidence, figure, title)
        return
    if experiment == 'E91':
        render_pi(evidence, figure, title)
        return
    if experiment == 'E90':
        render_forms(evidence, figure, title)
        return
    if experiment == 'E89':
        render_prompt_pairs(evidence, figure, title)
        return
    height = 404 if experiment == 'E87' else 340
    d = Drawing(660, height)
    d.add(Rect(0, 0, 660, height, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(d, 20, height-35, title, 23, bold=True)
    label(d, 20, height-60, 'Tasks reaching each stage out of two fixtures on Mac Metal', 13)
    xs = [290, 427, 564]
    stages = [('listed_target', 'Listed filename'), ('read_target', 'Read target'), ('exact_answer', 'Exact answer')]
    if strict:
        stages = [('listed', 'Saw listing'), ('selected_after_receipt', 'Read after listing'), ('waited_and_answered', 'Waited and answered')]
    for x, (_, title) in zip(xs, stages):
        label(d, x, height-94, title, 13, anchor='middle', bold=True)
    for case_index, (case, name) in enumerate([('list_read', 'Steps in prompt'), ('goal_only', 'Goal only, with decoy')]):
        y = height - 123 - case_index * (135 if experiment == 'E87' else 103)
        label(d, 20, y, name, 14, bold=True)
        for i, mode in enumerate(evidence['models']):
            rows = [r for r in evidence['rows'] if r['case'] == case and r['mode'] == mode]
            yrow = y - 28 - i * 28
            label(d, 30, yrow + 2, mode if strict else mode + ' Q3_K_M', 12)
            for x, (key, _) in zip(xs, stages):
                count = sum(r['directory' if strict else 'stages'][key] for r in rows)
                d.add(Rect(x - 55, yrow - 4, 110, 23, strokeColor=None,
                           fillColor=HexColor(('#e9edf0', '#d5e8df', '#a8d6bf')[count])))
                label(d, x, yrow + 2, f'{count} / {len(rows)}', 12, anchor='middle')
    label(d, 20, 18, 'Listing and reading require host receipts. The goal-only prompt gives no tool names or steps.', 11)
    save(d, figure)


if __name__ == '__main__':
    main()
