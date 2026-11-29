import tempfile
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from archive_bonsai_agent_tasks import audit_turn
from bench_bonsai_agent_tasks import grade, run_case, spec
from file_gc import registered
from file_ownership import state_dir


class TaskGrading(unittest.TestCase):
    def test_output_folder_retained_when_inference_start_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root/"evidence"
            with patch.dict(os.environ, CXF_LAUNCH_STATE=str(root/"state")), \
                 patch("bench_bonsai_agent_tasks.Worker", side_effect=RuntimeError("fixture refused")):
                with self.assertRaisesRegex(RuntimeError, "fixture refused"):
                    run_case({}, "directory", 0, folder, False)
                rows = {r["path"]:r["status"] for r in registered(state_dir())["entries"]}
            self.assertEqual(rows.pop(str(folder)), "retained")
            self.assertEqual(list(rows.values()), ["absent"])

    def test_empty_final_is_distinct_from_a_status_line(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"trace"
            path.write_bytes(b"=== summary ===\nfinal 0 B, failed 1, ticks 1, calls 0\n")
            turn = dict(failed=1, calls=0, answer="[task] #1 ticks 1", receipts=[], events=[])
            self.assertEqual(audit_turn(path, turn)["answer"], "")
            with self.assertRaises(ValueError):
                audit_turn(path, dict(turn, answer="unobserved answer"))

    def test_recovery_can_complete_a_real_task(self):
        files, _, target, _ = spec("directory", 0)
        path = "inbox/north-582.txt"
        turn = dict(answer=target, failed=1, capped=0, events=[], receipts=[["fs.read",path,files[path]]])
        row = dict(turns=[turn], states=[files])
        self.assertTrue(all(grade("directory", 0, row).values()))
        turn["receipts"].clear()
        self.assertFalse(grade("directory", 0, row)["found_value"])

    def test_all_ledger_targets_follow_the_written_rules(self):
        for seed in range(3):
            files, _, expected, _ = spec("ledger", seed)
            settled = {}
            for data in files.values():
                for line in data.splitlines():
                    event, state, kind, value = line.split()
                    if state == "已结算":
                        delta = int(value) if kind == "到账" else -int(value)
                        self.assertEqual(settled.setdefault(event, delta), delta)
            self.assertEqual(str(sum(settled.values())), expected)


if __name__ == "__main__":
    unittest.main()
