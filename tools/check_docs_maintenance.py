#!/usr/bin/env python3
"""Read-only document reminders and structural checks; no scheduler or edits."""
import argparse
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / 'docs/maintenance-state.json'


def reminder(state, today):
    reviewed = date.fromisoformat(state['last_reviewed'])
    updated = date.fromisoformat(state['last_updated'])
    age = (today - reviewed).days
    dates = f'last_updated={updated}; last_reviewed={reviewed}; today={today}'
    if reviewed > today or updated > today:
        return 'REMINDER: recorded date is in the future; verify it. ' + dates
    if age > state['remind_after_days']:
        return f'REMINDER: tool/document review is {age} days old; review when convenient; not blocking. ' + dates
    return f'OK: review age={age} days; reminder after more than {state["remind_after_days"]} days. ' + dates


def inspect(state, root=ROOT):
    errors, warnings, texts = [], [], {}
    for path, digest in state.get('reviewed_sha256', {}).items():
        file = root / path
        if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != digest:
            warnings.append('content changed since the recorded review; check decisions and owner links: ' + path)
    registry_path = root / 'docs/design/README.md'
    registry = registry_path.read_text() if registry_path.exists() else ''
    entries = {}
    for identity, row in re.findall(r'^\| (D-[A-Z0-9-]+) \| (.*)$', registry, re.M):
        entries.setdefault(identity, []).append(row)
    for identity, path in state['contract_owners'].items():
        rows = entries.get(identity, [])
        if len(rows) != 1:
            errors.append('missing or ambiguous contract entry: ' + identity)
        elif not (root / path).is_file() or (path not in rows[0] and Path(path).name not in rows[0]):
            errors.append('missing or unregistered contract owner: ' + identity)
    for path, baseline in state['size_baseline'].items():
        file = root / path
        if not file.is_file():
            errors.append('missing current document: ' + path)
            continue
        text = file.read_text()
        texts[path] = text
        lines, size = len(text.splitlines()), len(text.encode())
        if lines > max(baseline['lines'] * 1.25, baseline['lines'] + 40) or size > max(baseline['bytes'] * 1.25, baseline['bytes'] + 4000):
            warnings.append('document grew since reviewed baseline; inspect duplication/history: ' + path)
    paragraphs = {}
    for path, text in texts.items():
        for paragraph in re.split(r'\n\s*\n', text):
            normalized = re.sub(r'\s+', ' ', paragraph).strip()
            if len(normalized) >= 220 and not normalized.startswith(('|', '```', '<a ')):
                paragraphs.setdefault(normalized, set()).add(path)
    for paths in paragraphs.values():
        if len(paths) > 1:
            warnings.append('repeated long paragraph; prefer an owner link: ' + ', '.join(sorted(paths)))
    for path in state['history_documents']:
        file = root / path
        if not file.is_file() or '历史快照' not in file.read_text()[:500]:
            errors.append('missing explicit historical banner: ' + path)
    return errors, warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--today', type=date.fromisoformat)
    parser.add_argument('--state', type=Path, default=STATE)
    parser.add_argument('--reminder-only', action='store_true')
    args = parser.parse_args()
    state = json.loads(args.state.read_text())
    if state['schema_version'] != 1 or state['reminder_mode'] != 'on_read' or state['remind_after_days'] != 10:
        raise SystemExit('invalid maintenance reminder policy')
    today = args.today or datetime.now(ZoneInfo(state['timezone'])).date()
    print(reminder(state, today))
    if args.reminder_only:
        return
    errors, warnings = inspect(state)
    for message in warnings:
        print('REVIEW: ' + message)
    if errors:
        for message in errors:
            print('ERROR: ' + message)
        raise SystemExit(1)
    print('PASS: contract owners, current/history placement and growth inspection; semantic review remains manual')


if __name__ == '__main__':
    main()
