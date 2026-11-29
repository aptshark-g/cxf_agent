"""Persistent host file manifests and receipts for explicit, one-file-at-a-time cleanup."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import sys

from file_gc import inventory, registered
from file_ownership import PROJECT, state_dir
from file_review import DIR, DarwinFiles, build_path, live_paths, ownership_paths, parent_fd, recovery, reference_paths, unpack, version


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def implementation_hashes():
    tools = Path(__file__).resolve().parent
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
            (tools/"file_manifest.py", tools/"file_review.py", tools/"file_gc.py", tools/"file_ownership.py")}


def private(path, directory=False):
    st = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if not kind(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise ValueError(f"expected a private host-owned path: {path}")


def store_path(book, create=False):
    store = book/"manifests"
    if create:
        book.mkdir(mode=0o700, parents=True, exist_ok=True)
    private(book, True)
    if create:
        store.mkdir(mode=0o700, exist_ok=True)
    private(store, True)
    return store


@contextmanager
def database(store, *, write=False):
    path = store/"files.sqlite3"
    if write and not path.exists():
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        except FileExistsError:
            pass
    private(path)
    mode = "rw" if write else "ro"
    with closing(sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)) as db:
        db.row_factory = sqlite3.Row
        if write:
            db.execute("PRAGMA synchronous=FULL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS manifest(
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, created TEXT NOT NULL,
                    scope TEXT NOT NULL, document BLOB NOT NULL, proof BLOB NOT NULL,
                    before_scan TEXT, after_scan TEXT, checks TEXT);
                CREATE TABLE IF NOT EXISTS receipt(
                    id TEXT NOT NULL, path TEXT NOT NULL, status TEXT NOT NULL,
                    detail TEXT NOT NULL, allocated INTEGER NOT NULL,
                    device INTEGER, inode INTEGER, updated TEXT NOT NULL,
                    PRIMARY KEY(id,path));
            """)
        yield db


def binding(project):
    return json.dumps([[str(p), p.stat().st_dev, p.stat().st_ino] for p in (project, project/"build")])


def save(db, project, kind, raw, proof=b""):
    ident = hashlib.sha256(raw).hexdigest()
    with db:
        db.execute("INSERT OR IGNORE INTO manifest(id,kind,created,scope,document,proof) VALUES(?,?,?,?,?,?)",
                   (ident, kind, now(), binding(project), raw, proof))
    load(db, ident, project)
    return ident


def load(db, ident, project=None):
    row = db.execute("SELECT * FROM manifest WHERE id=?", (ident,)).fetchone()
    if row is None:
        raise ValueError("unknown manifest ID")
    if project and row["scope"] != binding(project):
        raise ValueError("manifest belongs to another project or build directory")
    if hashlib.sha256(row["document"]).hexdigest() != ident:
        raise ValueError("stored manifest checksum mismatch")
    return row


def import_review(db, project, folder, expected):
    private(folder, True)
    private(folder/"inventory.json")
    raw = (folder/"inventory.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("review SHA-256 does not match")
    review = json.loads(raw)
    if review["proof_file"] != "reviewed-files.jsonl.gz":
        raise ValueError("invalid proof filename")
    source = folder/review["proof_file"]
    private(source)
    proof = source.read_bytes()
    unpack(review, proof)
    return save(db, project, "review", raw, proof)


def snapshot(project, book):
    result = inventory(project/"build", book)
    if result["issues"]:
        raise ValueError("incomplete gc inventory: " + str(result["issues"]))
    return dict(time=now(), total_bytes=result["total_bytes"], totals=result["totals"],
                volume_free_bytes=shutil.disk_usage(project/"build").free)


def stage_name(ident, path):
    return hashlib.sha256((ident + "/" + str(path)).encode()).hexdigest()


def status_report(db, ident, files=False):
    stored = load(db, ident)
    doc = json.loads(stored["document"])
    if stored["kind"] == "ownership":
        return dict(id=ident, kind="ownership", captured=stored["created"], paths=len(doc["entries"]),
                    **({"entries": doc["entries"]} if files else {}))
    items = unpack(doc, stored["proof"])
    receipts = {r["path"]: dict(r) for r in db.execute("SELECT * FROM receipt WHERE id=?", (ident,))}
    counts = Counter()
    allocated = Counter()
    entries = []
    for path, row in items.items():
        r = receipts.get(str(path))
        outcome = r["status"] if r else ("pending" if row["status"] == "candidate" else "excluded")
        counts[outcome] += 1
        allocated[outcome] += row["allocated_bytes"]
        if files:
            entries.append(dict(row, outcome=outcome, receipt=r))
    result = dict(id=ident, kind="review", imported=stored["created"], counts=dict(counts),
                  reviewed_allocated_bytes=dict(allocated), recovery_archives=doc["zip_checks"],
                  before=json.loads(stored["before_scan"] or "null"), after=json.loads(stored["after_scan"] or "null"),
                  checks=json.loads(stored["checks"] or "null"))
    if result["before"] and result["after"]:
        result["build_bytes_reduced"] = result["before"]["total_bytes"] - result["after"]["total_bytes"]
        result["volume_free_bytes_change"] = result["after"]["volume_free_bytes"] - result["before"]["volume_free_bytes"]
    if files:
        result["entries"] = entries
    return result


def trace(db, project, book, name):
    path = Path(os.path.abspath(project/name))
    live = registered(book)
    if live["issues"]:
        raise ValueError("incomplete ownership ledger")
    history = []
    for entry in db.execute("SELECT id FROM manifest ORDER BY created"):
        saved = load(db, entry["id"], project)
        doc = json.loads(saved["document"])
        if saved["kind"] == "ownership":
            match = next((r for r in doc["entries"] if r["path"] == str(path)), None)
        else:
            if not path.is_relative_to(project):
                continue
            relative = path.relative_to(project)
            match = unpack(doc, saved["proof"]).get(relative)
            if match:
                r = db.execute("SELECT status,detail,allocated,device,inode,updated FROM receipt WHERE id=? AND path=?",
                               (saved["id"], str(relative))).fetchone()
                match = dict(match, receipt=dict(r) if r else None)
                if r and r["status"] in ("intent","held"):
                    held = book/"manifests/hold"/stage_name(saved["id"],relative)
                    match["observation"] = dict(original_present=os.path.lexists(path),
                                                holding_path=str(held), holding_present=os.path.lexists(held))
        if match:
            history.append(dict(id=saved["id"], kind=saved["kind"], record=match))
    return dict(path=str(path), registered=next((r for r in live["entries"] if r["path"]==str(path)),None),
                history=history)


def protection(project, path, group, blocked, handles):
    absolute = project/path
    for p in (absolute, *absolute.parents):
        if p in blocked:
            return blocked[p]
        if p in handles and (p == absolute or p == project/"build"/group or
                             project/"build"/group in p.parents):
            return "open file or reviewed subdirectory"
    return None


def remove_one(project, build_fd, hold_fd, osfiles, ident, path, row, blocked, handles, recheck=None):
    reason = protection(project, path, row["group"], blocked, handles)
    if reason:
        return "skipped", reason, None
    staged = stage_name(ident, path)
    with parent_fd(build_fd, path) as parent:
        original = osfiles.verify(parent, path.name, row)
        if (original.st_dev, original.st_ino) in handles.get(None, ()):
            return "skipped", "open inode", original
        if not os.path.samestat(original, os.stat(path.name, dir_fd=parent, follow_symlinks=False)):
            return "skipped", "replaced before staging", original
        osfiles.move(parent, path.name, hold_fd, staged)
        try:
            moved = osfiles.verify(hold_fd, staged, row)
            if not os.path.samestat(original, moved) or original.st_mtime_ns != moved.st_mtime_ns:
                raise ValueError("identity changed during staging")
            if recheck:
                recheck()
            # A replaced parent must not grant authority over a detached subtree.
            with parent_fd(build_fd, path) as current_parent:
                if not os.path.samestat(os.fstat(current_parent), os.fstat(parent)):
                    raise ValueError("parent changed")
            osfiles.unlink_idle(hold_fd, staged)
        except (OSError, ValueError) as exc:
            try:
                osfiles.move(hold_fd, staged, parent, path.name)
            except OSError as restore_error:
                return "held", f"inspect hold/{staged}: {exc}; restore: {restore_error}", original
            return "skipped", f"restored: {exc}", original
    return "removed", "verified file unlinked", original


def check_sources(seeds):
    try:
        return all(version(path.lstat()) == expected for path, expected in seeds)
    except OSError:
        return False


def execute(db, store, project, book, ident, perform):
    stored = load(db, ident, project)
    if stored["kind"] != "review":
        raise ValueError("an ownership snapshot cannot authorize removal")
    review = json.loads(stored["document"])
    items = unpack(review, stored["proof"])
    if perform and stored["after_scan"]:
        count = db.execute("SELECT COUNT(*) FROM receipt WHERE id=?", (ident,)).fetchone()[0]
        if count == sum(r["status"]=="candidate" for r in items.values()):
            return status_report(db, ident)
    osfiles = DarwinFiles()
    buildfd = os.open(project/"build", DIR)
    try:
        sources, failures = recovery(project, buildfd, review, items)
        static = reference_paths(project, set(sources) | set(failures))
        protected, handles = live_paths(project, book)
        checks = dict(time=now(), implementation_sha256=implementation_hashes(), checked_recovery_groups=sorted(sources),
                      unavailable_recovery=failures, explicit_references=len(static),
                      registered_or_configured_paths=len(protected), observed_open_paths=len(handles))
        if not perform:
            eligible = allocated = 0
            skipped = {}
            protected.update(static)
            open_inodes = {(dev,ino) for entries in handles.values() for dev,ino,*_ in entries}
            for path, row in items.items():
                if row["status"] != "candidate":
                    continue
                why = failures.get(row["group"]) or protection(project,path,row["group"],protected,handles)
                if not why:
                    try:
                        with parent_fd(buildfd,path) as fd:
                            st = osfiles.verify(fd,path.name,row)
                        if (st.st_dev,st.st_ino) in open_inodes:
                            why = "open inode"
                    except (OSError,ValueError) as exc:
                        why = str(exc)
                if why:
                    skipped[str(path)] = why
                else:
                    eligible += 1
                    allocated += row["allocated_bytes"]
            return dict(id=ident, checks=checks, current=snapshot(project, book),
                        eligible_files=eligible, eligible_bytes=allocated, skipped=skipped)
        with db:
            if not stored["before_scan"]:
                db.execute("UPDATE manifest SET before_scan=? WHERE id=?", (json.dumps(snapshot(project, book)), ident))
            db.execute("UPDATE manifest SET checks=COALESCE(checks,?) WHERE id=?", (json.dumps(checks), ident))
        hold = store/"hold"
        hold.mkdir(mode=0o700, exist_ok=True)
        private(hold, True)
        holdfd = os.open(hold, DIR)
        try:
            if os.fstat(holdfd).st_dev != os.fstat(buildfd).st_dev:
                raise ValueError("private holding directory must be on build's volume")
            done = {r[0] for r in db.execute("SELECT path FROM receipt WHERE id=?", (ident,))}
            groups = defaultdict(list)
            for path, row in items.items():
                if row["status"] == "candidate" and str(path) not in done:
                    groups[row["group"]].append((path,row))
            for group, members in groups.items():
                for offset in range(0, len(members), 256):
                    batch = members[offset:offset+256]
                    protected, handles = live_paths(project, book)
                    protected.update(static)
                    handles[None] = {(dev,ino) for entries in handles.values() for dev,ino,*_ in entries}
                    why = failures.get(group)
                    if not why and not check_sources(sources[group]):
                        why = "recovery material changed after verification"
                    with db:
                        db.executemany("INSERT INTO receipt VALUES(?,?,'intent',?,0,NULL,NULL,?)",
                                       [(ident,str(path),"unconfirmed; inspect hold/" + stage_name(ident,path),now())
                                        for path,_ in batch])
                    with db:
                        for path, row in batch:
                            state, detail, st = "skipped", why, None
                            if not why:
                                try:
                                    def recheck():
                                        reason = protection(project,path,group,ownership_paths(book),{})
                                        if reason or not check_sources(sources[group]):
                                            raise ValueError(reason or "recovery material changed")
                                    state, detail, st = remove_one(project, buildfd, holdfd, osfiles, ident,
                                                                   path, row, protected, handles, recheck)
                                except (FileNotFoundError, NotADirectoryError):
                                    detail = "missing or changed path"
                                except (OSError, ValueError) as exc:
                                    detail = str(exc)
                            db.execute("UPDATE receipt SET status=?,detail=?,allocated=?,device=?,inode=?,updated=? WHERE id=? AND path=?",
                                       (state, detail, row["allocated_bytes"] if state=="removed" else 0,
                                        st.st_dev if st else None, st.st_ino if st else None, now(), ident,str(path)))
        finally:
            os.close(holdfd)
        if groups or not stored["after_scan"]:
            with db:
                db.execute("UPDATE manifest SET after_scan=? WHERE id=?", (json.dumps(snapshot(project, book)), ident))
        return status_report(db, ident)
    finally:
        os.close(buildfd)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import")
    imp.add_argument("directory", type=Path)
    imp.add_argument("--sha256", required=True)
    sub.add_parser("capture")
    sub.add_parser("list")
    sub.add_parser("trace").add_argument("path",type=Path)
    for command in ("show","check","apply"):
        parser = sub.add_parser(command)
        parser.add_argument("id")
        if command=="show":
            parser.add_argument("--files",action="store_true")
    args = ap.parse_args()
    os.umask(0o077)
    book = state_dir()
    write = args.command in ("import","capture","apply")
    try:
        if args.command in ("list","trace") and not (book/"manifests"/"files.sqlite3").exists():
            if args.command=="list":
                print("[]")
            else:
                view = registered(book)
                if view["issues"]:
                    raise ValueError("incomplete ownership ledger")
                path = str(Path(os.path.abspath(PROJECT/args.path)))
                print(json.dumps(dict(path=path,registered=next((r for r in view["entries"] if r["path"]==path),None),
                                      history=[]),indent=2))
            return
        store = store_path(book, create=write)
        with database(store,write=write) as db:
            if args.command=="import":
                result = dict(id=import_review(db,PROJECT,args.directory,args.sha256))
            elif args.command=="capture":
                doc = registered(book)
                if doc["issues"]:
                    raise ValueError("incomplete ownership ledger")
                result = dict(id=save(db,PROJECT,"ownership",json.dumps(doc,sort_keys=True).encode()))
            elif args.command=="list":
                result = [dict(r) for r in db.execute("SELECT id,kind,created FROM manifest ORDER BY created")]
            elif args.command=="show":
                result = status_report(db,args.id,args.files)
            elif args.command=="trace":
                result = trace(db,PROJECT,book,args.path)
            else:
                lock = os.open(store, DIR)
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    result = execute(db,store,PROJECT,book,args.id,args.command=="apply")
                finally:
                    os.close(lock)
        print(json.dumps(result,ensure_ascii=True,indent=2))
    except (OSError,ValueError,KeyError,TypeError,EOFError,sqlite3.Error) as exc:
        ap.exit(2,f"清单操作未完成：{exc}\n")


if __name__ == "__main__":
    main()
