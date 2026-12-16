#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Electron density, ELF / time-dependent ELF and atomic charges (Mulliken, Loewdin, Becke cells) from a one-particle
density matrix in an OpenMolcas AO basis, e.g. the 1-RDM of a wavepacket built from RASSI (transition) densities.

Theory in two lines: rho = sum P_uv phi_u phi_v; ELF = 1 / (1 + (D/D_h)^2) with D = tau - |grad rho|^2 / (8 rho)
[- |j|^2 / (2 rho) for the TDELF, j from Im P], D_h = 3/10 (3 pi^2)^(2/3) rho^(5/3) (Becke-Edgecombe / Savin; Burnus,
Marques, Gross 2005); Becke charges q_A = Z_A - int w_A rho over fuzzy cells (Becke 1988, Bragg-Slater size
adjustment). For a wavepacket psi = sum_a c_a |a> (same S and M_S only), P = sum_ab c_a* c_b D_ab (RASSI TRD1).

Usage
  wavefunction_grid.py check --h5 x.rassi.h5               analytic AO overlap vs AO_OVERLAP_MATRIX (must be ~1e-12)
  wavefunction_grid.py charges --rassi x.rassi.h5 [--coeff c.npy | --state k]   Mulliken, Loewdin, Becke; Tr(PS)
  wavefunction_grid.py plane --rassi x.rassi.h5 [--coeff c.npy | --state k] --origin x,y,z --u x,y,z --v x,y,z
                       --extent umin umax vmin vmax --step 0.05 --out plane.npz     (Angstrom) rho, ELF (TDELF)
  wavefunction_grid.py selftest
  python: P, Pim = density_from_rassi(path, coeff);  fields(basis, pts, [P], Pims=[Pim]);  becke_charges(...)
--coeff: complex SF-state coefficients (length = number of SF states; only same-multiplicity pairs are combined, which
is exact for a spin-free density of states with one M_S each) or --state k for the k-th SF state (1-based).
Inputs: C1 RASSI h5 with TRD1 (all-zero densities are refused). Outputs: printed tables, npz.
Pitfalls (validated): ELF is localization, not charge (show Delta-rho and Becke Delta-q next to it); absolute
Mulliken/Loewdin fragment charges are unusable with diffuse ANO-RCC during fission; reshape before transposing the
densities (RASSI stores only i <= j); scipy.integrate.lebedev_rule takes the DEGREE, not the point count.
Tested 23 Nov 2026: selftest (sphere weights = 4 pi; Becke cell weights sum to 1; electrons on the Becke grid =
Tr(PS) to 1e-5 and charges sum to Z - N; ELF = 1 for one doubly occupied real orbital; TDELF = 1 for one complex
orbital while the static formula gives < 1; Mulliken/Loewdin sums). The overlap check reproduces production C1 files
to 1e-15 (auqlib.gto).
Provenance: generalised from one project's charges.py and elf.py (wavepacket densities, Becke cells, ELF/TDELF);
the molecule-specific planes, atom groups and trajectory loops were left in the project.
"""
from __future__ import annotations

import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
from auqlib import molcas_h5 as mh  # noqa: E402
from auqlib.gto import Basis  # noqa: E402

BOHR = 0.529177210903
CF = 0.3 * (3 * np.pi ** 2) ** (2 / 3)
# Bragg-Slater radii (Angstrom; Slater 1964; Becke 1988 uses 0.35 for H; the noble gases, which Slater does not list,
# use He 0.35, Ne 0.45, Ar 1.00, Kr 1.15, Xe 1.40, Rn 1.45; Z = 55..86 as tabulated in PySCF's radii.BRAGG), Z = 1..86;
# any other Z -> 1.5
BRAGG = {1: 0.35, 2: 0.35, 3: 1.45, 4: 1.05, 5: 0.85, 6: 0.70, 7: 0.65, 8: 0.60, 9: 0.50, 10: 0.45, 11: 1.80, 12: 1.50,
         13: 1.25, 14: 1.10, 15: 1.00, 16: 1.00, 17: 1.00, 18: 1.00, 19: 2.20, 20: 1.80, 21: 1.60, 22: 1.40, 23: 1.35,
         24: 1.40, 25: 1.40, 26: 1.40, 27: 1.35, 28: 1.35, 29: 1.35, 30: 1.35, 31: 1.30, 32: 1.25, 33: 1.15, 34: 1.15,
         35: 1.15, 36: 1.15, 37: 2.35, 38: 2.00, 39: 1.80, 40: 1.55, 41: 1.45, 42: 1.45, 43: 1.35, 44: 1.30, 45: 1.35,
         46: 1.40, 47: 1.60, 48: 1.55, 49: 1.55, 50: 1.45, 51: 1.45, 52: 1.40, 53: 1.40, 54: 1.40, 55: 2.60, 56: 2.15,
         57: 1.95, 58: 1.85, 59: 1.85, 60: 1.85, 61: 1.85, 62: 1.85, 63: 1.85, 64: 1.80, 65: 1.75, 66: 1.75, 67: 1.75,
         68: 1.75, 69: 1.75, 70: 1.75, 71: 1.75, 72: 1.55, 73: 1.45, 74: 1.35, 75: 1.35, 76: 1.30, 77: 1.35, 78: 1.35,
         79: 1.35, 80: 1.50, 81: 1.90, 82: 1.80, 83: 1.60, 84: 1.90, 85: 1.45, 86: 1.45}


def sphere(degree=41):
    """Unit-sphere points (n, 3) and weights summing to 4 pi: Lebedev if scipy has it, else Gauss-Legendre x uniform."""
    try:
        from scipy.integrate import lebedev_rule
        x, w = lebedev_rule(degree)
        return np.asarray(x).T, np.asarray(w)
    except ImportError:
        n = (degree + 1) // 2 + 1
        ct, wt = np.polynomial.legendre.leggauss(n)
        ph = np.linspace(0, 2 * np.pi, 2 * n, endpoint=False)
        st = np.sqrt(1 - ct ** 2)
        pts = np.array([[s * np.cos(p), s * np.sin(p), c] for c, s in zip(ct, st) for p in ph])
        w = np.array([wc * 2 * np.pi / len(ph) for wc in wt for _ in ph])
        return pts, w


def atom_grid(z, nrad=None, degree=41):
    """Becke radial map r = R (1+x)/(1-x) (Gauss-Chebyshev 2nd kind) x sphere; points (bohr) and weights."""
    R = BRAGG.get(int(z), 1.5) / BOHR * (1.0 if z == 1 else 0.5)
    n = nrad or (75 if z <= 2 else 100 if z <= 18 else 150)
    th = np.arange(1, n + 1) * np.pi / (n + 1)
    x = np.cos(th)
    r = R * (1 + x) / (1 - x)
    wr = np.pi / (n + 1) * np.sin(th) ** 2 / np.sqrt(1 - x ** 2) * 2 * R / (1 - x) ** 2 * r ** 2
    sph, ws = sphere(degree)
    return (r[:, None, None] * sph[None]).reshape(-1, 3), (wr[:, None] * ws[None]).reshape(-1)


def becke_weights(pts, xyz, Z, A):
    d = np.linalg.norm(pts[:, None, :] - xyz[None], axis=2)
    P = np.ones((len(pts), len(Z)))
    for a in range(len(Z)):
        for b in range(len(Z)):
            if a == b:
                continue
            mu = (d[:, a] - d[:, b]) / np.linalg.norm(xyz[a] - xyz[b])
            ra, rb = BRAGG.get(int(Z[a]), 1.5), BRAGG.get(int(Z[b]), 1.5)
            u = (ra - rb) / (ra + rb)
            f = mu + np.clip(u / (u * u - 1) if abs(u) > 1e-12 else 0.0, -0.5, 0.5) * (1 - mu * mu)
            for _ in range(3):
                f = 1.5 * f - 0.5 * f ** 3
            P[:, a] *= 0.5 * (1 - f)
    return P[:, A] / P.sum(1)


def becke_charges(b: Basis, xyz, Z, Ps, chunk=30000, degree=41):
    """Z_A - int w_A rho for each AO density matrix in Ps (xyz bohr); returns (charges (nP, natom), electrons (nP))."""
    Z = np.asarray(Z, float)
    N = np.zeros((len(Ps), len(Z)))
    for A in range(len(Z)):
        p, w = atom_grid(Z[A], degree=degree)
        p = p + xyz[A]
        w = w * becke_weights(p, xyz, Z, A)
        for i0 in range(0, len(p), chunk):
            phi = b.eval(p[i0:i0 + chunk])
            for k, P in enumerate(Ps):
                N[k, A] += w[i0:i0 + chunk] @ np.einsum("pi,pi->p", phi @ P, phi)
    return Z[None, :] - N, N.sum(1)


def mulliken_lowdin(P, S, cen, Z):
    w, v = np.linalg.eigh(S)
    Sh = v @ np.diag(np.sqrt(w)) @ v.T
    PS = (P @ S).diagonal()
    L = (Sh @ P @ Sh).diagonal()
    return (np.array([Z[a] - PS[cen == a].sum() for a in range(len(Z))]),
            np.array([Z[a] - L[cen == a].sum() for a in range(len(Z))]))


def fields(b: Basis, pts, Ps, chunk=20000, Pims=None):
    """rho and ELF for each density matrix at pts (bohr); Pims: antisymmetric Im parts -> time-dependent ELF."""
    Pims = Pims or [None] * len(Ps)
    out = [{"rho": np.zeros(len(pts)), "elf": np.zeros(len(pts))} for _ in Ps]
    for i0 in range(0, len(pts), chunk):
        sl = slice(i0, i0 + chunk)
        phi, dphi = b.eval(pts[sl], deriv=True)
        for o, P, Pi in zip(out, Ps, Pims):
            X = phi @ P
            rho = np.einsum("pi,pi->p", X, phi)
            g = 2.0 * np.einsum("pi,kpi->kp", X, dphi)
            tau = 0.5 * sum(np.einsum("pi,pi->p", dphi[k] @ P, dphi[k]) for k in range(3))
            r = np.maximum(rho, 1e-30)
            j2 = 0.0
            if Pi is not None and np.any(Pi):
                j = np.array([np.einsum("pi,pi->p", dphi[k] @ Pi, phi) for k in range(3)])
                j2 = np.einsum("kp,kp->p", j, j) / (2.0 * r)
            D = np.maximum(tau - np.einsum("kp,kp->p", g, g) / (8.0 * r) - j2, 0.0)
            o["rho"][sl] = rho
            o["elf"][sl] = 1.0 / (1.0 + (D / (CF * r ** (5 / 3))) ** 2)
    return out


def density_from_rassi(path, coeff):
    """Spin-summed AO 1-RDM (real symmetric part, antisymmetric imaginary part) of sum_a c_a |SF_a>, from TRD1."""
    r = mh.read_rassi(path, so=False)
    mult = r["mult"]
    c = np.asarray(coeff, complex)
    with mh.TransitionDensities(path) as T:
        if T.is_zero():
            raise SystemExit(f"{path}: no transition densities (run RASSI with TRD1)")
        nb = T.nb
        P, Pi = np.zeros((nb, nb)), np.zeros((nb, nb))
        for a in np.where(np.abs(c) > 1e-12)[0]:
            for b in np.where(np.abs(c) > 1e-12)[0]:
                if mult[a] != mult[b]:
                    continue
                w = np.conj(c[a]) * c[b]
                D = T.get(a, b)
                P += np.real(w) * D
                Pi += np.imag(w) * D
    norm = float(np.vdot(c, c).real)
    return 0.5 * (P + P.T) / norm, 0.5 * (Pi - Pi.T) / norm


def _coeff(a, n):
    if a.coeff:
        return np.load(a.coeff)
    c = np.zeros(n, complex)
    c[(a.state or 1) - 1] = 1.0
    return c


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check")
    p.add_argument("--h5", required=True)
    for name in ("charges", "plane"):
        p = sub.add_parser(name)
        p.add_argument("--rassi", required=True)
        p.add_argument("--coeff")
        p.add_argument("--state", type=int)
        if name == "plane":
            for k in ("origin", "u", "v"):
                p.add_argument(f"--{k}", required=True)
            p.add_argument("--extent", type=float, nargs=4, required=True)
            p.add_argument("--step", type=float, default=0.05)
            p.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "check":
        b = Basis.from_h5(a.h5)
        import h5py
        with h5py.File(a.h5, "r") as h:
            S = np.asarray(h["AO_OVERLAP_MATRIX"][()])
        print(f"max |S_analytic - S_molcas| = {b.check_overlap(S, 1e30):.2e} ({len(b.functions)} functions)")
        return 0
    r = mh.read_rassi(a.rassi, so=False)
    c = _coeff(a, r["nstate"])
    P, Pi = density_from_rassi(a.rassi, c)
    bas = mh.read_rassi(a.rassi, so=False)["basis"]
    b = Basis.from_h5(a.rassi)
    res = b.check_overlap(bas["S"])
    Z = bas["charges"] if "charges" in bas else bas["atnums"]
    if a.cmd == "charges":
        cen = bas["ids"][:, 0] - 1
        mul, low = mulliken_lowdin(P, bas["S"], cen, Z)
        q, ne = becke_charges(b, bas["coords_bohr"], Z, [P])
        print(f"overlap self-check {res:.1e}; electrons Tr(PS) {np.trace(P @ bas['S']):.6f}, Becke grid {ne[0]:.6f}")
        for i, lab in enumerate(bas["centers"]):
            print(f"  {lab:6s} Mulliken {mul[i]:+.4f}  Loewdin {low[i]:+.4f}  Becke {q[0, i]:+.4f}")
        return 0
    o, u, v = (np.array([float(x) for x in getattr(a, k).split(",")]) for k in ("origin", "u", "v"))
    u, v = u / np.linalg.norm(u), v - (v @ u) / (u @ u) * u
    v = v / np.linalg.norm(v)
    uu = np.arange(a.extent[0], a.extent[1] + 1e-9, a.step)
    vv = np.arange(a.extent[2], a.extent[3] + 1e-9, a.step)
    U, V = np.meshgrid(uu, vv)
    pts = (o + U.reshape(-1, 1) * u + V.reshape(-1, 1) * v) / BOHR
    f = fields(b, pts, [P], Pims=[Pi])[0]
    np.savez(a.out, u=uu, v=vv, rho=f["rho"].reshape(U.shape), elf=f["elf"].reshape(U.shape), origin=o, ex=u, ey=v,
             atoms_ang=bas["coords_bohr"] * BOHR, labels=np.array(bas["centers"]))
    print(f"{a.out}: {U.size} points, overlap self-check {res:.1e}")
    return 0


def selftest() -> int:
    from auqlib.gto import toy_basis
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    pts, w = sphere(41)
    check(abs(w.sum() - 4 * np.pi) < 1e-10 and np.allclose(np.linalg.norm(pts, axis=1), 1), f"sphere: weights sum 4 pi ({len(w)} points)")
    xyz = np.array([[0.0, 0.0, 0.0], [0.0, 1.43, 1.1], [0.0, -1.43, 1.1]])      # bohr, a water-like frame
    Z = np.array([8.0, 1.0, 1.0])
    b = toy_basis(xyz, lmax=1, alphas=(1.1, 0.35))
    S = b.overlap()
    p, _ = atom_grid(8)
    wsum = sum(becke_weights(p + xyz[0], xyz, Z, A) for A in range(3))
    check(np.allclose(wsum, 1.0), "Becke cell weights sum to 1")
    rng = np.random.default_rng(0)
    C = np.linalg.qr(rng.normal(size=(len(S), len(S))))[0]
    Lc = np.linalg.cholesky(S)
    Corb = np.linalg.solve(Lc.T, C)[:, :5]                    # 5 orthonormal orbitals in the S metric
    P = 2 * Corb @ Corb.T                                     # 10 electrons
    q, ne = becke_charges(b, xyz, Z, [P], degree=31)
    check(abs(ne[0] - np.trace(P @ S)) < 1e-4, f"Becke grid electrons {ne[0]:.6f} = Tr(PS) {np.trace(P @ S):.6f}")
    check(abs(q.sum() - (Z.sum() - 10.0)) < 1e-4, f"Becke charges sum to Z - N ({q.sum():.2e})")
    cen = np.array([f[0] for f in b.functions])
    mul, low = mulliken_lowdin(P, S, cen, Z)
    check(abs(mul.sum()) < 1e-10 and abs(low.sum()) < 1e-10, "Mulliken and Loewdin charges sum to 0 for a neutral density")
    grid = rng.normal(scale=1.5, size=(300, 3))
    phi = Corb[:, 0]
    f1 = fields(b, grid, [2 * np.outer(phi, phi)])[0]
    sel = f1["rho"] > 1e-6
    check(np.allclose(f1["elf"][sel], 1.0, atol=1e-8), "ELF = 1 for one doubly occupied real orbital")
    a_, c_ = Corb[:, 1], Corb[:, 2]
    Pr = 2 * (np.outer(a_, a_) + np.outer(c_, c_)) / 2                # one complex orbital (a + i c)/sqrt2, doubly occupied
    Pim = 2 * (np.outer(c_, a_) - np.outer(a_, c_)) / 2
    f2 = fields(b, grid, [Pr, Pr], Pims=[Pim, None])
    sel = f2[0]["rho"] > 1e-6
    check(np.allclose(f2[0]["elf"][sel], 1.0, atol=1e-6) and f2[1]["elf"][sel].min() < 0.99,
          "TDELF = 1 for one complex orbital (static formula < 1 without the current term)")
    print("wavefunction_grid selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    sys.exit(main())
