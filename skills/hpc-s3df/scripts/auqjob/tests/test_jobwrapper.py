# SPDX-License-Identifier: Apache-2.0
"""auqjob_job.sh with fake programs: F5 (hang after the marker; never SIGSTOP; heartbeat dies with the job),
stall -> TERM group (KILL if ignored), retries -> exit 4, USR1 -> exit 75 (F6), deadline, missing input -> 3."""
import json
import os
import re
import signal
import subprocess
import time
import unittest

from helpers import JOB_SH, ROOT, Base, write

FAKE_SHARC = """#!/usr/bin/env bash
# fake sharc.x: writes output.lis steps up to $FAKE_T fs; fails on the first call if $FAKE_FAIL_FIRST is set
n=$(cat calls 2>/dev/null || echo 0); echo $((n+1)) > calls
if [[ -n ${FAKE_FAIL_FIRST:-} && $n == 0 ]]; then touch restart.ctrl output.dat; exit 1; fi
for s in $(seq 0 $(( FAKE_T * 2 ))); do echo "$s $(awk -v s=$s 'BEGIN{print s/2}') a b c d e" >> output.lis; done
touch output.dat
"""

SCRIPT = """#!/usr/bin/env bash
source "$AUQ_JOB_SH"
auq_begin
auq_set_unit; unit=$AUQ_UNIT_VALUE
[[ -n ${NEED:-} ]] && auq_need "$NEED"
auq_run --name main -- "$@"
auq_end 0 done
"""


class TestJobWrapper(Base):
    def setUp(self):
        Base.setUp(self)
        self.script = write(os.path.join(self.proj, "slurm", "t.slurm"), SCRIPT, 0o755)
        self.env = {"AUQ_JOB_SH": JOB_SH, "SLURM_JOB_ID": "777", "SLURM_SUBMIT_DIR": self.proj,
                    "AUQ_PROJECT_DIR": self.proj, "AUQ_POLL_S": "0.2", "AUQ_HB_S": "0.3", "AUQ_KILL_GRACE_S": "2",
                    "AUQ_GRACE_MIN": "0.03", "AUQ_STALL_MIN": "0", "AUQ_RETRIES": "1", "AUQ_UNIT": "u1",
                    "AUQ_RESTART": "none", "AUQ_MARKER": "", "AUQ_PROGRESS": "", "SLURM_CPUS_PER_TASK": "2",
                    "PYTHONDONTWRITEBYTECODE": "1"}   # no __pycache__ in the plugin tree (release check)
        self.run_dir = os.path.join(self.proj, "run")

    def run_job(self, cmd, timeout=60, **env):
        e = os.environ.copy()
        e.update(self.env)
        e.update({k: str(v) for k, v in env.items()})
        p = subprocess.run(["bash", self.script, "bash", "-c", cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, env=e, cwd=self.proj, timeout=timeout)
        return p.returncode, p.stdout

    def end(self, key="777"):
        return json.load(open(os.path.join(self.run_dir, key + ".end.json")))

    def alive(self, pidfile):
        try:
            os.kill(int(open(pidfile).read().strip()), 0)
            return True
        except (OSError, ValueError):
            return False

    def test_site_set_thread_counts_cleared_in_the_job(self):
        """A site that sets OMP_NUM_THREADS in every job (ETH Euler) must not leak it into the stage (19 Dec 2026);
        the stage's own `export =` values (env file) are kept, and jobs without AUQ_SCRUB are unchanged."""
        envf = write(os.path.join(self.tmp, "stage.env"), "export MKL_NUM_THREADS=3\n")
        show = 'echo "SEEN OMP=${OMP_NUM_THREADS:-unset} MEM=${MOLCAS_MEM:-unset} MKL=${MKL_NUM_THREADS:-unset}"'
        site = {"OMP_NUM_THREADS": 48, "MOLCAS_MEM": 8000, "AUQ_ENV_FILE": envf}
        rc, out = self.run_job(show, AUQ_SCRUB="MOLCAS_MEM:OMP_NUM_THREADS:MKL_NUM_THREADS", **site)
        self.assertEqual(rc, 0, out)
        self.assertIn("SEEN OMP=unset MEM=unset MKL=3", out)
        self.assertIn("cleared from the job environment", out)
        self.assertIn("OMP_NUM_THREADS=48", out)
        rc, out = self.run_job(show, **site)                                 # submitted before AUQ_SCRUB existed
        self.assertEqual(rc, 0, out)
        self.assertIn("SEEN OMP=48 MEM=8000 MKL=3", out)
        self.assertNotIn("cleared from the job environment", out)
        for scrub in (None, "OMP_NUM_THREADS"):                             # sourced under set -u (run_trajectory.slurm)
            e = dict(os.environ, AUQ_JOB_SH=JOB_SH, OMP_NUM_THREADS="48")
            e.pop("AUQ_SCRUB", None)
            if scrub:
                e["AUQ_SCRUB"] = scrub
            p = subprocess.run(["bash", "-c", 'set -euo pipefail; source "$AUQ_JOB_SH"; echo "OK ${OMP_NUM_THREADS:-unset}"'],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, env=e, timeout=30)
            self.assertEqual(p.returncode, 0, p.stdout)
            self.assertIn("OK %s" % ("unset" if scrub else "48"), p.stdout)

    def test_F5_hang_after_marker_ended_as_done(self):
        pidf = os.path.join(self.tmp, "prog.pid")
        cmd = "echo $$ > %s; mkdir -p work; echo 'Happy landing' > work/out.log; sleep 300" % pidf
        t0 = time.time()
        rc, out = self.run_job(cmd, AUQ_MARKER="work/out.log:Happy landing")
        self.assertEqual(rc, 0, out)
        self.assertLess(time.time() - t0, 30)
        self.assertIn("HUNG-AFTER-DONE", out)
        self.assertEqual(self.end()["reason"], "done")
        self.assertFalse(self.alive(pidf))                                   # the hung program is gone
        hb = os.path.join(self.run_dir, "777.hb")
        m = os.stat(hb).st_mtime
        time.sleep(1.0)
        self.assertEqual(os.stat(hb).st_mtime, m)                            # the heartbeat died with the job

    def test_F5_term_ignored_then_kill(self):
        pidf = os.path.join(self.tmp, "prog.pid")
        cmd = "trap '' TERM; echo $$ > %s; mkdir -p work; echo 'Happy landing' > work/out.log; " \
              "while :; do sleep 0.2; done" % pidf
        rc, out = self.run_job(cmd, AUQ_MARKER="work/out.log:Happy landing")
        self.assertEqual(rc, 0, out)
        self.assertIn("still alive after TERM: KILL", out)
        self.assertFalse(self.alive(pidf))

    def test_F5_never_sigstop_in_code(self):
        bad = re.compile(r"(kill\s+-(STOP|SIGSTOP|19)\b|signal\.SIGSTOP|SIGTSTP|kill\s+-s\s+STOP)")
        for d, _, files in os.walk(ROOT):
            if "/tests" in d:
                continue
            for f in files:
                p = os.path.join(d, f)
                if f.endswith((".py", ".sh", ".slurm")) or os.access(p, os.X_OK):
                    for n, ln in enumerate(open(p, errors="ignore"), 1):
                        code = ln.split("#")[0]
                        self.assertIsNone(bad.search(code), "%s:%d sends STOP: %s" % (p, n, ln.strip()))

    def test_stall_term_group_retry_then_75(self):
        rc, out = self.run_job("sleep 300", AUQ_STALL_MIN="0.03", AUQ_RETRIES="1")
        self.assertEqual(rc, 75, out)
        self.assertEqual(out.count("STALLED"), 2)                            # first attempt + one retry
        self.assertEqual(self.end()["reason"], "stalled")

    def test_return_mode_hands_rc_to_the_caller(self):
        # --return (callers with their own retry policy, e.g. run_molcas.sh): stall -> 75, failure -> rc, job goes on
        script = write(os.path.join(self.proj, "slurm", "r.slurm"),
                       'source "$AUQ_JOB_SH"\nauq_begin\nrc=0; auq_run --return --retries 0 -- "$@" || rc=$?\n'
                       'echo "caller got rc=$rc"\nauq_end 0 done\n', 0o755)
        for cmd, want, stall in (("sleep 300", 75, "0.03"), ("exit 3", 3, "0")):
            e = os.environ.copy()
            e.update(self.env)
            e.update({"AUQ_STALL_MIN": stall})
            p = subprocess.run(["bash", script, "bash", "-c", cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               universal_newlines=True, env=e, cwd=self.proj, timeout=60)
            self.assertEqual(p.returncode, 0, p.stdout)
            self.assertIn("caller got rc=%d" % want, p.stdout)
            self.assertEqual(self.end()["reason"], "done")

    def test_progress_keeps_it_alive(self):
        cmd = "mkdir -p work; for i in $(seq 12); do touch work/p.status; sleep 0.25; done; " \
              "echo 'Happy landing' > work/out.log"
        rc, out = self.run_job(cmd, AUQ_STALL_MIN="0.02", AUQ_PROGRESS="work/*.status",
                               AUQ_MARKER="work/out.log:Happy landing")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("STALLED", out)

    def test_deterministic_failure_exit_4(self):
        rc, out = self.run_job("exit 1", AUQ_RETRIES="1")
        self.assertEqual(rc, 4, out)
        self.assertIn("attempt 2:", out)
        self.assertNotIn("attempt 3:", out)
        self.assertEqual(self.end()["reason"], "failed-deterministic")

    def test_retry_then_success(self):
        cnt = os.path.join(self.tmp, "n")
        cmd = "n=$(cat %s 2>/dev/null || echo 0); echo $((n+1)) > %s; [[ $n -ge 1 ]]" % (cnt, cnt)
        rc, out = self.run_job(cmd, AUQ_RETRIES="2")
        self.assertEqual(rc, 0, out)
        self.assertEqual(open(cnt).read().strip(), "2")

    def test_exit0_without_marker_is_a_failure(self):
        rc, out = self.run_job("true", AUQ_RETRIES="0", AUQ_MARKER="work/out.log:Happy landing")
        self.assertEqual(rc, 4, out)
        self.assertIn("marker", out)

    def test_F6_usr1_timelimit_exit_75(self):
        e = os.environ.copy()
        e.update(self.env)
        p = subprocess.Popen(["bash", self.script, "bash", "-c", "sleep 300"], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, universal_newlines=True, env=e, cwd=self.proj)
        for _ in range(100):
            if os.path.exists(os.path.join(self.run_dir, "777.main.pgid")):
                break
            time.sleep(0.1)
        time.sleep(0.5)
        os.kill(p.pid, signal.SIGUSR1)                                       # what --signal=B:USR1@600 sends
        out, _ = p.communicate(timeout=30)
        self.assertEqual(p.returncode, 75, out)
        self.assertTrue(os.path.exists(os.path.join(self.run_dir, "777.timelimit")))
        self.assertIn("TIMELIMIT-LOST", out)                                 # restart=none
        self.assertEqual(self.end()["reason"], "timelimit")

    def test_deadline_file(self):
        os.makedirs(self.run_dir, exist_ok=True)
        write(os.path.join(self.run_dir, "777.deadline"), "%d\n" % (time.time() - 5))
        rc, out = self.run_job("sleep 300")
        self.assertEqual(rc, 75, out)
        self.assertIn("DEADLINE", out)

    def test_term_from_scancel(self):
        e = os.environ.copy()
        e.update(self.env)
        p = subprocess.Popen(["bash", self.script, "bash", "-c", "sleep 300"], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, universal_newlines=True, env=e, cwd=self.proj)
        time.sleep(1.0)
        os.kill(p.pid, signal.SIGTERM)
        out, _ = p.communicate(timeout=30)
        self.assertEqual(p.returncode, 75, out)
        self.assertEqual(self.end()["reason"], "signal-term")

    def sharc(self, t, **env):
        traj = os.path.join(self.proj, "work", "traj", "t001")
        write(os.path.join(traj, "input"), "tmax 10\nstepsize 0.5\n")
        write(os.path.join(traj, "QM", "MOLCAS.resources"), "ncpu 1\n")
        fake = write(os.path.join(self.tmp, "sharc.x"), FAKE_SHARC, 0o755)
        tmpl = os.path.join(ROOT, "templates", "sharc_trajectory.slurm")
        e = os.environ.copy()
        e.update(self.env)
        e.update({"AUQ_UNIT": "work/traj/t001", "SHARC_X": fake, "FAKE_T": str(t), "AUQ_RETRIES": "2"})
        e.update(env)
        p = subprocess.run(["bash", tmpl], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                           env=e, cwd=self.proj, timeout=60)
        return p.returncode, p.stdout, traj

    def test_sharc_template_done_incomplete_retry(self):
        rc, out, traj = self.sharc(10)
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.exists(os.path.join(traj, "DONE.json")))
        os.remove(os.path.join(traj, "DONE.json"))
        os.remove(os.path.join(traj, "output.lis"))
        rc, out, traj = self.sharc(5)                                        # stopped before tmax
        self.assertEqual(rc, 75, out)
        for f in ("output.lis", "calls", "output.dat"):
            os.remove(os.path.join(traj, f))
        rc, out, traj = self.sharc(10, FAKE_FAIL_FIRST="1")                  # crash, then continue from restart
        self.assertEqual(rc, 0, out)
        self.assertTrue(open(os.path.join(traj, "input")).read().startswith("restart"))

    def test_stage_array_template(self):
        bindir = os.path.join(self.tmp, "bin")
        write(os.path.join(bindir, "pymolcas"), "#!/usr/bin/env bash\necho \"MEM=$MOLCAS_MEM\"; echo 'Happy landing'\n", 0o755)
        imap = write(os.path.join(self.proj, "logs", "imap.txt"), "g00\ng01\n")
        tmpl = os.path.join(ROOT, "templates", "stage_array.slurm")
        e = os.environ.copy()
        e.update(self.env)
        e.update({"AUQ_UNIT": "", "AUQ_INDEX_MAP": imap, "SLURM_ARRAY_JOB_ID": "50", "SLURM_ARRAY_TASK_ID": "1",
                  "AUQ_STAGE": "val", "AUQ_MARKER": "work/val/{unit}/out.log:Happy landing", "MOLCAS_MEM": "8000",
                  "PATH": bindir + os.pathsep + e["PATH"]})
        run = lambda: subprocess.run(["bash", tmpl], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     universal_newlines=True, env=e, cwd=self.proj, timeout=60)
        p = run()
        self.assertEqual(p.returncode, 3, p.stdout)                          # input missing
        write(os.path.join(self.proj, "work", "val", "g01", "input.inp"), "&GATEWAY\n")
        p = run()
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("MEM=48000", open(os.path.join(self.proj, "work", "val", "g01", "out.log")).read())
        p = run()
        self.assertIn("marker already present", p.stdout)                    # idempotent

    def test_missing_input_exit_3_and_index_map(self):
        rc, out = self.run_job("true", NEED="work/nope.inp")
        self.assertEqual(rc, 3, out)
        self.assertEqual(self.end()["reason"], "input-missing")
        imap = write(os.path.join(self.proj, "logs", "imap.txt"), "a01\nb02\nc03\n")
        env = dict(AUQ_UNIT="", AUQ_INDEX_MAP=imap, SLURM_ARRAY_JOB_ID="900", SLURM_ARRAY_TASK_ID="1")
        rc, out = self.run_job("echo unit-is-$AUQ_UNIT_VALUE", **env)
        self.assertEqual(rc, 0, out)
        info = json.load(open(os.path.join(self.run_dir, "900_1.json")))
        self.assertEqual(info["job"], "900_1")
        env["SLURM_ARRAY_TASK_ID"] = "7"
        rc, out = self.run_job("true", **env)
        self.assertEqual(rc, 3, out)                                         # no unit for task 7


if __name__ == "__main__":
    unittest.main()
