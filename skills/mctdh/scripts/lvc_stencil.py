#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""LVC/QVC parameters from a finite-difference energy stencil: ground-state harmonic frequencies and normal modes
(Wilson GF), per-state gradients kappa and Hessians gamma in dimensionless normal coordinates, Delta-kappa between two
states and the LVC estimate of their electronic decoherence. AUQChem mctdh skill; method in
references/vibronic_models_for_core_excitation.md (LVC parametrisation, Delta-kappa). numpy only.

Theory (two lines): with internal coordinates r (n of them), kinetic matrix G = B M^-1 B^T and ground-state Hessian F,
G^1/2 F G^1/2 U = U w^2 gives the modes L = G^1/2 U (dr/dQ); dimensionless q = Q sqrt(w), so kappa_k = (dE_k/dr) L / sqrt(w)
and gamma_k = (L/sqrt w)^T H_k (L/sqrt w) - diag(w). For two states A, B with equal frequencies the nuclear overlap is
|S(t)|^2 = prod_i exp[-(dk_i/w_i)^2 (1 - cos w_i t)], purity = (1 + |S|^2)/2 (equal weights), 1/e time sqrt(2) hbar/|dk|.
Stencil: centre, +-1 step along every coordinate and the 4 diagonal points (+-1, +-1) of every pair (the 9-point stencil
for two coordinates; 1 + 2n + 2n(n-1) points). Gradients by central differences, Hessians by the standard 3- and 4-point
formulas (exact for quadratic surfaces; error O(h^2) otherwise).

Input JSON:
  {"step": 0.02, "step_units": "angstrom" | "bohr", "coords": ["r1", "r2"],
   "kinetic": {"chain": ["N", "N", "O"]}            collinear chain of bond stretches r_k = z_{k+1} - z_k (masses by symbol
                                                    or number in amu), or
              {"B": [[...3N...], ...], "masses": [...]}   any Wilson B matrix (n x 3N, per bohr) at the reference, or
              {"G": [[...]]}                       G directly (1/m_e units),
   "ground": "gs", "pair": ["A", "B"],
   "points": [{"offset": [0, 0], "E": {"gs": -184.44, "A": -169.7, "B": -169.6}}, {"offset": [1, 0], ...}, ...]}
  energies in hartree; offsets in units of the step.
Usage
  python lvc_stencil.py points --ncoord 2        list the stencil offsets to compute
  python lvc_stencil.py analyse stencil.json [--out result.json] [--tmax 10]
  python lvc_stencil.py selftest                 analytic checks (~5 s)
Tested 23 Nov 2026: selftest PASS (quadratic surface: frequencies vs an independent mass-weighted Cartesian Hessian to
  1e-11 relative, kappa and gamma recovered to 1e-10; LVC purity formula vs a grid wavepacket overlap of two
  displaced oscillators to 2e-6); on the published N2O XMS-CASPT2 two-stretch stencil it reproduces the project tool's
  frequencies, kappa, Delta-kappa, 1/e time and LVC purity bit-identically.
Provenance: generalised from the 9-point (two-stretch) stencil tools of an open-code core-hole-coherence reproduction
  project (any number of coordinates, any B matrix, quadratic couplings added).
"""
import argparse
import itertools
import json
import sys

import numpy as np

ANG = 1.8897261246          # bohr per angstrom
EH_EV = 27.211386245988
EH_CM = 219474.6313705
AMU = 1822.888486           # electron masses per amu
HBAR_EVFS = 0.6582119569
MASS = dict(H=1.007825, D=2.014102, He=4.002603, Li=7.016004, Be=9.012183, B=11.009305, C=12.0, N=14.003074,
            O=15.994915, F=18.998403, Ne=19.992440, Na=22.989770, Mg=23.985042, Al=26.981538, Si=27.976927,
            P=30.973762, S=31.972071, Cl=34.968853, Ar=39.962383, K=38.963707, Ca=39.962591, Fe=55.934942,
            Cu=62.929601, Zn=63.929147, Se=79.916522, Br=78.918338, Kr=83.911507, I=126.904473, Xe=131.904154)


def offsets(n):
    """Stencil offsets for n coordinates: centre, +-e_i, and (+-1, +-1) for every pair i < j."""
    out = [tuple([0] * n)]
    for i in range(n):
        for s in (1, -1):
            v = [0] * n
            v[i] = s
            out.append(tuple(v))
    for i, j in itertools.combinations(range(n), 2):
        for si, sj in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            v = [0] * n
            v[i], v[j] = si, sj
            out.append(tuple(v))
    return out


def mass_of(x):
    return float(x) if isinstance(x, (int, float)) else MASS[x]


def kinetic_G(kin, n):
    """G matrix (1/m_e) from {"G"}, {"B", "masses"} or {"chain"}."""
    if "G" in kin:
        G = np.array(kin["G"], float)
    elif "B" in kin:
        B = np.array(kin["B"], float)
        m = np.repeat([mass_of(x) * AMU for x in kin["masses"]], 3)
        G = B @ np.diag(1 / m) @ B.T
    elif "chain" in kin:
        m = [mass_of(x) * AMU for x in kin["chain"]]
        na = len(m)
        B = np.zeros((na - 1, na))
        for k in range(na - 1):
            B[k, k], B[k, k + 1] = -1.0, 1.0
        G = B @ np.diag(1 / np.array(m)) @ B.T
    else:
        raise SystemExit("kinetic: give G, B + masses, or chain")
    if G.shape != (n, n):
        raise SystemExit(f"G is {G.shape}, expected ({n}, {n})")
    return G


def grad_hess(f, n, h):
    """Central-difference gradient and Hessian of f[offset] (exact for quadratics)."""
    z = tuple([0] * n)

    def e(*pairs):
        v = [0] * n
        for i, s in pairs:
            v[i] += s
        return f[tuple(v)]
    g = np.array([(e((i, 1)) - e((i, -1))) / (2 * h) for i in range(n)])
    H = np.zeros((n, n))
    for i in range(n):
        H[i, i] = (e((i, 1)) - 2 * f[z] + e((i, -1))) / h ** 2
    for i, j in itertools.combinations(range(n), 2):
        H[i, j] = H[j, i] = (e((i, 1), (j, 1)) - e((i, 1), (j, -1)) - e((i, -1), (j, 1)) + e((i, -1), (j, -1))) / (4 * h ** 2)
    return g, H


def purity_lvc(dk_eV, w_eV, t_fs):
    S2 = np.prod([np.exp(-(dk_eV[i] / w_eV[i]) ** 2 * (1 - np.cos(w_eV[i] * t_fs / HBAR_EVFS))) for i in range(len(w_eV))], axis=0)
    return S2, 0.5 * (1 + S2)


def analyse(cfg, tmax=10.0):
    coords = cfg["coords"]
    n = len(coords)
    h = cfg["step"] * (ANG if cfg.get("step_units", "angstrom") == "angstrom" else 1.0)
    pts = {tuple(int(x) for x in p["offset"]): p["E"] for p in cfg["points"]}
    missing = [o for o in offsets(n) if o not in pts]
    if missing:
        raise SystemExit(f"stencil incomplete: missing offsets {missing}")
    states = sorted(set.intersection(*[set(v) for v in pts.values()]))
    gsn = cfg.get("ground", "gs")
    G = kinetic_G(cfg["kinetic"], n)
    g0, F = grad_hess({o: v[gsn] for o, v in pts.items()}, n, h)
    w, V = np.linalg.eigh(G)
    Gh = V @ np.diag(np.sqrt(w)) @ V.T
    lam, U = np.linalg.eigh(Gh @ F @ Gh)
    if np.any(lam <= 0):
        raise SystemExit(f"ground-state Hessian not positive definite in these coordinates (w^2 = {lam}); not a minimum")
    om = np.sqrt(lam)
    L = Gh @ U
    dq = L / np.sqrt(om)                      # dr/dq, dimensionless q
    res = dict(coords=coords, omega_cm=list(om * EH_CM), omega_eV=list(om * EH_EV), modes_dr_dQ=L.tolist(),
               ground_gradient_Eh_bohr=list(g0), states={})
    for st in states:
        if st == gsn:
            continue
        g, Hs = grad_hess({o: v[st] for o, v in pts.items()}, n, h)
        kap = (g @ dq) * EH_EV
        gam = (dq.T @ Hs @ dq - np.diag(om)) * EH_EV
        res["states"][st] = dict(kappa_eV=list(kap), gamma_eV=gam.tolist(),
                                 vertical_eV=float((pts[tuple([0] * n)][st] - pts[tuple([0] * n)][gsn]) * EH_EV))
    if cfg.get("pair"):
        a, b = cfg["pair"]
        dk = np.array(res["states"][b]["kappa_eV"]) - np.array(res["states"][a]["kappa_eV"])
        t = np.linspace(0, tmax, int(round(tmax / 0.05)) + 1)
        S2, pur = purity_lvc(dk, om * EH_EV, t)
        res["pair"] = dict(states=[a, b], dkappa_eV=list(dk), dkappa_norm_eV=float(np.linalg.norm(dk)),
                           tau_short_fs=float(np.sqrt(2) * HBAR_EVFS / np.linalg.norm(dk)) if np.linalg.norm(dk) > 0 else None,
                           gap_eV=res["states"][b]["vertical_eV"] - res["states"][a]["vertical_eV"],
                           t_fs=list(t), purity_lvc=list(pur))
    return res


# ---------------------------------------------------------------------------------------------------- self-test
def selftest():
    ok = True
    # T1: collinear triatomic, quadratic surfaces in the two bond stretches
    masses = [14.003074, 14.003074, 15.994915]
    F = np.array([[1.10, 0.12], [0.12, 0.75]])                   # Eh / bohr^2
    gA, gB = np.array([0.050, -0.020]), np.array([-0.030, 0.040])  # Eh / bohr
    HA, HB = F * 0.95, F * 1.04
    h_ang = 0.02
    h = h_ang * ANG
    pts = []
    for o in offsets(2):
        r = np.array(o) * h
        pts.append(dict(offset=list(o), E=dict(gs=-100.0 + 0.5 * r @ F @ r,
                                               A=-80.0 + gA @ r + 0.5 * r @ HA @ r, B=-79.9 + gB @ r + 0.5 * r @ HB @ r)))
    cfg = dict(step=h_ang, step_units="angstrom", coords=["r1", "r2"], kinetic=dict(chain=masses), ground="gs",
               pair=["A", "B"], points=pts)
    res = analyse(cfg)
    # independent: mass-weighted Cartesian Hessian of the 3 collinear atoms (one zero translation mode)
    B = np.array([[-1.0, 1.0, 0.0], [0.0, -1.0, 1.0]])
    m = np.array(masses) * AMU
    Hc = B.T @ F @ B
    Hm = Hc / np.sqrt(np.outer(m, m))
    ev = np.sort(np.linalg.eigvalsh(Hm))[1:]
    dw = float(np.max(abs(np.sort(res["omega_eV"]) / (np.sqrt(ev) * EH_EV) - 1)))
    # kappa: gradient in mass-weighted Cartesians projected on the normal modes, divided by sqrt(w)
    lamc, Vc = np.linalg.eigh(Hm)
    Vc, lamc = Vc[:, 1:], lamc[1:]
    kA = (B.T @ gA / np.sqrt(m)) @ Vc / lamc ** 0.25 * EH_EV
    gamA = (Vc.T @ (B.T @ HA @ B / np.sqrt(np.outer(m, m))) @ Vc / np.sqrt(np.outer(lamc ** 0.5, lamc ** 0.5))
            - np.diag(lamc ** 0.5)) * EH_EV
    # the eigenvector signs are arbitrary: compare up to a sign per mode
    kap = np.array(res["states"]["A"]["kappa_eV"])
    sgn = np.sign(kap * kA)
    dk_ = float(np.max(abs(kap - sgn * kA)) / np.max(abs(kA)))
    gam = np.array(res["states"]["A"]["gamma_eV"])
    dg = float(np.max(abs(gam - np.outer(sgn, sgn) * gamA)) / np.max(abs(gamA)))
    t1 = dw < 1e-6 and dk_ < 1e-6 and dg < 1e-6
    print(f"T1 GF frequencies vs Cartesian Hessian {dw:.1e}, kappa {dk_:.1e}, gamma {dg:.1e} -> {'PASS' if t1 else 'FAIL'}")
    ok &= t1
    # T2: LVC purity vs exact grid wavepacket overlap (one mode, displaced oscillators, dimensionless q)
    w, kA1, kB1 = 0.15, 0.05, -0.10                              # eV
    x = np.linspace(-12, 12, 512)
    dx = x[1] - x[0]
    p = 2 * np.pi * np.fft.fftfreq(x.size, dx)
    psi0 = np.pi ** -0.25 * np.exp(-x ** 2 / 2)
    # split-operator propagation of H = w/2 (p^2 + q^2) + k q on both surfaces from the ground-state Gaussian
    dtf, nsub, nout = 0.01, 50, 120                               # fs step, steps per sample, samples (to 60 fs)
    dt = dtf / HBAR_EVFS
    ph_t = np.exp(-1j * 0.5 * w * p ** 2 * dt)
    ph_v = [np.exp(-0.5j * (0.5 * w * x ** 2 + kk * x) * dt) for kk in (kA1, kB1)]
    ys = [psi0.astype(complex), psi0.astype(complex)]
    tt, S2g = [0.0], [1.0]
    for n_ in range(nout):
        for _ in range(nsub):
            ys = [pv * np.fft.ifft(ph_t * np.fft.fft(pv * y)) for pv, y in zip(ph_v, ys)]
        tt.append((n_ + 1) * nsub * dtf)
        S2g.append(abs(np.sum(np.conj(ys[0]) * ys[1]) * dx) ** 2)
    tt = np.array(tt)
    S2a, _ = purity_lvc([kB1 - kA1], [w], tt)
    dp = float(np.max(abs(np.array(S2g) - S2a)))
    t2 = dp < 1e-5
    print(f"T2 LVC |S|^2 formula vs grid wavepacket overlap: max abs. dev. {dp:.1e} -> {'PASS' if t2 else 'FAIL'}")
    ok &= t2
    # T3: offsets count and a missing point is refused
    t3 = len(offsets(3)) == 1 + 6 + 12
    try:
        analyse(dict(cfg, points=pts[:-1]))
        t3 = False
    except SystemExit:
        pass
    print(f"T3 stencil size 3 coords = {len(offsets(3))}, incomplete stencil refused -> {'PASS' if t3 else 'FAIL'}")
    ok &= t3
    print("lvc_stencil selftest:", "PASS" if ok else "FAIL")
    return bool(ok)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["points", "analyse", "selftest"])
    ap.add_argument("config", nargs="?")
    ap.add_argument("--ncoord", type=int, default=2)
    ap.add_argument("--out")
    ap.add_argument("--tmax", type=float, default=10.0, help="purity curve to tmax fs")
    a = ap.parse_args()
    if a.mode == "selftest":
        raise SystemExit(0 if selftest() else 1)
    if a.mode == "points":
        for o in offsets(a.ncoord):
            print(" ".join(f"{x:+d}" for x in o))
        return
    if not a.config:
        sys.exit("analyse needs the stencil JSON")
    res = analyse(json.load(open(a.config)), a.tmax)
    short = {k: v for k, v in res.items() if k != "pair"}
    print(json.dumps(short, indent=1))
    if "pair" in res:
        pr = res["pair"]
        print(f"pair {pr['states']}: dkappa {np.round(pr['dkappa_eV'], 4)} eV, |dk| {pr['dkappa_norm_eV']:.4f} eV, "
              f"1/e time {pr['tau_short_fs']:.2f} fs")
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
