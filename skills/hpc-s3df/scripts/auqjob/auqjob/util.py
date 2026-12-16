# SPDX-License-Identifier: Apache-2.0
"""Shared helpers: paths, KEY=VALUE files, Slurm time strings, atomic writes, locks, key=value event logs."""
import contextlib
import errno
import fcntl
import json
import os
import re
import shlex
import socket
import stat
import time

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
AUQJOB_DIR = os.path.dirname(PKG_DIR)                      # .../scripts/auqjob
BIN = os.path.join(AUQJOB_DIR, "bin", "auqjob")
JOB_SH = os.path.join(AUQJOB_DIR, "auqjob_job.sh")
MOCK_DIR = os.path.join(AUQJOB_DIR, "mock_slurm")
TEMPLATES = os.path.join(AUQJOB_DIR, "templates")


class AuqError(Exception):
    """A user-facing error: printed without a traceback, exit code 2 (or .rc)."""

    def __init__(self, msg, rc=2):
        Exception.__init__(self, msg)
        self.rc = rc


# ------------------------------------------------------------------------------------------------ paths
def auq_home():
    """$AUQ_HOME (site.conf, guard/, cross-project commandNOW), default ~/.auqchem."""
    h = os.environ.get("AUQ_HOME") or os.path.join(os.path.expanduser("~"), ".auqchem")
    return os.path.abspath(h)


def find_project(start=None):
    """Project root = $AUQ_PROJECT_DIR, else the nearest parent of `start` (cwd) with config/stages.ini."""
    env = os.environ.get("AUQ_PROJECT_DIR")
    if env:
        return os.path.abspath(env)
    d = os.path.abspath(start or os.getcwd())
    while True:
        if os.path.isfile(os.path.join(d, "config", "stages.ini")):
            return d
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up


def ensure_dir(p):
    os.makedirs(p, exist_ok=True)
    return p


# ------------------------------------------------------------------------------------------------ KEY=VALUE files
def strip_comment(line):
    """Remove a trailing ' # comment' (a '#' preceded by whitespace) and surrounding blanks."""
    line = line.strip()
    if line.startswith("#"):
        return ""
    return re.split(r"\s+#", line, maxsplit=1)[0].strip()


def parse_kv_text(text, source="<text>"):
    """KEY=VALUE lines (bash-readable). Returns (dict, list of (lineno, error))."""
    out, errs = {}, []
    for n, raw in enumerate(text.splitlines(), 1):
        ln = strip_comment(raw)
        if not ln:
            continue
        if ln.startswith("export "):
            ln = ln[7:].strip()
        if "=" not in ln:
            errs.append((n, "%s:%d: not KEY=VALUE: %r" % (source, n, raw.strip())))
            continue
        k, v = ln.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        if not k or " " in k:
            errs.append((n, "%s:%d: bad key %r" % (source, n, k)))
            continue
        out[k] = v
    return out, errs


def read_kv(path):
    with open(path) as f:
        return parse_kv_text(f.read(), path)


# ------------------------------------------------------------------------------------------------ time
def now():
    """Wall clock; AUQ_FAKE_NOW (epoch seconds) overrides it in tests."""
    v = os.environ.get("AUQ_FAKE_NOW")
    return float(v) if v else time.time()


def iso(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now() if t is None else t))


def stamp(t=None):
    return time.strftime("%Y%m%d_%H%M%S", time.localtime(now() if t is None else t))


def slurm_seconds(t):
    """'1-02:03:04', '02:03:04', '03:04', '45', 'UNLIMITED' -> seconds (None for unlimited/invalid)."""
    t = (t or "").strip()
    if not t or t.upper() in ("UNLIMITED", "INVALID", "NONE", "N/A", "NOT_SET"):
        return None
    try:
        if "-" in t:                             # days-hours[:minutes[:seconds]]
            a, t = t.split("-", 1)
            p = [int(x) for x in t.split(":")] + [0, 0]
            return int(a) * 86400 + p[0] * 3600 + p[1] * 60 + p[2]
        p = [int(x) for x in t.split(":")]
    except ValueError:
        return None
    if len(p) == 1:
        return p[0] * 60                         # sbatch: a bare number is minutes
    if len(p) == 2:
        return p[0] * 60 + p[1]                  # minutes:seconds
    return p[0] * 3600 + p[1] * 60 + p[2]


def elapsed_seconds(t):
    """squeue %M style ('1-02:03:04', '2:03:04', '3:04', '0:05') -> seconds."""
    t = (t or "").strip()
    if not t or t.upper() in ("INVALID", "N/A"):
        return 0
    d = 0
    if "-" in t:
        a, t = t.split("-", 1)
        d = int(a)
    parts = [int(float(x)) for x in t.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return d * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]


def fmt_slurm_time(sec):
    sec = int(round(sec))
    d, r = divmod(sec, 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    return ("%d-%02d:%02d:%02d" % (d, h, m, s)) if d else ("%02d:%02d:%02d" % (h, m, s))


def parse_hours(v):
    """'9', '1.5', '13:30:00', '2-00:00:00' -> hours (float)."""
    v = str(v).strip()
    if re.match(r"^\d+(\.\d+)?$", v):
        return float(v)
    s = slurm_seconds(v)
    return None if s is None else s / 3600.0


# ------------------------------------------------------------------------------------------------ files
def atomic_write(path, text, mode=None):
    """Write `path` via path.new + rename (running bash keeps the old inode, F19); optional chmod."""
    tmp = path + ".new"
    if os.path.exists(tmp):
        os.chmod(tmp, 0o644)
    with open(tmp, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    if mode is not None:
        os.chmod(tmp, mode)
    os.replace(tmp, path)


def archive_name(path):
    """`path` if free, else path with _2, _3 ... before the extension: never overwrite (F21)."""
    if not os.path.exists(path):
        return path
    base, ext = path, ""
    for e in (".tar.gz", ".json", ".sh", ".log", ".conf", ".tsv", ".txt"):
        if path.endswith(e):
            base, ext = path[: -len(e)], e
            break
    k = 2
    while os.path.exists("%s_%d%s" % (base, k, ext)):
        k += 1
    return "%s_%d%s" % (base, k, ext)


def write_protect(path):
    """chmod a-w on a file or a tree."""
    def ro(p):
        m = os.lstat(p).st_mode
        if not stat.S_ISLNK(m):
            os.chmod(p, m & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
    if os.path.isdir(path):
        for d, dirs, files in os.walk(path, topdown=False):
            for f in files:
                ro(os.path.join(d, f))
            ro(d)
    elif os.path.exists(path):
        ro(path)


def unprotect(path):
    def rw(p):
        m = os.lstat(p).st_mode
        if not stat.S_ISLNK(m):
            os.chmod(p, m | stat.S_IWUSR)
    if os.path.isdir(path):
        for d, dirs, files in os.walk(path):
            rw(d)
            for f in files:
                rw(os.path.join(d, f))
    elif os.path.exists(path):
        rw(path)


@contextlib.contextmanager
def flocked(path, timeout=60.0, what="lock"):
    """Exclusive flock on `path` (created). Waits up to `timeout` s, then AuqError (F10: serializes double runs)."""
    ensure_dir(os.path.dirname(path) or ".")
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    t0 = time.time()
    try:
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as e:
                if e.errno not in (errno.EAGAIN, errno.EACCES):
                    raise
                if time.time() - t0 > timeout:
                    raise AuqError("%s %s is held by another process for > %.0f s (a second run?)" % (what, path, timeout))
                time.sleep(0.2)
        yield fd
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def kv_line(level, event, **kw):
    """'2026-11-23T00:38:13 INFO event k=v ...' (values with blanks are quoted)."""
    parts = [iso(), level, event]
    for k, v in kw.items():
        if v is None:
            continue
        v = str(v)
        if v == "" or re.search(r"[\s\"']", v):
            v = json.dumps(v)
        parts.append("%s=%s" % (k, v))
    return " ".join(parts)


def parse_kv_line(line):
    """Inverse of kv_line: (ts, level, event, dict)."""
    toks = shlex.split(line)
    if len(toks) < 3:
        return None
    d = {}
    for t in toks[3:]:
        if "=" in t:
            k, v = t.split("=", 1)
            d[k] = v
    return toks[0], toks[1], toks[2], d


class EventLog(object):
    """Append-only key=value log (project logs/auqjob.log or the guard log). dry=True prints only."""

    def __init__(self, path, dry=False, echo=False):
        self.path, self.dry, self.echo = path, dry, echo

    def __call__(self, level, event, **kw):
        line = kv_line(level, event, **kw)
        if self.echo or self.dry:
            print(("[dry-run] " if self.dry else "") + line)
        if self.dry or not self.path:
            return line
        ensure_dir(os.path.dirname(self.path))
        with open(self.path, "a") as f:
            f.write(line + "\n")
        return line


def hostname():
    return socket.gethostname().split(".")[0]


def shell_join(argv):
    return " ".join(shlex.quote(str(a)) for a in argv)


def read_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, obj):
    ensure_dir(os.path.dirname(path) or ".")
    atomic_write(path, json.dumps(obj, indent=1, sort_keys=True) + "\n")


def file_age(path):
    try:
        return now() - os.stat(path).st_mtime
    except OSError:
        return None
