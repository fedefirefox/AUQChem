#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Core photoionization dipoles from Dyson orbitals with partial Coulomb waves (photoelectrons of tens to hundreds of eV).
AUQChem ukrmolplus skill; method, numerics and gates: references/dyson_coulomb_high_energy.md. Needs PySCF + scipy.

Theory (Dyson orbitals: Oana & Krylov, JCP 127, 234106 (2007); partial-wave cross sections: Oana & Krylov, JCP 131,
124114 (2009); Coulomb instead of plane waves: Gozem et al., JPCL 6, 4532 (2015); two-centre interference: Cohen & Fano,
Phys. Rev. 150, 30 (1966)):
  length-gauge amplitude for ionising the N-electron state i into ion state f + electron (energy E, direction k^)
      d_if(E, k^) = < psi_{E,k^}^(-) | eps . r - c | phi_D^{if} >,   phi_D = sqrt(N) <Psi_f^{N-1}|Psi_i^N>  (Dyson orbital)
  c = <phi_D|eps.r|phi_D>/<phi_D|phi_D> (the Dyson centroid along eps) = the continuum orthogonalised to phi_D (exact
  identity), which makes the amplitude independent of the dipole origin. Energy-normalised incoming Coulomb wave of a
  charge-Z ion (Z = +1 for a cation made from a neutral):
      psi_{E,k^}(r) = sqrt(k) sqrt(2/pi) sum_lm i^l e^{-i sigma_l} [F_l(eta, k r)/(k r)] Y_lm(r^) Y_lm(k^),  eta = -Z/k
  hence d(E, k^) = sqrt(2k/pi) sum_lm (-i)^l e^{i sigma_l} Y_lm(k^) I_lm,  I_lm = int [F_l/(kr)] Y_lm(r^) (eps.r - c) phi_D,
  and the angle-integrated products (2k/pi) sum_lm I^a_lm* I^b_lm (diagonal: cross section; off-diagonal: interference
  of two paths into the same ion state, incl. the two-centre factor when they emit from different atoms).
Numerics: F_l by Numerov (k h ~ 0.02, R = 60 bohr) with a Frobenius-series start for high l and WKB normalisation;
Dyson orbitals on an UNPRUNED PySCF Becke grid (default 150 x 590); real spherical harmonics; l <= lmax (30).

Usage
  python dyson_coulomb_dipoles.py test                    gates G1 (hydrogenic vs Stobbe: Z=1 at 10 eV, Z=7 at 395 eV) and
                                                          G2 (plane-wave limit vs analytic Fourier transform); ~7 min, 1 core
  python dyson_coulomb_dipoles.py run --dyson A=rassi.dys.molden.SF.1 --dyson B=rassi.dys.molden.SF.2 \
         --nfinal 2 --final-names F1,F2 --eps x --emin 388 --emax 402 --de 1 --out dipoles_x
      Inputs: OpenMolcas RASSI DYSO + DYSExport Molden files, one per initial (N-electron) state; in each file the
      orbitals are the Dyson orbitals to the final (N-1) states in RASSI order, Ene = binding energy (Eh), Occup = Dyson
      intensity. Output: dipoles.npz (E_eV, I[chan, E, lm] real, sigma[E, l], chans "<label>_<final>", lmax, Z, origin,
      eps, BE_eV, dyson_intensity) + dipoles.json (per-channel info, gates on the real orbitals: G2, l_max - 6,
      Coulomb-centre sensitivity, Dyson centroids). Run once per probe polarisation (e.g. x and z for orientation averages).
Tested 18 Nov 2026 (S3DF milano, PySCF 2.x): gates PASS (G1 2.8e-4 / 6.8e-5, G2 9.4e-3; real Dyson orbitals 7e-4).
"""
import argparse
import json
import os
import sys

import numpy as np
from scipy import special as sp
from scipy.interpolate import CubicSpline

C_AU = 137.035999084
BOHR2_MB = 28.0028
EH_EV = 27.211386245988


# ---------------------------------------------------------------- radial Coulomb functions
def coulomb_F(lmax, k, Z, rmax=60.0, kh=0.02):
    """F_l(eta, k r) for l = 0..lmax on a radial mesh, normalised to unit asymptotic amplitude.
    Numerov needs h^2 |f| << 1, but near the origin h^2 l(l+1)/r^2 is large for high l: each l therefore starts at the
    radius where h^2 l(l+1)/r^2 < 0.1, from the exact Frobenius series of u'' = [l(l+1)/r^2 - 2Z/r - k^2] u,
    u = r^{l+1} sum a_n r^n, a_{n+1} = -(2 Z a_n + k^2 a_{n-1}) / ((n+1)(n+2l+2)), and the series also fills r < r_start.
    Normalisation: the WKB invariant u^2 + (u'/q)^2 equals A^2 k/q(r) at finite r, so A = sqrt(inv q/k)."""
    h = kh / k
    r = np.arange(1, int(rmax / h) + 1) * h
    F = np.zeros((lmax + 1, r.size))
    for l in range(lmax + 1):
        f = l * (l + 1) / r ** 2 - 2.0 * Z / r - k ** 2
        n0 = max(1, int(np.ceil(np.sqrt(10.0 * l * (l + 1)))))
        a = [1.0, -Z / (l + 1)]
        for n in range(1, 40):
            a.append(-(2 * Z * a[n] + k ** 2 * a[n - 1]) / ((n + 1) * (n + 2 * l + 2)))
        a = np.array(a)
        rs = r[: n0 + 1]
        # series, scaled by r_start^(l+1) to avoid underflow: u(r) = (r/r_s)^(l+1) * sum a_n r^n
        u = np.zeros(r.size)
        u[: n0 + 1] = (rs / rs[-1]) ** (l + 1) * np.polyval(a[::-1], rs)
        w = 1 - h * h * f / 12.0
        for n in range(n0, r.size - 1):
            u[n + 1] = ((12 - 10 * w[n]) * u[n] - w[n - 1] * u[n - 1]) / w[n + 1]
        tail = slice(int(0.95 * r.size), r.size - 1)
        up = np.gradient(u, h)
        q = np.sqrt(np.maximum(k ** 2 + 2.0 * Z / r - l * (l + 1) / r ** 2, 1e-12))
        inv = u[tail] ** 2 + (up[tail] / q[tail]) ** 2
        A = np.sqrt(np.mean(inv * q[tail] / k))
        F[l] = u / A
    eta = -Z / k
    sigma = np.array([sp.loggamma(l + 1 + 1j * eta).imag for l in range(lmax + 1)])
    return r, F, sigma


def real_sph_degree(l, theta, phi):
    """Real orthonormal spherical harmonics of one degree l, m = -l..l: array (2l+1, npts)."""
    Ys = [np.real(sp.sph_harm_y(l, 0, theta, phi))]
    for m in range(1, l + 1):
        Y = sp.sph_harm_y(l, m, theta, phi)
        Ys.append(np.sqrt(2) * (-1) ** m * Y.real)
        Ys.insert(0, np.sqrt(2) * (-1) ** m * Y.imag)
    return np.array(Ys)


def real_sph(lmax, theta, phi):
    """Real orthonormal spherical harmonics Y_lm(theta, phi), m = -l..l, as a list per l of arrays (2l+1, npts)."""
    return [real_sph_degree(l, theta, phi) for l in range(lmax + 1)]


def partial_wave_integrals(coords, weights, phi_vals, eps, k, Z, lmax, origin):
    """I_lm = int [F_l(kr)/(kr)] Y_lm(r^) (eps . r) phi(r) d^3r on the given quadrature (r relative to origin)."""
    x = coords - origin
    r = np.linalg.norm(x, axis=1)
    rr = np.maximum(r, 1e-12)
    theta = np.arccos(np.clip(x[:, 2] / rr, -1, 1))
    ph = np.arctan2(x[:, 1], x[:, 0])
    rg, F, sigma = coulomb_F(lmax, k, Z)
    # eps . r measured from the origin. For eps = x (perpendicular to the molecular axis z) and an origin on the axis the
    # length-gauge amplitude is origin-independent even for a continuum not orthogonal to phi_D (eps . shift = 0).
    integrand = weights * ((coords - origin) @ eps) * phi_vals
    Ys = real_sph(lmax, theta, ph)
    I = []
    for l in range(lmax + 1):
        Fl = CubicSpline(np.concatenate([[0.0], rg]), np.concatenate([[0.0], F[l]]))(np.minimum(r, rg[-1]))
        radial = Fl / (k * rr)
        I.append(Ys[l] @ (integrand * radial))
    return I, sigma


class Expansion:
    """Cache for one quadrature + origin: angles and real harmonics computed once, radial functions once per (k, Z)."""

    def __init__(self, coords, weights, origin, lmax):
        x = coords - origin
        self.r = np.linalg.norm(x, axis=1)
        rr = np.maximum(self.r, 1e-12)
        self.rr = rr
        self.w = weights
        self.xo = x
        self.lmax = lmax
        self.Ys = real_sph(lmax, np.arccos(np.clip(x[:, 2] / rr, -1, 1)), np.arctan2(x[:, 1], x[:, 0]))
        self.radial = None

    def set_k(self, k, Z):
        rg, F, sigma = coulomb_F(self.lmax, k, Z)
        rc = np.minimum(self.r, rg[-1])
        self.radial = [CubicSpline(np.concatenate([[0.0], rg]), np.concatenate([[0.0], F[l]]))(rc) / (k * self.rr)
                       for l in range(self.lmax + 1)]
        self.sigma, self.k = sigma, k

    def integrals(self, phi_vals, eps):
        g = self.w * (self.xo @ eps) * phi_vals
        return [self.Ys[l] @ (g * self.radial[l]) for l in range(self.lmax + 1)]


def amplitude(I, sigma, k, kdir):
    """Molecular-frame energy-normalised amplitude d(E, k^) for unit vectors kdir (n, 3)."""
    kd = kdir / np.linalg.norm(kdir, axis=1)[:, None]
    th = np.arccos(np.clip(kd[:, 2], -1, 1))
    ph = np.arctan2(kd[:, 1], kd[:, 0])
    Ys = real_sph(len(I) - 1, th, ph)
    d = np.zeros(len(kd), complex)
    for l in range(len(I)):
        d += (-1j) ** l * np.exp(1j * sigma[l]) * (Ys[l].T @ I[l])
    return np.sqrt(2 * k / np.pi) * d


def angle_integrated(Ia, Ib, k):
    return (2 * k / np.pi) * sum(np.vdot(a, b) for a, b in zip(Ia, Ib))


# ---------------------------------------------------------------- tests
def test():
    from pyscf import gto, dft
    ok = True
    # G1: hydrogenic 1s, Z_nuc = Z_ion = Z: H at 10 eV and Z = 7 at 395 eV (k/Z = 0.8, the N 1s regime), against
    # the Stobbe formula with hydrogenic scaling sigma_Z(w) = sigma_H(w/Z^2)/Z^2. (H at 395 eV, k/Z = 5.4, probes only the
    # nuclear cusp, which atom-centred quadratures do not resolve; it is far from the systems treated here.)
    for Zn, Ekin_eV in ((1, 10.0), (7, 395.0)):
        mol = gto.M(atom="H 0 0 0", basis="sto-3g", spin=1)
        gr = dft.gen_grid.Grids(mol)
        gr.level = 8
        gr.build()
        r = np.linalg.norm(gr.coords, axis=1)
        phi = np.sqrt(Zn ** 3 / np.pi) * np.exp(-Zn * r)
        k = np.sqrt(2 * Ekin_eV / EH_EV)
        I, sg = partial_wave_integrals(gr.coords, gr.weights, phi, np.array([1.0, 0, 0]), k, float(Zn), 4, np.zeros(3))
        w = Zn ** 2 / 2 + k ** 2 / 2
        sig = 4 * np.pi ** 2 * w / C_AU * angle_integrated(I, I, k).real * BOHR2_MB
        wh, n = w / Zn ** 2, Zn / k
        stobbe = (2 ** 9 * np.pi ** 2 / 3) / C_AU * (0.5 / wh) ** 4 * np.exp(-4 * n * np.arctan(1 / n)) / (1 - np.exp(-2 * np.pi * n)) * BOHR2_MB / Zn ** 2
        rel = abs(sig / stobbe - 1)
        ok &= rel < 5e-3
        print(f"G1 hydrogenic Z = {Zn}, E_kin = {Ekin_eV:6.1f} eV: sigma = {sig:.6e} Mb, Stobbe = {stobbe:.6e} Mb, "
              f"rel. dev. {rel:.1e} -> {'PASS' if rel < 5e-3 else 'FAIL'}")
    # G2: plane-wave limit vs ft_ao on an off-centre N 1s-like orbital (real N2O-like geometry, ANO-L basis)
    mol = gto.M(atom="N 0 0 -2.1267; N 0 0 0; O 0 0 2.2395", unit="bohr", basis="ano", charge=0)
    from pyscf import scf
    mf = scf.RHF(mol).run(verbose=0)
    c = mf.mo_coeff[:, 2]                      # an N 1s (third lowest MO)
    gr = dft.gen_grid.Grids(mol)
    gr.level = 6
    gr.build()
    phi = dft.numint.eval_ao(mol, gr.coords) @ c
    k = np.sqrt(2 * 395.0 / EH_EV)
    eps = np.array([1.0, 0, 0])
    kdirs = np.array([[1, 0, 0], [0, 0, 1], [1, 0, 1], [0.3, 0.5, 0.8]], float)
    from pyscf.gto.ft_ao import ft_ao
    kd = kdirs / np.linalg.norm(kdirs, axis=1)[:, None]

    def phitilde(G):
        return ft_ao(mol, G) @ c                # int e^{-iG.r} phi(r) d^3r
    dk = 1e-4
    ana = []
    for kv in kd * k:
        dpx = (phitilde((kv + [dk, 0, 0])[None]) - phitilde((kv - [dk, 0, 0])[None])) / (2 * dk)
        ana.append(1j * dpx[0] / (2 * np.pi) ** 1.5 * np.sqrt(k))     # energy-normalised plane wave
    ana = np.array(ana)
    gr = dft.gen_grid.Grids(mol)
    gr.atom_grid, gr.prune = (150, 590), None
    gr.build()
    phi = dft.numint.eval_ao(mol, gr.coords) @ c
    I, sg = partial_wave_integrals(gr.coords, gr.weights, phi, eps, k, 0.0, 30, np.zeros(3))
    num = amplitude(I, sg, k, kdirs)
    e2 = np.max(abs(num - ana)) / np.max(abs(ana))
    print(f"G2 plane-wave limit: partial-wave sum (lmax 30, unpruned (150,590) grid) vs analytic Fourier transform of an "
          f"off-centre N 1s at 395 eV: max rel. dev. {e2:.1e} -> {'PASS' if e2 < 1e-2 else 'FAIL'}")
    print("   (a brute-force e^{-ik.r} quadrature on the same grid is not used: it is erratic, 2e-2...2e-1, because the diffuse"
          " tails need an angular resolution no practical grid has; the partial-wave sum band-limits them)")
    ok &= e2 < 1e-2
    print("ALL", "PASS" if ok else "FAIL")
    return ok


# ---------------------------------------------------------------- production
def batched_integrals(gr, origin, phis, eps, Egrid, Z, lmax, shift=None):
    """I[c, e, (l,m)] for channels c (orbital values phis[c]) and energies e; harmonics per l on the fly.
    shift[c] (optional): operator eps.(r - origin) - shift[c]. With shift = <phi|eps.(r-O)|phi>/<phi|phi> this equals the
    amplitude with the continuum orthogonalised to phi (exact identity), which is independent of the dipole origin."""
    x = gr.coords - origin
    r = np.linalg.norm(x, axis=1)
    rr = np.maximum(r, 1e-12)
    th, ph = np.arccos(np.clip(x[:, 2] / rr, -1, 1)), np.arctan2(x[:, 1], x[:, 0])
    op = (x @ eps)[None, :] - (np.zeros(len(phis)) if shift is None else np.asarray(shift))[:, None]
    g = gr.weights * op * phis                                          # (nchan, npts)
    rad = []
    for E in Egrid:
        k = np.sqrt(2 * E / EH_EV)
        rg, F, sigma = coulomb_F(lmax, k, Z)
        rc = np.minimum(r, rg[-1])
        rad.append((k, sigma, [CubicSpline(np.concatenate([[0.0], rg]), np.concatenate([[0.0], F[l]]))(rc) / (k * rr)
                               for l in range(lmax + 1)]))
    nlm = (lmax + 1) ** 2
    I = np.zeros((phis.shape[0], len(Egrid), nlm))
    sig = np.array([s_[1] for s_ in rad])
    for l in range(lmax + 1):
        Yl = real_sph_degree(l, th, ph)                                 # (2l+1, npts); one degree at a time
        sl = slice(l * l, (l + 1) ** 2)
        for e, (k, sigma, radl) in enumerate(rad):
            I[:, e, sl] = (g * radl[l]) @ Yl.T
    return I, sig


def amp_from_I(Ivec, sigma, k, kdirs, lmax):
    return amplitude([Ivec[l * l:(l + 1) ** 2] for l in range(lmax + 1)], sigma, k, kdirs)


def mulliken_atoms(mol, c):
    S = mol.intor("int1e_ovlp")
    pop = c * (S @ c)
    out = np.zeros(mol.natm)
    for i, (sh0, sh1, p0, p1) in enumerate(mol.aoslice_by_atom()):
        out[i] = pop[p0:p1].sum()
    return out / max(pop.sum(), 1e-30)


def parse_origin(spec, mol):
    Zc, xyz = mol.atom_charges(), mol.atom_coords()
    if spec == "charge":
        return (Zc[:, None] * xyz).sum(0) / Zc.sum()
    if spec.startswith("atom:"):
        return xyz[int(spec.split(":")[1])]
    raise SystemExit(f"--origin {spec}: use charge or atom:<index>")


def run(a):
    from pyscf import dft
    from pyscf.gto.ft_ao import ft_ao
    from pyscf.tools import molden
    eps = {"x": np.array([1.0, 0, 0]), "y": np.array([0, 1.0, 0]), "z": np.array([0, 0, 1.0])}[a.eps]
    chans, info, mol0 = [], {}, None
    names = a.final_names.split(",") if a.final_names else None
    for spec in a.dyson:
        lab, path = spec.split("=", 1)
        mol, ene, coef, occ, irrep, spin = molden.load(path)
        mol0 = mol0 or mol
        S = mol.intor("int1e_ovlp")
        nf = a.nfinal or coef.shape[1]
        for f in range(nf):
            c = coef[:, f] / np.sqrt(coef[:, f] @ S @ coef[:, f]) * np.sqrt(occ[f])   # |phi_D|^2 = Dyson intensity
            fname = names[f] if names else f"F{f + 1}"
            pop = {f"{mol.atom_pure_symbol(i)}{i + 1}": float(v) for i, v in enumerate(mulliken_atoms(mol, c))}
            chans.append(f"{lab}_{fname}")
            info[chans[-1]] = dict(BE_eV=float(ene[f]) * EH_EV, dyson_intensity=float(occ[f]), mulliken=pop, coef=c)
    gr = dft.gen_grid.Grids(mol0)
    gr.atom_grid, gr.prune = (a.nrad, a.nang), None
    gr.build()
    ao = dft.numint.eval_ao(mol0, gr.coords)
    phis = np.array([ao @ info[c]["coef"] for c in chans])
    O = parse_origin(a.origin, mol0)
    if a.alt_origin:
        Oalt = parse_origin(a.alt_origin, mol0)
    else:                                           # default check: the atom nearest to the chosen centre
        Oalt = mol0.atom_coords()[int(np.argmin(np.linalg.norm(mol0.atom_coords() - O, axis=1)))]
    Egrid = np.arange(a.emin, a.emax + 1e-9, a.de)
    echk = a.echeck if a.echeck is not None else float(Egrid[len(Egrid) // 2])
    checks = {}
    # G2 on the real Dyson orbitals: plane-wave limit vs analytic Fourier transform
    kdirs = np.array([[1.0, 0, 0], [1.0, 0, 1.0], [0.3, 0.5, 0.8]])
    kd = kdirs / np.linalg.norm(kdirs, axis=1)[:, None]
    kc = np.sqrt(2 * echk / EH_EV)
    Ipw, spw = batched_integrals(gr, np.zeros(3), phis, eps, [echk], 0.0, a.lmax)
    devs = []
    for ci, cn in enumerate(chans):
        c = info[cn]["coef"]
        ft = lambda G: (ft_ao(mol0, G) @ c)[0]
        dk = 1e-4
        ana = np.array([1j * (ft((kv + dk * eps)[None]) - ft((kv - dk * eps)[None])) / (2 * dk) for kv in kd * kc])
        ana *= np.sqrt(kc) / (2 * np.pi) ** 1.5
        devs.append(float(np.max(abs(amp_from_I(Ipw[ci, 0], spw[0], kc, kdirs, a.lmax) - ana)) / np.max(abs(ana))))
    checks["G2_plane_wave_vs_analytic_max_rel_dev"] = max(devs)
    print(f"check G2 (real Dyson orbitals, plane-wave limit vs analytic, {echk:.0f} eV): max rel. dev. {max(devs):.1e} -> "
          f"{'PASS' if max(devs) < 1e-2 else 'FAIL'}", flush=True)
    # production, then l_max and Coulomb-centre sensitivity at the check energy (continuum orthogonalised to phi_D)
    cent = lambda Or: np.array([np.sum(gr.weights * ((gr.coords - Or) @ eps) * p ** 2) / np.sum(gr.weights * p ** 2) for p in phis])
    I, sig = batched_integrals(gr, O, phis, eps, Egrid, a.Z, a.lmax, cent(O))
    I6, _ = batched_integrals(gr, O, phis, eps, [echk], a.Z, a.lmax - 6, cent(O))
    Ic, _ = batched_integrals(gr, Oalt, phis, eps, [echk], a.Z, a.lmax, cent(Oalt))
    ie_chk = np.where(np.isclose(Egrid, echk))[0]
    I0 = I[:, ie_chk[:1], :] if len(ie_chk) else batched_integrals(gr, O, phis, eps, [echk], a.Z, a.lmax, cent(O))[0]
    M = lambda X: (2 * kc / np.pi) * (X[:, 0, :].conj() @ X[:, 0, :].T)
    M0 = M(I0)
    checks["lmax_minus6_rel_change"] = float(np.max(abs(M(I6) - M0)) / np.max(abs(M0)))
    checks["coulomb_centre_rel_change"] = float(np.max(abs(M(Ic) - M0)) / np.max(abs(M0)))
    checks["dyson_centroid_along_eps_bohr"] = [float(v) for v in cent(O)]
    checks["check_energy_eV"] = echk
    print(f"check l_max {a.lmax - 6} vs {a.lmax}: {checks['lmax_minus6_rel_change']:.1e}; Coulomb centre: "
          f"{checks['coulomb_centre_rel_change']:.1e} (angle-integrated dipole products, max rel. change)")
    os.makedirs(a.out, exist_ok=True)
    np.savez(os.path.join(a.out, "dipoles.npz"), E_eV=Egrid, I=I, sigma=sig, chans=np.array(chans), lmax=a.lmax, Z=a.Z,
             origin=O, eps=eps, BE_eV=np.array([info[c]["BE_eV"] for c in chans]),
             dyson_intensity=np.array([info[c]["dyson_intensity"] for c in chans]))
    json.dump(dict(chans=chans, info={c: {k_: v for k_, v in info[c].items() if k_ != "coef"} for c in chans},
                   checks=checks, eps=a.eps, lmax=a.lmax, Z=a.Z, origin=a.origin, grid=[a.nrad, a.nang]),
              open(os.path.join(a.out, "dipoles.json"), "w"), indent=1)
    for c in chans:
        print(f"{c}: BE {info[c]['BE_eV']:.3f} eV, Dyson intensity {info[c]['dyson_intensity']:.3f}, Mulliken {info[c]['mulliken']}")
    print("wrote", os.path.join(a.out, "dipoles.npz"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["test", "run"])
    ap.add_argument("--dyson", action="append", default=[], help="LABEL=Molden file of Dyson orbitals (repeat per initial state)")
    ap.add_argument("--nfinal", type=int, default=None, help="Dyson orbitals (final states) used per file; default all")
    ap.add_argument("--final-names", default=None, help="comma list, e.g. F1,F2")
    ap.add_argument("--out", default="dipoles")
    ap.add_argument("--lmax", type=int, default=30)
    ap.add_argument("--Z", type=float, default=1.0, help="charge of the ion seen by the photoelectron")
    ap.add_argument("--origin", default="charge", help="Coulomb centre: charge (nuclear-charge centre) or atom:<index>")
    ap.add_argument("--alt-origin", default=None, help="centre for the sensitivity check (default: nearest atom)")
    ap.add_argument("--eps", default="x", choices=["x", "y", "z"], help="probe polarisation in the molecular frame")
    ap.add_argument("--nrad", type=int, default=150)
    ap.add_argument("--nang", type=int, default=590)
    ap.add_argument("--emin", type=float, required=False, default=388.0)
    ap.add_argument("--emax", type=float, required=False, default=402.0)
    ap.add_argument("--de", type=float, default=1.0)
    ap.add_argument("--echeck", type=float, default=None, help="energy of the gates on the real orbitals (default: mid)")
    a = ap.parse_args()
    if a.mode == "test":
        raise SystemExit(0 if test() else 1)
    if not a.dyson:
        raise SystemExit("run needs --dyson LABEL=file (one per initial state)")
    run(a)


if __name__ == "__main__":
    main()
