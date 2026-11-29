"""Local receipts for host-created filesystem resources. The kernel holds each owner's lease."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import stat
import sys
import tempfile
import uuid

PROJECT = Path(__file__).resolve().parents[1]
KINDS = {"temp", "sandbox", "kv", "cache", "ref", "reserve", "keep"}


def state_dir():
    base = Path(os.environ.get("CXF_LAUNCH_STATE", PROJECT/".cxf-launcher"))
    return base.absolute()/".cxf-ownership"


def identity(st):
    return (st.st_dev, st.st_ino, round(getattr(st, "st_birthtime", 0) * 1_000_000))


class Owner:
    def __init__(self, producer, directory=None):
        directory = state_dir() if directory is None else directory
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        st = directory.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise ValueError("file ownership requires a private state directory")
        self.name = producer + "-" + uuid.uuid4().hex
        self.file = directory/(self.name + ".lease")
        self.fd = os.open(self.file, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_APPEND, 0o600)
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX)
            self.append(b"CXF-OWN-1\n")
        except BaseException:
            os.close(self.fd)
            raise

    def append(self, data):
        if os.write(self.fd, data) != len(data):
            raise OSError("incomplete ownership receipt")
        os.fsync(self.fd)

    def record(self, kind, path, *, expected=None):
        if kind not in KINDS:
            raise ValueError("unknown ownership record")
        path = Path(path)
        # Normalize aliases of the parent, but never adopt a symlink at the leaf.
        path = path.parent.resolve(strict=True)/path.name
        st = path.lstat()
        if expected is not None and (identity(st), st.st_size, st.st_mtime_ns) != (
                identity(expected), expected.st_size, expected.st_mtime_ns):
            raise ValueError("published file changed before ownership registration")
        if not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)):
            raise ValueError("expected a directory or regular file")
        dev, ino, born = identity(st)
        version = f"{st.st_size}:{st.st_mtime_ns}" if stat.S_ISREG(st.st_mode) else "-"
        self.append(f"{kind} {dev} {ino} {born} {version} {os.fsencode(path).hex()}\n".encode("ascii"))

    def child_env(self, *, final=False):
        st = os.fstat(self.fd)
        # A later exec with a recycled descriptor must not write into an unrelated file.
        return {"CXF_OWNER_FD": f"{self.fd}:{st.st_dev}:{st.st_ino}", "CXF_OWNER_FINAL": str(int(final))}

    @contextmanager
    def temporary_directory(self, **options):
        with tempfile.TemporaryDirectory(**options) as name:
            folder = Path(name).resolve()
            self.record("temp", folder)
            yield folder

    def close(self, *, completed=True):
        if self.fd is not None:
            try:
                if completed:
                    self.append(b"end\n")
            finally:
                os.close(self.fd)
                self.fd = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        self.close(completed=exc_type is None)


def exec_owned(owner, argv):
    os.set_inheritable(owner.fd, True)
    os.execve(argv[0], argv, dict(os.environ, **owner.child_env(final=True)))


if __name__ == "__main__":
    with Owner("cli") as lease:
        exec_owned(lease, sys.argv[1:])
