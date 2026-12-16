# SPDX-License-Identifier: Apache-2.0
"""Test fixtures: a throw-away AUQ_HOME + project + mock Slurm state per test (no cluster, no network)."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                       # scripts/auqjob
sys.path.insert(0, ROOT)

from auqjob import guard, siteconf, slurm, util  # noqa: E402

BIN = os.path.join(ROOT, "bin", "auqjob")
MOCK = os.path.join(ROOT, "mock_slurm", "mockslurm.py")
JOB_SH = os.path.join(ROOT, "auqjob_job.sh")

SITE = """
MAX_ARRAY_INDEX=99
MAX_TIME_DEFAULT=2-00:00:00
MAX_TIME_partA=4-00:00:00
MAX_TIME_partB=4-00:00:00
FEATURE_MEM_partA=MEM_SIZE:720GB
FEATURE_MEM_partB=MEM_SZE:480GB
PREEMPT_MODE_acctP@partA=cancel
PREEMPT_MODE_acctP@partB=cancel
QOS_acctP@partA=preemptable
QOS_acctP@partB=preemptable
DEFAULT_ASSOC=acctA@partA
POLL_MAX_S=5
RELAY_HINT=on a login node: ./commandNOW.sh
"""

GUARD = """
ASSOCS=acctA@partA acctA@partB acctP@partA acctP@partB
CAP_acctA@partA=64
CAP_acctA@partB=64
CAP_acctP@partA=64
CAP_acctP@partB=64
INTERVAL=1
MANAGED=both
PREFER_RESTART_none=acctP@partA acctA@partA acctA@partB
PREFER_RESTART_resume=acctP@partA acctA@partA
PREFER_RESTART_rerun=acctP@partA acctA@partA
"""

STAGES = """
[project]
name = exa
prefix = exa
managed = yes
assoc = acctA@partA

[orb]
script = slurm/job.slurm
cpus = 4
est_h = 0.5
restart = rerun
prio = 1
units = main
marker = work/orb/done.txt
gate = none

[val]
script = slurm/job.slurm
cpus = 16
phases = scf:1 pt2:7 xms:1
restart = none
prio = 3
array = config/tasks_val.txt
marker = work/val/{unit}/out.log:Happy landing
gate = tools/gate.sh {unit}
after = orb:ok
version = v2
retired = v1

[nobudget]
script = slurm/job.slurm
cpus = 2
restart = rerun
units = a b
gate = none

[big]
script = slurm/job.slurm
cpus = 8
est_h = 200
restart = none
units = main
"""


def write(path, text, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(textwrap.dedent(text).lstrip("\n"))
    if mode:
        os.chmod(path, mode)
    return path


class Base(unittest.TestCase):
    """Fresh AUQ_HOME, guard dir, project and mock state; os.environ patched for in-process calls."""
    stages = STAGES
    guard_conf = GUARD
    site_conf = SITE
    n_val = 6
    mock_config = None

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="auqjob_test_")
        self.home = os.path.join(self.tmp, "home")
        self.gdir = os.path.join(self.home, "guard")
        self.proj = os.path.join(self.tmp, "proj")
        self.state = os.path.join(self.tmp, "mock_state.json")
        self._env = dict(os.environ)
        for k in list(os.environ):
            if k.startswith("AUQ_") or k in ("MOLCAS_MEM", "OMP_NUM_THREADS"):
                del os.environ[k]
        os.environ.update({"AUQ_HOME": self.home, "AUQ_MOCK_STATE": self.state, "AUQ_SLURM_MODE": "mock",
                           "AUQ_PY": sys.executable, "USER": os.environ.get("USER", "tester")})
        write(os.path.join(self.home, "site.conf"), self.site_conf)
        write(os.path.join(self.gdir, "guard.conf"), self.guard_conf)
        write(os.path.join(self.proj, "config", "stages.ini"), self.stages)
        write(os.path.join(self.proj, "config", "tasks_val.txt"),
              "".join("g%02d  geometry %d\n" % (i, i) for i in range(self.n_val)))
        write(os.path.join(self.proj, "slurm", "job.slurm"), "#!/usr/bin/env bash\necho job\n", 0o755)
        write(os.path.join(self.proj, "tools", "gate.sh"), "#!/usr/bin/env bash\ngrep -q PASS work/val/$1/out.log\n", 0o755)
        cfg = os.path.join(self.tmp, "mock_config.json")
        with open(cfg, "w") as f:
            json.dump(self.mock_config or {}, f)
        self.ctl("init", cfg)
        self.site = siteconf.load()
        self.out = io.StringIO()                       # in-process prints are kept for assertions, not shown
        self._redir = contextlib.redirect_stdout(self.out)
        self._redir.__enter__()

    def tearDown(self):
        self._redir.__exit__(None, None, None)
        os.environ.clear()
        os.environ.update(self._env)
        for d, dirs, files in os.walk(self.tmp):
            for x in dirs + files:
                try:
                    os.chmod(os.path.join(d, x), 0o755)
                except OSError:
                    pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- helpers
    def ctl(self, *args):
        p = subprocess.run([sys.executable, MOCK, "ctl"] + [str(a) for a in args], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, universal_newlines=True, env=os.environ.copy())
        if p.returncode != 0:
            raise AssertionError("mock ctl %s failed: %s" % (args, p.stderr))
        return p.stdout

    def mock(self, cmd, *args, env=None):
        e = os.environ.copy()
        e.update(env or {})
        p = subprocess.run([sys.executable, os.path.join(ROOT, "mock_slurm", cmd)] + [str(a) for a in args],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=e,
                           cwd=self.proj)
        return p.returncode, p.stdout, p.stderr

    def mstate(self):
        with open(self.state) as f:
            return json.load(f)

    def job(self, key):
        return self.mstate()["jobs"][str(key)]

    def cli(self, *args, env=None, cwd=None, timeout=120):
        e = os.environ.copy()
        e.update(env or {})
        p = subprocess.run([sys.executable, BIN] + [str(a) for a in args], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, universal_newlines=True, env=e, cwd=cwd or self.proj,
                           timeout=timeout)
        return p.returncode, p.stdout

    def shim(self, **kw):
        return slurm.Shim(self.site, self.proj, mode="mock", **kw)

    def gctx(self, dry=False):
        return guard.Ctx(self.gdir, self.site, dry=dry, shim=slurm.Shim(self.site, None, mode="mock", dry_run=dry))

    def glog(self):
        p = os.path.join(self.gdir, "guard.log")
        return open(p).read() if os.path.exists(p) else ""

    def plog(self):
        p = os.path.join(self.proj, "logs", "auqjob.log")
        return open(p).read() if os.path.exists(p) else ""

    def add_job(self, key, **fields):
        """Create a mock job record directly (state, account, tag ...)."""
        st = self.mstate()
        base = dict(job_id=int(str(key).split("_")[0]), task=None, name="x", account="acctA@partA",
                    partition="partA", qos="normal", state="PENDING", reason="None", prio=1000, cpus=8,
                    time_limit=3600, submit=st["now"], start=None, end=None, deps=[], workdir=self.proj,
                    comment="", features="MEM_SIZE:720GB", begin=None, throttle=None, requeue=False,
                    kill_invalid=True, exit_code=0, runtime=None, env={}, restarts=0)
        if "_" in str(key):
            base["task"] = int(str(key).split("_")[1])
        base.update(fields)
        if base.get("state") == "RUNNING" and base.get("start") is None:
            base["start"] = st["now"]
        st["jobs"][str(key)] = base
        st["next_id"] = max(st["next_id"], base["job_id"] + 1)
        with open(self.state, "w") as f:
            json.dump(st, f)
        return base

    def tag(self, **kw):
        d = dict(p="exa", s="val", v="v2", u="g00", r="none", pr="3", b="9")
        d.update(kw)
        return slurm.make_tag(**d)

    def drop_in(self, name, text):
        return write(os.path.join(self.gdir, "overrides.d", name), text)

    def bash(self, script, env=None, timeout=60):
        e = os.environ.copy()
        e.update(env or {})
        p = subprocess.run(["bash", "-c", script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, env=e, cwd=self.proj, timeout=timeout)
        return p.returncode, p.stdout
