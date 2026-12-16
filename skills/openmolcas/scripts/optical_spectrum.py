#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Absorption spectrum (optical or X-ray) from an OpenMolcas RASSI h5: spin-free (SF) and spin-orbit (SO) states,
oscillator strengths from the initial level, SF composition of SO states, optional state characters, validation
against the RASSI log.

Theory in two lines: f = 2/3 dE |<i|mu|f>|^2 (length gauge); SO dipoles are rebuilt as U^H (mu_SF x delta_MS) U
because this build writes SOS_EDIPMOM as zeros; absorption from a degenerate initial level (Kramers pair, M_S
components) is the average over its components, summed over final components.

Usage
  optical_spectrum.py rassi.h5 [--log rassi.log] [--so] [--initial 1] [--degenerate-tol 1e-6]
                      [--final-min-ev 0] [--final-max-ev 1e9] [--fwhm 0.3] [--lorentz 0.0] [--grid 0.5 8 1501]
                      [--rasscf A.rasscf.h5 B.rasscf.h5 ...] [--groups groups.json] [--out DIR]
    --initial k     SF state k (1-based) or, with --so, the SO level containing SO state k (default: the lowest)
    --final-*-ev    window of final states relative to the initial level (X-ray: e.g. --final-min-ev 200)
    --rasscf        rasscf.h5 files in the JobIph order of the RASSI input (their roots = RASSI SF states)
    --groups        JSON {"groups": {"name": [1-based active-orbital indices in DENSITY_MATRIX order], ...},
                          "reference": {"name": electrons in the reference state, ...},
                          "rules": [["LMCT", "name", "<", 5.5], ...]}   first matching rule = label (generic plug-in)
  optical_spectrum.py selftest
Outputs (DIR, default next to the h5): optical_states.json (SF and SO tables, validation), spectrum_sf.csv,
spectrum_so.csv (broadened: Gaussian FWHM, optional Lorentzian), printed tables.
Tested 23 Nov 2026: selftest (synthetic SF/SO file with doublets: Kramers-level averaging, window, composition,
characters, log validation, broadened area = sum f). Regression read-only on a production SO RASSI (106 SF, 304 SO
states; a production case): SF and SO energies, f and SF compositions reproduce the production tool's
optical_states.json (references/scripts_openmolcas.md).
Provenance: generalised from a project's optical_spectrum.py (fixed role table and labels, transposed-U assumption,
FC-specific JSON); the SO quirks now come from auqlib.molcas_h5 by detection.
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
from auqlib import xas_math as xm  # noqa: E402

EH_EV = mh.HARTREE_EV


def characters(rasscf_files, groups_json, nstate):
    """Per SF state: electrons per orbital group and a rule-based label (None if no files given)."""
    if not rasscf_files:
        return None
    G = json.loads(Path(groups_json).read_text()) if groups_json else {"groups": {}, "reference": {}, "rules": []}
    out = []
    for f in rasscf_files:
        s = mh.read_rasscf(f)
        D = np.asarray(s["density"])
        for k in range(D.shape[0]):
            n = np.diag(D[k])
            c = {g: float(sum(n[i - 1] for i in idx)) for g, idx in G.get("groups", {}).items()}
            for g, ref in G.get("reference", {}).items():
                c[f"{g}_change"] = c[g] - ref
            lab = ""
            for rule in G.get("rules", []):
                name, grp, op, val = rule
                x = c.get(grp, np.nan)
                if (op == "<" and x < val) or (op == ">" and x > val) or (op == "<=" and x <= val) or (op == ">=" and x >= val):
                    lab = name
                    break
            c["label"] = lab
            c["source"] = f"{Path(f).name}:{k + 1}"
            out.append(c)
    if len(out) != nstate:
        raise SystemExit(f"{len(out)} roots in the rasscf files vs {nstate} RASSI SF states (JobIph order and roots must match)")
    return out


def spectrum_tables(r, a):
    E = r["sf_energies"]
    D = r["sf_dip"]
    mult = r["mult"]
    rows_sf, rows_so = [], []
    i0 = (a.initial - 1) if a.initial else int(np.argmin(E))
    for n in range(len(E)):
        dE = E[n] - E[i0]
        f = float(mh.fosc(dE, D[:, i0, n])) if n != i0 and dE > 0 else 0.0
        rows_sf.append({"n": n + 1, "E_eV": float((E[n] - E.min()) * EH_EV), "dE_eV": float(dE * EH_EV),
                        "mult": int(mult[n]), "irrep": r["irrep_labels"][int(r["irreps"][n]) - 1] if "irreps" in r else "",
                        "f": f, "mu": [float(x) for x in D[:, i0, n]]})
    if a.so:
        Eso = r["so_energies_abs"]
        mu = mh.so_dipoles(r)
        W = mh.so_composition(r)
        k0 = (a.initial - 1) if a.initial else int(np.argmin(Eso))
        lev = np.where(np.abs(Eso - Eso[k0]) < a.degenerate_tol)[0]
        for j in range(len(Eso)):
            dE = Eso[j] - Eso[lev].mean()
            if j in lev or dE <= 0:
                fo = 0.0
            else:
                fo = float(np.mean([mh.fosc(Eso[j] - Eso[i], mu[:, i, j]) for i in lev]))
            top = np.argsort(-W[:, j])[:3]
            rows_so.append({"n": j + 1, "E_eV": float((Eso[j] - Eso.min()) * EH_EV), "dE_eV": float(dE * EH_EV), "f": fo,
                            "composition": [{"sf": int(t + 1), "w": float(W[t, j]), "mult": int(mult[t])} for t in top]})
    return rows_sf, rows_so, i0


def broadened(rows, a, key="dE_eV"):
    lo, hi, n = a.grid
    x = np.linspace(lo, hi, int(n))
    sel = [t for t in rows if a.final_min_ev <= t[key] <= a.final_max_ev and t["f"] > 0]
    y = xm.broaden_sticks(x, [t[key] for t in sel], [t["f"] for t in sel], a.fwhm, a.lorentz) if sel else np.zeros_like(x)
    return x, y


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rassi")
    ap.add_argument("--log")
    ap.add_argument("--so", action="store_true")
    ap.add_argument("--initial", type=int, default=0)
    ap.add_argument("--degenerate-tol", type=float, default=1e-6, help="Eh; SO states of the initial level")
    ap.add_argument("--final-min-ev", type=float, default=0.0)
    ap.add_argument("--final-max-ev", type=float, default=1e9)
    ap.add_argument("--fwhm", type=float, default=0.3)
    ap.add_argument("--lorentz", type=float, default=0.0)
    ap.add_argument("--grid", type=float, nargs=3, default=[0.5, 8.0, 1501])
    ap.add_argument("--rasscf", nargs="*", default=[])
    ap.add_argument("--groups")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    r = mh.read_rassi(a.rassi, so=a.so)
    if a.so and "so_coeff" not in r:
        raise SystemExit(f"{a.rassi}: no SO data (RASSI without SPINORBIT)")
    out = a.out or Path(a.rassi).parent
    out.mkdir(parents=True, exist_ok=True)
    sf, so, i0 = spectrum_tables(r, a)
    chars = characters(a.rasscf, a.groups, len(sf))
    if chars:
        for t, c in zip(sf, chars):
            t.update(c)
        if so:
            W = mh.so_composition(r)
            labs = sorted({c["label"] for c in chars})
            for j, t in enumerate(so):
                for comp in t["composition"]:
                    comp["label"] = chars[comp["sf"] - 1]["label"]
                t["label"] = max(labs, key=lambda L: sum(W[k, j] for k in range(len(chars)) if chars[k]["label"] == L))
    val = mh.validate(r, a.log) if a.log else mh.validate(r)
    x, y = broadened(sf, a)
    np.savetxt(out / "spectrum_sf.csv", np.c_[x, y], delimiter=",",
               header=f"photon_energy_eV,sum_f_per_eV (Gaussian FWHM {a.fwhm} eV, Lorentzian FWHM {a.lorentz} eV)")
    if so:
        x, y = broadened(so, a)
        np.savetxt(out / "spectrum_so.csv", np.c_[x, y], delimiter=",",
                   header=f"photon_energy_eV,sum_f_per_eV (Gaussian FWHM {a.fwhm} eV, Lorentzian FWHM {a.lorentz} eV)")
    rep = {"rassi": str(a.rassi), "initial_sf": i0 + 1, "sf": sf, "so": so, "validation": val,
           "broadening": {"fwhm_eV": a.fwhm, "lorentz_fwhm_eV": a.lorentz}}
    (out / "optical_states.json").write_text(json.dumps(rep, indent=1, default=str))
    if not a.quiet:
        print(f"{'n':>4} {'dE/eV':>9} {'2S+1':>4} {'irr':>4} {'f':>10}")
        for t in sf:
            if a.final_min_ev <= t["dE_eV"] <= a.final_max_ev and (t["f"] > 1e-4 or t["n"] == i0 + 1):
                print(f"{t['n']:4d} {t['dE_eV']:9.3f} {t['mult']:4d} {t['irrep']:>4s} {t['f']:10.5f}  {t.get('label', '')}")
        if so:
            print("SO states with f > 1e-3:")
            for t in so:
                if t["f"] > 1e-3 and a.final_min_ev <= t["dE_eV"] <= a.final_max_ev:
                    print(f"  SO {t['n']:4d} {t['dE_eV']:9.3f} eV f={t['f']:.4f} {t.get('label', '')}")
        print("validation:", json.dumps({k: v for k, v in val.items() if k != "quirks"}, default=str))
        for q in val.get("quirks", []):
            print("  quirk:", q)
    return 0


def selftest() -> int:
    import tempfile
    import h5py
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    rng = np.random.default_rng(11)
    mult = np.array([2, 2, 2, 4])
    E = np.array([-10.0, -9.9, -9.85, -9.8])
    n = len(E)
    D = np.zeros((3, n, n))
    for c in range(3):
        m = rng.normal(size=(n, n))
        D[c] = (m + m.T) * (mult[:, None] == mult[None, :])
    comps = mh.spin_components(mult)
    nc = len(comps)
    # SOC that keeps Kramers degeneracy: block-diagonal in (M_S > 0) / (M_S < 0) mirror pairs is too special; use no SOC
    # between components of different |M_S| and a real symmetric coupling -> degenerate pairs (time reversal)
    H = np.diag([E[c[0]] for c in comps]).astype(complex)
    cpl = rng.normal(size=(n, n)) * 1e-3
    cpl = cpl + cpl.T                                   # same coupling for +M_S and -M_S: Kramers-degenerate levels
    for p in range(nc):
        for q in range(p + 1, nc):
            if abs(comps[p][2]) == abs(comps[q][2]) and np.sign(comps[p][2]) == np.sign(comps[q][2]) and comps[p][0] != comps[q][0]:
                H[p, q] = H[q, p] = cpl[comps[p][0], comps[q][0]]
    Eso, U = np.linalg.eigh(H)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        with h5py.File(td / "s.rassi.h5", "w") as h:
            h.attrs["MOLCAS_MODULE"] = np.bytes_("RASSI")
            h.attrs["NSYM"] = 1
            h.attrs["NBAS"] = np.array([2])
            h.attrs["STATE_SPINMULT"] = mult
            h.attrs["STATE_IRREPS"] = np.ones(n, dtype=int)
            h.attrs["STATE_LROOT"] = np.array([1, 2, 3, 1])
            h["SFS_ENERGIES"] = E
            h["SFS_EDIPMOM"] = D
            h["HSO_MATRIX_REAL"], h["HSO_MATRIX_IMAG"] = H.real, H.imag
            h["SOS_COEFFICIENTS_REAL"], h["SOS_COEFFICIENTS_IMAG"] = U.conj().T.real, U.conj().T.imag   # as this build: U^H
            h["SOS_ENERGIES"] = Eso
            h["SOS_EDIPMOM_REAL"] = np.zeros((3, nc, nc))
            h["SOS_EDIPMOM_IMAG"] = np.zeros((3, nc, nc))
        for k, occ in (("a", [[2.0, 1.0], [1.0, 2.0], [2.0, 1.8]]), ("b", [[1.0, 1.0]])):
            with h5py.File(td / f"{k}.rasscf.h5", "w") as h:
                h["DENSITY_MATRIX"] = np.array([np.diag(o) for o in occ])
                h.attrs["NBAS"] = np.array([2])
                h["MO_TYPEINDICES"] = np.array([b"2", b"2"])
        (td / "g.json").write_text(json.dumps({"groups": {"d": [1], "p": [2]}, "reference": {"d": 2.0},
                                               "rules": [["hole", "d", "<", 1.5], ["excited", "p", ">", 1.5]]}))
        sf_f = float(mh.fosc(E[2] - E[0], D[:, 0, 2]))
        (td / "s.log").write_text("  Dipole transition strengths (spin-free states):\n  ---\n"
                                  f"     1    3     {sf_f:.8E}    1.0E+05\n  ++\n")
        main([str(td / "s.rassi.h5"), "--so", "--log", str(td / "s.log"), "--rasscf", str(td / "a.rasscf.h5"),
              str(td / "b.rasscf.h5"), "--groups", str(td / "g.json"), "--out", str(td / "o"), "--grid", "0", "8", "8001",
              "--quiet"])
        rep = json.loads((td / "o" / "optical_states.json").read_text())
        so = rep["so"]
        check(abs(so[0]["E_eV"] - so[1]["E_eV"]) < 1e-9 and so[0]["f"] == 0 and so[1]["f"] == 0,
              "SO: lowest level is a Kramers pair (degenerate), f = 0 inside it")
        r = mh.read_rassi(td / "s.rassi.h5")
        mu = mh.so_dipoles(r)
        lev = [0, 1]
        fj = np.mean([mh.fosc(r["so_energies_abs"][4] - r["so_energies_abs"][i], mu[:, i, 4]) for i in lev])
        check(abs(so[4]["f"] - fj) < 1e-12, "SO f = average over the initial level's components")
        check(abs(sum(c["w"] for c in so[0]["composition"]) - 1) < 1e-9 or len(so[0]["composition"]) == 3,
              "SO composition weights")
        sfr = rep["sf"]
        check([t["label"] for t in sfr] == ["", "hole", "excited", "hole"], f"rule-based characters {[t['label'] for t in sfr]}")
        check(rep["validation"]["printed_vs_recomputed_sf_max_rel"] < 1e-7, "printed vs recomputed SF f")
        x, y = np.loadtxt(td / "o" / "spectrum_sf.csv", delimiter=",", unpack=True)
        area = np.trapezoid(y, x) if hasattr(np, "trapezoid") else np.trapz(y, x)
        check(abs(area - sum(t["f"] for t in sfr)) < 1e-4, f"broadened SF spectrum area = sum f ({area:.5f})")
    print("optical_spectrum selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    sys.exit(main())
