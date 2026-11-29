#!/usr/bin/env python3
"""Detect handbook drift and keep read-time reminders nonblocking/read-only."""
from datetime import date
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from check_tool_manual import check_manual
from check_docs_maintenance import reminder, inspect


class ToolDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manual = (ROOT / 'docs/tools-manual.md').read_text()
        cls.catalog = json.loads((ROOT / 'docs/tools-catalog.json').read_text())
        cls.state = json.loads((ROOT / 'docs/maintenance-state.json').read_text())

    def test_current_manual(self):
        self.assertEqual(check_manual(self.manual, self.catalog), 13)

    def test_missing_tool_row(self):
        broken = '\n'.join(s for s in self.manual.splitlines() if not s.startswith('| `fs.read`'))
        with self.assertRaises(ValueError):
            check_manual(broken, self.catalog)

    def test_wrong_mapping(self):
        with self.assertRaises(ValueError):
            check_manual(self.manual.replace('| `fs_read` |', '| `fs_readd` |', 1), self.catalog)

    def test_missing_error_handling(self):
        with self.assertRaises(ValueError):
            check_manual(self.manual.replace('**错误处理**', '**省略**', 1), self.catalog)

    def test_node_example_missing(self):
        broken = '\n'.join(s for s in self.manual.splitlines() if not s.startswith('| `fs_list`'))
        with self.assertRaisesRegex(ValueError, 'scoped /tools'):
            check_manual(broken, self.catalog)

    def test_node_handoff_requires_the_same_filename(self):
        with self.assertRaisesRegex(ValueError, 'same listed filename'):
            check_manual(self.manual.replace('"mac/report.md"', '"mac/other.md"'), self.catalog)

    def test_three_digit_experiment_in_chinese_prose(self):
        with self.assertRaisesRegex(ValueError, 'historical experiments'):
            check_manual(self.manual + '\n本次E109实验结果。', self.catalog)

    def test_wrong_argument_envelope(self):
        with self.assertRaises(ValueError):
            check_manual(self.manual.replace('"args":"."', '"path":"."', 1), self.catalog)

    def test_ten_days_is_not_overdue(self):
        state = dict(self.state, last_updated='2026-11-16', last_reviewed='2026-11-16')
        self.assertTrue(reminder(state, date(2026, 11, 26)).startswith('OK:'))

    def test_eleventh_day_reminds(self):
        state = dict(self.state, last_updated='2026-11-16', last_reviewed='2026-11-16')
        self.assertTrue(reminder(state, date(2026, 11, 27)).startswith('REMINDER:'))

    def test_future_date_reminds(self):
        self.assertIn('future', reminder(dict(self.state, last_reviewed='2026-11-28'), date(2026, 11, 27)))

    def test_reminder_does_not_write_or_fail(self):
        with tempfile.TemporaryDirectory(prefix='doc-reminder-') as folder:
            state = Path(folder) / 'state.json'
            state.write_text(json.dumps(dict(self.state, last_reviewed='2026-11-16')))
            before, mtime = state.read_bytes(), state.stat().st_mtime_ns
            result = subprocess.run([sys.executable, str(ROOT / 'tools/check_docs_maintenance.py'),
                '--state', str(state), '--today', '2026-11-27', '--reminder-only'], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
            self.assertIn('REMINDER:', result.stdout)
            self.assertEqual(state.read_bytes(), before)
            self.assertEqual(state.stat().st_mtime_ns, mtime)

    def test_current_document_structure(self):
        errors, _ = inspect(self.state)
        self.assertEqual(errors, [])

    def test_growth_and_duplicates_are_only_warnings(self):
        with tempfile.TemporaryDirectory(prefix='doc-growth-') as folder:
            root = Path(folder)
            paragraph = 'long documentation paragraph ' * 15
            for name in ('a.md', 'b.md'):
                (root / name).write_text((paragraph + '\n\n') * 20)
            state = dict(contract_owners={}, history_documents=[],
                         size_baseline={name: dict(lines=1, bytes=20) for name in ('a.md', 'b.md')})
            errors, warnings = inspect(state, root)
            self.assertEqual(errors, [])
            self.assertGreaterEqual(len(warnings), 3)

    def test_history_requires_explicit_banner(self):
        with tempfile.TemporaryDirectory(prefix='doc-history-') as folder:
            root = Path(folder)
            (root / 'old.md').write_text('A past decision that looks current.')
            errors, _ = inspect(dict(contract_owners={}, size_baseline={}, history_documents=['old.md']), root)
            self.assertEqual(len(errors), 1)

    def test_duplicate_contract_entry_rejected(self):
        with tempfile.TemporaryDirectory(prefix='doc-owner-') as folder:
            root = Path(folder)
            (root / 'docs/design').mkdir(parents=True)
            (root / 'owner.md').write_text('Current owner')
            (root / 'docs/design/README.md').write_text('| D-TOOLS | owner.md | current |\n' * 2)
            errors, _ = inspect(dict(contract_owners={'D-TOOLS': 'owner.md'},
                                    size_baseline={}, history_documents=[]), root)
            self.assertTrue(any('ambiguous' in error for error in errors))

    def test_owner_cannot_match_another_topic(self):
        with tempfile.TemporaryDirectory(prefix='doc-owner-topic-') as folder:
            root = Path(folder)
            (root / 'docs/design').mkdir(parents=True)
            (root / 'owner.md').write_text('Current owner')
            (root / 'docs/design/README.md').write_text('| D-TOOLS | other.md | current |\n| D-NAME | owner.md | current |\n')
            errors, _ = inspect(dict(contract_owners={'D-TOOLS': 'owner.md'},
                                    size_baseline={}, history_documents=[]), root)
            self.assertTrue(any('unregistered' in error for error in errors))


if __name__ == '__main__':
    unittest.main()
