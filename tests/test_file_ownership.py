"""Exercise on-disk receipts through independent processes and the host's gc entry point."""
import json
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from file_ownership import Owner


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.scope = base / "build"
        self.scope.mkdir()
        self.state = base / "state"
        self.book = self.state / ".cxf-ownership"
        self.env = dict(os.environ, CXF_LAUNCH_STATE=str(self.state), PYTHONPATH=str(ROOT / "tools"))

    def gc(self, *args):
        mode = args or ("--root", str(self.scope))
        output = subprocess.check_output([str(ROOT / "cxf.sh"), "gc", "--dry-run", "--json", *mode],
                                         env=self.env, text=True)
        return json.loads(output)

    def rows(self):
        return {r["path"]: r for r in self.gc()["entries"]}

    def holder(self, *names):
        # Each child owns a separate kernel lease and exits only on signal or EOF.
        script = """from pathlib import Path
from file_ownership import Owner
import sys
with Owner('fixture') as owner:
    for name in sys.argv[1:]:
        path = Path(name)
        if not path.exists():
            path.mkdir()
            owner.record('temp',path)
            (path/'arbitrary-child').write_bytes(b'private bytes')
        else:
            owner.record('ref',path)
    print('ready',flush=True)
    sys.stdin.readline()
"""
        proc = subprocess.Popen([sys.executable, "-B", "-c", script, *map(str, names)],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=self.env)
        def stop():
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=10)
            proc.stdin.close()
            proc.stdout.close()
        self.addCleanup(stop)
        self.assertEqual(proc.stdout.readline(), "ready\n")
        return proc

    def test_crash_then_reconcile_from_a_fresh_process(self):
        cache = self.scope / "binary"
        cache.write_bytes(b"cached binary")
        with Owner("creator", self.book) as owner:
            owner.record("cache", cache)
        first = self.holder(cache)
        task = self.scope / "task"
        payload = task / "arbitrary-child"
        second = self.holder(cache, task)
        self.assertEqual(len(self.rows()["binary"]["references"]), 2)
        self.assertEqual(self.rows()["task"]["status"], "active")
        second.kill()
        second.wait(timeout=10)
        recovered = self.rows()
        self.assertEqual(recovered["task"]["status"], "orphan")
        self.assertEqual(len(recovered["binary"]["references"]), 1)
        first.stdin.close()
        self.assertEqual(first.wait(timeout=10), 0)
        initial = self.gc()
        self.assertEqual(self.rows()["binary"]["status"], "reclaimable")
        self.assertEqual(initial, self.gc())
        self.assertEqual(payload.read_bytes(), b"private bytes")
        self.assertEqual(cache.read_bytes(), b"cached binary")
        records = self.gc("--registered")["entries"]
        self.assertEqual({r["path"] for r in records}, {str(task), str(cache)})
        self.assertEqual(len(list(self.book.glob("*.lease"))), 3)
        self.assertTrue(all(b"private bytes" not in p.read_bytes() for p in self.book.iterdir()))

    def test_legacy_links_and_empty_state_are_read_only(self):
        legacy = self.scope / "cxf-native-cache"
        legacy.mkdir()
        external = self.scope.parent / "elsewhere"
        external.mkdir()
        (external / "large").write_bytes(b"z" * 32768)
        (legacy / "link").symlink_to(external, target_is_directory=True)
        self.assertEqual(self.rows()[legacy.name]["status"], "unknown")
        self.assertFalse(self.book.exists())
        proc = subprocess.run([str(ROOT / "cxf.sh"), "gc"], capture_output=True, env=self.env)
        self.assertNotEqual(proc.returncode, 0)
        with Owner("consumer", self.book) as owner:
            owner.record("ref", legacy)
            self.assertEqual(self.rows()[legacy.name]["status"], "active")
        self.assertEqual(self.rows()[legacy.name]["status"], "unknown")
        self.assertLess(self.gc()["total_bytes"], (external / "large").stat().st_blocks * 512)

    def test_worker_inherits_lease_and_inventory_readers_do_not_count(self):
        artifact = self.scope / "shared"
        artifact.touch()
        owner = Owner("launcher", self.book)
        try:
            owner.record("cache", artifact)
            with subprocess.Popen([sys.executable,"-B","-c","import sys; sys.stdin.read()"],
                                  stdin=subprocess.PIPE, pass_fds=(owner.fd,)) as worker:
                owner.close(completed=False)
                try:
                    self.assertEqual(self.rows()["shared"]["references"], [owner.name])
                finally:
                    worker.kill()
        finally:
            owner.close(completed=False)
        with owner.file.open("rb") as second_inventory:
            fcntl.flock(second_inventory, fcntl.LOCK_SH)
            self.assertEqual(self.rows()["shared"]["status"], "reclaimable")

    def test_replaced_file_changed_file_and_torn_journal(self):
        originals = [self.scope / x for x in ("replaced", "modified", "stable", "alias")]
        with Owner("creator", self.book) as owner:
            for path in originals:
                path.write_bytes(b"v1")
                owner.record("cache", path)
        replaced, modified, stable, alias = originals
        replaced.rename(self.scope.parent / "old-inode")
        replaced.write_bytes(b"v1")
        modified.write_text("a changed payload")
        os.link(alias, self.scope.parent / "another-name")
        rows = self.rows()
        for path in (replaced, modified, alias):
            self.assertEqual(rows[path.name]["status"], "unknown")
        self.assertEqual(rows[stable.name]["status"], "reclaimable")
        with owner.file.open("ab") as journal:
            journal.write(b"partial")
        report = self.gc()
        self.assertTrue(report["issues"])
        self.assertEqual(report["totals"]["reclaimable"], 0)
        self.assertFalse(any(r["status"]=="reclaimable" for r in self.gc("--registered")["entries"]))

    def test_nested_delivery_and_configured_path_protect_the_tree(self):
        task = self.scope / "task"
        nested = task / "sub"
        nested.mkdir(parents=True)
        delivery = nested / "report.md"
        delivery.write_text("user copy")
        sdk = self.scope / "sdk"
        sdk.mkdir()
        with Owner("host", self.book) as owner:
            owner.record("temp", task)
            owner.record("keep", delivery)
            owner.record("temp", sdk)
        self.state.joinpath("windows.json").write_text(json.dumps({"profiles":{"local":{"kind":"native","sdk":str(sdk)}}}))
        delivery.write_text("user edit")
        rows = self.rows()
        self.assertEqual(rows["task/sub/report.md"]["status"], "retained")
        self.assertEqual(rows["task"]["status"], "unknown")
        self.assertEqual(rows["sdk"]["status"], "configured")
        self.assertEqual(self.gc("--root",str(nested))["totals"]["reclaimable"], 0)
        self.assertEqual({r["path"]:r for r in self.gc("--registered")["entries"]}[str(task)]["status"], "unknown")

    def test_normal_private_directory_and_nested_hard_link(self):
        task = self.scope / "normal"
        task.mkdir()
        with Owner("creator", self.book) as creator:
            creator.record("temp", task)
        payload = task / "data"
        payload.write_bytes(b"ok")
        self.assertEqual(self.rows()["normal"]["status"], "reclaimable")
        self.assertGreater(self.gc("--root",str(task))["totals"]["reclaimable"], 0)
        (task/"subdir").mkdir()
        (task/"subdir"/"item").write_bytes(b"partial scan")
        self.assertEqual(self.gc("--root",str(task/"subdir"))["totals"]["reclaimable"], 0)
        os.link(payload, self.scope.parent / "external-hard-link")
        (task/"z-last").write_bytes(b"same ownership unit")
        self.assertEqual(self.rows()["normal"]["status"], "unknown")
        self.assertEqual(self.gc("--root",str(task))["totals"]["reclaimable"], 0)

    @unittest.skipUnless(sys.platform == "darwin", "macOS open-file snapshot")
    def test_unregistered_reader_is_visible_and_legacy_stays_unknown_after_close(self):
        work = self.scope / "legacy"
        work.mkdir()
        file = work / "index"
        file.write_bytes(os.urandom(4096))
        with file.open("rb"):
            row = self.rows()["legacy/index"]
            self.assertEqual(row["status"], "active")
            self.assertIn(os.getpid(), [r["pid"] for r in row["open_by"]])
        self.assertEqual(self.rows()["legacy"]["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
