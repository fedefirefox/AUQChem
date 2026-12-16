#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Write an OpenMolcas INPORB file with a chosen orbital ORDER and TypeIndex (C1), from an orbital h5 or orbital file.

Theory in two lines: a core partition (core orbital in RAS1, extra virtuals in RAS3) is easiest to give RASSCF as an
orbital file reordered to frozen|inactive|RAS1|RAS2|RAS3|rest with the matching TypeIndex: no ALTEr (max 16 pairs
in this build) and no index arithmetic in the input. Use LUMORB + TYPEINDEX, or FILEORB = <absolute path> with the
Inactive/RAS1/RAS2/RAS3 counts (FileOrb is opened relative to the WorkDir: relative paths fail under Slurm).

Usage
  inporb.py partition --src orb.rasscf.h5|orb.RasOrb --inactive 1-25 --ras1 26 --ras2 27-36 --ras3 41,44 \
            --out core.RasOrb [--frozen 1-3] [--title TEXT]
      occupations written: 2 for frozen/inactive/RAS1, the source's for RAS2/RAS3, 0 for the rest
  inporb.py counts FILE.RasOrb                       TypeIndex counts per irrep and the one-ruler-per-irrep check
  inporb.py selftest
  python: inporb.write_partition(C, occ, eps, inactive, ras1, ras2, ras3, path)   (0-based lists)
Inputs: C1 RASSCF/SCF h5 (MO_VECTORS, MO_OCCUPATIONS, MO_ENERGIES) or an INPORB file. Outputs: an INPORB 2.2 file.
Tested 23 Nov 2026: selftest (h5 and RasOrb sources, order/TypeIndex/occupations read back, one ruler); its writer
reproduced a production bridge's VAL RasOrb partition (same order and TypeIndex) in the xas_bridge regression.
Provenance: generalised from a bridge project's inporb.py (C1, h5 source) and the RasOrb retyping of a second one.
"""
from __future__ import annotations

import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
from auqlib import molcas_orb as mo  # noqa: E402


def ints(s) -> list[int]:
    """'1-3,7' -> [1, 2, 3, 7] (empty string -> [])."""
    out = []
    for part in (s or "").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def load_source(path):
    """C (MO rows), occupations, energies of a C1 orbital h5 or INPORB file."""
    if str(path).endswith(".h5"):
        sys.path.insert(0, os.path.dirname(mo.__file__))
        from auqlib import molcas_h5 as mh
        s = mh.read_rasscf(path)
        if len(s["nbas"]) != 1:
            raise SystemExit(f"{path}: symmetry (nsym {len(s['nbas'])}) - reordering is implemented for C1 only")
        n = s["C"].shape[0]
        return s["C"], s.get("mo_occupations", np.zeros(n)), s.get("mo_energies", np.zeros(n))
    o = mo.read_inporb(path)
    if o["nsym"] != 1:
        raise SystemExit(f"{path}: symmetry (nsym {o['nsym']}) - reordering is implemented for C1 only")
    return o["mos"][0], o["occ"][0], o["one"][0]


def write_partition(C, occ, eps, inactive, ras1, ras2, ras3, path, frozen=(), title="reordered orbitals"):
    order, types = mo.partition(C.shape[0], inactive, ras1, ras2, ras3, frozen)
    occ = np.asarray(occ, float).copy()
    nfull = len(frozen) + len(inactive) + len(ras1)
    new_occ = np.zeros(len(order))
    new_occ[:nfull] = 2.0
    na = len(ras2) + len(ras3)
    new_occ[nfull:nfull + na] = occ[order[nfull:nfull + na]]
    orb = mo.from_arrays(C, occ, eps, order, types, title)
    orb["occ"] = [new_occ]
    mo.write_inporb(path, orb, title=title)
    return order, types


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("partition")
    p.add_argument("--src", required=True)
    for k in ("frozen", "inactive", "ras1", "ras2", "ras3"):
        p.add_argument(f"--{k}", default="", help="1-based MO indices of the source (a-b ranges)")
    p.add_argument("--out", required=True)
    p.add_argument("--title", default="partition written by inporb.py")
    p = sub.add_parser("counts")
    p.add_argument("file")
    a = ap.parse_args(argv)
    if a.cmd == "counts":
        o = mo.read_inporb(a.file)
        bad = mo.check_index(o) + [f"irrep {s + 1}: {n} rulers" for s, n in enumerate(o["rulers"]) if o["index"][s] and n != 1]
        for s, c in enumerate(mo.counts(o)):
            print(f"irrep {s + 1}: " + " ".join(f"{k}={v}" for k, v in c.items() if v))
        print("OK" if not bad else "PROBLEMS: " + "; ".join(bad))
        return 0 if not bad else 1
    C, occ, eps = load_source(a.src)
    lists = {k: [i - 1 for i in ints(getattr(a, k))] for k in ("frozen", "inactive", "ras1", "ras2", "ras3")}
    order, types = write_partition(C, occ, eps, lists["inactive"], lists["ras1"], lists["ras2"], lists["ras3"], a.out,
                                   lists["frozen"], a.title)
    print(f"wrote {a.out}: " + ", ".join(f"{k} {len(v)}" for k, v in lists.items() if v) + f", secondary {types.count('s')}")
    return 0


def selftest() -> int:
    import tempfile
    from pathlib import Path
    import h5py
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    rng = np.random.default_rng(2)
    nb = 14
    C = np.linalg.qr(rng.normal(size=(nb, nb)))[0]
    occ = np.r_[np.full(5, 2.0), 1.6, 0.4, np.zeros(nb - 7)]
    eps = np.linspace(-11, 2, nb)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        with h5py.File(td / "s.rasscf.h5", "w") as h:
            h.attrs["NSYM"] = 1
            h.attrs["NBAS"] = np.array([nb])
            h["MO_VECTORS"] = C.reshape(-1)
            h["AO_OVERLAP_MATRIX"] = np.eye(nb).reshape(-1)
            h["MO_OCCUPATIONS"] = occ
            h["MO_ENERGIES"] = eps
        main(["partition", "--src", str(td / "s.rasscf.h5"), "--inactive", "2-5", "--ras1", "1", "--ras2", "6-7",
              "--ras3", "10,12", "--out", str(td / "p.RasOrb")])
        o = mo.read_inporb(td / "p.RasOrb")
        want = [1, 2, 3, 4, 0, 5, 6, 9, 11, 7, 8, 10, 12, 13]
        check(np.allclose(o["mos"][0], C[want]), "h5 source: orbitals reordered inactive|RAS1|RAS2|RAS3|rest")
        check(o["index"][0] == "iiii1223" + "3" + "sssss" and o["rulers"] == [1], f"TypeIndex {o['index'][0]}, one ruler")
        check(np.allclose(o["occ"][0][:7], [2, 2, 2, 2, 2, 1.6, 0.4]), "occupations: 2 for inactive/RAS1, source for RAS2")
        main(["partition", "--src", str(td / "p.RasOrb"), "--inactive", "1-4", "--ras1", "5", "--ras2", "6-7",
              "--ras3", "8-9", "--out", str(td / "q.RasOrb")])
        q = mo.read_inporb(td / "q.RasOrb")
        check(np.allclose(q["mos"][0], o["mos"][0]) and q["index"] == o["index"], "RasOrb source: identity partition round trip")
        check(main(["counts", str(td / "q.RasOrb")]) == 0, "counts: OK")
    print("inporb selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    sys.exit(main())
