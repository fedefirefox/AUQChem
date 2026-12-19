# SPDX-License-Identifier: Apache-2.0
"""PARTITION_MODE=auto (sites where the scheduler picks the partition from the wall time, e.g. ETH Euler):
no -p on sbatch, jobs keyed by account, one guard pool per account across partitions, moves without Partition=,
config validation. The default (explicit) mode is covered by every other test file."""
import os
import unittest

from helpers import Base, STAGES, write
from auqjob import guard, ledger, siteconf, submit

SITE_AUTO = """
PARTITION_MODE=auto
SQUEUE_ACCOUNT=plain
SCONTROL_ACCOUNT=plain
MAX_ARRAY_INDEX=99
MAX_TIME_DEFAULT=5-00:00:00
DEFAULT_ASSOC=acctA
POLL_MAX_S=5
RELAY_HINT=on a login node: ./commandNOW.sh
"""

GUARD_AUTO = """
ASSOCS=acctA
BASE_acctA=64
CAP_PCT=100
NIGHT_PCT=100
INTERVAL=1
MANAGED=both
"""


class AutoBase(Base):
    site_conf = SITE_AUTO
    guard_conf = GUARD_AUTO
    stages = STAGES.replace("assoc = acctA@partA", "assoc = acctA")
    mock_config = {"autostart": False}


class TestPartitionAuto(AutoBase):
    def test_site_flag(self):
        self.assertTrue(self.site.partition_auto())
        self.assertEqual(siteconf.assoc_triple("acctA", self.site), ("acctA", "", "normal"))
        self.assertEqual(self.site.errors, [])

    def test_bad_mode_rejected(self):
        write(os.path.join(self.home, "site.conf"), SITE_AUTO.replace("=auto", "=sometimes"))
        self.assertTrue(any("PARTITION_MODE" in e for e in siteconf.load().errors))

    def test_submit_has_no_partition_flag(self):
        recs = submit.submit(self.proj, "orb", o=submit.Options(), site=self.site, shim=self.shim())
        self.assertEqual(len(recs), 1)
        sb = [c for c in self.mstate()["calls"] if c[1] == "sbatch"][-1]
        self.assertIn("-A", sb)
        self.assertNotIn("-p", sb)
        self.assertNotIn("--partition", " ".join(sb[1:]))
        r = ledger.Ledger(self.proj).records()[0]
        self.assertEqual(r["assoc"], "acctA")
        self.assertEqual(r["time"], "00:45:00")                              # MAX_TIME_DEFAULT applies, no clamp

    def test_explicit_partition_still_honoured(self):
        submit.submit(self.proj, "orb", o=submit.Options(assoc="acctA@partB"), site=self.site, shim=self.shim())
        sb = [c for c in self.mstate()["calls"] if c[1] == "sbatch"][-1]
        self.assertEqual(sb[sb.index("-p") + 1], "partB")

    def test_jobs_keyed_by_account_across_partitions(self):
        self.add_job("3000", account="acctA@partA", partition="partA", state="RUNNING", cpus=8)
        self.add_job("3001", account="acctA@partB", partition="partB", state="RUNNING", cpus=8)
        jobs = {j["id"]: j for j in self.shim().squeue()}
        self.assertEqual(jobs["3000"]["assoc"], "acctA")
        self.assertEqual(jobs["3001"]["assoc"], "acctA")
        self.assertEqual(jobs["3001"]["partition"], "partB")                 # the partition itself is still shown


class TestGuardPartitionAuto(AutoBase):
    def test_one_pool_per_account_across_partitions(self):
        # 32 cores already run in two different (time-based) partitions; the 64-core pool has room for 2 x 16 more
        self.add_job("4000", account="acctA@partA", partition="partA", state="RUNNING", cpus=16,
                     comment=self.tag(r="none", u="r0"), name="exa-val")
        self.add_job("4001", account="acctA@partB", partition="partB", state="RUNNING", cpus=16,
                     comment=self.tag(r="none", u="r1"), name="exa-val")
        for i in range(4):
            self.add_job("410%d" % i, cpus=16, prio=0, reason="JobHeldUser", account="acctA@partB",
                         partition="partB", comment=self.tag(r="none", u="h%d" % i), name="exa-val")
        rep = guard.cycle(self.gctx())
        self.assertEqual(rep["released_now"], 2)
        pool = rep["pools"]["acctA"]
        self.assertEqual(pool["run"] + pool["committed"], 64)
        self.assertEqual(pool["cap"], 64)
        released = [k for k in ("4100", "4101", "4102", "4103") if self.job(k)["prio"] != 0]
        self.assertEqual(len(released), 2)
        for k in released:                                                   # released in place, partition untouched
            self.assertEqual(self.job(k)["partition"], "partB")


class TestWaitOkExtra(AutoBase):
    REASON = "ReqNodeNotAvail, UnavailableNodes:eu-a2p-[001,103]"

    def released_then_reason(self, conf_extra=""):
        write(os.path.join(self.gdir, "guard.conf"), GUARD_AUTO + conf_extra)
        self.add_job("5000", cpus=16, prio=0, reason="JobHeldUser", comment=self.tag(r="none"), name="exa-val")
        guard.cycle(self.gctx())
        self.assertNotEqual(self.job("5000")["prio"], 0)
        self.ctl("advance", 2000)                                            # > BLOCKED_GRACE_S and STALE_S
        self.ctl("set", "5000", "reason=" + self.REASON)
        return guard.cycle(self.gctx())

    def test_default_treats_reqnodenotavail_as_blocked(self):
        self.released_then_reason()
        self.assertEqual(self.job("5000")["prio"], 0)                        # re-held (S3DF behaviour, unchanged)
        self.assertIn("WARN avoid id=5000", self.glog())

    def test_wait_ok_extra_keeps_job_queued(self):
        rep = self.released_then_reason("WAIT_OK_EXTRA=ReqNodeNotAvail\n")
        self.assertNotEqual(self.job("5000")["prio"], 0)                     # still released, just waiting
        self.assertNotIn("WARN avoid", self.glog())
        self.assertEqual(rep["pools"]["acctA"]["committed"], 16)             # its cores stay counted

    def test_key_is_known(self):
        write(os.path.join(self.gdir, "guard.conf"), GUARD_AUTO + "WAIT_OK_EXTRA=ReqNodeNotAvail\n")
        c, errors, warnings, _ = guard.read_config(self.gdir)
        self.assertEqual((errors, warnings), ([], []))
        self.assertEqual(c.list("WAIT_OK_EXTRA"), ["ReqNodeNotAvail"])


class TestEulerShareAccount(AutoBase):
    """ETH Euler: -A es_x shows as account 'normal/es_x' (or bigmem/es_x), QOS 'es_x/normal/4'; QOS updates refused."""
    site_conf = SITE_AUTO.replace("SQUEUE_ACCOUNT=plain", "SQUEUE_ACCOUNT=share")

    def test_jobs_keyed_by_share(self):
        self.add_job("6000", account="normal/acctA", partition="normal.4h", qos="acctA/normal/4")
        self.add_job("6001", account="bigmem/acctA", partition="bigmem.24h", qos="acctA/bigmem/4")
        jobs = {j["id"]: j for j in self.shim().squeue()}
        for k in ("6000", "6001"):
            self.assertTrue(siteconf.assoc_matches("acctA", jobs[k]["assoc"]), jobs[k]["assoc"])

    def test_guard_releases_in_place_without_update(self):
        self.add_job("6100", cpus=1, prio=0, reason="JobHeldUser", account="normal/acctA", partition="normal.4h",
                     qos="acctA/normal/4", comment=self.tag(r="none"), name="exa-val")
        rep = guard.cycle(self.gctx())
        self.assertEqual(rep["released_now"], 1)
        self.assertNotEqual(self.job("6100")["prio"], 0)
        calls = [c for c in self.mstate()["calls"] if c[1] == "scontrol" and "update" in c]
        self.assertEqual(calls, [])

    def test_move_sends_no_qos_in_auto_mode(self):
        self.add_job("6200", cpus=1, prio=0, reason="JobHeldUser", account="normal/acctB", partition="normal.4h",
                     qos="acctB/normal/4")
        j = [x for x in self.shim().squeue() if x["id"] == "6200"][0]
        self.shim().move(j, "acctA", why="test")
        upd = [c for c in self.mstate()["calls"] if c[1] == "scontrol" and "update" in c][-1]
        self.assertIn("Account=acctA", upd)
        self.assertFalse(any(str(a).startswith("QOS=") for a in upd), upd)

SITE_SHARE = SITE_AUTO.replace("SQUEUE_ACCOUNT=plain", "SQUEUE_ACCOUNT=share")


class Rec(list):
    """Event recorder for a shim created in a test (its default log writes nowhere)."""
    def __bool__(self):                                           # Shim(log=...) uses `log or EventLog(None)`
        return True

    def __call__(self, level, event, **kw):
        self.append((level, event, kw))

    def has(self, event, **want):
        return any(e == event and all(str(kw.get(k, "")).find(str(v)) >= 0 for k, v in want.items()) for _, e, kw in self)
GUARD_URGENT = "ASSOCS=acctA^urgent\nCAP_acctA^urgent=64\nINTERVAL=1\nMANAGED=both\n"


class TestAutoMoveVerification(AutoBase):
    """Auto mode writes no QOS= on a move, but the read-back still verifies a QoS that the route requires (upstream
    review, 18 Dec 2026): before, a silent no-op released jobs at another QoS, 64 -> 128 cores of a 64-core cap."""
    site_conf = SITE_SHARE
    guard_conf = GUARD_URGENT

    def held_share(self, key, acct="acctA", cls="normal"):
        return self.add_job(key, cpus=16, prio=0, reason="JobHeldUser", account="%s/%s" % (cls, acct),
                            partition=cls + ".4h", qos="%s/%s/4" % (acct, cls), name="exa-val",
                            comment=self.tag(r="none"))

    def released(self):
        return sum(j["cpus"] for j in self.mstate()["jobs"].values() if j["prio"] > 0)

    def test_required_qos_not_applied_stays_held(self):          # S3DF-like mock: the partial update is a no-op
        for i in range(8):
            self.held_share("810%d" % i, cls=("normal", "bigmem")[i % 2])
        for _ in range(2):
            rep = guard.cycle(self.gctx())
            self.assertEqual(self.released(), 0)
            self.assertEqual(rep["pools"]["acctA^urgent"]["committed"], 0)
        self.assertIn("MOVE-NOT-APPLIED", self.glog())

    def test_partial_update_noop_detected(self):
        self.held_share("8200", acct="acctB")
        rec = Rec(); sh = self.shim(log=rec)
        j = [x for x in sh.squeue() if x["id"] == "8200"][0]
        self.assertFalse(sh.move(j, "acctA", why="test"))               # rc 0 but nothing changed
        self.assertTrue(rec.has("MOVE-NOT-APPLIED", id="8200"), rec)


class TestAutoMoveShareSite(TestAutoMoveVerification):
    """The same with a mock that behaves like a share-accounting site (update_mode=share): Account alone is a complete
    update, the scheduler derives the QoS from the account, and QOS= is refused."""
    mock_config = {"autostart": False, "update_mode": "share"}

    def test_required_qos_not_applied_stays_held(self):          # the move changes the account, the QoS stays derived
        super().test_required_qos_not_applied_stays_held()

    def test_partial_update_noop_detected(self):                 # not a no-op on this site: a verified success instead
        self.held_share("8300", acct="acctB")
        j = [x for x in self.shim().squeue() if x["id"] == "8300"][0]
        self.assertTrue(self.shim().move(j, "acctA", why="test"))       # bare route: the scheduler's QoS is accepted
        g = self.job("8300")
        self.assertEqual((g["account"], g["qos"]), ("normal/acctA", "acctA/normal/4"))
        upd = [c for c in self.mstate()["calls"] if c[1] == "scontrol" and "update" in c][-1]
        self.assertFalse(any(str(a).startswith(("QOS=", "Partition=")) for a in upd), upd)

    def test_guard_release_after_verified_move(self):
        write(os.path.join(self.gdir, "guard.conf"), "ASSOCS=acctA\nCAP_acctA=64\nINTERVAL=1\nMANAGED=both\n")
        for i in range(8):
            self.held_share("840%d" % i, acct="acctB")
        for _ in range(2):
            rep = guard.cycle(self.gctx())
            self.assertEqual(self.released(), 64)
            self.assertEqual(rep["pools"]["acctA"]["committed"], 64)


class TestExplicitModeNeedsPartition(Base):
    """Explicit mode (the default) keeps requiring a partition: the fork's empty-partition omission of -p / Partition=
    applies to PARTITION_MODE=auto only, so a misconfigured association fails loudly instead of using the default."""
    mock_config = {"autostart": False}

    def test_move_refused(self):
        self.add_job("8500", cpus=16, prio=0, reason="JobHeldUser", name="exa-val", comment=self.tag(r="none"))
        rec = Rec(); sh = self.shim(log=rec)
        j = [x for x in sh.squeue() if x["id"] == "8500"][0]
        self.assertFalse(sh.move(j, "acctA", why="test"))
        self.assertTrue(rec.has("MOVE-FAILED", err="no partition"), rec)
        self.assertFalse([c for c in self.mstate()["calls"] if c[1] == "scontrol" and "update" in c])

    def test_submit_refused(self):
        from auqjob import util
        with self.assertRaises(util.AuqError):
            submit.submit(self.proj, "orb", o=submit.Options(assoc="acctA"), site=self.site, shim=self.shim())

    def test_unknown_squeue_account_mode_rejected(self):
        write(os.path.join(self.home, "site.conf"), SITE_AUTO.replace("SQUEUE_ACCOUNT=plain", "SQUEUE_ACCOUNT=pain"))
        self.assertTrue(any("SQUEUE_ACCOUNT" in e for e in siteconf.load().errors))


class TestWaitReasons(AutoBase):
    R = "ReqNodeNotAvail, UnavailableNodes:eu-a2p-[001,103]"

    def test_reason_classes(self):
        self.assertEqual(guard.reason_class(self.R), "blocked")                          # default: unchanged
        self.assertEqual(guard.reason_class(self.R, ["ReqNodeNotAvail"]), "wait-ok")     # opt-in
        self.assertEqual(guard.reason_class(self.R, ["ReqNodeNotAvail"], "MEM_SIZE:720GB"), "wait-ok")  # own tag
        self.assertEqual(guard.reason_class(self.R, ["ReqNodeNotAvail"], "EPYC_7763"), "blocked")      # requested
        self.assertEqual(guard.reason_class("AssocGrpCpuLimit", ["ReqNodeNotAvail"]), "blocked")
        self.assertEqual(guard.reason_class("DependencyNeverSatisfied", ["Dependency"]), "dead")

    def test_explicit_constraint_is_rehelded(self):
        write(os.path.join(self.gdir, "guard.conf"), GUARD_AUTO + "WAIT_OK_EXTRA=ReqNodeNotAvail\n")
        self.add_job("5100", cpus=16, prio=0, reason="JobHeldUser", features="EPYC_7763", name="exa-val",
                     comment=self.tag(r="none"))
        guard.cycle(self.gctx())
        self.assertNotEqual(self.job("5100")["prio"], 0)
        self.ctl("advance", 2000)
        self.ctl("set", "5100", "reason=" + self.R)
        guard.cycle(self.gctx())
        self.assertEqual(self.job("5100")["prio"], 0)                  # it asked for these nodes: not a normal wait


class TestQosPreference(AutoBase):
    """QOS_<assoc> is the QoS used when a job is moved there (auqjob.md); a job already matching a bare route is
    released in place at its own QoS. To require a QoS, use a '^qos' route (verified on read-back)."""
    guard_conf = GUARD_AUTO + "QOS_acctA=urgent\n"

    def test_bare_route_releases_in_place(self):
        for i in range(4):
            self.add_job("860%d" % i, cpus=16, prio=0, reason="JobHeldUser", qos="normal", name="exa-val",
                         comment=self.tag(r="none"))
        guard.cycle(self.gctx())
        rel = [j for j in self.mstate()["jobs"].values() if j["prio"] > 0]
        self.assertEqual(len(rel), 4)
        self.assertEqual({j["qos"] for j in rel}, {"normal"})
        self.assertFalse([c for c in self.mstate()["calls"] if c[1] == "scontrol" and "update" in c])


if __name__ == "__main__":
    unittest.main()
