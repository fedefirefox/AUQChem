#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Core-hole gate: before any RASSI, verify that EVERY core block (each rasscf.h5 that produced a core JobIph/JobMix)
really holds the intended core hole in every root.

Theory in two lines: a core-excited/ionised state has RAS1 = the core orbitals with exactly `holes` electrons missing,
RAS1 orbitals deep in energy, and an energy ~ the edge above the ground state. A restart that reuses a SUPSYM lock
built for other orbitals can silently rotate valence orbitals into RAS1: the roots then converge to valence
(e.g. ligand-hole) states 20+ Eh too low, the log still lands happily and nothing downstream notices.

Checks per core block (FAIL if any applicable check fails):
  occupation  RAS1 electrons of every root = 2 n(RAS1) - holes  (+- --occ-tol; from DENSITY_MATRIX)
  energy      RAS1 orbital energies < --eps-max (Eh; skipped for CI-only runs, which store no orbital energies)
  gap         lowest root >= --min-gap-ev above the valence ground state (lowest root over --valence files);
              with --pt2: the same on the (XMS-)CASPT2 energies of the block's log vs the valence PT2 ground state
  identity    with --ref-orb/--ref-mo: every RAS1 orbital overlaps > --min-overlap with one reference core orbital
              (e.g. the SCF 1s/2p; same basis and geometry); works for CI-only blocks too
Defaults from --edge-ev E (approximate edge, eV): eps-max = -E/2 / 27.2 Eh, min-gap = 0.8 E.

Usage
  core_hole_gate.py --core c1.rasscf.h5 [c2 ...] --valence v1.rasscf.h5 [...] --edge-ev 530 [--holes 1] [--pt2]
                    [--ref-orb scf.scf.h5 --ref-mo 5,6,7] [--json gate.json]
  core_hole_gate.py --dir RUN [--core-glob 'core_*/*/*.rasscf.h5'] [--val-glob 'val/*/*.rasscf.h5'] --edge-ev 530
  core_hole_gate.py selftest
Exit 0 = PASS, 1 = FAIL, 2 = usage error. Prints one line per block and the reasons.
Tested 23 Nov 2026: selftest (synthetic fixtures: relaxed PASS, SUPSYM-lock failure, CI-only, one bad root, wrong
orbital identity, PT2 too low, symmetry). Regression read-only on a production pair (8 and 7 core blocks with
symmetry): PASS on the validated relaxed core blocks, FAIL on the bad-SUPSYM rerun, the same verdicts and numbers
as the production gate (references/scripts_openmolcas.md).
Provenance: generalised from a project's core-hole gate (fixed thresholds and directory layout); added the
per-edge defaults, the orbital-identity test, explicit file lists and the JSON report.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
from auqlib import molcas_h5 as mh  # noqa: E402

EH_EV = 27.211386245988
PT2_TAGS = ("::    XMS-CASPT2 Root", "::    MS-CASPT2 Root", "::    RMS-CASPT2 Root", "::    XDW-CASPT2 Root",
            "::    CASPT2 Root")


def pt2_energies(log: Path):
    """(X)MS-CASPT2 root energies from a landed log (the multistate values when present), else None."""
    if not log.exists():
        return None
    lines = log.read_text(errors="ignore").splitlines()
    for tag in PT2_TAGS:
        e = [float(ln.split()[-1]) for ln in lines if ln.startswith(tag)]
        if e:
            return np.array(e)
    return None


def log_of(h5: Path) -> Path:
    name = h5.name
    for suf in (".rasscf.h5", ".h5"):
        if name.endswith(suf):
            return h5.with_name(name[: -len(suf)] + ".log")
    return h5.with_suffix(".log")


def check_block(f: Path, gs: float | None, gs_pt2: float | None, a, ref=None) -> tuple[dict, list[str]]:
    s = mh.read_rasscf(f)
    row: dict = {"file": str(f)}
    fails: list[str] = []
    T = s.get("mo_types", [])
    r1 = [i for i, t in enumerate(T) if t == "1"]
    row["n_ras1"] = len(r1)
    if not r1:
        return row, [f"{f.name}: no RAS1 orbitals"]
    E = np.asarray(s.get("mo_energies", np.zeros(len(T))))
    if s.get("orbital_energies_present", False):
        er = E[r1]
        row["ras1_eps_hartree"] = np.round(er, 3).tolist()
        if np.any(er > a.eps_max):
            fails.append(f"RAS1 orbital energies {np.round(er, 2).tolist()} Eh above {a.eps_max:.1f} Eh: not the core orbitals")
    else:
        row["ras1_eps_hartree"] = "skipped (CI-only run: no orbital energies)"
    if s.get("density") is not None:
        occ1 = mh.ras_occupations(s)["1"]
        want = 2 * len(r1) - a.holes
        row["ras1_electrons_min_max"] = [round(float(occ1.min()), 4), round(float(occ1.max()), 4)]
        row["ras1_electrons_wanted"] = want
        bad = np.where(np.abs(occ1 - want) > a.occ_tol)[0]
        if len(bad):
            fails.append(f"RAS1 electrons {occ1.min():.3f}-{occ1.max():.3f} (want {want} +- {a.occ_tol}; roots "
                         f"{(bad + 1).tolist()[:10]}{' ...' if len(bad) > 10 else ''})")
    else:
        row["ras1_electrons_min_max"] = "no DENSITY_MATRIX"
        fails.append("no DENSITY_MATRIX: the hole cannot be verified")
    if ref is not None:
        if "C" not in s:
            fails.append("no MO_VECTORS for the identity check")
        else:
            Cref, Sref = ref
            ov = np.abs(s["C"][r1] @ Sref @ Cref.T)               # (n_ras1, n_ref)
            best = ov.max(axis=1)
            row["ras1_overlap_with_reference"] = np.round(best, 4).tolist()
            if np.any(best < a.min_overlap):
                fails.append(f"RAS1 orbital overlap with the reference core orbitals {np.round(best, 3).tolist()} "
                             f"< {a.min_overlap}")
    if "root_energies" in s and gs is not None:
        gap = (float(np.min(s["root_energies"])) - gs) * EH_EV
        row["gap_rasscf_eV"] = round(gap, 2)
        if gap < a.min_gap_ev:
            fails.append(f"lowest RASSCF root only {gap:.1f} eV above the valence ground state (want >= {a.min_gap_ev:.0f})")
    if a.pt2:
        ep = pt2_energies(log_of(f))
        if ep is not None and gs_pt2 is not None:
            gp = (float(ep.min()) - gs_pt2) * EH_EV
            row["gap_pt2_eV"] = round(gp, 2)
            if gp < a.min_gap_ev:
                fails.append(f"lowest PT2 root only {gp:.1f} eV above the valence PT2 ground state")
        else:
            row["gap_pt2_eV"] = "no PT2 energies in the log" if ep is None else "no valence PT2 reference"
    return row, fails


def run_gate(core, val, a) -> tuple[bool, list]:
    gs = min(float(np.min(mh.read_rasscf(v)["root_energies"])) for v in val) if val else None
    pv = [e for e in (pt2_energies(log_of(Path(v))) for v in val) if e is not None] if a.pt2 else []
    gs_pt2 = min(float(e.min()) for e in pv) if pv else None
    ref = None
    if a.ref_orb:
        r = mh.read_rasscf(a.ref_orb)
        idx = [int(x) - 1 for x in a.ref_mo.split(",")]
        ref = (r["C"][idx], r["S"])
    rows, allok = [], True
    for f in core:
        row, fails = check_block(Path(f), gs, gs_pt2, a, ref)
        row["verdict"] = "PASS" if not fails else "FAIL"
        row["reasons"] = fails
        allok = allok and not fails
        rows.append(row)
    return allok, rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--core", nargs="*", default=[], help="rasscf.h5 of every core block")
    ap.add_argument("--valence", nargs="*", default=[], help="valence rasscf.h5 files (ground-state reference)")
    ap.add_argument("--dir", type=Path, help="run directory with the globs below")
    ap.add_argument("--core-glob", default="core_*/*/*.rasscf.h5")
    ap.add_argument("--val-glob", default="val/*/*.rasscf.h5")
    ap.add_argument("--holes", type=int, default=1, help="core holes per state (1 = core-excited, 2 = DCH)")
    ap.add_argument("--occ-tol", type=float, default=0.02)
    ap.add_argument("--edge-ev", type=float, help="approximate edge energy (eV): sets --eps-max and --min-gap-ev")
    ap.add_argument("--eps-max", type=float, help="RAS1 orbital energies must be below this (Eh)")
    ap.add_argument("--min-gap-ev", type=float, help="lowest core root at least this far above the valence GS (eV)")
    ap.add_argument("--pt2", action="store_true", help="also gate the (XMS-)CASPT2 energies of <name>.log")
    ap.add_argument("--ref-orb", help="h5 with reference core orbitals (same basis/geometry)")
    ap.add_argument("--ref-mo", help="1-based MO indices of the reference core orbitals in --ref-orb")
    ap.add_argument("--min-overlap", type=float, default=0.9)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    if a.edge_ev:
        a.eps_max = a.eps_max if a.eps_max is not None else -0.5 * a.edge_ev / EH_EV
        a.min_gap_ev = a.min_gap_ev if a.min_gap_ev is not None else 0.8 * a.edge_ev
    if a.eps_max is None or a.min_gap_ev is None:
        ap.error("give --edge-ev, or both --eps-max and --min-gap-ev")
    if a.ref_orb and not a.ref_mo:
        ap.error("--ref-orb needs --ref-mo")
    core, val = list(a.core), list(a.valence)
    if a.dir:
        core += sorted(str(p) for p in a.dir.glob(a.core_glob))
        val += sorted(str(p) for p in a.dir.glob(a.val_glob))
    if not core:
        ap.error("no core blocks given/found")
    ok, rows = run_gate(core, val, a)
    for r in rows:
        extra = "; ".join(f"{k} {r[k]}" for k in ("ras1_eps_hartree", "ras1_electrons_min_max", "gap_rasscf_eV", "gap_pt2_eV",
                                                  "ras1_overlap_with_reference") if k in r)
        print(f"{r['verdict']}  {r['file']}: n(RAS1) {r.get('n_ras1')}; {extra}")
        for x in r["reasons"]:
            print(f"      - {x}")
    print(f"GATE core hole ({len(rows)} blocks, eps < {a.eps_max:.2f} Eh, gap >= {a.min_gap_ev:.0f} eV, holes {a.holes}):",
          "PASS" if ok else "FAIL")
    if a.json:
        a.json.write_text(json.dumps({"pass": ok, "blocks": rows}, indent=1))
    return 0 if ok else 1


# ----------------------------------------------------------------------------- selftest
def _block(path, *, nras1=3, eps1=-28.0, occ_roots=(5.0, 5.0), e_roots=(-1200.0, -1199.9), nsym=1, cionly=False,
           rot=0.0, ras1_irrep=0):
    import h5py
    nb = 8
    nbas = [nb] if nsym == 1 else [5, 3]
    N = sum(nbas)
    T = ["i"] * N
    if nsym == 1:
        r1 = list(range(1, 1 + nras1))
        T[0] = "i"
        for i in r1:
            T[i] = "1"
        T[4], T[5] = "2", "2"
        T[6], T[7] = "s", "s"
    else:                                   # irrep 1: i 2 2 s s | irrep 2: 1 (nras1=1) s s
        T = ["i", "2", "2", "s", "s", "1", "s", "s"]
        nras1 = 1
    act = [i for k in range(len(nbas)) for t in "123" for i in range(N)
           if T[i] == t and (i < nbas[0]) == (k == 0)]
    types_act = [T[i] for i in act]
    D = []
    for occ in occ_roots:
        d = np.zeros(len(act))
        r1pos = [k for k, t in enumerate(types_act) if t == "1"]
        d[r1pos] = occ / len(r1pos)
        r2pos = [k for k, t in enumerate(types_act) if t == "2"]
        d[r2pos] = 1.0
        D.append(np.diag(d))
    C = np.eye(N)
    if rot:                                  # rotate the first RAS1 orbital into a secondary one
        i, j = (1, 6) if nsym == 1 else (5, 6)
        c, s_ = np.cos(rot), np.sin(rot)
        Ci, Cj = C[i].copy(), C[j].copy()
        C[i], C[j] = c * Ci + s_ * Cj, -s_ * Ci + c * Cj
    E = np.where(np.array(T) == "1", eps1, -0.5)
    if cionly:
        E = np.zeros(N)
    with h5py.File(path, "w") as h:
        h.attrs["MOLCAS_MODULE"] = np.bytes_("RASSCF")
        h.attrs["NSYM"] = len(nbas)
        h.attrs["NBAS"] = np.array(nbas)
        h["MO_TYPEINDICES"] = np.array([t.encode() for t in T])
        h["MO_ENERGIES"] = E
        h["DENSITY_MATRIX"] = np.array(D)
        h["ROOT_ENERGIES"] = np.array(e_roots)
        flat, Sflat, o = [], [], 0
        for nbk in nbas:
            flat.append(C[o:o + nbk, o:o + nbk].reshape(-1))
            Sflat.append(np.eye(nbk).reshape(-1))
            o += nbk
        h["MO_VECTORS"] = np.concatenate(flat)
        h["AO_OVERLAP_MATRIX"] = np.concatenate(Sflat)


def selftest() -> int:
    import tempfile
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "val").mkdir()
        _block(td / "val" / "v.rasscf.h5", occ_roots=(6.0, 6.0), e_roots=(-1226.2, -1226.1))
        gs_args = ["--valence", str(td / "val" / "v.rasscf.h5"), "--edge-ev", "530"]
        _block(td / "good.rasscf.h5", e_roots=(-1200.0, -1199.9))               # (E - GS) = 26.2 Eh = 713 eV
        check(main(["--core", str(td / "good.rasscf.h5"), *gs_args]) == 0, "relaxed core block: PASS")
        _block(td / "bad.rasscf.h5", eps1=-0.01, occ_roots=(6.0, 6.0), e_roots=(-1226.1, -1226.0))
        rc = main(["--core", str(td / "good.rasscf.h5"), str(td / "bad.rasscf.h5"), *gs_args, "--json", str(td / "g.json")])
        rep = json.loads((td / "g.json").read_text())
        check(rc == 1 and rep["blocks"][1]["verdict"] == "FAIL" and len(rep["blocks"][1]["reasons"]) == 3,
              "SUPSYM-lock failure (valence orbitals in RAS1, no hole, 3 eV gap): FAIL with 3 reasons")
        _block(td / "ci.rasscf.h5", cionly=True)
        check(main(["--core", str(td / "ci.rasscf.h5"), *gs_args]) == 0, "CI-only block: orbital-energy test skipped, PASS")
        _block(td / "oneroot.rasscf.h5", occ_roots=(5.0, 5.5))
        check(main(["--core", str(td / "oneroot.rasscf.h5"), *gs_args]) == 1, "one root without the hole: FAIL")
        _block(td / "rot.rasscf.h5", cionly=True, rot=0.8)
        _block(td / "ref.h5")
        check(main(["--core", str(td / "rot.rasscf.h5"), *gs_args, "--ref-orb", str(td / "ref.h5"), "--ref-mo", "2,3,4"]) == 1,
              "CI-only block with a RAS1 orbital rotated away from the reference core orbital: FAIL (identity)")
        check(main(["--core", str(td / "ci.rasscf.h5"), *gs_args, "--ref-orb", str(td / "ref.h5"), "--ref-mo", "2,3,4"]) == 0,
              "identity test passes for the right orbitals")
        (td / "good.log").write_text("::    XMS-CASPT2 Root  1     Total energy:  -1226.0\n")
        (td / "val" / "v.log").write_text("::    XMS-CASPT2 Root  1     Total energy:  -1226.9\n")
        check(main(["--core", str(td / "good.rasscf.h5"), *gs_args, "--pt2"]) == 1, "PT2 root only 24 eV above the PT2 GS: FAIL")
        _block(td / "sym.rasscf.h5", nsym=2, occ_roots=(1.0, 1.0), nras1=1)
        check(main(["--core", str(td / "sym.rasscf.h5"), *gs_args]) == 0, "two irreps, RAS1 in irrep 2 (DM irrep by irrep): PASS")
        (td / "core_x" / "s1").mkdir(parents=True)
        _block(td / "core_x" / "s1" / "s1.rasscf.h5")
        (td / "val" / "s0").mkdir()
        _block(td / "val" / "s0" / "s0.rasscf.h5", occ_roots=(6.0, 6.0), e_roots=(-1226.2, -1226.1))
        check(main(["--dir", str(td), "--edge-ev", "530"]) == 0, "directory mode with the default globs")
    print("core_hole_gate selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    sys.exit(main())
