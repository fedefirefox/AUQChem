#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build check after an OpenMolcas build or move: VERIFY PASS only on fresh, successful results of the smoke tests.

Why: `pymolcas verify` exits 0 when its selection is empty. The bare form `pymolcas verify 000 003` looks the tests up
in the virtual group `.default`; when that selects nothing (or a named group does not exist) verify prints "no tests
requested, bye!" and exits 0 (sbin/verify of OpenMolcas b65003763). Its default test directory is inside the
installation ($MOLCAS/test), where `result` is a symlink to the newest run's log, so a run that selects nothing leaves
an EARLIER run's OK lines in place. Neither the exit status nor that symlink may count.
Procedure (references/build_and_run.md):
  V=$(mktemp -d <scratch>/verify.XXXX)                          # fresh, empty, outside the installation
  pymolcas verify --path "$V" --keep standard:000,003          # group form; --keep keeps the outputs of passed tests
  python3 verify_check.py "$V"                                  # prints VERIFY PASS or VERIFY FAIL
Checks (FAIL if any fails):
  fresh     exactly one run log under V/log/ (a fresh directory), whose `result` is a file written there, not a symlink
  tests     every requested test (--tests, default standard:000,standard:003) reads "<mark>:<group>:<name> OK";
            missing, Failed! or Skipped! fails
  energies  when standard:003 is requested, its kept output V/tmp/standard__003.out reproduces the test suite's own
            check-file numbers (E_SCF -2094.329154622485, RASSCF root 1 -2097.012839519684, CASPT2 root 1
            -2097.031303709395 Eh; within 1e-6); a missing output fails (run verify with --keep); --no-energies skips
Exit 0 = VERIFY PASS, 1 = FAIL, 2 = usage error.
  verify_check.py selftest
Tested 18 Dec 2026: selftest on fixtures (fresh OK, empty selection, stale symlinked result, a failed, a skipped and a
missing test, two runs in one directory, 003 energies reproduced / off / output not kept); energy line formats taken
from production logs of the same build. No OpenMolcas run needed.
Provenance: written for AUQChem 1.6 after a group site (ETH Euler) found that the bare form ran nothing yet exited 0;
reproduced on S3DF the same day.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

E003 = {"SCF": -2094.329154622485, "RASSCF": -2097.012839519684, "CASPT2": -2097.031303709395}
PAT003 = {"SCF": r"Total SCF energy\s+(-?\d+\.\d+)", "RASSCF": r"RASSCF root number\s+1 Total energy:\s+(-?\d+\.\d+)",
          "CASPT2": r"CASPT2 Root\s+1\s+Total energy:\s+(-?\d+\.\d+)"}
TOL = 1e-6
LINE = re.compile(r"^\s*(?:\d+:)?([^:\s]+):(\S+)\s+(OK|Failed!|Skipped!)")


def results(result: Path) -> dict:
    out = {}
    for ln in result.read_text(errors="ignore").splitlines():
        m = LINE.match(ln)
        if m:
            out["%s:%s" % (m.group(1), m.group(2))] = m.group(3)
    return out


def energies(text: str) -> dict:
    got = {}
    for key, pat in PAT003.items():
        m = re.search(pat, text)
        if m:
            got[key] = float(m.group(1))
    return got


def check(v: Path, tests: list, e003: bool = True) -> tuple:
    log = v / "log"
    runs = sorted(p for p in log.iterdir() if p.is_dir()) if log.is_dir() else []
    if not runs:
        return False, ["no run log under %s: nothing ran (an empty selection still exits 0)" % log]
    if len(runs) > 1:
        return False, ["%d run logs under %s: use a fresh, empty --path for every check" % (len(runs), log)]
    res = runs[0] / "result"
    if res.is_symlink() or not res.is_file():
        return False, ["%s is missing or a symlink: not a result written by this run" % res]
    got, why = results(res), []
    for t in tests:
        s = got.get(t)
        if s != "OK":
            why.append("%s: %s" % (t, s or "not in the result (not selected or not run)"))
    if e003 and "standard:003" in tests and not why:
        out = v / "tmp" / "standard__003.out"
        if not out.is_file():
            why.append("%s missing: run verify with --keep (or pass --no-energies)" % out)
        else:
            g = energies(out.read_text(errors="ignore"))
            for k, ref in E003.items():
                if k not in g:
                    why.append("003 %s energy not found in %s" % (k, out.name))
                elif abs(g[k] - ref) > TOL:
                    why.append("003 %s %.9f, check file %.9f" % (k, g[k], ref))
    return not why, why or ["%s OK in %s" % (", ".join(tests), res)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("path", help="the fresh --path directory of the verify run, or 'selftest'")
    ap.add_argument("--tests", default="standard:000,standard:003")
    ap.add_argument("--no-energies", action="store_true", help="skip the 003 energy check")
    a = ap.parse_args(argv)
    if a.path == "selftest":
        return selftest()
    if not Path(a.path).is_dir():
        print("no such directory: %s" % a.path)
        return 2
    ok, why = check(Path(a.path), [t.strip() for t in a.tests.split(",") if t.strip()], not a.no_energies)
    for w in why:
        print(("  " if ok else "  FAIL: ") + w)
    print("VERIFY PASS" if ok else "VERIFY FAIL")
    return 0 if ok else 1


def selftest() -> int:
    root = tempfile.TemporaryDirectory(prefix="verify_check_")
    base, n = Path(root.name), [0]

    def make(lines=None, nruns=1, out003=None, link=False):
        n[0] += 1
        d = base / ("case%02d" % n[0])
        d.mkdir()
        for k in range(nruns if lines is not None else 0):
            run = d / "log" / ("2026-12-18_at_10-0%d-00" % k)
            run.mkdir(parents=True)
            if link:            # a result pointing at an earlier run elsewhere
                old = base / ("old%02d" % n[0])
                old.write_text("1:standard:000 OK\n1:standard:003 OK\n")
                (run / "result").symlink_to(old)
            else:
                (run / "result").write_text("group standard from: /x/test/standard\n" + "\n".join(lines) + "\n")
        if out003 is not None:
            (d / "tmp").mkdir()
            (d / "tmp" / "standard__003.out").write_text(
                "::    Total SCF energy                              %.10f\n"
                "::    RASSCF root number  1 Total energy:  -2097.01283952\n"
                "::    CASPT2 Root  1     Total energy:  -2097.03130371\n"
                "::    MS-CASPT2 Root  1     Total energy:  -2097.03130371\n" % out003)
        return d

    ok2 = ["1:standard:000 OK", "1:standard:003 OK"]
    good = E003["SCF"]
    tests = ["standard:000", "standard:003"]
    cases = [("fresh OK, 003 energies reproduced", make(ok2, out003=good), True, True),
             ("empty selection (no run log)", make(), True, False),
             ("stale result (symlink)", make(ok2, out003=good, link=True), True, False),
             ("a failed test", make(["1:standard:000 OK", "1:standard:003 Failed! (check)"], out003=good), True, False),
             ("a skipped test", make(["1:standard:000 OK", "1:standard:003 Skipped!"], out003=good), True, False),
             ("a missing test", make(["1:standard:000 OK"], out003=good), True, False),
             ("two runs in one directory", make(ok2, nruns=2, out003=good), True, False),
             ("003 SCF energy off by 5e-5", make(ok2, out003=good + 5e-5), True, False),
             ("003 output not kept", make(ok2), True, False),
             ("003 output not kept, --no-energies", make(ok2), False, True)]
    fails = 0
    for name, path, e003, want in cases:
        ok, why = check(path, tests, e003)
        fails += ok != want
        print("%-36s %s (want %s)%s  %s" % (name, "PASS" if ok else "FAIL", "PASS" if want else "FAIL",
                                           "" if ok == want else "  <-- WRONG", why[0]))
    root.cleanup()
    print("selftest", "PASS" if not fails else "FAIL")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
