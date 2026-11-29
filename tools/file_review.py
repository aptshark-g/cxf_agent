"""Verify the inputs of a host-reviewed build file manifest."""
import base64
from collections import Counter, defaultdict
from contextlib import contextmanager
import ctypes
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import zipfile

from file_gc import config_paths, open_files, read_book


def checksum(stream, algorithm="sha256"):
    h = hashlib.new(algorithm)
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(chunk)
    return h.hexdigest()


def build_path(name):
    if not isinstance(name, str):
        raise ValueError("invalid manifest path")
    parts = name.split("/")
    if len(parts) < 2 or parts[0] != "build" or any(
            p in ("", ".", "..", ".git", ".cxf-ownership") or "\0" in p for p in parts):
        raise ValueError(f"not a canonical build path: {name!r}")
    return Path(name)


def unpack(review, compressed):
    if hashlib.sha256(compressed).hexdigest() != review["proof_sha256"]:
        raise ValueError("reviewed file list checksum mismatch")
    items = {}
    sizes = Counter()
    counts = Counter()
    for line in gzip.decompress(compressed).splitlines():
        row = json.loads(line)
        name = build_path(row["path"])
        kind = row["status"]
        if (kind not in ("candidate", "conditional") or name in items or
                not re.fullmatch("[a-f0-9]{64}", row["sha256"]) or
                not re.fullmatch("0o[0-7]{1,4}", row["mode"]) or
                min(row["bytes"], row["allocated_bytes"]) < 0):
            raise ValueError("invalid or duplicate reviewed item")
        items[name] = row
        sizes[kind] += row["allocated_bytes"]
        counts[(row["group"], kind)] += 1
    for kind in ("candidate", "conditional"):
        if sizes[kind] != review["allocated_bytes"].get(kind, 0):
            raise ValueError("review byte totals disagree")
    expected = {(g["group"], g["status"]): g["files"] for g in review["groups"]
                if g["status"] in ("candidate", "conditional") and g["files"]}
    if counts != expected:
        raise ValueError("review group counts disagree")
    return items


DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


@contextmanager
def parent_fd(root_fd, relative):
    """Walk every ancestor from the pinned build fd without following links."""
    fd = os.dup(root_fd)
    try:
        for name in relative.parts[1:-1]:
            child = os.open(name, DIR, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def version(st):
    return st.st_dev, st.st_ino, st.st_mode, st.st_nlink, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def regular_file(fd):
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        raise ValueError("not a single-link regular file")
    return st


class DarwinFiles:
    """Darwin fd xattrs, exclusive rename, and kernel-enforced busy/unique unlink."""
    def __init__(self):
        if sys.platform != "darwin":
            raise ValueError("reviewed unlink requires macOS")
        self.lib = ctypes.CDLL(None, use_errno=True)
        self.lib.flistxattr.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
        self.lib.flistxattr.restype = ctypes.c_ssize_t
        self.lib.renameatx_np.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        self.lib.unlinkat.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]

    @staticmethod
    def checked(result):
        if result < 0:
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code))
        return result

    def verify(self, parent, name, row):
        with os.fdopen(os.open(name, READ, dir_fd=parent), "rb") as f:
            st = regular_file(f.fileno())
            if (st.st_size != row["bytes"] or stat.S_IMODE(st.st_mode) != int(row["mode"], 8)
                    or st.st_blocks * 512 != row["allocated_bytes"]):
                raise ValueError("file size, allocation or permissions changed")
            n = self.checked(self.lib.flistxattr(f.fileno(), None, 0, 0))
            if n:
                buf = ctypes.create_string_buffer(n)
                used = self.checked(self.lib.flistxattr(f.fileno(), buf, n, 0))
                if set(buf.raw[:used].split(b"\0")) - {b"", b"com.apple.provenance"}:
                    raise ValueError("extended attributes require review")
            if checksum(f) != row["sha256"] or version(os.fstat(f.fileno())) != version(st):
                raise ValueError("content or identity changed")
            return st

    def move(self, src, name, dst, target):
        self.checked(self.lib.renameatx_np(src, os.fsencode(name), dst, os.fsencode(target), 0x4))  # RENAME_EXCL

    def unlink_idle(self, fd, name):
        # Darwin unlink(2): AT_NODELETEBUSY | AT_UNIQUE. Never request AT_REMOVEDIR.
        self.checked(self.lib.unlinkat(fd, os.fsencode(name), 0x4000 | 0x8000))


def recovery(project, build_fd, review, items):
    """Verify all recovery materials before mutation. Missing evidence holds that group."""
    groups = defaultdict(list)
    for path, row in items.items():
        if row["status"] == "candidate":
            groups[row["group"]].append((path, row))
    archives = {str(build_path(z["root"]).relative_to("build")): z for z in review["zip_checks"]}
    sources, failed = {}, {}
    for group, members in groups.items():
        try:
            root = build_path("build/" + group)
            if any(root not in path.parents for path, _ in members):
                raise ValueError("group does not contain all reviewed files")
            if group in archives:
                z = archives[group]
                arc = build_path(z["archive"])
                if arc in items:
                    raise ValueError("recovery ZIP overlaps the reviewed list")
                with parent_fd(build_fd, arc) as parent, os.fdopen(os.open(arc.name, READ, dir_fd=parent), "rb") as f:
                    st = regular_file(f.fileno())
                    if checksum(f) != z["archive_sha256"]:
                        raise ValueError("recovery ZIP checksum mismatch")
                    with zipfile.ZipFile(f) as bundle:
                        if len(bundle.namelist()) != len(set(bundle.namelist())):
                            raise ValueError("duplicate archive member")
                        for path, row in members:
                            member = bundle.getinfo(str(path.relative_to(root)))
                            if member.file_size != row["bytes"] or (member.external_attr >> 16 & 0o7777) != int(row["mode"], 8):
                                raise ValueError("archive member metadata mismatch")
                            with bundle.open(member) as data:
                                if checksum(data) != row["sha256"]:
                                    raise ValueError("archive member checksum mismatch")
                    if version(os.fstat(f.fileno())) != version(st):
                        raise ValueError("ZIP changed during verification")
                    sources[group] = [(project/arc, version(st))]
            elif root.parts[-2:] == ("npm-cache", "_cacache") and review.get("npm", {}).get("offline_ci"):
                lock = project/root.parent.parent/"package-lock.json"
                raw = lock.read_bytes()
                if hashlib.sha256(raw).hexdigest() != review["npm"]["lock_sha256"]:
                    raise ValueError("package lock changed")
                seeds = [(lock, version(lock.stat()))]
                for name, pkg in json.loads(raw)["packages"].items():
                    if not name:
                        continue
                    algo, digest = pkg["integrity"].split("-", 1)
                    if algo != "sha512":
                        raise ValueError("unsupported package digest")
                    h = base64.b64decode(digest, validate=True).hex()
                    p = Path.home()/".npm/_cacache/content-v2/sha512"/h[:2]/h[2:4]/h[4:]
                    with p.open("rb") as f:
                        st = regular_file(f.fileno())
                        if checksum(f, algo) != h or version(os.fstat(f.fileno())) != version(st):
                            raise ValueError("independent package cache changed")
                    seeds.append((p, version(st)))
                sources[group] = seeds
            else:
                raise ValueError("no supported independent recovery evidence")
        except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
            failed[group] = str(exc)
    return sources, failed


def checked_walk(area):
    def fail(exc):
        raise exc
    yield from os.walk(area, onerror=fail)


def reference_paths(project, groups):
    """Recheck explicit workspace/runner paths and inbound links in the reviewed scope."""
    units = {project/build_path("build/" + group) for group in groups}
    protected = {}
    def note(target, why):
        if any(target == root or root in target.parents for root in units):
            protected[target] = why
    def link_reference(path):
        try:
            target = path.resolve()
        except RuntimeError:
            return  # A symlink cycle cannot resolve to a candidate.
        reason = "inbound symlink: " + str(path.relative_to(project))
        note(target, reason)
        if target.is_relative_to(project/"build") and any(target in u.parents for u in units):
            protected[target] = reason
    scripts = [p for p in (project/"Makefile", project/"cxf.command", project/"cxf.sh") if p.exists()]
    for area in ("tools", "tests", "include", "src", "docs", "build"):
        base = project/area
        if not base.exists():
            continue
        for folder, dirs, files in checked_walk(base):
            parent = Path(folder)
            for name in dirs + files:
                path = parent/name
                if path.is_symlink():
                    link_reference(path)
                elif name in files and (
                        (area in ("tools","tests","include","src") and path.suffix in (".py",".sh",".c",".h",".cpp",".mm",".cjs")) or
                        (area == "docs" and path.suffix == ".md") or
                        (area == "build" and parent.parent == base and parent not in units and path.suffix in (".py",".sh",".cjs"))):
                    scripts.append(path)
    for path in project.iterdir():
        if path.is_symlink():
            link_reference(path)
    pattern = re.compile(r"""(?:\bbuild/|['"]build['"]\s*/\s*['"])([\w.\-/]+)""")
    for script in scripts:
        for word in pattern.findall(script.read_text(errors="replace")):
            note(project/"build"/word.rstrip("/"), "script reference: " + str(script.relative_to(project)))
    return protected


def ownership_paths(directory):
    records, issues = read_book(directory)
    if issues:
        raise ValueError("incomplete ownership ledger: " + str(issues))
    # Any ownership registration is stronger than a historical cleanup review.
    protected = dict.fromkeys(records, "registered owner, retention or reference")
    protected.update(config_paths(directory.parent))
    return protected


def live_paths(project, directory):
    handles, issues = open_files(project/"build")
    if issues:
        raise ValueError("incomplete open file inventory: " + str(issues))
    return ownership_paths(directory), handles
