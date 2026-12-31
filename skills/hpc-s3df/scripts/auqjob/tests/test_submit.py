# SPDX-License-Identifier: Apache-2.0
"""auqjob submit against the mock: F1, F4, F6, F7, F8, F10, F12, F18 + dry run + tag + ledger."""
import json
import os
import threading
import unittest

from helpers import Base, write
from auqjob import ledger, submit, util


def opts(**kw):
    return submit.Options(**kw)


class TestSubmit(Base):
    def orb_done(self):
        write(os.path.join(self.proj, "work", "orb", "done.txt"), "ok\n")

    def recs(self):
        return ledger.Ledger(self.proj).records()

    def test_held_tagged_ledger(self):
        recs = submit.submit(self.proj, "orb", o=opts(), site=self.site, shim=self.shim())
        self.assertEqual(len(recs), 1)
        j = self.job(recs[0]["job_id"])
        self.assertEqual(j["prio"], 0)                                        # always --hold
        self.assertIn("auq:p=exa;s=orb;v=v1;u=main;r=rerun;pr=1;b=0.5", j["comment"])
        self.assertTrue(j["requeue"])                                         # rerun -> --requeue
        self.assertTrue(j["kill_invalid"])
        r = self.recs()[0]
        for k in ("ts", "project", "stage", "version", "units", "job_id", "assoc", "cpus", "time", "est_h",
                  "restart", "prio", "deps", "mode", "argv", "overrides", "budget"):
            self.assertIn(k, r)
        self.assertEqual(r["time"], "00:45:00")                               # 0.5 h x 1.5

    def test_no_hold_is_logged(self):
        recs = submit.submit(self.proj, "orb", o=opts(no_hold=True), site=self.site, shim=self.shim())
        self.assertNotEqual(self.job(recs[0]["job_id"])["prio"], 0)
        self.assertIn("no-hold", recs[0]["overrides"])
        self.assertIn("overrides=no-hold", self.plog())

    def test_F10_duplicate_unit_skipped(self):
        submit.submit(self.proj, "orb", o=opts(), site=self.site, shim=self.shim())
        again = submit.submit(self.proj, "orb", o=opts(), site=self.site, shim=self.shim())
        self.assertEqual(again, [])
        forced = submit.submit(self.proj, "orb", o=opts(force_dup=True), site=self.site, shim=self.shim())
        self.assertEqual(len(forced), 1)
        self.assertIn("force-dup", forced[0]["overrides"])
        self.orb_done()                                                       # marker present -> skipped
        self.ctl("finish", forced[0]["job_id"])
        self.ctl("finish", self.recs()[0]["job_id"])
        self.assertEqual(submit.submit(self.proj, "orb", o=opts(), site=self.site, shim=self.shim()), [])

    def test_F10_parallel_submits_serialized(self):
        out = []

        def go():
            out.append(submit.submit(self.proj, "orb", o=opts(), site=self.site, shim=self.shim()))
        ts = [threading.Thread(target=go) for _ in range(3)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(sum(len(x) for x in out), 1)                         # flock + dup check: one job

    def test_F1_throttle_dropped_when_managed(self):
        self.orb_done()
        recs = submit.submit(self.proj, "val", o=opts(throttle="4"), site=self.site, shim=self.shim())
        self.assertNotIn("%", [a for a in recs[0]["argv"] if a.startswith("--array")][0])
        recs = submit.submit(self.proj, "val", o=opts(throttle="4", keep_throttle=True, force_dup=True),
                             site=self.site, shim=self.shim())
        self.assertIn("--array=0-5%4", recs[0]["argv"])
        self.assertIn("keep-throttle", recs[0]["overrides"])

    def test_F8_chunks_at_max_array_index(self):
        write(os.path.join(self.proj, "config", "tasks_val.txt"), "".join("u%03d\n" % i for i in range(150)))
        self.orb_done()
        recs = submit.submit(self.proj, "val", o=opts(), site=self.site, shim=self.shim())
        self.assertEqual([len(r["units"]) for r in recs], [100, 50])
        self.assertEqual(recs[0]["array"], "0-99")
        self.assertTrue(all(r["job_id"] for r in recs))
        imap = open(recs[1]["index_map"]).read().split()
        self.assertEqual(imap[0], "u100")

    def test_F6_budget(self):
        self.orb_done()
        rec = submit.submit(self.proj, "val", o=opts(), site=self.site, shim=self.shim())[0]
        self.assertEqual((rec["time"], rec["budget"], rec["est_h"]), ("13:30:00", "ok", 9.0))
        rec = submit.submit(self.proj, "nobudget", ["a"], o=opts(), site=self.site, shim=self.shim())[0]
        self.assertEqual(rec["budget"], "UNBUDGETED")                         # no est_h
        self.assertIn("b=UNBUDGETED", self.job(rec["job_id"])["comment"])
        rec = submit.submit(self.proj, "big", o=opts(), site=self.site, shim=self.shim())[0]
        self.assertEqual((rec["budget"], rec["time"]), ("UNBUDGETED", "4-00:00:00"))  # 200 h > the limit: clamped

    def test_F6_usr1_offset_fits_short_limits(self):
        # a fixed USR1@600 on a 270 s limit (est_h 0.05 x 1.5) fired at job start, and the wrapper stopped the job
        write(os.path.join(self.proj, "config", "stages.ini"), open(os.path.join(self.proj, "config", "stages.ini")).read()
              + "\n[tiny]\nscript = slurm/job.slurm\ncpus = 1\nest_h = 0.05\nrestart = none\nunits = main\n")
        rec = submit.submit(self.proj, "tiny", o=opts(), site=self.site, shim=self.shim())[0]
        self.assertEqual(rec["time"], "00:05:00")                             # 270 s raised to the 300 s minimum
        self.assertEqual([a for a in rec["argv"] if a.startswith("--signal")], ["--signal=B:USR1@75"])
        rec = submit.submit(self.proj, "orb", o=opts(), site=self.site, shim=self.shim())[0]
        self.assertIn("--signal=B:USR1@300", rec["argv"])                     # 45 min, rerun: the nominal 300 s
        self.orb_done()
        rec = submit.submit(self.proj, "val", o=opts(), site=self.site, shim=self.shim())[0]
        self.assertIn("--signal=B:USR1@600", rec["argv"])                     # 13.5 h, none: the nominal 600 s

    def test_F6_usr1_explicit_time_and_signal(self):
        rec = submit.submit(self.proj, "orb", o=opts(time="0:03:00"), site=self.site, shim=self.shim())[0]
        self.assertEqual(rec["time"], "00:03:00")                             # an explicit --time is kept
        self.assertIn("--signal=B:USR1@60", rec["argv"])                      # the 60 s floor
        rec = submit.submit(self.proj, "orb", o=opts(force_dup=True, sbatch=["--signal=B:USR1@30"]), site=self.site,
                            shim=self.shim())[0]
        self.assertEqual([a for a in rec["argv"] if a.startswith("--signal")], ["--signal=B:USR1@30"])  # it wins

    def test_usr1_signal_offsets(self):
        f = submit.usr1_signal
        self.assertEqual(f("none", "00:04:30"), ("--signal=B:USR1@67", None))
        self.assertEqual(f("none", "13:30:00"), ("--signal=B:USR1@600", None))
        self.assertEqual(f("resume", "1-00:00:00"), ("--signal=B:USR1@600", None))
        self.assertEqual(f("rerun", "00:45:00"), ("--signal=B:USR1@300", None))
        self.assertEqual(f("rerun", "00:10:00"), ("--signal=B:USR1@150", None))
        sig, warn = f("resume", "00:02:00")
        self.assertEqual(sig, "--signal=B:USR1@60")
        self.assertIn("< 4 min", warn)
        self.assertEqual(f("none", "UNLIMITED"), ("--signal=B:USR1@600", None))

    def test_F4_restart_none_avoids_preempting_assoc(self):
        self.orb_done()
        rec = submit.submit(self.proj, "val", o=opts(assoc="acctP@partA"), site=self.site, shim=self.shim())[0]
        self.assertEqual(rec["assoc"], "acctA@partA")                         # moved off the preempt=cancel pool
        self.assertIn("--no-requeue", rec["argv"])
        write(os.path.join(self.proj, "config", "stages.ini"),
              open(os.path.join(self.proj, "config", "stages.ini")).read().replace(
                  "assoc = acctA@partA", "assoc = acctP@partB"))
        self.site.values["DEFAULT_ASSOC"] = ""                                # only preempting associations left
        with self.assertRaises(util.AuqError) as cm:
            submit.submit(self.proj, "big", o=opts(), site=self.site, shim=self.shim())
        self.assertIn("restart=none", str(cm.exception))
        rec = submit.submit(self.proj, "big", o=opts(allow_preempt=True), site=self.site, shim=self.shim())[0]
        self.assertEqual(rec["assoc"], "acctP@partB")
        self.assertIn("allow-preempt", rec["overrides"])

    def test_F7_dependencies(self):
        orb = submit.submit(self.proj, "orb", o=opts(), site=self.site, shim=self.shim())[0]
        val = submit.submit(self.proj, "val", o=opts(), site=self.site, shim=self.shim())[0]
        self.assertEqual(val["deps"], ["afterok:%s" % orb["job_id"]])
        self.assertIn("--dependency=afterok:%s" % orb["job_id"], val["argv"])
        self.ctl("finish", orb["job_id"], 1)                                  # the input stage failed
        with self.assertRaises(util.AuqError) as cm:
            submit.submit(self.proj, "val", o=opts(force_dup=True), site=self.site, shim=self.shim())
        self.assertIn("DEP-DEAD", str(cm.exception))
        rec = submit.submit(self.proj, "val", o=opts(force_dup=True, after=["none"]), site=self.site,
                            shim=self.shim())[0]
        self.assertEqual(rec["deps"], [])
        self.assertIn("after-none", rec["overrides"])

    def test_F18_env_scrub(self):
        os.environ["MOLCAS_MEM"] = "8000"
        os.environ["OMP_NUM_THREADS"] = "1"
        try:
            rec = submit.submit(self.proj, "orb", o=opts(), site=self.site, shim=self.shim())[0]
        finally:
            del os.environ["MOLCAS_MEM"], os.environ["OMP_NUM_THREADS"]
        env = self.job(rec["job_id"])["env"]
        self.assertNotIn("MOLCAS_MEM", env)
        self.assertNotIn("OMP_NUM_THREADS", env)
        self.assertIn("AUQ_ENV_FILE", env)
        self.assertIn("OMP_NUM_THREADS", env["AUQ_SCRUB"].split(":"))       # cleared again inside the job
        text = open(rec["env_file"]).read()
        self.assertIn("AUQ_STAGE=orb", text)

    def test_dry_run_writes_nothing(self):
        rc, out = self.cli("submit", "orb", "--dry-run")
        self.assertEqual(rc, 0, out)
        self.assertIn("[dry-run] sbatch --parsable --hold", out)
        self.assertIn("[dry-run] ledger record", out)
        self.assertFalse(os.path.exists(os.path.join(self.proj, "logs")))
        self.assertEqual(self.mstate()["jobs"], {})

    def test_F12_relay_mode_drafts(self):
        rc, out = self.cli("--mode", "relay", "submit", "orb")
        self.assertEqual(rc, 0, out)
        d = json.load(open(os.path.join(self.proj, "logs", "commandNOW.d", "draft.json")))
        self.assertEqual(d["actions"][0]["cmd"], "auqjob submit orb")
        self.assertEqual(self.mstate()["jobs"], {})

    def test_submission_failed_is_loud(self):
        self.ctl("config", 'deny=["sbatch"]')
        with self.assertRaises(util.AuqError) as cm:
            submit.submit(self.proj, "orb", o=opts(), site=self.site, shim=self.shim())
        self.assertIn("REFUSED", str(cm.exception))                           # refusal -> draft, no other route
        d = json.load(open(os.path.join(self.proj, "logs", "commandNOW.d", "draft.json")))
        self.assertTrue(d["actions"][0]["cmd"].startswith("auqjob submit orb"))
        self.ctl("config", "deny=[]")
        write(os.path.join(self.proj, "config", "stages.ini"),
              open(os.path.join(self.proj, "config", "stages.ini")).read().replace("assoc = acctA@partA",
                                                                                     "assoc = nosuch@partA"))
        with self.assertRaises(util.AuqError) as cm:
            submit.submit(self.proj, "orb", o=opts(), site=self.site, shim=self.shim())
        self.assertIn("SUBMISSION FAILED", str(cm.exception))
        self.assertEqual(self.recs(), [])


if __name__ == "__main__":
    unittest.main()
