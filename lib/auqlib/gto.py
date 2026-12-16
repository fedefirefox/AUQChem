# SPDX-License-Identifier: Apache-2.0
"""Contracted Gaussian basis of an OpenMolcas HDF5 file (RASSCF/RASSI .h5, C1) evaluated on grids, with values and
gradients, plus an analytic AO overlap that must reproduce Molcas' AO_OVERLAP_MATRIX (ordering/sign/normalisation check).

Theory in two lines: the basis comes from PRIMITIVE_IDS (centre, l, shell), PRIMITIVES (exponent, coefficient of a
normalised primitive) and BASIS_FUNCTION_IDS (centre, shell, l, m); angular parts are real regular solid harmonics
(Helgaker et al., eq. 6.4.47-50), p ordered (x, y, z) = m (1, -1, 0) as in Molcas.

Usage
    from auqlib.gto import Basis
    b = Basis.from_h5("x.rassi.h5"); res = b.check_overlap(S_molcas)     # raises if > tol (default 1e-6)
    phi, dphi = b.eval(points_bohr, deriv=True)                          # (npts, nbf), (3, npts, nbf)
    python gto.py check x.rasscf.h5      # residual of the analytic vs stored AO overlap
    python gto.py selftest
Tested 23 Nov 2026: selftest (analytic s-s overlap formula to 1e-12, unit self-overlaps up to l = 4, gradient vs
finite differences 1e-7); `check` on production C1 h5 files of two production cases reproduced AO_OVERLAP_MATRIX to
1.1e-15 (cc-pVDZ) and 3.9e-15 (ANO-RCC). The production evaluator gave 1.1e-6 and
1.7e-8: it did not renormalise contracted functions as Molcas does (fixed here).
Provenance: the grid evaluator of one production project (byte-identical in a second), unchanged in its algebra;
contraction renormalisation, C1 guard, CLI and selftest added.
"""
from __future__ import annotations

import sys
from math import comb, factorial, pi, sqrt

import numpy as np


def _dfact(n: int) -> int:
    return 1 if n <= 0 else n * _dfact(n - 2)


def solid_harmonic(l: int, m: int) -> dict:
    """Real regular solid harmonic S_lm as {(i, j, k): coefficient of x^i y^j z^k}."""
    am = abs(m)
    vm = 0.0 if m >= 0 else 0.5
    n = 1.0 / (2 ** am * factorial(l)) * sqrt(2 * factorial(l + am) * factorial(l - am) / (2 if m == 0 else 1))
    out: dict = {}
    for t in range((l - am) // 2 + 1):
        for u in range(t + 1):
            v = vm
            while v <= int(am / 2 - vm) + vm + 1e-9:
                c = ((-1) ** int(t + v - vm) * 0.25 ** t * comb(l, t) * comb(l - t, am + t) * comb(t, u)
                     * comb(am, int(round(2 * v))))
                key = (int(round(2 * t + am - 2 * (u + v))), int(round(2 * (u + v))), l - 2 * t - am)
                out[key] = out.get(key, 0.0) + n * c
                v += 1.0
    return {k: c for k, c in out.items() if abs(c) > 1e-14}


def _prim_norm(alpha, l: int):
    """Normalization of S_lm(r) exp(-alpha r^2) for the Racah-normalized S_lm (m independent)."""
    a = 2.0 * np.asarray(alpha, float)
    nn = l + 1
    radial = _dfact(2 * nn - 1) / (2 ** (nn + 1) * a ** nn) * np.sqrt(pi / a)
    return np.sqrt((2 * l + 1) / (4 * pi) / radial)


def _ov1d(a: int, b: int, PA, PB, p):
    out = np.zeros_like(p)
    for i in range(a + 1):
        for j in range(b + 1):
            n = i + j
            if n % 2:
                continue
            out = out + comb(a, i) * comb(b, j) * PA ** (a - i) * PB ** (b - j) * _dfact(n - 1) / (2 * p) ** (n // 2)
    return out


class Basis:
    def __init__(self, centers, shells, functions):
        self.centers = np.asarray(centers, float)          # (natom, 3) bohr
        self.shells = shells                               # (center, l, shell) -> (alpha[], coef[] incl. norm)
        self.functions = functions                         # [(center, l, shell, m)] in Molcas AO order
        self.harm = {(l, m): solid_harmonic(l, m) for (_, l, _, m) in functions}

    @classmethod
    def from_h5(cls, path, centers=None) -> "Basis":
        import h5py
        with h5py.File(path, "r") as h:
            nsym = int(np.atleast_1d(h.attrs.get("NSYM", [1]))[0])
            if nsym != 1:
                raise NotImplementedError(f"{path}: symmetry-adapted basis (NSYM={nsym}); rerun with Group = Nosym")
            pid, pr, bid = h["PRIMITIVE_IDS"][()], h["PRIMITIVES"][()], h["BASIS_FUNCTION_IDS"][()]
            xyz = h["CENTER_COORDINATES"][()] if centers is None else centers
        shells = {}
        for key in sorted({tuple(int(v) for v in r) for r in pid}):
            sel = np.all(pid == key, axis=1)
            al, co = pr[sel, 0], pr[sel, 1]
            l = key[1]
            # Molcas renormalises every contracted function: <chi|chi> = 1 even when the library coefficients are
            # rounded (cc-pVDZ: 1.1e-6 off without this step)
            ov = (2 * np.sqrt(np.outer(al, al)) / np.add.outer(al, al)) ** (l + 1.5)
            co = co / np.sqrt(float(co @ ov @ co))
            shells[(key[0] - 1, l, key[2])] = (al, co * _prim_norm(al, l))
        funcs = [(int(c) - 1, int(l), int(s), int(m)) for c, s, l, m in bid]
        return cls(xyz, shells, funcs)

    def overlap(self) -> np.ndarray:
        nb = len(self.functions)
        S = np.zeros((nb, nb))
        for i in range(nb):
            ci, li, si, mi = self.functions[i]
            ai, di = self.shells[(ci, li, si)]
            for j in range(i, nb):
                cj, lj, sj, mj = self.functions[j]
                aj, dj = self.shells[(cj, lj, sj)]
                A, B = self.centers[ci], self.centers[cj]
                al, be = ai[:, None], aj[None, :]
                p = al + be
                P = (al[..., None] * A + be[..., None] * B) / p[..., None]
                K = np.exp(-(al * be / p) * np.sum((A - B) ** 2)) * (pi / p) ** 1.5
                tot = 0.0
                for (ex1, c1) in self.harm[(li, mi)].items():
                    for (ex2, c2) in self.harm[(lj, mj)].items():
                        val = K.copy()
                        for d in range(3):
                            val = val * _ov1d(ex1[d], ex2[d], P[..., d] - A[d], P[..., d] - B[d], p)
                        tot += c1 * c2 * float(di @ val @ dj)
                S[i, j] = S[j, i] = tot
        return S

    def check_overlap(self, S_molcas, tol: float = 1e-6) -> float:
        res = float(np.abs(self.overlap() - np.asarray(S_molcas).reshape(len(self.functions), -1)).max())
        if res > tol:
            raise SystemExit(f"GTO evaluator does not reproduce the Molcas AO overlap (max deviation {res:.1e})")
        return res

    def eval(self, pts, deriv: bool = False):
        """phi (npts, nbf) and, with deriv, dphi (3, npts, nbf) at pts (npts, 3) in bohr."""
        pts = np.asarray(pts, float)
        npts, nb = len(pts), len(self.functions)
        phi = np.zeros((npts, nb))
        dphi = np.zeros((3, npts, nb)) if deriv else None
        rad = {}
        for key, (al, co) in self.shells.items():
            r = pts - self.centers[key[0]]
            r2 = np.einsum("pi,pi->p", r, r)
            e = np.exp(-np.clip(np.outer(r2, al), None, 700.0))
            R = e @ co
            dR = (e * (-2.0 * al)) @ co if deriv else None
            rad[key] = (r, R, dR)
        for f, (c, l, s, m) in enumerate(self.functions):
            r, R, dR = rad[(c, l, s)]
            poly = np.zeros(npts)
            grad = np.zeros((3, npts)) if deriv else None
            for (i, j, k), cf in self.harm[(l, m)].items():
                xi, yj, zk = r[:, 0] ** i, r[:, 1] ** j, r[:, 2] ** k
                poly += cf * xi * yj * zk
                if deriv:
                    if i:
                        grad[0] += cf * i * r[:, 0] ** (i - 1) * yj * zk
                    if j:
                        grad[1] += cf * j * r[:, 1] ** (j - 1) * xi * zk
                    if k:
                        grad[2] += cf * k * r[:, 2] ** (k - 1) * xi * yj
            phi[:, f] = poly * R
            if deriv:
                dphi[:, :, f] = grad * R + poly * dR * r.T
        return (phi, dphi) if deriv else phi


def toy_basis(centers, lmax=2, alphas=(1.3, 0.4)) -> Basis:
    """A small two-primitive-contraction basis up to lmax on every centre (tests and examples)."""
    shells, funcs = {}, []
    for c in range(len(centers)):
        for l in range(lmax + 1):
            al = np.array(alphas, float)
            co = np.array([0.6, 0.5]) * _prim_norm(al, l)
            shells[(c, l, 1)] = (al, co)
            ms = [1, -1, 0] if l == 1 else list(range(-l, l + 1))
            funcs += [(c, l, 1, m) for m in ms]
    b = Basis(centers, shells, funcs)
    # normalise the contractions (self-overlap 1)
    d = np.sqrt(np.diag(b.overlap()))
    for key in list(shells):
        k = next(i for i, f in enumerate(funcs) if (f[0], f[1], f[2]) == key)
        al, co = shells[key]
        shells[key] = (al, co / d[k])
    return Basis(centers, shells, funcs)


def selftest() -> int:
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    # analytic s-s overlap of two normalised primitives
    a, b_, R = 0.8, 0.3, 1.7
    bas = Basis([[0, 0, 0], [0, 0, R]], {(0, 0, 1): (np.array([a]), _prim_norm([a], 0)),
                                        (1, 0, 1): (np.array([b_]), _prim_norm([b_], 0))},
                [(0, 0, 1, 0), (1, 0, 1, 0)])
    S = bas.overlap()
    ref = (2 * np.sqrt(a * b_) / (a + b_)) ** 1.5 * np.exp(-a * b_ / (a + b_) * R ** 2)
    check(abs(S[0, 1] - ref) < 1e-12 and abs(S[0, 0] - 1) < 1e-12, f"s-s overlap analytic ({S[0, 1]:.6f} vs {ref:.6f})")
    prim = Basis([[0, 0, 0]], {(0, l, 1): (np.array([0.7]), _prim_norm([0.7], l)) for l in range(5)},
                 [(0, l, 1, m) for l in range(5) for m in ([1, -1, 0] if l == 1 else range(-l, l + 1))])
    Sp = prim.overlap()
    check(np.abs(np.diag(Sp) - 1).max() < 1e-12 and np.abs(Sp - np.diag(np.diag(Sp))).max() < 1e-12,
          "normalised, orthogonal real solid harmonics up to l = 4 on one centre")
    tb = toy_basis([[0, 0, 0], [0.0, 1.2, 0.9]], lmax=2)
    pts = np.random.default_rng(0).normal(size=(5, 3))
    phi, dphi = tb.eval(pts, deriv=True)
    h = 1e-5
    num = np.array([(tb.eval(pts + h * e) - tb.eval(pts - h * e)) / (2 * h) for e in np.eye(3)])
    check(np.abs(num - dphi).max() < 1e-7, f"gradients vs finite differences ({np.abs(num - dphi).max():.1e})")
    # numerical overlap on a grid vs analytic
    g = np.linspace(-7, 7, 71)
    X, Y, Z = np.meshgrid(g, g, g, indexing="ij")
    P = np.c_[X.ravel(), Y.ravel(), Z.ravel()]
    ph = tb.eval(P)
    Sn = ph.T @ ph * (g[1] - g[0]) ** 3
    check(np.abs(Sn - tb.overlap()).max() < 2e-3, f"grid quadrature of the overlap ({np.abs(Sn - tb.overlap()).max():.1e})")
    print("gto selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    if len(sys.argv) > 2 and sys.argv[1] == "check":
        import h5py
        b = Basis.from_h5(sys.argv[2])
        with h5py.File(sys.argv[2], "r") as h:
            S = np.asarray(h["AO_OVERLAP_MATRIX"][()])
        print(f"{sys.argv[2]}: {len(b.functions)} functions, max |S_analytic - S_molcas| = {b.check_overlap(S, 1e30):.2e}")
        sys.exit(0)
    print(__doc__)
    sys.exit(2)
