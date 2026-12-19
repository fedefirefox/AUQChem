# SPDX-License-Identifier: Apache-2.0
"""Units: util, siteconf, manifest, tags, Python check; and the mock Slurm itself (what the other tests rely on)."""
import os
import unittest

from helpers import Base, write
from auqjob import check_python, manifest, siteconf, slurm, util


class TestUtil(unittest.TestCase):
    def test_slurm_times(self):
        self.assertEqual(util.slurm_seconds("1-02:03:04"), 93784)
        self.assertEqual(util.slurm_seconds("02:03:04"), 7384)
        self.assertEqual(util.slurm_seconds("45"), 2700)          # bare number = minutes
        self.assertEqual(util.slurm_seconds("3:30"), 210)         # minutes:seconds
        self.assertEqual(util.slurm_seconds("2-12"), 216000)      # days-hours
        self.assertIsNone(util.slurm_seconds("UNLIMITED"))
        self.assertEqual(util.elapsed_seconds("1:00:05"), 3605)
        self.assertEqual(util.fmt_slurm_time(13.5 * 3600), "13:30:00")
        self.assertEqual(util.parse_hours("13:30:00"), 13.5)

    def test_kv_roundtrip(self):
        line = util.kv_line("INFO", "ACT", act="release", id="12_3", to="a@b", note="two words")
        ts, lvl, ev, d = util.parse_kv_line(line)
        self.assertEqual((lvl, ev, d["id"], d["note"]), ("INFO", "ACT", "12_3", "two words"))

    def test_python_check(self):
        self.assertIn("needs Python >= 3.8", check_python((3, 6, 8)))
        self.assertIsNone(check_python((3, 8, 0)))

    def test_py38_syntax(self):
        import ast
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        files = [os.path.join(root, "bin", "auqjob")]
        for d in ("auqjob", "mock_slurm", "tests"):
            files += [os.path.join(root, d, f) for f in os.listdir(os.path.join(root, d))
                      if f.endswith(".py") or d == "mock_slurm"]
        for f in files:
            if os.path.isfile(f):
                ast.parse(open(f).read(), f, feature_version=(3, 8))

    def test_tags(self):
        t = slurm.make_tag(p="exa", s="val", v="v2", u="g01", r="none", pr=3, b=9)
        self.assertEqual(slurm.parse_tag(t), {"p": "exa", "s": "val", "v": "v2", "u": "g01", "r": "none",
                                              "pr": "3", "b": "9"})
        self.assertEqual(slurm.parse_tag("(null)"), {})

    def test_assoc(self):
        self.assertEqual(siteconf.assoc_triple("acct:repo@partA^preemptable"), ("acct:repo", "partA", "preemptable"))
        self.assertEqual(siteconf.assoc_key("acct", "partA", "normal"), "acct@partA")
        self.assertTrue(siteconf.assoc_matches("acct@partA", "acct@partA^preemptable"))
        self.assertFalse(siteconf.assoc_matches("acct@partA^preemptable", "acct@partA"))
        self.assertEqual(slurm.strip_mem("(OS_VER:9.6)&MEM_SZE:480GB"), "(OS_VER:9.6)")

    def test_assoc_qos_identity(self):
        # explicit '^normal' accepts an observed-normal job, whose key has no suffix (assoc_key drops 'normal')
        self.assertTrue(siteconf.assoc_matches("acct@partA^normal", "acct@partA"))
        self.assertTrue(siteconf.assoc_matches("acct@partA^normal", "acct@partA", "normal"))
        self.assertFalse(siteconf.assoc_matches("acct@partA^normal", "acct@partA^urgent"))
        self.assertFalse(siteconf.assoc_matches("acct@partA^normal", "acct@partA", "urgent"))
        # a missing QoS is unknown, not normal: no QoS-specific route accepts it; the bare route still does
        self.assertFalse(siteconf.assoc_matches("acct@partA^normal", "acct@partA", ""))
        self.assertFalse(siteconf.assoc_matches("acct@partA^normal", "acct@partA", "(null)"))
        self.assertTrue(siteconf.assoc_matches("acct@partA", "acct@partA", ""))
        self.assertEqual(siteconf.job_qos("acct@partA"), "normal")
        self.assertEqual(siteconf.job_qos("acct@partA", "urgent"), "urgent")
        self.assertIsNone(siteconf.job_qos("acct@partA", ""))
        # overlapping bare and QoS-specific routes: the most specific match, whatever the configured order
        for routes in (["acct@partA", "acct@partA^urgent"], ["acct@partA^urgent", "acct@partA"]):
            self.assertEqual(siteconf.pool_route(routes, "acct@partA^urgent"), "acct@partA^urgent")
            self.assertEqual(siteconf.pool_route(routes, "acct@partA", "normal"), "acct@partA")
        # unknown QoS: still counted against a route with its base (conservative); another base: no route
        self.assertEqual(siteconf.pool_route(["acct@partA^normal"], "acct@partA", ""), "acct@partA^normal")
        self.assertIsNone(siteconf.pool_route(["acct@partB"], "acct@partA"))

    def test_archive_name_never_overwrites(self):
        import tempfile
        d = tempfile.mkdtemp()
        p = os.path.join(d, "x.tar.gz")
        self.assertEqual(util.archive_name(p), p)
        open(p, "w").close()
        self.assertEqual(util.archive_name(p), os.path.join(d, "x_2.tar.gz"))


class TestManifest(Base):
    def test_parse(self):
        m = manifest.Manifest(self.proj)
        self.assertEqual(m.errors, [])
        v = m.stage("val")
        self.assertEqual(v.est_h, 9.0)                  # phases sum, incl. the last phase
        self.assertEqual(v.all_units()[:2], ["g00", "g01"])
        self.assertEqual(v.job_name(), "exa-val")
        self.assertEqual(m.stage("nobudget").job_name("a"), "exa-nobudget-a")
        self.assertEqual(v.after, [("orb", "ok")])

    def test_validation_errors(self):
        write(os.path.join(self.proj, "config", "stages.ini"), "[x]\nscript = a\nrestart = maybe\nafter = nope:ok\nfoo = 1\n")
        m = manifest.Manifest(self.proj)
        txt = " ".join(m.errors)
        self.assertIn("restart=maybe", txt)
        self.assertIn("no such stage", txt)
        self.assertIn("unknown key 'foo'", txt)

    def test_retire_keeps_comments(self):
        m = manifest.Manifest(self.proj)
        manifest.retire(m.path, "val", "v2b", "D12 model dropped")
        m2 = manifest.Manifest(self.proj)
        self.assertEqual(m2.stage("val").retired, ["v1", "v2b"])
        manifest.retire(m.path, "orb", "v0", "D13")
        self.assertEqual(manifest.Manifest(self.proj).stage("orb").retired, ["v0"])
        self.assertIn("D12 model dropped", open(m.path).read())


class TestMock(Base):
    """The mock must model the failure modes (job-layer audit, test plan item 1)."""

    def test_array_limit_and_throttle(self):
        rc, out, err = self.mock("sbatch", "--parsable", "-A", "acctA", "-p", "partA", "--array=0-100", "--wrap", "true")
        self.assertEqual(rc, 1)
        self.assertIn("Invalid job array specification", err)              # F8: MaxArraySize 100
        rc, out, _ = self.mock("sbatch", "--parsable", "-A", "acctA", "-p", "partA", "-c", "4", "--array=0-5%2",
                               "--wrap", "true")
        jid = out.strip()
        self.ctl("advance", 1)
        st = self.mstate()["jobs"]
        self.assertEqual(sorted(st[jid + "_%d" % i]["state"] for i in range(6)).count("RUNNING"), 2)
        self.assertEqual(st[jid + "_5"]["reason"], "JobArrayTaskLimit")    # F1

    def test_partial_update_is_silent(self):
        _, out, _ = self.mock("sbatch", "--parsable", "--hold", "-A", "acctA", "-p", "partA", "--wrap", "true")
        jid = out.strip()
        rc, _, _ = self.mock("scontrol", "update", "JobId=" + jid, "Account=acctA@partB")
        self.assertEqual(rc, 0)
        self.assertEqual(self.job(jid)["account"], "acctA@partA")         # F9: rc 0, nothing changed
        rc, _, _ = self.mock("scontrol", "update", "JobId=" + jid, "Partition=partB", "Account=acctA@partB", "QOS=normal")
        self.assertEqual((rc, self.job(jid)["account"]), (0, "acctA@partB"))
        self.mock("scontrol", "release", jid)
        self.ctl("advance", 1)
        self.assertEqual(self.job(jid)["reason"], "BadConstraints")       # stale memory tag after the move

    def test_preempt_cancel_and_deps(self):
        _, out, _ = self.mock("sbatch", "--parsable", "-A", "acctP", "-p", "partA", "--qos=preemptable", "--requeue",
                              "--wrap", "true")
        a = out.strip()
        _, out, _ = self.mock("sbatch", "--parsable", "-A", "acctA", "-p", "partA", "-d", "afterok:" + a,
                              "--kill-on-invalid-dep=yes", "--wrap", "true")
        b = out.strip()
        self.ctl("advance", 1)
        self.assertEqual(self.job(b)["reason"], "Dependency")
        self.ctl("preempt", a)
        self.assertEqual(self.job(a)["state"], "PREEMPTED")              # F3: cancel mode, --requeue ignored
        self.ctl("advance", 1)
        self.assertEqual(self.job(b)["state"], "CANCELLED")              # kill-on-invalid-dep (F7)

    def test_begin_comment_squeue_fields(self):
        _, out, _ = self.mock("sbatch", "--parsable", "-A", "acctA", "-p", "partA", "--begin=now+600",
                              "--comment=auq:p=exa;s=val", "--array=0-1", "--wrap", "true")
        jid = out.strip()
        self.ctl("advance", 1)
        rc, out, _ = self.mock("squeue", "-h", "-r", "-o", "%i|%r|%k|%Z")
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0].split("|")[:3], [jid + "_0", "BeginTime", "auq:p=exa;s=val"])
        rc, out, _ = self.mock("squeue", "-h", "-o", "%i")
        self.assertEqual(out.strip(), "%s_[0,1]" % jid)                  # without -r a pending array is one line

    def test_deny_list(self):
        self.ctl("config", 'deny=["scancel"]')
        rc, _, err = self.mock("scancel", "1")
        self.assertEqual(rc, 1)
        self.assertIn("permission denied", err.lower())


if __name__ == "__main__":
    unittest.main()
