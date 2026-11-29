"""Exercise the host CLI from separate processes with a disposable project tree."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
from file_manifest import remove_one, stage_name
from file_ownership import Owner
from file_review import DIR, DarwinFiles


class ManifestTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name).resolve()
        self.build = self.project/"build"
        self.work = self.build/"snapshot"
        self.work.mkdir(parents=True)
        self.env = dict(os.environ, CXF_LAUNCH_STATE=str(self.project/"state"))
        self.book = self.project/"state/.cxf-ownership"
        tools = self.project/"tools"
        tools.mkdir()
        for file in ("file_manifest.py","file_review.py","file_gc.py","file_ownership.py"):
            shutil.copy(ROOT/"tools"/file,tools/file)
        shutil.copy(ROOT/"cxf.sh",self.project/"cxf.sh")
        folder = self.project/"review"
        folder.mkdir(mode=0o700)
        self.folder = folder
        self.archive = self.build/"restore.zip"
        self.rows = []
        with zipfile.ZipFile(self.archive, "w") as z:
            for name, status in (("one","candidate"),("two","candidate"),("mpi","conditional")):
                p = self.work/name
                p.write_text(name)
                z.write(p,name)
                st = p.stat()
                self.rows.append(dict(path=str(p.relative_to(self.project)), status=status, group="snapshot",
                                      bytes=st.st_size, mode=oct(st.st_mode & 0o7777), allocated_bytes=st.st_blocks*512,
                                      sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
        (self.work/"unknown").write_text("outside manifest")
        self.seal()

    def seal(self):
        packed = gzip.compress(b"".join(json.dumps(r).encode()+b"\n" for r in self.rows))
        proof = self.folder/"reviewed-files.jsonl.gz"
        proof.write_bytes(packed)
        proof.chmod(0o600)
        zipcheck = dict(root="build/snapshot",archive="build/restore.zip",
                        archive_sha256=hashlib.sha256(self.archive.read_bytes()).hexdigest())
        report = dict(proof_file=proof.name,proof_sha256=hashlib.sha256(packed).hexdigest(),zip_checks=[zipcheck],
                      groups=[],allocated_bytes={})
        for kind in ("candidate","conditional"):
            selected = [r for r in self.rows if r["status"]==kind]
            report["groups"].append(dict(group="snapshot",status=kind,files=len(selected)))
            report["allocated_bytes"][kind]=sum(r["allocated_bytes"] for r in selected)
        file = self.folder/"inventory.json"
        file.write_text(json.dumps(report))
        file.chmod(0o600)
        self.ident = hashlib.sha256(file.read_bytes()).hexdigest()

    def cli(self, *args, fail=False):
        result = subprocess.run([str(self.project/"cxf.sh"),"gc","manifest",*map(str,args)],
                                capture_output=True,text=True,env=self.env)
        if fail:
            self.assertNotEqual(result.returncode,0)
            return result.stderr
        self.assertEqual(result.returncode,0,result.stderr)
        return json.loads(result.stdout)

    def save(self):
        self.assertEqual(self.cli("import",self.folder,"--sha256",self.ident)["id"],self.ident)

    def test_separate_processes_and_capture_after_owner_exits(self):
        self.assertEqual(self.cli("list"),[])
        f = self.work/"one"
        with Owner("worker",self.book) as worker:
            worker.record("keep",f)
        self.assertEqual(self.cli("trace",f)["registered"]["owners"],[worker.name])
        ident = self.cli("capture")["id"]
        f.rename(self.work/"renamed")
        files = self.cli("show",ident,"--files")["entries"]
        self.assertEqual(files[0]["status"],"retained")
        self.assertEqual(files[0]["observed"]["inode"],(self.work/"renamed").stat().st_ino)
        self.assertTrue(files[0]["provenance"][0]["ended"])
        result = self.cli("trace",f)
        self.assertEqual(result["registered"]["status"],"absent")
        self.assertEqual(result["history"][0]["record"]["owners"],[worker.name])
        self.cli("apply",ident,fail=True)

    def test_corrupt_and_escaping_manifest_rejected_before_import(self):
        self.cli("import",self.folder,"--sha256","0"*64,fail=True)
        self.rows[0]["path"]="build/../outside"
        self.seal()
        self.cli("import",self.folder,"--sha256",self.ident,fail=True)
        self.assertEqual(self.cli("list"),[])

    @unittest.skipUnless(sys.platform=="darwin","Darwin busy unlink")
    def test_apply_reopen_and_no_replay(self):
        self.save()
        moved = self.folder.rename(self.project/"old-review")
        self.assertTrue(moved.is_dir())
        self.assertEqual(self.cli("check",self.ident)["eligible_files"],2)
        result = self.cli("apply",self.ident)
        self.assertEqual(result["counts"],{"removed":2,"excluded":1})
        self.assertEqual({p.name for p in self.work.iterdir()},{"unknown","mpi"})
        self.assertTrue(self.archive.is_file())
        (self.work/"one").write_text("one")
        self.assertEqual(self.cli("apply",self.ident)["counts"],result["counts"])
        self.assertTrue((self.work/"one").exists())
        self.assertEqual(self.cli("trace",self.work/"one")["history"][0]["record"]["receipt"]["status"],"removed")

    @unittest.skipUnless(sys.platform=="darwin","Darwin busy unlink")
    def test_changed_archive_open_file_kept_and_modified_file(self):
        self.save()
        (self.work/"one").write_text("new")
        with (self.work/"two").open():
            self.assertEqual(self.cli("check",self.ident)["eligible_files"],0)
            self.assertEqual(self.cli("apply",self.ident)["counts"]["skipped"],2)
        with self.archive.open("ab") as f:
            f.write(b"changed archive")
        self.assertIn("snapshot",self.cli("check",self.ident)["checks"]["unavailable_recovery"])
        self.assertEqual((self.work/"one").read_text(),"new")

    @unittest.skipUnless(sys.platform=="darwin","Darwin busy unlink")
    def test_bad_recovery_zip_skips_the_entire_group(self):
        self.save()
        with self.archive.open("ab") as f:
            f.write(b"modified after review")
        result = self.cli("apply",self.ident)
        self.assertEqual(result["counts"],{"skipped":2,"excluded":1})
        self.assertTrue((self.work/"one").exists())
        self.assertTrue((self.work/"two").exists())

    @unittest.skipUnless(sys.platform=="darwin","Darwin busy unlink")
    def test_new_references_after_check_are_preserved(self):
        self.save()
        self.assertEqual(self.cli("check",self.ident)["eligible_files"],2)
        with Owner("worker",self.book) as worker:
            worker.record("keep",self.work/"one")
        config = {"profiles":{"local":{"kind":"native","model":str(self.work/"two")}}}
        self.book.parent.joinpath("windows.json").write_text(json.dumps(config))
        self.assertEqual(self.cli("apply",self.ident)["counts"]["skipped"],2)
        self.assertEqual((self.work/"one").read_text(),"one")
        self.assertEqual((self.work/"two").read_text(),"two")

    @unittest.skipUnless(sys.platform=="darwin","Darwin busy unlink")
    def test_inbound_reference_and_interrupted_intent(self):
        self.save()
        (self.work/"unlisted-consumer-link").symlink_to(self.work/"two")
        db = sqlite3.connect(self.book/"manifests/files.sqlite3")
        with db:
            db.execute("INSERT INTO receipt VALUES(?,?,'intent','interrupted',0,NULL,NULL,'previous')",
                       (self.ident,"build/snapshot/one"))
        db.close()
        result=self.cli("apply",self.ident)
        self.assertEqual(result["counts"],{"intent":1,"skipped":1,"excluded":1})
        self.assertTrue((self.work/"one").exists())
        self.assertTrue((self.work/"two").exists())

    @unittest.skipUnless(sys.platform=="darwin","Darwin busy unlink")
    def test_process_exit_after_stage_is_observable_from_new_process(self):
        self.save()
        code = """import os,sys
sys.path.insert(0,'tools')
import file_manifest as m
m.DarwinFiles.unlink_idle = lambda *args: os._exit(73)
sys.argv = ['manifest','apply',sys.argv[1]]
m.main()
"""
        proc = subprocess.run([sys.executable,"-B","-c",code,self.ident],cwd=self.project,env=self.env)
        self.assertEqual(proc.returncode,73)
        old = self.cli("trace",self.work/"one")["history"][0]["record"]
        self.assertEqual(old["receipt"]["status"],"intent")
        self.assertTrue(old["observation"]["holding_present"])
        self.assertFalse(old["observation"]["original_present"])
        (self.work/"one").write_text("new delivery")
        self.assertEqual(self.cli("apply",self.ident)["counts"]["intent"],2)
        self.assertEqual((self.work/"one").read_text(),"new delivery")

    @unittest.skipUnless(sys.platform=="darwin","Darwin busy unlink")
    def test_kernel_busy_and_name_replacement_are_restored(self):
        store = self.project/"hold"
        store.mkdir()
        bfd = os.open(self.build,DIR)
        hfd = os.open(store,DIR)
        self.addCleanup(os.close,bfd)
        self.addCleanup(os.close,hfd)
        files = DarwinFiles()
        path = Path(self.rows[0]["path"])
        def run():
            return remove_one(self.project,bfd,hfd,files,self.ident,path,self.rows[0],{}, {})
        with (self.project/path).open():
            self.assertEqual(run()[0],"skipped")
        move = files.move
        def switch(src,name,dst,target):
            if target==stage_name(self.ident,path):
                original = self.project/path
                original.rename(original.with_name("prior"))
                original.write_text("replacement")
            move(src,name,dst,target)
        with patch.object(files,"move",side_effect=switch):
            self.assertEqual(run()[0],"skipped")
        self.assertEqual((self.project/path).read_text(),"replacement")
        self.assertEqual(list(store.iterdir()),[])


if __name__=="__main__":
    unittest.main()
