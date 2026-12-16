#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Relabel the #INDEX (TypeIndex) of a C1 OpenMolcas orbital file WITHOUT reordering the orbitals.

Theory in two lines: with LUMORB + TYPEINDEX, RASSCF takes the orbital spaces from the type labels; relabelling the
chosen MOs as 1/2/3 and the lowest unselected ones as inactive defines a partition in place. The file must keep
exactly one '* 1234567890' ruler per irrep (one per row aborts RASSCF with "Type=4 is UNKNOWN").

Usage
  rasorb_index.py IN.RasOrb OUT.RasOrb --inactive 22 --ras1 5 --ras2 18-25 --ras3 31,33,40,41 \
                  [--frozen 0] [--expect i=22,1=1,2=8,3=4]
      --ras1/--ras2/--ras3: 1-based MO indices; --inactive N: the N lowest unselected MOs become inactive
      (--frozen M: the M lowest of those frozen); every other MO is secondary
  rasorb_index.py selftest
Inputs: C1 INPORB file (nsym > 1 is refused). Outputs: the relabelled file (coefficients untouched) and the counts.
Tested 23 Nov 2026: selftest (counts, untouched coefficients, one ruler, refusals: overlap, out of range, symmetry,
wrong --expect).
Provenance: generalised from an early project's rasorb_index.py (selection from YAML, hard-coded counts, and one
ruler per row: the RASSCF abort), now with counts from the CLI and the auqlib writer.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
from auqlib import molcas_orb as mo  # noqa: E402


def ints(s):
    out = []
    for part in (s or "").split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out


def labels_for(n, inactive, ras1, ras2, ras3, frozen=0):
    sel = ras1 + ras2 + ras3
    if len(set(sel)) != len(sel):
        raise SystemExit("orbital lists overlap")
    if sel and (min(sel) < 1 or max(sel) > n):
        raise SystemExit(f"orbital index outside 1..{n}")
    lab = ["s"] * n
    cand = [i for i in range(1, n + 1) if i not in set(sel)]
    if len(cand) < inactive:
        raise SystemExit(f"only {len(cand)} unselected orbitals for {inactive} inactive")
    for k, i in enumerate(cand[:inactive]):
        lab[i - 1] = "f" if k < frozen else "i"
    for t, lst in (("1", ras1), ("2", ras2), ("3", ras3)):
        for i in lst:
            lab[i - 1] = t
    return "".join(lab)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--inactive", type=int, required=True)
    ap.add_argument("--frozen", type=int, default=0)
    ap.add_argument("--ras1", default="")
    ap.add_argument("--ras2", default="")
    ap.add_argument("--ras3", default="")
    ap.add_argument("--expect", help="e.g. i=22,1=1,2=8,3=4 (refuse on mismatch)")
    a = ap.parse_args(argv)
    o = mo.read_inporb(a.input)
    if o["nsym"] != 1:
        raise SystemExit(f"{a.input}: {o['nsym']} irreps - this tool relabels C1 files only (Group = Nosym)")
    lab = labels_for(o["norb"][0], a.inactive, ints(a.ras1), ints(a.ras2), ints(a.ras3), a.frozen)
    got = {t: lab.count(t) for t in "fi123"}
    if a.expect:
        exp = {k: int(v) for k, v in (x.split("=") for x in a.expect.split(","))}
        bad = {k: (got.get(k, 0), v) for k, v in exp.items() if got.get(k, 0) != v}
        if bad:
            raise SystemExit(f"counts {got} differ from --expect {exp}")
    mo.write_inporb(a.output, mo.relabel(o, {0: lab}), title=f"relabelled by rasorb_index.py from {os.path.basename(a.input)}")
    print(f"wrote {a.output}: " + " ".join(f"{k}={v}" for k, v in got.items() if v) + f" s={lab.count('s')}")
    return 0


def selftest() -> int:
    import tempfile
    from pathlib import Path
    import numpy as np
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    def refused(args):
        try:
            main(args)
            return False
        except SystemExit:
            return True

    rng = np.random.default_rng(4)
    n = 23
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        orb = mo.from_arrays(rng.normal(size=(n, n)), np.zeros(n), np.zeros(n), list(range(n)), "s" * n)
        mo.write_inporb(td / "in.RasOrb", orb)
        main([str(td / "in.RasOrb"), str(td / "out.RasOrb"), "--inactive", "5", "--ras1", "1", "--ras2", "7-14",
              "--ras3", "20,22", "--expect", "i=5,1=1,2=8,3=2"])
        o = mo.read_inporb(td / "out.RasOrb")
        check(o["index"][0] == "1iiiii22222222sssss3s3s" and o["rulers"] == [1], f"labels {o['index'][0]}, one ruler")
        check(np.allclose(o["mos"][0], orb["mos"][0]), "coefficients untouched")
        check(refused([str(td / "in.RasOrb"), str(td / "x.RasOrb"), "--inactive", "5", "--ras1", "1", "--ras2", "1-3"]),
              "overlapping lists refused")
        check(refused([str(td / "in.RasOrb"), str(td / "x.RasOrb"), "--inactive", "5", "--ras2", "30"]), "index out of range refused")
        check(refused([str(td / "in.RasOrb"), str(td / "x.RasOrb"), "--inactive", "5", "--ras2", "7", "--expect", "2=8"]),
              "--expect mismatch refused")
        o2 = {"info": [0, 2, 0], "nsym": 2, "nbas": [2, 1], "norb": [2, 1], "mos": [np.eye(2), np.eye(1)],
              "occ": [np.zeros(2), np.zeros(1)], "one": [np.zeros(2), np.zeros(1)], "index": ["is", "s"]}
        mo.write_inporb(td / "sym.RasOrb", o2)
        check(refused([str(td / "sym.RasOrb"), str(td / "x.RasOrb"), "--inactive", "1"]), "symmetry refused")
    print("rasorb_index selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    sys.exit(main())
