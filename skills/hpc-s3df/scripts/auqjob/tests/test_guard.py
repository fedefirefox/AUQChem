# SPDX-License-Identifier: Apache-2.0
"""auqjob guard against the mock: F1, F2, F4, F9, F13, F14, F20, F21 (log rotation), F22 (empty limit lookup), legacy
config, loop/ALERT/stop."""
import json
import os
import subprocess
import sys
import time
import unittest

from helpers import BIN, Base, write
from auqjob import guard, util


class GuardBase(Base):
    mock_config = {"autostart": False}

    def held(self, key, cpus=16, r="none", pr=3, account="acctA@partA", part="partA", name="exa-val", **kw):
        return self.add_job(key, cpus=cpus, prio=0, reason="JobHeldUser", account=account, partition=part,
                            features="MEM_SIZE:720GB" if part == "partA" else "MEM_SZE:480GB", name=name,
                            comment=self.tag(r=r, pr=str(pr)), requeue=(r != "none"), **kw)

    def cycle(self, explain=None, dry=False):
        return guard.cycle(self.gctx(dry=dry), explain=explain)


class TestGuardRouting(GuardBase):
    def test_holds_new_pending_and_releases_within_cap(self):
        for i in range(5):
            self.add_job("100%d" % i, cpus=16, comment=self.tag(r="none"), name="exa-val")
        rep = self.cycle()
        self.assertEqual(rep["held_new"], 5)
        self.assertIn("ACT act=hold n=5", self.glog())
        rep = self.cycle()                                                   # next cycle: 4 x 16 = 64 per pool
        self.assertEqual(rep["released_now"], 5)
        accts = sorted(j["account"] for j in self.mstate()["jobs"].values() if j["prio"] != 0)
        self.assertEqual(accts, ["acctA@partA"] * 4 + ["acctA@partB"])      # the 5th moved to the next pool
        self.assertEqual(rep["pools"]["acctA@partA"]["committed"], 64)

    def test_F4_restart_none_never_to_preempt_cancel(self):
        self.held("2000", r="none")
        rep = self.cycle(explain="2000")
        j = self.job("2000")
        self.assertEqual(j["account"], "acctA@partA")                        # first route entry acctP@partA skipped
        self.assertNotEqual(j["prio"], 0)
        self.assertTrue(any("PREEMPT_MODE=cancel and restart=none" in x for x in rep["trace"]["2000"]))
        self.held("2001", r="resume")                                        # restartable: preemptable pool first
        self.cycle()
        self.assertEqual((self.job("2001")["account"], self.job("2001")["qos"]), ("acctP@partA", "preemptable"))

    def test_F4_overcap_never_requeues_restart_none(self):
        self.add_job("3000", cpus=48, state="RUNNING", comment=self.tag(r="none"), name="exa-pt2")
        self.add_job("3001", cpus=32, state="RUNNING", comment=self.tag(r="resume"), name="exa-traj", requeue=True)
        write(os.path.join(self.gdir, "guard.conf"), self.guard_conf.replace("CAP_acctA@partA=64", "CAP_acctA@partA=40"))
        self.cycle()
        self.assertEqual(self.job("3000")["state"], "RUNNING")               # protected
        self.assertEqual((self.job("3001")["state"], self.job("3001")["prio"]), ("PENDING", 0))   # requeued + held
        log = self.glog()
        self.assertIn("act=requeue id=3001", log)
        self.assertIn("OVERCAP-PROTECTED", log)
        self.assertNotIn("id=3000 name=exa-pt2 pool", log.split("OVERCAP")[0])

    def _empty_lookup_ctx(self):
        ctx = self.gctx()
        ro = ctx.shim.ro
        ctx.shim.ro = lambda name, args, timeout=120: ((0, "", "") if args[:2] == ["show", "assoc_mgr"]
                                                         else ro(name, args, timeout))
        return ctx

    def test_F22_empty_limit_lookup_never_means_cap_zero(self):
        write(os.path.join(self.gdir, "guard.conf"), self.guard_conf.replace("CAP_acctA@partA=64", "PCT_acctA@partA=100"))
        self.add_job("3101", cpus=32, state="RUNNING", comment=self.tag(r="resume"), name="exa-traj", requeue=True)
        lg = os.path.join(self.gdir, "limits_last_good.json")
        self.cycle()                                                         # live lookup (mock: 240) -> remembered
        self.assertEqual(util.read_json(lg, {}).get("acctA@partA"), 240)
        guard.cycle(self._empty_lookup_ctx())                                # empty answer: the last good limit is used
        self.assertEqual(self.job("3101")["state"], "RUNNING")
        self.assertIn("limit-lookup-empty", self.glog())
        os.remove(lg)
        guard.cycle(self._empty_lookup_ctx())                                # no limit known at all: pool left alone
        self.assertEqual(self.job("3101")["state"], "RUNNING")               # pre-F22 code: cap 0 -> requeued
        self.assertNotIn("act=requeue id=3101", self.glog())

    def test_F1_F2_wait_ok_reasons_not_stale_not_committed(self):
        for i in range(4):
            self.held("4000_%d" % i, r="rerun", account="acctA@partA", throttle=2)
        write(os.path.join(self.gdir, "guard.conf"),
              self.guard_conf + "PREFER_RESTART_rerun=acctA@partA\n")
        self.cycle()                                                         # releases 4 x 16 = 64 = cap
        self.ctl("set", "4000", "reason=JobArrayTaskLimit")
        self.ctl("set", "4000_3", "reason=BeginTime")
        self.ctl("advance", 2000)                                            # > STALE_S, > BLOCKED_GRACE_S
        self.ctl("set", "4000", "reason=JobArrayTaskLimit")
        self.ctl("set", "4000_3", "reason=BeginTime")
        self.held("4001", r="rerun")
        rep = self.cycle()
        log = self.glog()
        self.assertNotIn("WARN avoid", log)                                  # F1/F2: not re-held, not avoided
        self.assertEqual(rep["pools"]["acctA@partA"]["committed"], 16)       # only the new release is committed
        self.assertNotEqual(self.job("4001")["prio"], 0)                     # it got the "throttled" cores

    def test_blocked_reason_rehold_and_avoid(self):
        self.held("5000", r="none")
        self.cycle()
        self.ctl("advance", 200)
        self.ctl("set", "5000", "reason=BadConstraints")
        self.cycle()
        self.assertIn("WARN avoid id=5000", self.glog())                     # re-held, association avoided ...
        self.assertEqual(self.job("5000")["account"], "acctA@partB")         # ... and routed to the next one
        st = json.load(open(os.path.join(self.gdir, "state.json")))
        self.assertIn("5000|acctA@partA", st["avoid"])

    def test_dead_dependency_never_released(self):
        self.add_job("5500", state="FAILED", exit_code=1, end=1)
        self.held("5501", deps=[["afterok", "5500"]])
        rep = self.cycle()
        self.assertEqual(self.job("5501")["prio"], 0)
        self.assertIn("5501", rep["dead"])
        self.assertIn("WARN dead id=5501", self.glog())

    def test_F9_move_read_back(self):
        self.held("6000", r="rerun", account="acctA@partB", part="partB")
        self.ctl("config", 'ignore_updates=["6000"]')
        self.cycle()
        self.assertEqual(self.job("6000")["prio"], 0)                        # no release after a failed move
        self.assertIn("MOVE-NOT-APPLIED id=6000", self.glog())
        self.held("6001", r="rerun", account="acctA@partB", part="partB")
        self.cycle()
        j = self.job("6001")
        self.assertEqual((j["account"], j["partition"], j["qos"]), ("acctP@partA", "partA", "preemptable"))
        self.assertNotIn("MEM_SZE", j["features"])                           # memory tag stripped on the move
        self.ctl("config", "autostart=true")
        self.ctl("advance", 1)
        self.assertEqual(self.job("6001")["state"], "RUNNING")               # no BadConstraints


class TestGuardQosIdentity(GuardBase):
    """An explicit '^normal' route lost its released jobs from the accounting in the next cycle (assoc_key drops
    'normal', assoc_matches compared strings): 64 -> 128 cores against a 64-core cap. Released cores are counted from
    the mock state, independently of the guard's report."""
    guard_conf = "ASSOCS=acctA@partA^normal\nCAP_acctA@partA^normal=64\nMANAGED=both\nINTERVAL=1\n"

    def released(self, qos=None):
        return sum(j["cpus"] for j in self.mstate()["jobs"].values()
                   if j["prio"] > 0 and j["state"] == "PENDING" and (qos is None or j["qos"] == qos))

    def test_explicit_normal_route_keeps_its_released_jobs(self):
        for i in range(8):
            self.held("710%d" % i, r="none")                                # actual QoS normal
        for _ in range(2):
            rep = self.cycle()
            self.assertEqual(self.released(), 64)
            self.assertEqual(rep["pools"]["acctA@partA^normal"]["committed"], 64)

    def test_explicit_normal_route_and_non_normal_jobs(self):
        for i in range(8):
            self.held("720%d" % i, r="none", qos="urgent")                  # incompatible with the route
        for _ in range(2):
            rep = self.cycle()
            self.assertLessEqual(self.released(), 64)
            self.assertEqual(self.released(), self.released("normal"))      # only after a verified move to normal
            self.assertEqual(rep["pools"]["acctA@partA^normal"]["committed"], self.released())

    def test_missing_qos_counted_conservatively(self):
        self.add_job("7300", cpus=32, prio=1000, state="RUNNING", qos="", name="exa-val", comment=self.tag(r="none"))
        for i in range(4):
            self.held("731%d" % i, r="none")
        for _ in range(2):
            rep = self.cycle()
            self.assertEqual(rep["pools"]["acctA@partA^normal"]["run"], 32)  # the job without a QoS still counts
            self.assertEqual(self.released(), 32)


class TestGuardOverlappingRoutes(GuardBase):
    """A bare route and a QoS-specific route on the same base: each job counts in its most specific pool, whatever the
    order in ASSOCS (before: the first match, so the bare pool was charged for '^urgent' jobs and the urgent pool
    looked empty)."""
    guard_conf = ("ASSOCS=acctA@partA acctA@partA^urgent\nCAP_acctA@partA=64\nCAP_acctA@partA^urgent=32\n"
                  "MANAGED=both\nINTERVAL=1\n")

    def test_overlapping_routes_give_disjoint_pools(self):
        for i in range(2):
            self.add_job("740%d" % i, cpus=16, prio=1000, state="RUNNING", qos="urgent", name="exa-val",
                         comment=self.tag(r="none"))
        for i in range(8):
            self.held("741%d" % i, r="none")
        for _ in range(2):
            rep = self.cycle()
            pend = [j for j in self.mstate()["jobs"].values() if j["prio"] > 0 and j["state"] == "PENDING"]
            self.assertEqual(sum(j["cpus"] for j in pend if j["qos"] == "normal"), 64)
            self.assertEqual(sum(j["cpus"] for j in pend if j["qos"] == "urgent"), 0)   # urgent pool full (32/32)
            self.assertEqual(rep["pools"]["acctA@partA^urgent"]["run"], 32)
            self.assertEqual(rep["pools"]["acctA@partA"]["run"], 0)


class TestGuardOperator(GuardBase):
    def test_F13_first_keep_clear_avoid_via_drop_ins(self):
        write(os.path.join(self.gdir, "guard.conf"), self.guard_conf.replace("CAP_acctA@partA=64", "CAP_acctA@partA=16")
              + "PREFER_RESTART_none=acctA@partA\n")
        self.held("7000")
        self.held("7001")
        rc, out = self.cli("guard", "first", "7001")
        self.assertEqual(rc, 0, out)
        self.cycle()
        self.assertNotEqual(self.job("7001")["prio"], 0)                     # first-listed before the older job
        self.assertEqual(self.job("7000")["prio"], 0)
        self.held("7002", cpus=1)
        rc, out = self.cli("guard", "keep", "7002")
        write(os.path.join(self.gdir, "guard.conf"), self.guard_conf + "PREFER_RESTART_none=acctA@partB\n")
        self.cycle()
        self.assertEqual(self.job("7002")["prio"], 0)                        # kept held
        rc, out = self.cli("guard", "keep", "7002", "until", os.path.join(self.proj, "flag.txt"), "go", "now")
        write(os.path.join(self.proj, "flag.txt"), "ready: go now\n")
        self.cycle()
        self.assertNotEqual(self.job("7002")["prio"], 0)                     # condition true -> released
        st = json.load(open(os.path.join(self.gdir, "state.json")))
        st["avoid"]["7000|acctA@partA"] = self.mstate()["now"]
        json.dump(st, open(os.path.join(self.gdir, "state.json"), "w"))
        rc, out = self.cli("guard", "clear-avoid", "7000")
        self.cycle()
        st = json.load(open(os.path.join(self.gdir, "state.json")))
        self.assertNotIn("7000|acctA@partA", st["avoid"])
        self.assertIn("act=clear-avoid id=7000", self.glog())
        left = os.listdir(os.path.join(self.gdir, "overrides.d"))
        self.assertFalse([f for f in left if f.startswith("clear_avoid") and f.endswith(".conf")])   # consumed

    def test_F14_bad_config_rejected_last_good_kept(self):
        self.held("8000")
        self.cycle()
        write(os.path.join(self.gdir, "guard.conf"), self.guard_conf + "PCT_acctA@partA=abc\nCAP_PCT=300\n")
        self.held("8001")
        rep = self.cycle()                                                   # still enforcing with the last good
        self.assertTrue(rep["ok"])
        self.assertIn("CONFIG-REJECTED", self.glog())
        self.assertNotEqual(self.job("8001")["prio"], 0)
        rc, out = self.cli("guard", "check-config")
        self.assertEqual(rc, 1)
        self.assertIn("REJECTED", out)

    def test_F14_no_valid_config_does_nothing(self):
        write(os.path.join(self.gdir, "guard.conf"), "ASSOCS=\n")
        self.held("8100")
        with self.assertRaises(util.AuqError):
            self.cycle()
        self.assertEqual(self.job("8100")["prio"], 0)

    def test_F20_budget_pool(self):
        write(os.path.join(self.gdir, "guard.conf"), self.guard_conf + "PREFER_RESTART_none=acctA@partA\n"
              "BUDGET_exb=acctA@partA:32\n")
        self.add_job("9000", cpus=64, state="RUNNING", comment=self.tag(r="none"))          # main pool full
        self.add_job("9001", cpus=16, prio=0, reason="JobHeldUser", comment=self.tag(p="exb", r="none"))
        self.add_job("9002", cpus=16, prio=0, reason="JobHeldUser", comment=self.tag(p="exb", r="none"))
        self.add_job("9003", cpus=16, prio=0, reason="JobHeldUser", comment=self.tag(p="exb", r="none"))
        self.held("9004")
        rep = self.cycle()
        self.assertEqual([self.job(k)["prio"] != 0 for k in ("9001", "9002", "9003", "9004")],
                         [True, True, False, False])
        self.assertEqual(rep["pools"]["exb:acctA@partA"]["committed"], 32)
        rc, out = self.cli("guard", "status", "--json", "--cached")
        self.assertEqual(rc, 0, out)
        self.assertIn("exb:acctA@partA", json.loads(out)["pools"])           # launchers read this, not the code

    def test_legacy_core_cap_conf(self):
        legacy = os.path.join(self.tmp, "core_cap.conf")
        write(legacy, """
            CAP_PCT=30              # comment
            NIGHT_PCT=30
            NIGHT_START=20
            NIGHT_END=7
            PCT_acctA@partA=50
            ASSOCS=acctA@partA acctA@partB acctP@partA
            BASE_acctA@partA=200
            BASE_acctA@partB=1000
            BASE_acctP@partA=3200 until 2020-01-01 06:00 then 100
            MANAGED_DIRS=%s
            PREFER_leg-=acctA@partB acctA@partA
            PREFER_default=acctA@partA
            TRAJ_SHARE=0.75
            INTERVAL=120
            IGNORE_PREFIXES=own- other-
            """ % self.proj)
        c, errs, warns, _ = guard.read_config(self.gdir, legacy)
        self.assertEqual(errs, [])
        os.environ["AUQ_GUARD_CONF"] = legacy
        self.add_job("9500", cpus=8, name="leg-x", account="acctA@partA", partition="partA")   # untagged, managed dir
        self.add_job("9501", cpus=8, name="own-helper")                                         # ignored
        rep = self.cycle()
        self.assertEqual(rep["pools"]["acctA@partA"]["cap"], 100)            # 50 % of 200
        self.assertEqual(rep["pools"]["acctP@partA"]["cap"], 30)             # BASE 'until' passed: 30 % of 100
        self.assertEqual(self.job("9500")["prio"], 0)                        # held (virtual queue)
        self.assertNotEqual(self.job("9501")["prio"], 0)                     # IGNORE_PREFIXES: untouched
        self.cycle()
        self.assertEqual(self.job("9500")["account"], "acctA@partB")         # PREFER_<name prefix>


class TestGuardService(GuardBase):
    def test_dry_run_writes_nothing(self):
        self.add_job("1100", cpus=8, comment=self.tag())
        rc, out = self.cli("guard", "once", "--dry-run")
        self.assertEqual(rc, 0, out)
        self.assertIn("[dry-run] scontrol hold 1100", out)
        self.assertFalse(os.path.exists(os.path.join(self.gdir, "state.json")))
        self.assertFalse(os.path.exists(os.path.join(self.gdir, "guard.log")))
        self.assertFalse(os.path.exists(os.path.join(self.gdir, "heartbeat")))
        self.assertNotEqual(self.job("1100")["prio"], 0)

    def test_shadow_guard_acts_on_nothing(self):
        from auqjob import slurm
        self.held("1150", r="none")
        ctx = guard.Ctx(self.gdir, self.site, shadow=True, shim=slurm.Shim(self.site, None, mode="mock"))
        guard.cycle(ctx)
        self.assertEqual(self.job("1150")["prio"], 0)                        # nothing released for real
        shadow_log = open(os.path.join(self.gdir, "shadow", "guard.log")).read()
        self.assertIn("ACT act=release id=1150", shadow_log)                 # but the decision is logged
        self.assertFalse(os.path.exists(os.path.join(self.gdir, "state.json")))
        self.assertFalse(os.path.exists(os.path.join(self.gdir, "heartbeat")))

    def test_loop_alert_and_recovery(self):
        self.ctl("config", 'deny=["squeue"]')
        guard.run_loop(self.gctx(), max_cycles=3, force=True)
        self.assertTrue(os.path.exists(os.path.join(self.gdir, "ALERT")))
        self.assertIn("ALERT caps-not-enforced fails=3", self.glog())
        self.assertEqual(self.glog().count("ERROR cycle-failed"), 3)
        self.ctl("config", "deny=[]")
        guard.run_loop(self.gctx(), max_cycles=1, force=True)
        self.assertFalse(os.path.exists(os.path.join(self.gdir, "ALERT")))
        self.assertTrue(guard.health(self.gdir)["alive"])

    def test_F14_code_reload_refused_when_selftest_fails(self):
        calls = {"n": 0}
        real_mtime, real_test = guard.code_mtime, guard.selftest_reload

        def fake_mtime():
            calls["n"] += 1
            return 1.0 if calls["n"] == 1 else 2.0                           # "the code changed on disk"
        guard.code_mtime = fake_mtime
        guard.selftest_reload = lambda ctx: (False, "SyntaxError: broken edit")
        try:
            guard.run_loop(self.gctx(), max_cycles=2, force=True)
        finally:
            guard.code_mtime, guard.selftest_reload = real_mtime, real_test
        log = self.glog()
        self.assertEqual(log.count("reload-refused"), 1)                     # refused once, not retried per cycle
        self.assertEqual(log.count("INFO cycle assoc=acctA@partA"), 2)       # the running version kept enforcing

    def test_stop_and_log_format(self):
        p = subprocess.Popen([sys.executable, BIN, "guard", "run", "--quiet"], stdout=subprocess.DEVNULL,
                             stderr=subprocess.STDOUT, env=os.environ.copy(), cwd=self.proj)
        try:
            for _ in range(100):
                if os.path.exists(os.path.join(self.gdir, "heartbeat")):
                    break
                time.sleep(0.1)
            rc, out = self.cli("guard", "run", "--max-cycles", "1")
            self.assertNotEqual(rc, 0)                                       # a second loop refuses
            self.assertIn("already running", out)
            rc, out = self.cli("guard", "stop")
            self.assertEqual(p.wait(timeout=20), 0)
        finally:
            if p.poll() is None:
                p.kill()
        lines = [ln for ln in self.glog().splitlines() if ln.strip()]
        self.assertTrue(lines[0].split()[2] == "guard-started")
        self.assertIn("guard-stopped", lines[-1])
        cyc = [util.parse_kv_line(ln) for ln in lines if " cycle " in ln]
        self.assertTrue(cyc)
        for k in ("assoc", "run", "committed", "cap", "queue", "ready"):
            self.assertIn(k, cyc[0][3])

    def test_start_detached_then_stop(self):
        rc, out = self.cli("guard", "start")
        try:
            self.assertEqual(rc, 0, out)
            self.assertIn("guard started", out)
            self.assertTrue(guard.health(self.gdir)["alive"])
            rc, out = self.cli("guard", "start")
            self.assertIn("already running", out)
        finally:
            self.cli("guard", "stop")
        for _ in range(50):
            if not os.path.exists(os.path.join(self.gdir, "guard.pid")):
                break
            time.sleep(0.2)
        self.assertFalse(os.path.exists(os.path.join(self.gdir, "guard.pid")))

    def test_F21_log_rotation_never_overwrites(self):
        p = os.path.join(self.gdir, "guard.log")
        write(p, "old\n")
        os.utime(p, (time.time() - 3 * 86400, time.time() - 3 * 86400))
        day = time.strftime("%Y-%m-%d", time.localtime(time.time() - 3 * 86400))
        write(p + "." + day, "older\n")
        self.cycle()
        self.assertEqual(open(p + "." + day).read(), "older\n")
        self.assertEqual(open(p + "." + day + "_2").read(), "old\n")        # rotated next to it, not over it
        self.assertIn("cycle", open(p).read())

    def test_explain_cli(self):
        self.held("1200", r="none")
        rc, out = self.cli("guard", "explain", "1200")
        self.assertEqual(rc, 0, out)
        self.assertIn("acctP@partA: skipped, PREEMPT_MODE=cancel and restart=none", out)
        self.assertEqual(self.job("1200")["prio"], 0)                        # explain never acts


if __name__ == "__main__":
    unittest.main()
