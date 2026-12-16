#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Exact 2D wavepacket dynamics of a core-hole coherence on two uncoupled core-excited surfaces (A, B) of a collinear
triatomic stretch, with an impulsive (Condon) launch or an explicit attosecond pump. AUQChem mctdh skill; physics and
validation: references/vibronic_models_for_core_excitation.md (core-hole coherence), SKILL.md pitfalls. numpy + scipy.

Model: coordinates r1 = R(atom1-atom2), r2 = R(atom2-atom3) (bohr inside, Angstrom in the PES file). Kinetic energy
T = 1/2 p^T G p with the constant Wilson G matrix (G11 = 1/m1 + 1/m2, G22 = 1/m2 + 1/m3, G12 = -1/m2), so the
split-operator FFT propagation is exact up to the time step and grid. Atomic units inside; fs and eV at the interface.
  impulsive: S0 vibrational ground state (imaginary-time relaxation) put on both surfaces with weight 1/2 each
             (chi_AB(0) = 0.5, the convention of the published N2O case); purity = n_A^2 + n_B^2 + 2|chi_AB|^2 (no decay)
             and a renormalised variant with Auger widths.
  pump:      S0, A, B coupled by a Gaussian pulse in the rotating-wave approximation (frame rotating at the carrier w0),
             f(t) = exp(-t^2/(2 sigma^2)), t_FWHM = 2 sqrt(ln 2) sigma (intensity FWHM), E0 from the intensity; Condon
             dipoles mu_A, mu_B (use the SIGNED values from one RASSI, see openmolcas core_hole_states.md); the 3x3
             potential + coupling matrix is diagonalised at every grid point for each half step. Carrier: --w0 tune
             (bisected for equal A/B populations after the pulse), mid (midpoint of the vertical energies) or a value (eV).
             Optional Auger decay -i Gamma/2 on A and B. Purity renormalised to the CE population:
             Tr rho^2 = (n_A^2 + n_B^2 + 2|chi_AB|^2) / (n_A + n_B)^2.
  checks:    norms, population within 4 points of the grid edges (keep < 1e-6), analytic test below.

PES file (.npz): 1D arrays r1, r2 (Angstrom) and 2D arrays V_gs, V_A, V_B (Eh) on the (r1, r2) grid; other key names via
  --keys r1,r2,gs,A,B (e.g. --keys rnn,rno,gs,Nt,Nc). Masses in amu via --masses m1,m2,m3 (atom order 1-2-3).
Usage
  python core_coherence_grid.py test        2D displaced oscillators with a coupled G matrix vs the analytic overlap
                                             (the LVC smoke test T7 in 2D), plus a pump norm/50-50 check; ~6 min, 1 core
  python core_coherence_grid.py test --quick  the same impulsive check + one pump run at the midpoint carrier (norm); ~1 min
  python core_coherence_grid.py impulsive --pes pes.npz --masses 14.003074,14.003074,15.994915 --out dyn [--n 128 --tmax 20]
  python core_coherence_grid.py pump --pes pes.npz --masses ... --mu 0.07,-0.07 --fwhm 0.3 --intensity 1e16 \
         --w0 tune --gamma 0.152,0.118 --out pump
Outputs: impulsive -> dynamics.csv/.npz + summary.json; pump -> pump_no_decay.csv, pump_auger.csv
  (t_fs, n_gs, n_A, n_B, chi_re, chi_im, purity) + summary.json (w0, populations, purity at 1..7 fs).
Tested 18 Nov 2026 on the published N2O case (see the case-studies skill, Example D): test PASS; the impulsive run and the
pump run reproduce the project tools exactly (differences 0 to 4e-16).
Tested 23 Nov 2026: test --quick PASS in ~30 s (impulsive 7e-6, pump norm 5e-13); computational paths unchanged.
Provenance: generalised from the grid-dynamics and pump-dynamics tools of an open-code core-hole-coherence reproduction project.
"""
import argparse
import json
import os

import numpy as np

AU_FS = 0.02418884326585747      # fs per a.u. of time
EH_EV = 27.211386245988
ANG = 1.8897261246
AMU = 1822.888486
HBAR_EVFS = 0.6582119569
I_AU = 3.50944758e16             # W/cm^2 per (E = 1 a.u.)^2


def gmatrix(masses_amu):
    m1, m2, m3 = (m * AMU for m in masses_amu)
    return np.array([[1 / m1 + 1 / m2, -1 / m2], [-1 / m2, 1 / m2 + 1 / m3]])


class Grid:
    def __init__(self, r1, r2, G):
        self.r1, self.r2 = r1, r2
        self.d1, self.d2 = r1[1] - r1[0], r2[1] - r2[0]
        self.R1, self.R2 = np.meshgrid(r1, r2, indexing="ij")
        k1 = 2 * np.pi * np.fft.fftfreq(len(r1), self.d1)
        k2 = 2 * np.pi * np.fft.fftfreq(len(r2), self.d2)
        K1, K2 = np.meshgrid(k1, k2, indexing="ij")
        self.T = 0.5 * (G[0, 0] * K1 ** 2 + 2 * G[0, 1] * K1 * K2 + G[1, 1] * K2 ** 2)
        self.dA = self.d1 * self.d2

    def dot(self, a, b):
        return np.sum(np.conj(a) * b) * self.dA

    def edge(self, psi, w=4):
        p = np.abs(psi) ** 2 * self.dA
        m = np.ones_like(p, dtype=bool)
        m[w:-w, w:-w] = False
        return float(p[m].sum())


def relax(g, V, dtau=2.0, nmax=40000, tol=1e-12):
    """Imaginary-time split operator; returns the normalized ground state and its energy (a.u.)."""
    psi = np.exp(-((g.R1 - g.R1[np.unravel_index(np.argmin(V), V.shape)]) ** 2 +
                   (g.R2 - g.R2[np.unravel_index(np.argmin(V), V.shape)]) ** 2) / 0.02).astype(complex)
    eV, eT = np.exp(-0.5 * dtau * V), np.exp(-dtau * g.T)
    e_old = None
    for it in range(nmax):
        psi = eV * np.fft.ifft2(eT * np.fft.fft2(eV * psi))
        psi /= np.sqrt(g.dot(psi, psi).real)
        if it % 50 == 0:
            Tpsi = np.fft.ifft2(g.T * np.fft.fft2(psi))
            e = (g.dot(psi, Tpsi) + g.dot(psi, V * psi)).real
            if e_old is not None and abs(e - e_old) < tol:
                return psi, e
            e_old = e
    return psi, e_old


def propagate(g, psi0, V, dt_fs, tmax_fs, nout):
    dt = dt_fs / AU_FS
    eV, eT = np.exp(-0.5j * dt * V), np.exp(-1j * dt * g.T)
    nstep = int(round(tmax_fs / dt_fs))
    every = max(1, nstep // nout)
    psi, out, ts = psi0.copy(), [psi0.copy()], [0.0]
    for n in range(1, nstep + 1):
        psi = eV * np.fft.ifft2(eT * np.fft.fft2(eV * psi))
        if n % every == 0:
            out.append(psi.copy())
            ts.append(n * dt_fs)
    return np.array(ts), out


def observables(g, ts, A, B, gamma):
    chi = np.array([g.dot(a, b) for a, b in zip(A, B)])
    n1 = np.array([g.dot(a, a).real for a in A])
    n2 = np.array([g.dot(b, b).real for b in B])
    pur = n1 ** 2 + n2 ** 2 + 2 * np.abs(chi) ** 2
    d1, d2 = np.exp(-gamma[0] * ts / HBAR_EVFS), np.exp(-gamma[1] * ts / HBAR_EVFS)
    r11, r22, r12 = n1 * d1, n2 * d2, chi * np.sqrt(d1 * d2)
    pur_dec = (r11 ** 2 + r22 ** 2 + 2 * np.abs(r12) ** 2) / (r11 + r22) ** 2
    edge = np.array([max(g.edge(a), g.edge(b)) for a, b in zip(A, B)])
    mean = lambda P, R: np.array([g.dot(p, R * p).real / g.dot(p, p).real for p in P]) / ANG
    return dict(t_fs=ts, chi_re=chi.real, chi_im=chi.imag, chi_abs=np.abs(chi), purity=pur, purity_decay=pur_dec,
                norm_A=n1, norm_B=n2, edge_pop=edge, r1_A=mean(A, g.R1), r2_A=mean(A, g.R2),
                r1_B=mean(B, g.R1), r2_B=mean(B, g.R2))


def load_pes(path, keys, n, masses):
    from scipy.interpolate import RectBivariateSpline
    k1, k2, kg, ka, kb = keys.split(",")
    d = np.load(path)
    r1, r2 = d[k1] * ANG, d[k2] * ANG
    g = Grid(np.linspace(r1[0], r1[-1], n), np.linspace(r2[0], r2[-1], n), gmatrix(masses))
    V = {s: RectBivariateSpline(r1, r2, d[k], kx=3, ky=3)(g.r1, g.r2) for s, k in (("gs", kg), ("A", ka), ("B", kb))}
    return g, V


# ---------------------------------------------------------------- impulsive launch
def run_impulsive(a):
    g, V = load_pes(a.pes, a.keys, a.n, [float(x) for x in a.masses.split(",")])
    e0 = V["gs"].min()
    i0 = np.unravel_index(np.argmin(V["gs"]), V["gs"].shape)
    eref = 0.5 * (V["A"] + V["B"])[i0]                                  # mean vertical CE energy
    psi0, egs = relax(g, V["gs"] - e0)
    psi0 = psi0 / np.sqrt(2.0)
    ts, A = propagate(g, psi0, V["A"] - eref, a.dt, a.tmax, a.nout)
    _, B = propagate(g, psi0, V["B"] - eref, a.dt, a.tmax, a.nout)
    obs = observables(g, ts, A, B, [float(x) for x in a.gamma.split(",")])
    os.makedirs(a.out, exist_ok=True)
    np.savez(os.path.join(a.out, "dynamics.npz"), **obs)
    cols = list(obs)
    np.savetxt(os.path.join(a.out, "dynamics.csv"), np.column_stack([obs[c] for c in cols]), delimiter=",",
               header=",".join(cols), comments="")
    summ = dict(n=a.n, dt_fs=a.dt, tmax_fs=a.tmax, zpe_eV=egs * EH_EV, max_edge_pop=float(obs["edge_pop"].max()),
                dE_vertical_eV=float((V["B"] - V["A"])[i0] * EH_EV),
                purity_at={str(t): round(float(np.interp(t, ts, obs["purity"])), 4) for t in range(1, 8)})
    json.dump(summ, open(os.path.join(a.out, "summary.json"), "w"), indent=1)
    print(json.dumps(summ, indent=1))


# ---------------------------------------------------------------- explicit pump
def pump_run(g, V, psi0, w0, mu, fwhm, inten, gamma, tmax, dt=0.002, nout=500):
    """V: dict gs/A/B (a.u., S0 minimum = 0); w0 carrier (a.u.); mu (2,) a.u.; gamma (2,) eV or None (no decay)."""
    sig = fwhm / (2 * np.sqrt(np.log(2))) / AU_FS
    E0 = np.sqrt(inten / I_AU)
    t0 = -6 * sig
    dta = dt / AU_FS
    nstep = int(round((tmax / AU_FS - t0) / dta))
    every = max(1, nstep // nout)
    psi = np.zeros((3,) + psi0.shape, complex)
    psi[0] = psi0
    vd = np.stack([V["gs"], V["A"] - w0, V["B"] - w0])
    m = np.array([0.0, mu[0], mu[1]])
    eT = np.exp(-1j * dta * g.T)
    dec = (np.array([1.0, np.exp(-gamma[0] / EH_EV * dta / 2), np.exp(-gamma[1] / EH_EV * dta / 2)])
           if gamma is not None else np.ones(3))
    eVdiag = np.exp(-0.5j * dta * vd)
    out = dict(t=[], n=[], chi=[])

    def half_potential(t, psi):
        w = -0.5 * E0 * np.exp(-t ** 2 / (2 * sig ** 2))
        if abs(w) * max(abs(m)) < 1e-12:
            return eVdiag * psi
        M = np.zeros(vd.shape[1:] + (3, 3))
        M[..., 0, 0], M[..., 1, 1], M[..., 2, 2] = vd[0], vd[1], vd[2]
        M[..., 0, 1] = M[..., 1, 0] = w * m[1]
        M[..., 0, 2] = M[..., 2, 0] = w * m[2]
        lam, U = np.linalg.eigh(M)
        c = np.einsum("...ji,j...->...i", U, psi) * np.exp(-0.5j * dta * lam)
        return np.einsum("...ij,...j->i...", U, c)

    t = t0
    for k in range(nstep + 1):
        if k % every == 0:
            out["t"].append(t * AU_FS)
            out["n"].append([g.dot(psi[s], psi[s]).real for s in range(3)])
            out["chi"].append(g.dot(psi[1], psi[2]))
        if k == nstep:
            break
        psi = half_potential(t + 0.25 * dta, psi)
        for s in range(3):
            psi[s] = np.fft.ifft2(eT * np.fft.fft2(psi[s]))
        psi = half_potential(t + 0.75 * dta, psi)
        psi *= dec[:, None, None]
        t += dta
    t, n, chi = np.array(out["t"]), np.array(out["n"]), np.array(out["chi"])
    pur = (n[:, 1] ** 2 + n[:, 2] ** 2 + 2 * abs(chi) ** 2) / np.maximum((n[:, 1] + n[:, 2]) ** 2, 1e-300)
    return dict(t_fs=t, n_gs=n[:, 0], n_A=n[:, 1], n_B=n[:, 2], chi_re=chi.real, chi_im=chi.imag, purity=pur)


def tune(g, V, psi0, i0, mu, fwhm, inten, nbis=18):
    """Bisect w0 so that n_A = n_B right after the pulse (no decay)."""
    lo, hi = sorted([V["A"][i0], V["B"][i0]])
    a_low = V["A"][i0] <= V["B"][i0]
    for _ in range(nbis):
        w = 0.5 * (lo + hi)
        r = pump_run(g, V, psi0, w, mu, fwhm, inten, None, tmax=3 * fwhm, nout=4)
        more_low = (r["n_A"][-1] > r["n_B"][-1]) if a_low else (r["n_B"][-1] > r["n_A"][-1])
        lo, hi = (w, hi) if more_low else (lo, w)
    return 0.5 * (lo + hi)


def run_pump(a):
    g, V = load_pes(a.pes, a.keys, a.n, [float(x) for x in a.masses.split(",")])
    e0 = V["gs"].min()
    V = {k: v - e0 for k, v in V.items()}
    i0 = np.unravel_index(np.argmin(V["gs"]), V["gs"].shape)
    psi0, _ = relax(g, V["gs"])
    mu = [float(x) for x in a.mu.split(",")]
    gam = [float(x) for x in a.gamma.split(",")]
    if a.w0 == "tune":
        w0 = tune(g, V, psi0, i0, mu, a.fwhm, a.intensity)
    elif a.w0 == "mid":
        w0 = 0.5 * (V["A"][i0] + V["B"][i0])
    else:
        w0 = float(a.w0) / EH_EV
    summ = dict(fwhm_fs=a.fwhm, intensity_Wcm2=a.intensity, spectral_fwhm_eV=4 * np.log(2) * HBAR_EVFS / a.fwhm,
                w0_eV=w0 * EH_EV, w0_mode=a.w0, vert_A_eV=V["A"][i0] * EH_EV, vert_B_eV=V["B"][i0] * EH_EV,
                w0_minus_mid_eV=(w0 - 0.5 * (V["A"][i0] + V["B"][i0])) * EH_EV, mu_au=mu, gamma_eV=gam)
    os.makedirs(a.out, exist_ok=True)
    cols = ["t_fs", "n_gs", "n_A", "n_B", "chi_re", "chi_im", "purity"]
    for tag, gm in (("no_decay", None), ("auger", gam)):
        r = pump_run(g, V, psi0, w0, mu, a.fwhm, a.intensity, gm, a.tmax)
        np.savetxt(os.path.join(a.out, f"pump_{tag}.csv"), np.column_stack([r[c] for c in cols]), delimiter=",",
                   header=",".join(cols), comments="")
        k = int(np.argmin(abs(r["t_fs"] - 3 * a.fwhm)))
        summ[tag] = dict(after_pulse={c: float(r[c][k]) for c in ("t_fs", "n_gs", "n_A", "n_B")},
                         norm_total_end=float(r["n_gs"][-1] + r["n_A"][-1] + r["n_B"][-1]),
                         purity_at={str(t): round(float(np.interp(t, r["t_fs"], r["purity"])), 4) for t in range(1, 8)})
    json.dump(summ, open(os.path.join(a.out, "summary.json"), "w"), indent=1)
    print(json.dumps(summ, indent=1))


# ---------------------------------------------------------------- self-test
def run_test(quick=False):
    """2D displaced harmonic surfaces with a coupled G matrix: grid overlap vs the analytic LVC formula; then the pump:
    norm conservation without decay and equal populations after tuning. quick: one pump run at the midpoint carrier
    (norm only, no carrier tuning), ~1 min instead of ~6."""
    masses = [14.003074, 14.003074, 15.994915]
    G = gmatrix(masses)
    g = Grid(np.linspace(1.6, 2.8, 96), np.linspace(1.7, 2.9, 96), G)
    F = np.array([[0.9, 0.12], [0.12, 0.65]])      # a.u. force constants
    x = np.stack([g.R1 - 2.13, g.R2 - 2.24], axis=-1)
    V0 = 0.5 * np.einsum("...i,ij,...j->...", x, F, x)
    f1, f2 = np.array([0.02, -0.01]), np.array([-0.05, 0.04])          # forces (Eh/bohr) on A and B
    V1, V2 = V0 - x @ f1, V0 - x @ f2
    psi0, _ = relax(g, V0)
    ts, A = propagate(g, psi0 / np.sqrt(2), V1, 0.002, 6.0, 60)
    _, B = propagate(g, psi0 / np.sqrt(2), V2, 0.002, 6.0, 60)
    chi = np.array([abs(g.dot(a_, b_)) for a_, b_ in zip(A, B)]) * 2
    w, U0 = np.linalg.eigh(G)
    Gh = U0 @ np.diag(np.sqrt(w)) @ U0.T
    lam, U = np.linalg.eigh(Gh @ F @ Gh)
    om = np.sqrt(lam)
    L = Gh @ U
    dk = np.array([(-(f2 - f1) @ L[:, i]) / np.sqrt(om[i]) for i in range(2)])
    tau = ts / AU_FS
    S2 = np.prod([np.exp(-(dk[i] / om[i]) ** 2 * (1 - np.cos(om[i] * tau))) for i in range(2)], axis=0)
    err = np.max(np.abs(chi ** 2 - S2))
    ok1 = err < 1e-4
    print(f"impulsive: max | |S|^2 grid - analytic | = {err:.2e} -> {'PASS' if ok1 else 'FAIL'}")
    V = {"gs": V0, "A": V1 + 400.0 / EH_EV, "B": V2 + 403.6 / EH_EV}
    i0 = np.unravel_index(np.argmin(V0), V0.shape)
    mu = [0.07, -0.07]
    if quick:
        w0 = 0.5 * ((400.0 + 403.6) / EH_EV)
        r = pump_run(g, V, psi0, w0, mu, 0.3, 1e16, None, tmax=1.0, nout=10)
        nerr = abs(r["n_gs"][-1] + r["n_A"][-1] + r["n_B"][-1] - 1)
        perr = 0.0
        ok2 = nerr < 1e-10 and r["n_A"][-1] > 1e-3 and r["n_B"][-1] > 1e-3
        print(f"pump (quick, midpoint carrier): norm error {nerr:.1e}, n_A {r['n_A'][-1]:.3f}, n_B {r['n_B'][-1]:.3f} -> "
              f"{'PASS' if ok2 else 'FAIL'}")
        return ok1 and ok2
    w0 = tune(g, V, psi0, i0, mu, 0.3, 1e16, nbis=12)
    r = pump_run(g, V, psi0, w0, mu, 0.3, 1e16, None, tmax=1.0, nout=10)
    nerr = abs(r["n_gs"][-1] + r["n_A"][-1] + r["n_B"][-1] - 1)
    perr = abs(r["n_A"][-1] - r["n_B"][-1]) / r["n_A"][-1]
    ok2 = nerr < 1e-10 and perr < 2e-3
    print(f"pump: norm error {nerr:.1e}, 50/50 mismatch {perr:.1e} (w0 = {w0 * EH_EV:.3f} eV) -> {'PASS' if ok2 else 'FAIL'}")
    return ok1 and ok2


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["test", "impulsive", "pump"])
    ap.add_argument("--pes")
    ap.add_argument("--keys", default="r1,r2,V_gs,V_A,V_B", help="npz keys: r1,r2,ground,A,B")
    ap.add_argument("--masses", help="m1,m2,m3 in amu (atom order of r1 = 1-2, r2 = 2-3)")
    ap.add_argument("--out", default="dyn")
    ap.add_argument("--n", type=int, default=128)
    ap.add_argument("--dt", type=float, default=0.002, help="fs")
    ap.add_argument("--tmax", type=float, default=20.0, help="fs")
    ap.add_argument("--nout", type=int, default=400)
    ap.add_argument("--gamma", default="0.152,0.118", help="Auger widths of A,B (eV)")
    ap.add_argument("--mu", default=None, help="signed ground->A,B pump dipoles (a.u.)")
    ap.add_argument("--fwhm", type=float, default=0.3, help="pump intensity FWHM (fs)")
    ap.add_argument("--intensity", type=float, default=1e16, help="W/cm^2")
    ap.add_argument("--w0", default="tune", help="tune | mid | carrier in eV")
    ap.add_argument("--quick", action="store_true", help="test: one pump run at the midpoint carrier (no tuning)")
    a = ap.parse_args()
    if a.mode == "test":
        raise SystemExit(0 if run_test(quick=a.quick) else 1)
    if not (a.pes and a.masses):
        raise SystemExit("impulsive/pump need --pes and --masses")
    if a.mode == "impulsive":
        run_impulsive(a)
    else:
        if not a.mu:
            raise SystemExit("pump needs --mu muA,muB")
        if a.tmax == 20.0:
            a.tmax = 10.0
        run_pump(a)


if __name__ == "__main__":
    main()
