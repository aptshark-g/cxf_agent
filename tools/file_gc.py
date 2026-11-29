"""Read-only local artifact inventory for cxf."""
import argparse
from collections import Counter, defaultdict
import fcntl
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

from file_ownership import KINDS, PROJECT, identity, state_dir

LABELS = {"reclaimable": "可回收候选", "active": "正在使用（引用或打开文件）", "retained": "默认保留",
          "configured": "配置依赖", "orphan": "异常遗留待核查", "unknown": "归属不明"}


def read_book(directory):
    records = defaultdict(list)
    issues = []
    if not directory.exists() and not directory.is_symlink():
        return records, issues
    directory_stat = directory.lstat()
    if not stat.S_ISDIR(directory_stat.st_mode) or directory_stat.st_uid != os.getuid() or directory_stat.st_mode & 0o077:
        raise ValueError("invalid ownership state directory")
    for path in sorted(directory.iterdir()):
        try:
            if path.name == "manifests":
                st = path.lstat()
                if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                    raise ValueError("invalid private manifest store")
                continue
            if path.suffix != ".lease":
                raise ValueError("unexpected ledger entry")
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                st = os.fstat(fd)
                if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                    raise ValueError("invalid owner file")
                try:
                    # Concurrent inventory readers can take shared probes without
                    # being mistaken for a process still using the resource.
                    fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    live = False
                except BlockingIOError:
                    live = True
                raw = stream.read()
            lines = raw.splitlines()
            if not raw.endswith(b"\n") or not lines or lines[0] != b"CXF-OWN-1":
                raise ValueError("incomplete ledger")
            ended = lines[-1] == b"end"
            for line in lines[1:-1] if ended else lines[1:]:
                kind, dev, ino, born, version, name = line.decode("ascii").split()
                key = Path(os.fsdecode(bytes.fromhex(name)))
                if kind not in KINDS or not key.is_absolute() or ".." in key.parts:
                    raise ValueError("invalid ownership record")
                records[key].append((kind, (int(dev), int(ino), int(born)), version, path.stem, live, ended))
        except (OSError, ValueError) as exc:
            issues.append(f"{path.name}: {exc}")
    return records, issues


def config_paths(state):
    profile_file = state/"windows.json"
    if not profile_file.exists():
        return {}
    profiles = json.loads(profile_file.read_bytes())["profiles"]
    pins = {}
    for profile in profiles.values():
        fields = {"native": ("sdk","runtime","model"), "llama-server": ("gguf","runtime")}.get(profile["kind"], ())
        for field in fields:
            if profile.get(field):
                path = Path(profile[field]).expanduser().resolve()
                pins[path] = "已配置的 " + field
    return pins


def open_files(root):
    """Match Darwin open files, mappings and directory handles of the current user."""
    if sys.platform != "darwin":
        return {}, []
    try:
        run = subprocess.run(["/usr/sbin/lsof", "-nP", "-u", str(os.getuid()), "-F0pcfDin"],
                             cwd="/", capture_output=True, timeout=20, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        return {}, [f"未能核对当前用户的打开文件: {exc}"]
    found = defaultdict(set)
    prefix = os.fsencode(root)
    pid = process = None
    for record in run.stdout.split(b"\0\n"):
        fields = {item[:1]: item[1:] for item in record.split(b"\0") if item}
        if b"p" in fields:
            pid = int(fields[b"p"])
            process = os.fsdecode(fields.get(b"c", b"?"))
            continue
        path = fields.get(b"n", b"")
        if pid is None or not (path == prefix or path.startswith(prefix.rstrip(b"/") + b"/")):
            continue
        if b"D" in fields and b"i" in fields:
            key = Path(os.fsdecode(path))
            found[key].add((int(fields[b"D"], 16), int(fields[b"i"]), pid, process))
    return found, ["系统打开文件列表可能不完整"] if run.stderr.strip() else []


def classify(path, st, records, pins):
    entries = records.get(path, ())
    if any(r[0] == "keep" for r in entries):
        return "retained", "宿主保留的工作区路径", []
    if any(r[0] == "reserve" for r in entries):
        return "retained", "宿主已保留写入目标，完成情况待查回执", []
    file_version = f"{st.st_size}:{st.st_mtime_ns}" if stat.S_ISREG(st.st_mode) else "-"
    dev, ino, born = identity(st)
    # Older Python exposes Darwin birth time as a double; allow rounding by one microsecond.
    match = [r for r in entries if r[1][:2] == (dev, ino) and abs(r[1][2] - born) <= 1
             and r[2] == file_version and not stat.S_ISLNK(st.st_mode)]
    refs = sorted({r[3] for r in match if r[4]})
    if refs:
        return "active", "当前宿主持有内核租约", refs
    if path in pins:
        return "configured", pins[path], []
    if not entries:
        return "unknown", "没有创建记录", []
    if not match:
        return "unknown", "身份或文件版本与登记不符", []
    if not any(r[0] != "ref" for r in match):
        return "unknown", "只有使用记录，创建归属未验证", []
    if any((r[0] == "temp" and not r[5]) or r[0] in ("sandbox", "kv") for r in match):
        return "orphan", "创建者异常退出，或应随 worker 关闭的目录仍可见", []
    reason = "创建凭证匹配，内核已释放异常退出者的缓存引用" if any(not r[5] for r in match) else "创建凭证匹配，引用均正常结束"
    return "reclaimable", reason, []


class Policies:
    def __init__(self, records, pins):
        self.records = records
        self.pins = pins
        self.marked = set(records) | set(pins)
        self.nested = {parent for p in self.marked for parent in p.parents}

    def at(self, path, st, inherited=None):
        verdict = classify(path, st, self.records, self.pins)
        status = verdict[0]
        if inherited:
            # A protected ancestor shields descendants; an ownership claim only
            # extends to previously unmarked entries within its private directory.
            if status not in ("retained", "active", "configured") and (
                    inherited[0] in ("retained", "active", "configured", "orphan")
                    or path not in self.marked):
                verdict = inherited
        if verdict[0] == "reclaimable":
            if path in self.nested:
                return "unknown", "目录内有单独登记项，不能整目录回收", []
            if not stat.S_ISDIR(st.st_mode) and st.st_nlink > 1:
                return "unknown", "文件有多个硬链接", []
        return verdict

    def ancestors(self, path):
        inherited = None
        for parent in reversed(path.parents):
            if parent in self.marked:
                inherited = self.at(parent, parent.lstat(), inherited)
                if inherited[0] == "reclaimable":
                    inherited = ("unknown", "请从已登记的私有目录根盘点整个回收单位", [])
        return inherited


def inventory(root, directory):
    if root.is_symlink():
        raise ValueError("scan root must be a real directory")
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("scan root must be a directory")
    records, issues = read_book(directory)
    initial_issues = list(issues)
    pins = config_paths(directory.parent)
    handles, handle_issues = open_files(root)
    issues.extend(handle_issues)
    rows = {}
    seen_links = set()
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    policies = Policies(records, pins)
    policies.nested.update(parent for path in handles for parent in path.parents)
    def row_for(rel, status, reason, refs=()):
        value = dict(path=str(rel), status=status, reason=reason, bytes=0, references=list(refs))
        rows[str(rel)] = value
        return value

    def visit(path, parent_fd, name, st, row, inherited=None):
        if (path == root or path in policies.marked or path in handles or path.parent in handles or
                (path.parent == root and root not in policies.marked and inherited is None)):
            status, reason, refs = policies.at(path, st, inherited)
            row = row_for(path.relative_to(root), status, reason, refs)
            inherited = (status, reason, refs) if status != "unknown" else None
            observed = [dict(pid=pid, process=proc) for dev,ino,pid,proc in sorted(handles.get(path, ()))
                        if (dev,ino) == (st.st_dev, st.st_ino)]
            if observed:
                row["open_by"] = observed
                if status not in ("retained", "active"):
                    row.update(status="active", reason="当前用户进程打开或映射此路径")
                    if status == "reclaimable" and stat.S_ISDIR(st.st_mode):
                        inherited = ("unknown", "父目录仍有打开句柄，不能整目录回收", [])
        if st.st_dev != volume:
            issues.append(f"{path.relative_to(root)}: 另一个卷，未计入")
            return
        if not stat.S_ISDIR(st.st_mode) and st.st_nlink > 1:
            if row["status"] == "reclaimable":
                row.update(status="unknown", reason="包含多链接文件，释放量待核查")
            inode = (st.st_dev, st.st_ino)
            if inode in seen_links:
                return
            seen_links.add(inode)
        row["bytes"] += st.st_blocks * 512
        if not stat.S_ISDIR(st.st_mode):
            return
        fd = os.open(name, dir_flags, dir_fd=parent_fd)
        try:
            if not os.path.samestat(st, os.fstat(fd)):
                raise OSError("directory changed during inventory")
            for child in sorted(os.listdir(fd)):
                sub = path/child
                try:
                    current = os.stat(child, dir_fd=fd, follow_symlinks=False)
                    visit(sub, fd, child, current, row, inherited)
                except OSError as exc:
                    issues.append(f"{sub.relative_to(root)}: {exc.strerror or exc}")
        finally:
            os.close(fd)

    first = root.stat()
    volume = first.st_dev
    # An explicit scan below a registered or configured directory inherits its policy.
    visit(root, None, str(root), first, None, policies.ancestors(root))
    latest_records, latest_issues = read_book(directory)
    if records != latest_records or latest_issues != initial_issues or pins != config_paths(directory.parent):
        issues.append("盘点期间归属或引用发生变化，请重新盘点")
    latest_handles, latest_handle_issues = open_files(root)
    if handles != latest_handles or latest_handle_issues != handle_issues:
        issues.append("盘点期间打开文件发生变化，请重新盘点")
    if issues:
        for row in rows.values():
            if row["status"] == "reclaimable":
                row.update(status="unknown", reason="本轮账本或文件盘点不完整")
    totals = Counter({status:0 for status in LABELS})
    for row in rows.values():
        totals[row["status"]] += row["bytes"]
    return dict(root=str(root), dry_run=True, unit="allocated_bytes", total_bytes=sum(totals.values()),
                process_check="macOS lsof (current uid)" if sys.platform == "darwin" else "not available",
                totals=dict(totals), issues=issues, entries=sorted(rows.values(), key=lambda r:(-r["bytes"],r["path"])))


def registered(directory):
    records, issues = read_book(directory)
    policies = Policies(records, config_paths(directory.parent))
    rows = []
    for path, entries in sorted(records.items()):
        observed = None
        try:
            st = path.lstat()
            if path.parent.resolve(strict=True) != path.parent:
                raise OSError("parent changed")
            device, inode, born = identity(st)
            observed = dict(device=device, inode=inode, birth_us=born, mode=oct(stat.S_IMODE(st.st_mode)),
                            bytes=st.st_size, mtime_ns=st.st_mtime_ns)
            status, reason, refs = policies.at(path, st, policies.ancestors(path))
            if status == "reclaimable":
                status, reason = "verify_scope", "创建者已经结束，请用 --root 核对占用与打开文件"
            if issues and status in ("reclaimable", "verify_tree"):
                status, reason = "unknown", "账本不完整"
        except FileNotFoundError:
            status, reason, refs = "absent", "原路径已不存在", []
        except OSError:
            status, reason, refs = "unknown", "当前无法核实路径", []
        provenance = [dict(kind=kind, owner=owner, device=ident[0], inode=ident[1],
                           birth_us=ident[2], version=version, live=live, ended=ended)
                      for kind,ident,version,owner,live,ended in entries]
        rows.append(dict(path=str(path), status=status, reason=reason, references=refs,
                         owners=sorted({r[3] for r in entries}), provenance=provenance, observed=observed))
    # This view is a receipt lookup, not a directory-size or deletion decision.
    return dict(dry_run=True, view="registered_paths", issues=issues, entries=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", required=True)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--root", type=Path, default=PROJECT/"build")
    scope.add_argument("--registered", action="store_true", help="look up registered paths, including task directories outside build")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        report = registered(state_dir()) if args.registered else inventory(args.root, state_dir())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"盘点未完成：{exc}\n")
    if args.json:
        print(json.dumps(report, ensure_ascii=True, indent=2))
        return
    if args.registered:
        for row in report["entries"]:
            print(row["path"], row["status"], row["reason"])
        for issue in report["issues"]:
            print("待核查", issue, file=sys.stderr)
        return
    print(f"只读盘点 {report['root']}  ·  {report['total_bytes']/2**30:.3f} GiB")
    for status, label in LABELS.items():
        items = [r for r in report["entries"] if r["status"] == status]
        print(f"{label}  {report['totals'][status]/2**20:,.2f} MiB  ({len(items)} 项)")
        for r in items[:5]:
            print(f"  {r['bytes']/2**20:9.2f} MiB  {r['path']}  {r['reason']}")
    for message in report["issues"]:
        print("待核查", message, file=sys.stderr)
    print("逐项路径、依据和引用见 --json。")


if __name__ == "__main__":
    main()
