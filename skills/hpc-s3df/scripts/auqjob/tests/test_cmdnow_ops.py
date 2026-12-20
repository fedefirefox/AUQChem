# SPDX-License-Identifier: Apache-2.0
"""commandNOW generator (F10 run-once, F11 versions/expiry/superseded, F12 relay, F19 atomic + chmod 555, F21 never
overwritten) and ops: finalize (F21), wait cap (F15), doctor, clean-environment run, privacy grep."""
import json
import os
import re
import stat
import subprocess
import sys
import time
import unittest

from helpers import BIN, ROOT, Base, write
from auqjob import cmdnow, ops, util


class TestCmdnow(Base):
    def make(self, *actions, why="test"):
        d = cmdnow.Draft(self.proj)
        d.new(why, replace=True)
        for a in actions:
            d.add(a)
        return cmdnow.finalize(self.proj, self.site, "exa", "mock")

    def run_cmdnow(self, path, *args, env=None):
        e = os.environ.copy()
        e.update(env or {})
        p = subprocess.run([path] + list(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, env=e, cwd=self.proj, timeout=120)
        return p.returncode, p.stdout

    def test_F10_F11_run_once_versions_expiry(self):
        v, root, meta = self.make("auqjob submit orb")
        self.assertEqual(v, 1)
        st = os.stat(root)
        self.assertEqual(stat.S_IMODE(st.st_mode), 0o555)                    # F19: read-only, executable
        txt = open(root).read()
        for k in ("commandNOW.sh v1", "# Why:  test", "expires=", "planned against ledger=", "auqjob submit orb"):
            self.assertIn(k, txt)
        rc, out = self.run_cmdnow(root)
        self.assertEqual(rc, 0, out)
        self.assertIn("submitted exa-orb", out)
        self.assertIn("snapshot", out)                                       # ends with a read-only snapshot
        self.assertTrue(os.path.exists(os.path.join(self.proj, "logs", "commandNOW.d", "v1.done")))
        rc, out = self.run_cmdnow(root)
        self.assertEqual(rc, 1)
        self.assertIn("REFUSE: v1 already ran", out)                         # F10: the second run refuses
        rc, out = self.run_cmdnow(root, "--again")
        self.assertEqual(rc, 0, out)
        self.assertIn("skip orb/main: live job", out)                        # and even then: no duplicate job
        self.assertEqual(len([j for j in self.mstate()["jobs"]]), 1)
        ino = os.stat(root).st_ino
        v2, root2, _ = self.make("auqjob snapshot", why="second")
        self.assertEqual(v2, 2)
        self.assertNotEqual(os.stat(root2).st_ino, ino)                      # F19: new inode (mv), not rewritten
        self.assertIn("auqjob submit orb", open(os.path.join(self.proj, "logs", "commandNOW.d", "v1.sh")).read())
        rc, out = self.run_cmdnow(os.path.join(self.proj, "logs", "commandNOW.d", "v1.sh"), "--again")
        self.assertEqual(rc, 1)
        self.assertIn("superseded by v2", out)                               # F11: an old copy refuses
        rows = cmdnow.listing([self.proj])
        self.assertEqual([(r["version"], r["state"]) for r in rows], [(1, "done"), (2, "pending")])
        rc, out = self.run_cmdnow(root2)
        self.assertEqual(rc, 0, out)
        self.assertEqual(cmdnow.state(self.proj, 2)[0], "done")
        self.assertTrue(os.path.exists(os.path.join(self.proj, "logs", "commandNOW.d", "v2.log")))

    def test_F11_expired_refuses(self):
        d = cmdnow.Draft(self.proj)
        d.new("old", expires_h=-1)
        d.add("auqjob snapshot")
        v, root, meta = cmdnow.finalize(self.proj, self.site, "exa", "mock")
        rc, out = self.run_cmdnow(root)
        self.assertEqual(rc, 1)
        self.assertIn("expired", out)
        rc, out = self.run_cmdnow(root, "--force-expired")
        self.assertEqual(rc, 0, out)

    def test_actions_are_auqjob_calls_raw_is_logged(self):
        d = cmdnow.Draft(self.proj)
        d.new("x")
        with self.assertRaises(util.AuqError):
            d.add("scancel 123")
        rc, out = self.cli("cmdnow", "add", "--raw", "--", "echo", "hello")
        self.assertEqual(rc, 0, out)
        self.assertIn("what=cmdnow-raw", self.plog())
        rc, out = self.cli("cmdnow", "show")
        self.assertIn("RAW shell line", out)

    def test_add_keeps_action_options(self):
        rc, out = self.cli("cmdnow", "add", "--why", "D7 dropped", "--", "auqjob", "cancel", "12", "--name", "x",
                           "--why", "inner")
        self.assertEqual(rc, 0, out)
        d = json.load(open(os.path.join(self.proj, "logs", "commandNOW.d", "draft.json")))
        self.assertEqual(d["actions"][0]["cmd"], "auqjob cancel 12 --name x --why inner")
        self.assertEqual(d["actions"][0]["why"], "D7 dropped")

    def test_mode_detection_without_slurm(self):
        env = {"AUQ_SLURM_MODE": "", "PATH": "/usr/bin:/bin"}
        rc, out = self.cli("doctor", env=env)
        self.assertIn("mode: relay (no Slurm client here and no LOGIN_NODES", out)

    def test_stop_at_failed_action_writes_partial(self):
        v, root, _ = self.make("auqjob submit nosuchstage", "auqjob snapshot")
        rc, out = self.run_cmdnow(root)
        self.assertNotEqual(rc, 0)
        self.assertIn("STOP at action 1", out)
        self.assertEqual(cmdnow.state(self.proj, v)[0], "partial")

    def test_F12_relay_cancel_goes_to_draft(self):
        self.add_job("1234", name="exa-val", state="PENDING")
        rc, out = self.cli("--mode", "relay", "cancel", "1234", "--name", "exa-val")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.job("1234")["state"], "PENDING")               # nothing executed here
        d = json.load(open(os.path.join(self.proj, "logs", "commandNOW.d", "draft.json")))
        self.assertEqual(d["actions"][0]["cmd"], "auqjob cancel 1234 --name exa-val --states PD,R")
        self.ctl("config", 'deny=["scancel"]')                               # a refusal is not routed around
        rc, out = self.cli("cancel", "1234", "--name", "exa-val")
        self.assertNotEqual(rc, 0)
        self.assertIn("REFUSED", out)
        calls = [c for c in self.mstate()["calls"] if c[1] in ("scancel", "scontrol", "srun")]
        self.assertEqual([c[1] for c in calls], ["scancel"])                 # one attempt, no other route


class TestOps(Base):
    def test_F21_finalize_never_overwrites(self):
        u = os.path.join(self.proj, "work", "val", "g00")
        write(os.path.join(u, "result.json"), '{"a": 1}\n')
        info = ops.finalize(u, tag="t1")
        self.assertTrue(os.path.exists(info["archive"]))
        self.assertIn("result.json", info["sha256"])
        self.assertFalse(os.access(os.path.join(u, "result.json"), os.W_OK) and os.getuid() != 0)
        with self.assertRaises(util.AuqError):
            ops.finalize(u, tag="t1")
        info2 = ops.finalize(u, tag="t1", again=True)
        self.assertNotEqual(info2["archive"], info["archive"])               # _2 suffix, the first kept
        self.assertTrue(os.path.exists(info["archive"]))
        ops.finalize(u, unprotect=True)
        self.assertTrue(os.access(os.path.join(u, "result.json"), os.W_OK))

    def test_F15_wait_is_capped(self):
        t0 = time.time()
        rc = ops.wait("file:%s" % os.path.join(self.tmp, "never"), self.proj, self.site, self.shim(), max_s=3600,
                      poll=0.5)
        self.assertEqual(rc, 1)
        self.assertLess(time.time() - t0, 8)                                 # POLL_MAX_S=5 in the test site.conf
        self.assertIn("capped at POLL_MAX_S", self.out.getvalue())
        write(os.path.join(self.tmp, "flag"), "ok go\n")
        self.assertEqual(ops.wait("file:%s:go" % os.path.join(self.tmp, "flag"), self.proj, self.site, self.shim(),
                                  max_s=2, poll=0.2), 0)

    def test_wait_job_final_state_from_sacct(self):
        """A finished job is not in squeue: wait reads its end from sacct (reported "gone" before, 19 Dec 2026)."""
        w = lambda cond, mx=2: ops.wait(cond, self.proj, self.site, self.shim(), max_s=mx, poll=0.2)
        self.add_job("700", state="COMPLETED")
        self.assertEqual(w("job:700"), 0)
        self.assertIn("job 700 finished: COMPLETED", self.out.getvalue())
        self.assertEqual(w("job:700:COMPLETED"), 0)                          # was never met before
        self.add_job("701", state="FAILED", exit_code=1)
        t0 = time.time()
        self.assertEqual(w("job:701:COMPLETED", mx=5), 2)                    # cannot be met: returns at once
        self.assertLess(time.time() - t0, 2)
        self.assertIn("finished: FAILED, not COMPLETED", self.out.getvalue())
        self.add_job("702_0", state="COMPLETED")                             # arrays: every task must match
        self.add_job("702_1", state="COMPLETED")
        self.assertEqual(w("job:702:COMPLETED"), 0)
        self.add_job("703_0", state="COMPLETED")
        self.add_job("703_1", state="TIMEOUT")
        self.assertEqual(w("job:703:COMPLETED"), 2)
        self.add_job("704", state="RUNNING")                                 # still queued: the queue state counts
        self.assertEqual(w("job:704:RUNNING"), 0)
        self.assertEqual(w("job:704", mx=1), 1)
        self.assertIn("job 704 still RUNNING", self.out.getvalue())

    def test_doctor_and_clean_environment(self):
        rc, out = self.cli("doctor")
        self.assertEqual(rc, 0, out)
        self.assertIn("mode: mock", out)
        rc, out = self.cli("--mode", "relay", "doctor", "--require-slurm", "--quiet")
        self.assertEqual(rc, 1)
        env = {"HOME": os.environ.get("HOME", self.tmp), "PATH": "/usr/bin:/bin", "AUQ_HOME": self.home,
               "AUQ_MOCK_STATE": self.state, "AUQ_SLURM_MODE": "mock", "USER": "tester"}
        p = subprocess.run([sys.executable, BIN, "status"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, env=env, cwd=self.proj, timeout=60)
        self.assertEqual(p.returncode, 0, p.stdout)                          # env -i style: no inherited PYTHONPATH
        self.assertIn("Next:", p.stdout)

    def test_python_too_old_message(self):
        src = open(BIN).read()
        self.assertIn("sys.version_info < (3, 8)", src)
        compile(src, BIN, "exec")
        self.assertNotIn("f\"", src.split("from auqjob")[0])                 # the guard part has no f-strings

    def test_privacy_grep_clean(self):
        # generic site forms only (split so that this file does not match itself); names of people, user names and
        # project tokens are never written in the tree: they come from the file outside it ($AUQ_PRIVATE_PATTERNS,
        # one extended regex per line, as in tests/integration/privacy_grep.sh) and are checked only when it is set
        generic = ["/" + "sdf/", "/" + "home/", "sdf" + "iana", "lc" + "ls:", "@" + "slac",
                   "(slurm|bench|job)[-_.]" + "[0-9]{6,}"]
        private = []
        pp = self._env.get("AUQ_PRIVATE_PATTERNS", "")                    # Base.setUp drops AUQ_* from os.environ
        if pp:
            self.assertTrue(os.path.isfile(pp), "AUQ_PRIVATE_PATTERNS is set but not a file: " + pp)
            with open(pp, errors="ignore") as fh:
                private = [ln.strip() for ln in fh if ln.strip()]           # strip() also drops a CR
            self.assertTrue(private, "AUQ_PRIVATE_PATTERNS has no pattern lines: " + pp)
        pat = re.compile("|".join(generic + private), re.I)
        hits = []
        for d, _, files in os.walk(ROOT):
            if "__pycache__" in d:
                continue
            for f in files:
                p = os.path.join(d, f)
                for n, ln in enumerate(open(p, errors="ignore"), 1):
                    if pat.search(ln):
                        hits.append("%s:%d" % (p, n))
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
