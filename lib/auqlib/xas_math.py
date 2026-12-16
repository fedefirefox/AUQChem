# SPDX-License-Identifier: Apache-2.0
"""X-ray absorption algebra shared by the bridge and the assembly tools: oscillator strengths, the impulsive-probe
absorption of a wavepacket (population + coherence parts), broadening and pump-probe photoselection weights.

Theory in two lines: for |Psi> = sum_k d_k |k> and core finals f, a_fk = d_k t_fk (t_fk = <f|e.mu|k>);
A(w) = -w Im sum_f S_f B_f(w) with S_f = sum_k a_fk, B_f = sum_l a_fl* / (w - w_fl + i gamma); the k = l terms are
the population part, the rest the coherence part. Parallel pump/probe photoselection multiplies a line by
0.6 (1 + 2 cos^2 a), perpendicular by 0.6 (2 - cos^2 a) (a = angle between pump and probe transition dipoles; both
average to 1 over random a, i.e. to the isotropic spectrum).

Usage
    from auqlib import xas_math as xm
    full, pop = xm.absorption(grid_eV, omega_fk, t_fk, d, gamma_eV)          # one probe polarization
    full, pop = xm.absorption_probe(grid_eV, omega_fk, t3_fk, d, gamma, probe="iso"|"par", eps=e_lab)
    y = xm.gaussian_broaden(grid, y, fwhm);  s = xm.broaden_sticks(grid, E, f, fwhm_g, fwhm_l)
    w = xm.kappa(t_cf, mu_pump, geometry="parallel")
    python xas_math.py selftest
Tested 23 Nov 2026: selftest (absorption algebra: full = population for one state and coherence != 0 for two;
area normalisation of the stick broadening; orientation average of the photoselection weights = 1 to 1e-3 over
2e5 random pairs; SO model). The absorption formula reproduces the production assembly of a production case (same
function, moved here unchanged).
Provenance: the impulsive-probe absorption and Gaussian broadening of one production snapshot-bridge library, the
Voigt stick broadening and photoselection weight of a second project, and the 0.6(1+2cos^2) normalisation of a
third (orientation average = isotropic spectrum).
"""
from __future__ import annotations

import math
import sys

import numpy as np

HARTREE_EV = 27.211386245988
SO_MODEL_2P = ((-0.4, 2.0 / 3.0), (0.8, 1.0 / 3.0))   # example atomic 2p SO model (1.2 eV splitting): (shift eV, weight)


def fosc_ev(omega_ev, t) -> np.ndarray:
    """f = 2/3 omega |t|^2 with omega in eV, t (3, ...) in a.u."""
    return 2.0 / 3.0 * np.asarray(omega_ev) / HARTREE_EV * np.sum(np.abs(np.asarray(t)) ** 2, axis=0)


def absorption(grid, omega_fk, t_fk, d, gamma):
    """Impulsive-probe absorption of sum_k d_k |k> for one probe polarization (t_fk = <f|e.mu|k>, (Nf, Nk));
    returns (full, population) on `grid` (same unit as omega and gamma = Lorentzian HWHM)."""
    grid = np.asarray(grid, float)
    a = np.asarray(t_fk) * np.asarray(d)[None, :]
    S = a.sum(axis=1)
    G = 1.0 / (grid[:, None, None] - np.asarray(omega_fk)[None, :, :] + 1j * gamma)
    B = np.einsum("gfl,fl->gf", G, np.conj(a))
    full = -np.imag(B @ S) * grid
    pop = -np.imag(np.einsum("gfk,fk->g", G, np.abs(a) ** 2)) * grid
    return full, pop


def absorption_probe(grid, omega_fk, t3_fk, d, gamma, probe="iso", eps=None):
    """probe='iso': mean over x, y, z (isotropic probe); 'par': t projected on the lab polarization eps."""
    if probe == "iso":
        out = [absorption(grid, omega_fk, t3_fk[c], d, gamma) for c in range(3)]
        return sum(o[0] for o in out) / 3.0, sum(o[1] for o in out) / 3.0
    e = np.asarray(eps, dtype=complex)
    e = e / np.linalg.norm(e)
    return absorption(grid, omega_fk, np.einsum("c,cfk->fk", e, t3_fk), d, gamma)


def gaussian_broaden(grid, y, fwhm):
    """Convolution with a unit-area Gaussian of FWHM `fwhm` on a uniform grid (edges: zero padding)."""
    if fwhm <= 0:
        return np.asarray(y)
    grid = np.asarray(grid, float)
    dx = grid[1] - grid[0]
    if np.abs(np.diff(grid) - dx).max() > 1e-6 * abs(dx):
        raise ValueError("gaussian_broaden needs a uniform grid")
    sig = fwhm / (2 * math.sqrt(2 * math.log(2)))
    x = np.arange(-5 * sig, 5 * sig + dx / 2, dx)
    k = np.exp(-0.5 * (x / sig) ** 2)
    y = np.asarray(y)
    if y.ndim == 1:
        return np.convolve(y, k / k.sum(), mode="same")
    return np.array([np.convolve(r, k / k.sum(), mode="same") for r in y])


def broaden_sticks(grid, pos, amp, fwhm_g=0.3, fwhm_l=0.0):
    """Sum of unit-area profiles (Voigt; pure Gaussian if fwhm_l = 0, pure Lorentzian if fwhm_g = 0) x amp."""
    grid = np.asarray(grid, float)[:, None]
    pos, amp = np.asarray(pos, float).ravel()[None, :], np.asarray(amp, float).ravel()
    x = grid - pos
    if fwhm_l <= 0:
        s = fwhm_g / 2.3548200450309493
        prof = np.exp(-0.5 * (x / s) ** 2) / (s * np.sqrt(2 * np.pi))
    elif fwhm_g <= 0:
        g = fwhm_l / 2
        prof = g / np.pi / (x ** 2 + g ** 2)
    else:
        from scipy.special import voigt_profile
        prof = voigt_profile(x, fwhm_g / 2.3548200450309493, fwhm_l / 2)
    return prof @ amp


def kappa(t, mu_pump, geometry="parallel"):
    """Photoselection weight of lines with transition dipoles t (3, ...) for a pump dipole mu_pump (3,): 0.6(1+2cos^2a)
    (parallel), 0.6(2-cos^2a) (perpendicular), 1 (isotropic)."""
    if geometry in ("iso", "isotropic"):
        return np.ones(np.asarray(t).shape[1:])
    t = np.asarray(t)
    mu = np.asarray(mu_pump)
    tn = np.sum(np.abs(t) ** 2, axis=0)
    c2 = np.abs(np.einsum("c,c...->...", np.conj(mu), t)) ** 2 / np.maximum(tn * np.real(np.vdot(mu, mu)), 1e-300)
    if geometry in ("par", "parallel"):
        return 0.6 * (1 + 2 * c2)
    if geometry in ("perp", "perpendicular"):
        return 0.6 * (2 - c2)
    raise ValueError(geometry)


def so_model_lines(omega, f, model=SO_MODEL_2P):
    """Split spin-free lines by an atomic SO model: each line -> (omega + dE_j, w_j f); returns (2, ...) arrays."""
    return np.array([omega + de for de, _ in model]), np.array([w * f for _, w in model])


def selftest() -> int:
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    grid = np.linspace(288, 292, 801)
    om = np.array([[290.0, 290.3]])
    t = np.array([[1.0, 0.5j]])
    full, pop = absorption(grid, om, t, np.array([1.0, 0.0]), 0.05)
    check(np.allclose(full, pop), "one populated state: full = population")
    full, pop = absorption(grid, om, t, np.array([1.0, 1.0]) / np.sqrt(2), 0.05)
    check(np.all(pop >= -1e-12) and np.abs(full - pop).max() > 1e-3, "two states: coherence part present, population >= 0")
    # population part integrates to pi * sum |a|^2 * w (Lorentzian area), check on a wide grid
    g2 = np.linspace(200, 380, 360001)
    _, p2 = absorption(g2, om, t, np.array([1.0, 1.0]) / np.sqrt(2), 0.05)
    area = np.trapezoid(p2 / g2, g2) if hasattr(np, "trapezoid") else np.trapz(p2 / g2, g2)
    check(abs(area - np.pi * (0.5 + 0.125)) < 2e-3, f"Lorentzian area of the population part {area:.4f}")
    s = broaden_sticks(g2, [290.0, 291.0], [1.0, 2.0], 0.4, 0.1)
    a = np.trapezoid(s, g2) if hasattr(np, "trapezoid") else np.trapz(s, g2)
    check(abs(a - 3.0) < 2e-3, f"Voigt sticks unit area x amplitude ({a:.4f})")
    rng = np.random.default_rng(0)
    tt = rng.normal(size=(3, 200000))
    mu = rng.normal(size=3)
    kp, kq = kappa(tt, mu, "parallel").mean(), kappa(tt, mu, "perpendicular").mean()
    check(abs(kp - 1) < 5e-3 and abs(kq - 1) < 5e-3, f"orientation average of photoselection weights {kp:.4f}, {kq:.4f}")
    o2, f2 = so_model_lines(np.array([160.0]), np.array([0.3]))
    check(np.allclose(o2[:, 0], [159.6, 160.8]) and np.isclose(f2.sum(), 0.3), "2p SO model split")
    y = np.zeros(801)
    y[400] = 1.0
    yb = gaussian_broaden(grid, y, 0.2)
    check(abs(yb.sum() - 1) < 1e-12 and abs(grid[np.argmax(yb)] - 290.0) < 1e-9, "Gaussian convolution keeps area/centre")
    print("xas_math selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    print(__doc__)
    sys.exit(2)
