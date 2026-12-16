# SPDX-License-Identifier: Apache-2.0
"""Orientation-averaged (gas-phase, random molecular orientation) dipole phase, defined without averaging phases.

Lab frame: linear polarisation along lab z, photoelectron detected along a lab direction k_LF. For a molecular
orientation R the lab amplitude is f_R(E) = sum_lm X_lm(n_k) sum_q (n_eps)_q B_lm,q(E), where n_k = R^T k_LF and
n_eps = R^T z are the molecular-frame directions and B = (-i)^l e^{i sigma_l} conj(D) (Coulomb phase included).
The orientation-averaged interference between neighbouring energies,
    C_i = < f_R*(E_i) f_R(E_{i+1}) >_R ,
defines the orientation-averaged phase increment arg C_i. Channels (ion states / hole sites) are distinguishable:
their C_i are added (incoherent sum) before taking the argument. This is the small-step limit of the
RABBITT/streaking observable for randomly oriented molecules; it is NOT an average of phases.
Angle-integrated version: < integral dk f* f' >_R = (1/3) sum_{lm,q} B_lm,q(E_i)* B_lm,q(E_{i+1}) (exact).

Effective phase (v2, alias-free; the default of `effective_phase`):
  phi_eff(E) = sigma_L(E) + sum_{j<i} arg[ C_j exp(-i (sigma_L(E_j+1) - sigma_L(E_j))) ],  referenced to E_ref,
with sigma_L = arg Gamma(L + 1 + i eta), eta = -Z/k, the Coulomb phase of a reference wave (L = 1 for a 1s hole),
common to all channels at equal kinetic energy. It equals the plain cumulative arg C_j (v1) wherever the grid
resolves the phase, but the divergent Coulomb phase near threshold (increments > pi per step, below ~0.04 eV on a
0.01 eV grid) no longer aliases. tau = hbar dphi_eff/dE; Coulomb-corrected: phi_eff - sigma_L and tau - tau_C.

Tested 2026-11-23: selftest (pure p wave: beta = 2, I_perp = 0; pure s wave: beta = 0; quadrature weights sum to 1;
v2 recovers an analytic phase through a Coulomb phase that aliases v1) PASS.
Provenance: generalized from a photoionization-dipole project library (v1 + the audited v2 phase accumulation).
"""
import numpy as np
from numpy.polynomial.legendre import leggauss

from . import HARTREE_EV, HBAR_EV_FS
from .amplitudes import real_sph_harm, coulomb_phase

_XYZ_FROM_STORAGE = [2, 0, 1]        # storage (y, z, x) -> (x, y, z)


def sphere_quadrature(nt=24, nphi=48):
    """Gauss-Legendre in cos(theta) x uniform phi; weights sum to 1."""
    x, w = leggauss(nt)
    th = np.arccos(x)
    ph = np.arange(nphi) * 2 * np.pi / nphi
    T, P = np.meshgrid(th, ph, indexing='ij')
    n = np.stack([np.sin(T) * np.cos(P), np.sin(T) * np.sin(P), np.cos(T)], -1).reshape(-1, 3)
    W = (np.outer(w, np.full(nphi, 1.0 / nphi)) / 2).ravel()
    return n, W


def orientations(kind, nt=24, nphi=48, ngamma=24):
    """MF directions (n_eps, n_k) and weights for lab k || eps ('par') or lab k perpendicular to eps ('perp')."""
    n, w = sphere_quadrature(nt, nphi)
    if kind == 'par':
        return n, n, w
    if kind != 'perp':
        raise ValueError(f"kind must be 'par' or 'perp', not {kind!r}")
    # orthonormal (u, v) perpendicular to n; k = cos g u + sin g v  (average over azimuth of k about eps)
    a = np.where(np.abs(n[:, 2:3]) < 0.9, np.array([[0, 0, 1.0]]), np.array([[1.0, 0, 0]]))
    u = np.cross(n, a); u /= np.linalg.norm(u, axis=1, keepdims=True)
    v = np.cross(n, u)
    g = np.arange(ngamma) * 2 * np.pi / ngamma
    nk = (np.cos(g)[None, :, None] * u[:, None, :] + np.sin(g)[None, :, None] * v[:, None, :]).reshape(-1, 3)
    ne = np.repeat(n, ngamma, axis=0)
    return ne, nk, np.repeat(w / ngamma, ngamma)


def _xlm(lm, nvec):
    th = np.arccos(np.clip(nvec[:, 2], -1, 1)); ph = np.arctan2(nvec[:, 1], nvec[:, 0])
    return np.array([real_sph_harm(int(l), int(m), th, ph) for l, m in lm])        # (nLM, N)


def lab_correlations(B, lm, kind, chunk=2048, **quad):
    """For one channel B (nLM, 3[y,z,x], nE): S0[E] = <|f|^2>, C1[i] = <f*(E_i) f(E_i+1)> over orientations."""
    ne, nk, w = orientations(kind, **quad)
    Bx = B[:, _XYZ_FROM_STORAGE, :]                                       # (nLM, 3[x,y,z], nE)
    nE = B.shape[-1]
    S0 = np.zeros(nE); C1 = np.zeros(max(nE - 1, 0), complex)
    for s in range(0, len(w), chunk):
        X = _xlm(lm, nk[s:s + chunk])                                       # (nLM, Nc)
        G = np.einsum('ln,nq->nlq', X, ne[s:s + chunk]).reshape(X.shape[1], -1)   # (Nc, nLM*3)
        f = G @ Bx.reshape(-1, nE)                                           # (Nc, nE)
        ww = w[s:s + chunk][:, None]
        S0 += np.sum(ww * np.abs(f) ** 2, axis=0)
        C1 += np.sum(ww * np.conj(f[:, :-1]) * f[:, 1:], axis=0)
    return S0, C1


def integrated_correlations(B):
    """Electron-angle-integrated, orientation-averaged S0 and C1 (exact)."""
    S0 = np.sum(np.abs(B) ** 2, axis=(0, 1)) / 3
    C1 = np.sum(np.conj(B[..., :-1]) * B[..., 1:], axis=(0, 1)) / 3
    return S0, C1


def effective_phase(C1, e_ev, e_ref_ev=10.0, charge=1.0, coulomb_l=1):
    """Effective spectral phase from interference correlations C1 on the kinetic-energy grid e_ev [eV].

    coulomb_l = L: alias-free v2 accumulation (Coulomb increments of an l = L wave removed analytically, then sigma_L
    added back). coulomb_l = None: plain cumulative arg C1 (v1; aliases where the phase step exceeds pi).
    Returns dict(phi, phi_cc, tau, tau_cc, tau_coulomb, em, max_inc) with phi referenced to the grid point closest to
    e_ref_ev; phi_cc/tau_cc are Coulomb-corrected (None for v1); tau on midpoints em.
    """
    e = np.asarray(e_ev, float)
    i = int(np.argmin(np.abs(e - e_ref_ev)))
    em = 0.5 * (e[1:] + e[:-1])
    if coulomb_l is None:
        inc = np.angle(C1)
        phi = np.concatenate([[0.0], np.cumsum(inc)]); phi -= phi[i]
        return dict(phi=phi, phi_cc=None, tau=HBAR_EV_FS * inc / np.diff(e), tau_cc=None, tau_coulomb=None,
                    em=em, max_inc=float(np.max(np.abs(inc))) if inc.size else 0.0)
    k = np.sqrt(2 * np.clip(e, 1e-300, None) / HARTREE_EV)
    s = coulomb_phase(coulomb_l, -charge / k)
    inc = np.angle(C1 * np.exp(-1j * np.diff(s)))
    phi_cc = np.concatenate([[0.0], np.cumsum(inc)]); phi_cc -= phi_cc[i]
    phi = phi_cc + (s - s[i])
    de = np.diff(e)
    return dict(phi=phi, phi_cc=phi_cc, tau=HBAR_EV_FS * np.diff(phi) / de, tau_cc=HBAR_EV_FS * np.diff(phi_cc) / de,
                tau_coulomb=HBAR_EV_FS * np.diff(s) / de, em=em, max_inc=float(np.max(np.abs(inc))) if inc.size else 0.0)


def phase_from_correlations(C1, e_ev, e_ref_ev=10.0, charge=1.0, coulomb_l=1):
    """(phi, tau [fs], E_mid) of `effective_phase` (v2 by default; coulomb_l=None reproduces the v1 accumulation)."""
    r = effective_phase(C1, e_ev, e_ref_ev, charge, coulomb_l)
    return r['phi'], r['tau'], r['em']
