# SPDX-License-Identifier: Apache-2.0
"""status / audit / resume / retire against the mock: F3, F5 (status side), F6 (WILL-TIMEOUT), F7, F10 (DUPLICATE),
F16 (three columns, done = gate PASS), F17 (SUPERSEDED), GUARD-DOWN, CMDNOW-PENDING, CLAIM-MISMATCH, relay snapshot."""
import json
import os
import time
import unittest

from helpers import Base, write
from auqjob import cmdnow, ops, status, submit


class StatusBase(Base):
    def submit(self, stage, units=None, **kw):
        return submit.submit(self.proj, stage, units, submit.Options(**kw), site=self.site, shim=self.shim())

    def orb_done(self):
        write(os.path.join(self.proj, "work", "orb", "done.txt"), "ok\n")

    def landed(self, unit, text="Happy landing\n", age_min=0):
        p = write(os.path.join(self.proj, "work", "val", unit, "out.log"), text)
        if age_min:
            t = time.time() - age_min * 60
            os.utime(p, (t, t))
        return p

    def rep(self, mode=None):
        from auqjob.slurm import Shim
        return status.collect(self.proj, self.site, Shim(self.site, self.proj, mode=mode or "mock"))

    def flags(self, rep, name):
        return [f for f in rep["flags"] if f["flag"] == name]


class TestStatusColumns(StatusBase):
    def test_F16_done_needs_gate_pass(self):
        self.orb_done()
        j = self.submit("val")[0]["job_id"]
        for i in range(3):
            self.ctl("finish", "%s_%d" % (j, i))
        self.landed("g00", "Happy landing\nPASS\n")                          # gate PASS
        self.landed("g01")                                                   # marker, gate FAIL
        rep = self.rep()                                                     # g02: exited 0, no marker
        c = rep["stages"]["val"]
        self.assertEqual((c["exited0"], c["marker"], c["gate_pass"], c["gate_fail"], c["done"]), (3, 2, 1, 1, 1))
        txt = status.format_text(rep)
        self.assertIn("exited 0 = 3, marker = 2, gate PASS = 1, gate FAIL = 1", txt)
        self.assertIn("DONE 1/6", txt)
        row = [r for r in rep["rows"] if r["unit"] == "g01"][0]
        self.assertEqual((row["sched"], row["marker"], row["gate"], row["done"]), ("COMPLETED", True, "FAIL", False))
        self.assertTrue(txt.strip().splitlines()[-1].startswith("Next: "))
        rc, out = self.cli("status", "--json")
        self.assertEqual(rc, 0, out)
        self.assertEqual(json.loads(out)["stages"]["val"]["done"], 1)

    def test_gate_none_counts_add_up(self):
        """`gate = none`: the unit is DONE and counted as "gate not needed" (it was in no gate count, 19 Dec 2026)."""
        j = self.submit("orb")[0]["job_id"]                                  # stage orb: gate = none
        self.ctl("finish", j)
        self.orb_done()
        rep = self.rep()
        c = rep["stages"]["orb"]
        self.assertEqual((c["marker"], c["gate_pass"], c["gate_fail"], c["gate_none"], c["no_gate"], c["done"]),
                         (1, 0, 0, 1, 0, 1))
        self.assertEqual(c["gate_pass"] + c["gate_fail"] + c["gate_none"] + c["no_gate"], c["marker"])
        self.assertIn("gate not needed = 1, no gate = 0 | DONE 1/1", status.format_text(rep))

    def test_F5_hung_after_done_and_stalled(self):
        self.orb_done()
        j = self.submit("val")[0]["job_id"]
        self.ctl("start", "%s_0" % j)
        self.ctl("start", "%s_1" % j)
        self.landed("g00", age_min=20)                                       # marker 20 min old, job still RUNNING
        os.makedirs(os.path.join(self.proj, "run"), exist_ok=True)
        p = write(os.path.join(self.proj, "run", "%s_1.progress" % j), "3 16 state 3\n")
        os.utime(p, (time.time() - 7200, time.time() - 7200))                # no progress for 2 h
        rep = self.rep()
        hung = self.flags(rep, "HUNG-AFTER-DONE")
        self.assertEqual([f["unit"] for f in hung], ["g00"])
        self.assertIn("auqjob cancel %s_0 --name exa-val" % j, hung[0]["action"])
        self.assertEqual([f["unit"] for f in self.flags(rep, "STALLED")], ["g01"])
        self.assertIn("HUNG-AFTER-DONE", rep["next"])                        # the most severe goes first

    def test_F6_will_timeout_and_unbudgeted(self):
        self.orb_done()
        j = self.submit("val")[0]["job_id"]
        self.ctl("start", "%s_0" % j)
        st = self.mstate()
        self.ctl("set", "%s_0" % j, "start=%d" % (st["now"] - 3 * 3600))
        write(os.path.join(self.proj, "run", "%s_0.progress" % j), "2 16 state 2\n")
        self.submit("nobudget", ["a"])
        rep = self.rep()
        wt = self.flags(rep, "WILL-TIMEOUT")
        self.assertEqual([f["unit"] for f in wt], ["g00"])
        self.assertIn("1-00:00:00", wt[0]["detail"])                         # 3 h / 2 x 16 = 24 h > 13:30:00
        self.assertEqual([f["stage"] for f in self.flags(rep, "UNBUDGETED")], ["nobudget"])

    def test_F10_duplicate(self):
        self.submit("orb")
        self.submit("orb", force_dup=True)
        rep = self.rep()
        self.assertEqual(len(self.flags(rep, "DUPLICATE")), 1)

    def test_guard_down_and_cmdnow_pending(self):
        self.submit("orb")
        rep = self.rep()
        self.assertEqual(len(self.flags(rep, "GUARD-DOWN")), 1)
        write(os.path.join(self.gdir, "heartbeat"), "now\n")                 # fresh heartbeat (< 3 x INTERVAL)
        self.assertEqual(self.flags(self.rep(), "GUARD-DOWN"), [])
        d = cmdnow.Draft(self.proj)
        d.new("test")
        d.add("auqjob snapshot")
        cmdnow.finalize(self.proj, self.site, "exa", "mock")
        self.assertEqual(len(self.flags(self.rep(), "CMDNOW-PENDING")), 1)

    def test_relay_mode_reads_snapshot(self):
        self.submit("orb")
        rep = self.rep(mode="relay")
        self.assertEqual(rep["sched_source"], "unknown")
        self.assertIn("snapshot", rep["next"])
        rc, out = self.cli("snapshot")
        self.assertEqual(rc, 0, out)
        rep = self.rep(mode="relay")
        self.assertEqual(rep["sched_source"], "snapshot")
        self.assertEqual(rep["rows"][0]["sched"], "PENDING")


class TestResumeRetire(StatusBase):
    def test_F3_preempted_resubmitted_by_resume(self):
        self.orb_done()
        j = self.submit("val")[0]["job_id"]
        self.ctl("start", "%s_4" % j)
        self.ctl("set", "%s_4" % j, "account=acctP@partA")                   # it ran on a preempt=cancel pool
        self.ctl("preempt", "%s_4" % j)
        rep = self.rep()
        pr = self.flags(rep, "PREEMPTED-NOT-RESUBMITTED")
        self.assertEqual([f["unit"] for f in pr], ["g04"])
        self.assertIn("not a time limit", pr[0]["detail"])                   # stop class from sacct State
        out = ops.resume(self.proj, site=self.site, shim=self.shim())
        self.assertEqual([r["units"] for r in out], [["g04"]])
        self.assertEqual(self.flags(self.rep(), "PREEMPTED-NOT-RESUBMITTED"), [])
        self.ctl("finish", "%s_5" % j, 4)
        write(os.path.join(self.proj, "run", "%s_5.end.json" % j), '{"rc": 4, "reason": "failed-deterministic"}\n')
        self.assertEqual(ops.resume(self.proj, site=self.site, shim=self.shim()), [])   # exit 4 never retried

    def test_resume_refuses_without_scheduler_view(self):
        from auqjob import util
        from auqjob.slurm import Shim
        with self.assertRaises(util.AuqError):
            ops.resume(self.proj, site=self.site, shim=Shim(self.site, self.proj, mode="relay"))

    def test_F7_dep_dead_and_rewire(self):
        orb = self.submit("orb")[0]["job_id"]
        val = self.submit("val", ["g00", "g01"])[0]["job_id"]
        self.ctl("start", orb)
        self.ctl("preempt", orb)                                             # input stage lost (PREEMPTED)
        rep = self.rep()
        dd = self.flags(rep, "DEP-DEAD")
        self.assertEqual(len(dd), 2)
        out = ops.resume(self.proj, site=self.site, shim=self.shim())
        stages = [r["stage"] for r in out]
        self.assertEqual(stages[0], "orb")
        new_orb = out[0]["job_id"]
        vals = [r for r in out if r["stage"] == "val"]
        self.assertTrue(vals and all(r["deps"] == ["afterok:%s" % new_orb] for r in vals))
        self.assertEqual(self.job("%s_0" % val)["state"], "CANCELLED")       # the dead chain was cancelled

    def test_F17_retire_superseded_audit_to_cmdnow(self):
        self.orb_done()
        j = self.submit("val")[0]["job_id"]
        ini = os.path.join(self.proj, "config", "stages.ini")
        write(ini, open(ini).read().replace("version = v2", "version = v3"))
        print(ops.retire(self.proj, "val", "v2", "D10 model dropped"))
        rep = self.rep()
        sup = self.flags(rep, "SUPERSEDED")
        self.assertEqual(len(sup), 6)
        reps = status.audit([self.proj], self.site, to_cmdnow=True, mode="mock")
        self.assertTrue(reps[0]["flags"])
        d = json.load(open(os.path.join(self.proj, "logs", "commandNOW.d", "draft.json")))
        cmds = [a["cmd"] for a in d["actions"]]
        self.assertIn("auqjob cancel %s_0 --name exa-val --states PD,R" % j, cmds)
        rc, out = self.cli("cancel", "%s_0" % j, "--name", "wrong-name")
        self.assertIn("skip", out)                                           # id + name guard
        self.assertEqual(self.job("%s_0" % j)["state"], "PENDING")
        rc, out = self.cli("cancel", "%s_0" % j, "--name", "exa-val")
        self.assertEqual(self.job("%s_0" % j)["state"], "CANCELLED")

    def test_claim_mismatch(self):
        self.orb_done()
        self.submit("val")
        write(os.path.join(self.proj, "PROGRESS.md"), "# progress\nval: 5 of 6 done (wrapping up)\n")
        reps = status.audit([self.proj], self.site, mode="mock")
        cm = [f for f in reps[0]["flags"] if f["flag"] == "CLAIM-MISMATCH"]
        self.assertEqual(len(cm), 1)
        self.assertIn("claimed 5", cm[0]["action"])


if __name__ == "__main__":
    unittest.main()
