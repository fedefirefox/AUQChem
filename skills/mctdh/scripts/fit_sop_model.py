#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Sum-of-products (polynomial) model of a 2D stretch PES (S0 + two core-excited states A, B of a collinear triatomic)
in S0 dimensionless normal coordinates: the input of MCTDH-type engines (renormalizer_coherence.py; an MCTDH operator
file needs the same coefficients). AUQChem mctdh skill.

MCTDH-type codes need the potential as a sum of products; MCTDH would use potfit, we fit polynomials (the vibronic-model
standard, cf. VCHam/PyVCHAM) and report the error. Coordinates: S0 minimum r0 and Hessian from a bicubic spline of the
grid; Wilson GF modes; Q = L^-1 (r - r0), q = sqrt(w) Q (dimensionless). Each surface V_s(q1, q2) = sum c_nm q1^n q2^m,
n + m <= order, least squares on the grid points inside an energy window above that surface's minimum.
Energies: S0 relative to its minimum; A/B relative to E_ref = mean vertical CE energy at r0 (as core_coherence_grid.py).
    python fit_sop_model.py --pes pes.npz --masses m1,m2,m3 --out model.json [--keys r1,r2,V_gs,V_A,V_B --order 6 --window 3.0]
           [--poly-npz poly.npz]
    python fit_sop_model.py test     synthetic exact-polynomial PES: GF frequencies, ~0 fit error, input coefficients (~1 s)
--poly-npz writes the fitted polynomials back onto the grid (keys r1, r2, V_gs, V_A, V_B) for an identical-Hamiltonian
grid-vs-MPS check (core_coherence_grid.py impulsive on it vs renormalizer_coherence.py run: gate |d chi| < 1e-2).
Report the fit RMS/max inside the window; the published-case fit (order 6, 3 eV) had RMS of a few meV.
Tested 18 Nov 2026: reproduces the project fit coefficients exactly (case-studies, Example D).
Tested 23 Nov 2026: test PASS (omega 4e-16, RMS 2e-11 meV, coefficients 1e-7); the refactor into fit() leaves the published
  N2O order-6 model JSON and the --poly-npz arrays byte-identical.
Provenance: generalised from the PES-fit tool of an open-code core-hole-coherence reproduction project.
"""
import argparse
import sys
import json

import numpy as np
from scipy.interpolate import RectBivariateSpline
from scipy.optimize import minimize

ANG = 1.8897261246
EH_EV = 27.211386245988
AMU = 1822.888486


def gf_modes(F, masses):
    m1, m2, m3 = (m * AMU for m in masses)
    G = np.array([[1 / m1 + 1 / m2, -1 / m2], [-1 / m2, 1 / m2 + 1 / m3]])
    w, V = np.linalg.eigh(G)
    Gh = V @ np.diag(np.sqrt(w)) @ V.T
    lam, U = np.linalg.eigh(Gh @ F @ Gh)
    return np.sqrt(lam), Gh @ U          # omega (Eh), L = dr/dQ


def powers(order):
    return [(n, k - n) for k in range(order + 1) for n in range(k, -1, -1)]


def main():
    if sys.argv[1:2] == ["test"]:
        raise SystemExit(0 if selftest() else 1)
    ap = argparse.ArgumentParser()
    ap.add_argument("--pes", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--order", type=int, default=6)
    ap.add_argument("--window", type=float, default=3.0, help="eV above each surface's grid minimum")
    ap.add_argument("--poly-npz", default=None)
    ap.add_argument("--keys", default="r1,r2,V_gs,V_A,V_B", help="npz keys: r1,r2,ground,A,B (r in Angstrom, V in Eh)")
    ap.add_argument("--masses", required=True, help="m1,m2,m3 in amu")
    a = ap.parse_args()
    model, poly = fit(np.load(a.pes), a.keys, [float(x) for x in a.masses.split(",")], a.order, a.window)
    json.dump(model, open(a.out, "w"), indent=1)
    print(f"S0 minimum r0 = {np.round(np.array(model['r0_ang']), 4)} A; omega = {np.round(np.array(model['omega_cm']), 1)} cm-1")
    for k in ("gs", "A", "B"):
        print(f"  {k}: order {a.order} fit RMS {model['fit_rms_meV'][k]:.2f} meV, max {model['fit_max_meV'][k]:.2f} meV "
              f"(window {a.window} eV)")
    if a.poly_npz:
        k1, k2 = a.keys.split(",")[:2]
        d0 = np.load(a.pes)
        np.savez(a.poly_npz, r1=d0[k1], r2=d0[k2], V_gs=poly["gs"], V_A=poly["A"], V_B=poly["B"])


def fit(d0, keys, masses, order, window):
    """The fit itself: d0 = PES arrays (dict-like), keys 'r1,r2,ground,A,B', masses (amu). Returns (model, poly)."""
    k1, k2, kg, ka, kb = keys.split(",")
    d = {"gs": d0[kg], "A": d0[ka], "B": d0[kb]}
    r1, r2 = d0[k1] * ANG, d0[k2] * ANG
    spl = {k: RectBivariateSpline(r1, r2, d[k], kx=3, ky=3) for k in ("gs", "A", "B")}
    i0 = np.unravel_index(np.argmin(d["gs"]), d["gs"].shape)
    res = minimize(lambda x: spl["gs"](x[0], x[1])[0, 0], [r1[i0[0]], r2[i0[1]]], method="Nelder-Mead",
                   options=dict(xatol=1e-7, fatol=1e-12))
    x0 = res.x
    F = np.array([[spl["gs"](*x0, dx=2)[0, 0], spl["gs"](*x0, dx=1, dy=1)[0, 0]],
                  [spl["gs"](*x0, dx=1, dy=1)[0, 0], spl["gs"](*x0, dy=2)[0, 0]]])
    om, L = gf_modes(F, masses)
    Linv = np.linalg.inv(L)
    R1, R2 = np.meshgrid(r1, r2, indexing="ij")
    X = np.stack([R1 - x0[0], R2 - x0[1]], -1) @ Linv.T * np.sqrt(om)     # dimensionless q on the grid
    e0 = spl["gs"](*x0)[0, 0]
    eref = 0.5 * (spl["A"](*x0)[0, 0] + spl["B"](*x0)[0, 0])
    P = powers(order)
    A = np.stack([X[..., 0] ** n * X[..., 1] ** m for n, m in P], -1)
    model = dict(omega_eV=list(om * EH_EV), omega_cm=list(om * 219474.6313705), r0_ang=list(x0 / ANG),
                 dr_dq_ang=(L / np.sqrt(om) / ANG).tolist(), order=order, window_eV=window,
                 E_ref_eV=eref * EH_EV, E_gs_min_eV=e0 * EH_EV, states=["A", "B"], pot={}, fit_rms_meV={}, fit_max_meV={})
    poly = {}
    for k, shift in (("gs", e0), ("A", eref), ("B", eref)):
        V = (d[k] - shift) * EH_EV
        m = (V - np.nanmin(V)) < window
        c, *_ = np.linalg.lstsq(A[m], V[m], rcond=None)
        fit = A @ c
        err = (fit - V)[m] * 1000
        model["pot"][k] = [(float(ci), [int(n), int(mm)]) for ci, (n, mm) in zip(c, P) if abs(ci) > 1e-9]
        model["fit_rms_meV"][k] = float(np.sqrt(np.mean(err ** 2)))
        model["fit_max_meV"][k] = float(np.max(np.abs(err)))
        poly[k] = fit / EH_EV + shift
    return model, poly


def selftest():
    """Synthetic PES that is an exact polynomial in the S0 dimensionless normal coordinates (built from a known force
    constant matrix and masses): the fit must return the GF frequencies, a fit error ~0 and the input coefficients."""
    masses = [14.003074, 14.003074, 15.994915]
    F = np.array([[1.0, 0.1], [0.1, 0.7]])                                   # Eh / bohr^2
    om, L = gf_modes(F, masses)
    r0 = np.array([2.13, 2.24])                                              # bohr
    r1, r2 = np.linspace(1.8, 2.5, 36), np.linspace(1.9, 2.6, 36)
    R1, R2 = np.meshgrid(r1, r2, indexing="ij")
    q = np.stack([R1 - r0[0], R2 - r0[1]], -1) @ np.linalg.inv(L).T * np.sqrt(om)
    cA = {(1, 0): 0.08, (0, 1): -0.05, (2, 0): 0.010, (1, 1): 0.004, (0, 3): 0.002}   # eV, relative to E_ref
    cB = {(1, 0): -0.06, (0, 1): 0.07, (0, 2): 0.012, (2, 1): -0.001}
    Vgs = 0.5 * (om[0] * q[..., 0] ** 2 + om[1] * q[..., 1] ** 2)                     # Eh, harmonic in q
    pol = lambda c: sum(v * q[..., 0] ** n * q[..., 1] ** m for (n, m), v in c.items()) / EH_EV
    VA, VB = 15.0 + pol(cA), 15.1 + pol(cB)                                           # vertical offsets (Eh)
    d0 = dict(r1=r1 / ANG, r2=r2 / ANG, V_gs=Vgs, V_A=VA, V_B=VB)
    model, _ = fit(d0, "r1,r2,V_gs,V_A,V_B", masses, 4, 50.0)
    dw = float(np.max(abs(np.array(model["omega_eV"]) / (om * EH_EV) - 1)))
    rms = max(model["fit_rms_meV"].values())
    got = {k: {tuple(p): c for c, p in model["pot"][k]} for k in ("A", "B")}
    # E_ref = mean vertical energy at r0 (eV): constant terms shift by -/+ 0.05 Eh; compare the non-constant terms
    dc = 0.0
    for k, c in (("A", cA), ("B", cB)):
        # the fitted modes may differ in sign from the construction: compare |coefficients| of odd terms up to sign
        for (n, m), v in c.items():
            g = got[k].get((n, m), 0.0)
            dc = max(dc, abs(abs(g) - abs(v)) / abs(v))
    ok = dw < 1e-6 and rms < 1e-3 and dc < 1e-4
    print(f"fit_sop_model test: GF omega dev {dw:.1e}, fit RMS {rms:.1e} meV, coefficient dev {dc:.1e} -> {'PASS' if ok else 'FAIL'}")
    return ok


if __name__ == "__main__":
    main()
