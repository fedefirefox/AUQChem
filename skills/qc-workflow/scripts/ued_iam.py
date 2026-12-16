#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Ultrafast electron diffraction (UED) forward model in the independent-atom model (IAM), from geometries or
trajectories: I_at, I_mol, sM, the difference signals dsM and dI/I, the (difference) pair-distribution function and
the instrument-response (IRF) convolution in time.

AUQChem qc-workflow skill. numpy (+ scipy only for the --iamxed smoothing, + matplotlib only for --fig).

Theory (IAM, complex elastic amplitudes f_i(s), s = 4 pi sin(theta/2) / lambda in 1/A):
  I_at(s) = sum_i |f_i|^2      I_mol(s) = sum_{i != j} Re(f_i f_j*) sin(s r_ij) / (s r_ij)      sM = s I_mol / I_at
  dsM(s,t) = s [<I_mol>(t) - <I_mol>_ref] / I_at  (per 100 % excitation)
  dI/I(s,t) = f_exc [<I>(t) - <I>_ref] / <I>_ref,  I = I_at + I_mol
  dPDF(r,t) = [r] * integral_{smin}^{smax} dsM(s,t) sin(s r) exp(-k s^2) ds
Per-time ensemble average: at each delay, the mean over the trajectories that reach it (weights optional); t = 0 is
the pump centre; negative delays carry the reference signal (zero padding to --tmin so the IRF convolution is exact).

Scattering amplitudes (this script ships NO tables): --amps DIR reads, per element, DIR/<El>_<E>MeV.dat or
DIR/<El>.dat (or --amps-pattern) with columns s [1/A], Re f [A], Im f [A] ('#' comments; --cols to pick other
columns). Free sources:
  - IAM-XED (MIT licence) amplitude tables or its own IAM signals (use --iamxed to compare with it on its grid);
  - eScatter (Apache-2.0), run by the user for the beam energy;
  - your own partial-wave (Mott) calculation.
Do not use tables derived from ELSEPA (non-free/non-commercial licences) in a redistributed tree.
--amps wentzel uses a screened-Coulomb (Wentzel/Yukawa, first Born, Thomas-Fermi radius) amplitude: real, smooth,
qualitative only (no Mott phase, wrong at large s for heavy atoms); it is for tests and quick looks.

Presets (--preset; JSON file via --preset-json overrides/extends): energy E [MeV], s window, damping k [A^2], IRF
FWHM [fs], r factor, and optional dI/I processing (f_exc, total-intensity normalisation window, polynomial background
order). The built-in presets are generic examples, not any facility's processing; take the real ones from the
experimentalists' description and reproduce their processing exactly for the primary comparison.

Usage:
  ued_iam.py test
  ued_iam.py static --xyz ENSEMBLE.xyz --amps DIR|wentzel [--E 3.7] --out static.npz
  ued_iam.py traj --trajs 'runs/*/output.xyz' --ref ENSEMBLE.xyz --amps DIR|wentzel [--preset nominal]
                  [--dt 2] [--tmin -600] [--usable usable.json] --out maps.npz [--fig maps.png]
  ued_iam.py traj ... --iamxed [--fwhm 130 --alpha 0.03]      (IAM-XED-compatible grid, reference and smoothing)
Trajectory files: multi-frame XYZ; the time of each frame is the first number after 't=' in its comment line, else
the first number in it, else frame index x --frame-dt. --usable: JSON {file: t_max_fs} (e.g. from an energy guard's
usable time); frames after t_max are dropped.
Outputs: .npz with s, t, r, n_traj(t), dsM, dPDF (+ _irf versions, + dI/I if the preset has f_exc).

Tested 2026-11-23: test (diatomic I_mol vs analytic 1e-12 with complex amplitudes, PDF peak at the bond length,
  synthetic bond stretch sign pattern, dI/I normalisation and polynomial residuals, IRF midpoint/10-90 % rise and
  short-series edge case, amplitude-table round trip, end-to-end traj mode on synthetic trajectories).
Provenance: generalized from a project's UED forward-model tool (which reproduced IAM-XED 1.1.0 to 2e-5 relative on
  test trajectories); amplitude tables, project readers and facility-specific presets removed.
"""
import argparse
import glob
import json
import os
import re
import sys
import tempfile

import numpy as np

_trapz = getattr(np, "trapezoid", None) or np.trapz
PLOT_TMIN = -200.0
BOHR_A = 0.529177210903                   # bohr in A: s[1/A] = s[1/bohr] / BOHR_A
PRESETS = {
    "nominal": dict(E=3.7, smin=1.0, smax=10.0, k=0.03, irf=150.0, rfac=False),
    "rfactor": dict(E=3.0, smin=0.0, smax=10.0, k=0.03, irf=130.0, rfac=True),
    "dI_I_example": dict(E=4.3, smin=1.0, smax=10.4, k=0.03, irf=190.0, rfac=False, fexc=0.003, norm=[1.7, 4.3],
                         bg_order=2),
}
ZNUM = {"H": 1, "He": 2, "Li": 3, "Be": 4, "B": 5, "C": 6, "N": 7, "O": 8, "F": 9, "Ne": 10, "Na": 11, "Mg": 12,
        "Al": 13, "Si": 14, "P": 15, "S": 16, "Cl": 17, "Ar": 18, "K": 19, "Ca": 20, "Fe": 26, "Cu": 29, "Zn": 30,
        "Ga": 31, "Ge": 32, "As": 33, "Se": 34, "Br": 35, "Kr": 36, "Rb": 37, "Sr": 38, "Ru": 44, "Rh": 45,
        "Pd": 46, "Ag": 47, "Sn": 50, "Sb": 51, "Te": 52, "I": 53, "Xe": 54, "Pt": 78, "Au": 79, "Hg": 80, "Pb": 82}


# ---------------------------------------------------------------- amplitudes
def wentzel_amplitude(el, s, E_MeV):
    """Screened-Coulomb first-Born amplitude [A]: f = 2 gamma Z / a0 / (s^2 + 1/R^2), R = 0.885 a0 Z^(-1/3)."""
    a0 = 0.529177210903
    Z = ZNUM[el]
    gamma = 1.0 + E_MeV / 0.51099895
    R = 0.885 * a0 * Z ** (-1.0 / 3.0)
    return (2.0 * gamma * Z / a0 / (np.asarray(s) ** 2 + R ** -2)).astype(complex)


def load_amplitudes(spec, elements, E, s=None, cols=(0, 1, 2), pattern=None):
    """{el: complex f(s)} on grid s (default: the grid of the first table, or 0-12 1/A step 0.01 for wentzel)."""
    if spec == "wentzel":
        s = np.arange(0.0, 12.0 + 1e-9, 0.01) if s is None else np.asarray(s)
        return s, {el: wentzel_amplitude(el, s, E) for el in elements}
    out = {}
    for el in elements:
        pats = [pattern] if pattern else ["{el}_{E:.1f}MeV.dat", "{el}.dat"]
        cands = [os.path.join(spec, q.format(el=el, E=E)) for q in pats]
        path = next((p for p in cands if os.path.exists(p)), None)
        if path is None:
            raise SystemExit("no amplitude table for %s: looked for %s" % (el, " or ".join(cands)))
        d = np.loadtxt(path, comments="#")
        grid, f = d[:, cols[0]], d[:, cols[1]] + 1j * d[:, cols[2]]
        if s is None:
            s = grid
        out[el] = np.interp(s, grid, f.real) + 1j * np.interp(s, grid, f.imag)
    return np.asarray(s), out


# ---------------------------------------------------------------- IAM signals
def intensities(sym, X, s, amp):
    """I_at(s), I_mol(s) for one geometry X [A] (n x 3) or a stack (m x n x 3); returns arrays (m, len(s))."""
    X = np.asarray(X, dtype=float)
    if X.ndim == 2:
        X = X[None]
    F = np.array([amp[e] for e in sym])
    Iat = (np.abs(F) ** 2).sum(0)
    iu, ju = np.triu_indices(len(sym), 1)
    pref = 2 * np.real(F[iu] * np.conj(F[ju]))
    Imol = np.empty((len(X), len(s)))
    for m, x in enumerate(X):
        r = np.linalg.norm(x[iu] - x[ju], axis=1)
        Imol[m] = (pref * np.sinc(np.outer(r, s) / np.pi)).sum(0)      # np.sinc(x) = sin(pi x) / (pi x)
    return np.broadcast_to(Iat, Imol.shape), Imol


def pdf(s, sm, r, smin, smax, k, rfac=False):
    """[r] * integral_{smin}^{smax} sm(s) sin(s r) exp(-k s^2) ds (trapezoid on the s grid); sm: (..., ns)."""
    m = (s >= smin - 1e-12) & (s <= smax + 1e-12)
    x = s[m]
    wt = np.zeros(len(x))
    dx = np.diff(x)
    wt[:-1] += dx / 2
    wt[1:] += dx / 2
    kern = np.sin(np.outer(x, r)) * (np.exp(-k * x ** 2) * wt)[:, None]
    out = sm[..., m] @ kern
    return out * r if rfac else out


def irf_convolve(t, y, fwhm):
    """Gaussian convolution along axis 0 (uniform t grid, fs); edges by normalised partial windows."""
    sig = fwhm / (2 * np.sqrt(2 * np.log(2)))
    dt = t[1] - t[0]
    n = int(np.ceil(4 * sig / dt))
    kk = np.exp(-0.5 * (np.arange(-n, n + 1) * dt / sig) ** 2)

    def conv(c):
        return np.convolve(c, kk, mode="full")[n:n + len(c)]
    num = np.apply_along_axis(conv, 0, y)
    den = conv(np.ones(len(t)))
    return num / den[:, None] if y.ndim > 1 else num / den


def processed_dI_I(s, Iat, I0, Imt, v):
    """dI/I with an excited fraction f_exc mixed into the reference, each delay's total intensity normalised over
    v['norm'] (1/A), then a polynomial of order v['bg_order'] in s fitted over [smin, smax] per delay and removed.
    Returns (raw, processed) as fractions."""
    f = v["fexc"]
    Iref = Iat + I0
    I = (1 - f) * Iref + f * (Iat + Imt)
    n = (s >= v["norm"][0]) & (s <= v["norm"][1])
    I = I * (_trapz(Iref[n], s[n]) / _trapz(I[:, n], s[n], axis=1))[:, None]
    raw = (I - Iref) / Iref
    m = (s >= v["smin"]) & (s <= v["smax"])
    c = np.polynomial.polynomial.polyfit(s[m], raw[:, m].T, v["bg_order"])
    return raw, raw - np.polynomial.polynomial.polyval(s, c)


# ---------------------------------------------------------------- readers
def read_xyz_frames(path, frame_dt=None):
    """(sym, t [fs] or None, X (m, n, 3)) of a multi-frame XYZ file."""
    with open(path) as f:
        L = f.read().split("\n")
    i, sym, X, T = 0, None, [], []
    while i < len(L) and L[i].strip():
        n = int(L[i].split()[0])
        com = L[i + 1]
        rows = [l.split() for l in L[i + 2:i + 2 + n]]
        sym = [r[0] for r in rows]
        X.append([[float(v) for v in r[1:4]] for r in rows])
        mt = re.search(r"t\s*=\s*([-+0-9.eE]+)", com) or re.search(r"([-+]?\d+\.?\d*(?:[eE][-+]?\d+)?)", com)
        T.append(float(mt.group(1)) if mt else None)
        i += n + 2
    if frame_dt is not None or any(t is None for t in T):
        T = [k * (frame_dt or 1.0) for k in range(len(X))]
    return sym, np.array(T, dtype=float), np.array(X)


def _per_time(runs, tg, s, amp):
    acc = np.zeros((len(tg), len(s)))
    cnt = np.zeros(len(tg))
    first, n0, Iat = np.zeros(len(s)), 0, None
    for sym, t, X, w in runs:
        if not len(t):
            continue
        idx = [int(np.argmin(np.abs(t - x))) for x in tg if x <= t[-1] + 1e-9]
        Ia, Im = intensities(sym, X[idx], s, amp)
        Iat = Ia[0]
        acc[:len(idx)] += w * Im
        cnt[:len(idx)] += w
        first += w * Im[0]
        n0 += w
    return acc, cnt, first / max(n0, 1e-300), Iat


def load_runs(files, usable=None, frame_dt=None, weights=None):
    runs = []
    for p in files:
        sym, t, X = read_xyz_frames(p, frame_dt)
        if usable and p in usable:
            keep = t <= float(usable[p]) + 1e-9
            t, X = t[keep], X[keep]
        runs.append((sym, t, X, float((weights or {}).get(p, 1.0))))
    return runs


def traj_maps(runs, ref, amps, preset, dt=2.0, tmin=-600.0, cols=(0, 1, 2), pattern=None):
    v = preset
    elements = sorted({e for r in runs for e in r[0]} | set(ref[0]))
    s, amp = load_amplitudes(amps, elements, v["E"], cols=cols, pattern=pattern)
    keep = s <= 12.0
    s, amp = s[keep], {k: f[keep] for k, f in amp.items()}
    sym0, X0 = ref
    Iat, I0 = intensities(sym0, X0, s, amp)
    Iat, I0 = Iat[0], I0.mean(0)
    tmax = max(r[1][-1] for r in runs if len(r[1]))
    tg = np.arange(0.0, tmax + 1e-9, dt)
    acc, cnt, _, _ = _per_time(runs, tg, s, amp)
    ok = cnt > 0
    tg, acc, cnt = tg[ok], acc[ok], cnt[ok]
    Imt = acc / cnt[:, None]
    neg = np.arange(tmin, 0.0, dt)
    T = np.r_[neg, tg]
    Imt = np.r_[np.repeat(I0[None], len(neg), 0), Imt]
    N = np.r_[np.zeros(len(neg)), cnt]
    dsm = s * (Imt - I0) / Iat
    r = np.linspace(0.5, 6.0, 551)
    out = dict(s=s, t=T, r=r, n_traj=N, dsM=dsm, dPDF=pdf(s, dsm, r, v["smin"], v["smax"], v["k"], v["rfac"]),
               E=v["E"], irf=v["irf"])
    out["dsM_irf"] = irf_convolve(T, dsm, v["irf"])
    out["dPDF_irf"] = irf_convolve(T, out["dPDF"], v["irf"])
    if "fexc" in v:
        raw, proc = processed_dI_I(s, Iat, I0, Imt, v)
        raw_c, proc_c = processed_dI_I(s, Iat, I0, irf_convolve(T, Imt, v["irf"]), v)
        out.update(dI_I=raw, dI_I_irf=raw_c, dI_I_proc=proc, dI_I_proc_irf=proc_c,
                   dI_I_srange=(s >= v["smin"]) & (s <= v["smax"]))
    return out


def iamxed_smooth(t, Z, fwhm):
    """IAM-XED-style time smoothing: pad 3 sigma with edge values, Gaussian filter ('nearest'), keep the left padding
    (negative times), drop the right one. Z: (n_t, n)."""
    from scipy.ndimage import gaussian_filter1d
    dt = t[1] - t[0]
    sig = fwhm / 2.355 / dt
    pw = int(np.ceil(3 * sig))
    Zs = gaussian_filter1d(np.pad(Z, ((pw, pw), (0, 0)), mode="edge"), sig, axis=0, mode="nearest")[:len(t) + pw]
    return np.r_[t[0] + dt * np.arange(-pw, 0), t], Zs


def iamxed_maps(runs, amps, dt=0.5, fwhm=130.0, alpha=0.03, E=3.7, npoints=500, smax_bohr=5.292, cols=(0, 1, 2),
                pattern=None):
    """r*dPDF(r,t) and dI/I(s,t) (%) on an IAM-XED-like grid: s = 0..smax_bohr 1/bohr (npoints), r = the same numbers
    in A, reference = the ensemble mean at t = 0 (per 100 % excitation), r * int dsM sin(sr) exp(-alpha s^2) ds, then
    IAM-XED-style smoothing. Use it to compare with an IAM-XED run on the same trajectories and amplitudes."""
    s = np.linspace(0.0, smax_bohr, npoints) / BOHR_A
    elements = sorted({e for r in runs for e in r[0]})
    _, amp = load_amplitudes(amps, elements, E, s=s, cols=cols, pattern=pattern)
    tmax = max(r[1][-1] for r in runs if len(r[1]))
    tg = np.arange(0.0, tmax + 1e-9, dt)
    acc, cnt, I0, Iat = _per_time(runs, tg, s, amp)
    ok = cnt > 0
    tg, acc, cnt = tg[ok], acc[ok], cnt[ok]
    Imt = acc / cnt[:, None]
    r = s.copy()
    rpdf = pdf(s, s * (Imt - I0) / Iat, r, 0.0, s[-1], alpha, rfac=True)
    dii = 100 * (Imt - I0) / (Iat + I0)
    T, rpdf_s = iamxed_smooth(tg, rpdf, fwhm)
    _, dii_s = iamxed_smooth(tg, dii, fwhm)
    return dict(t_raw=tg, t=T, s=s, r=r, n_traj=cnt, rpdf_raw=rpdf, rpdf=rpdf_s, dI_I_raw=dii, dI_I=dii_s,
                fwhm=fwhm, alpha=alpha)


def figure(o, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    T, s, r = o["t"], o["s"], o["r"]
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.6))
    for ax, key, y, yl in ((axs[0], "dsM_irf", s, "s (1/A)"), (axs[1], "dPDF_irf", r, "r (A)")):
        Z = o[key].T
        lim = np.nanmax(np.abs(Z)) or 1.0
        im = ax.pcolormesh(T, y, Z, cmap="RdBu_r", vmin=-lim, vmax=lim, shading="auto", rasterized=True)
        fig.colorbar(im, ax=ax, fraction=0.05)
        ax.set_xlabel("pump-probe delay (fs)")
        ax.set_ylabel(yl)
        ax.set_title("%s, IRF %.0f fs (theory, IAM)" % (key[:-4], o["irf"]), fontsize=9, loc="left")
        ax.set_xlim(max(PLOT_TMIN, T[0]), T[-1])
    fig.tight_layout()
    fig.savefig(path, dpi=150)


# ---------------------------------------------------------------- test
def test():
    ok = True

    def rep(name, good, msg):
        nonlocal ok
        print("%-4s %-34s %s" % ("ok" if good else "FAIL", name, msg))
        ok = ok and bool(good)
    s, amp = load_amplitudes("wentzel", ["C", "O", "H"], 3.7)
    # complex amplitudes with element-dependent phases, to test the Re(f_i f_j*) cross terms
    camp = {"C": amp["C"] * np.exp(0.3j * s / 10), "O": amp["O"] * np.exp(0.7j * s / 10), "H": amp["H"]}
    Iat, Imol = intensities(["C", "O"], np.array([[0, 0, 0], [0, 0, 1.2]]), s, camp)
    ana = 2 * np.real(camp["C"] * np.conj(camp["O"])) * np.sinc(s * 1.2 / np.pi)
    e1 = float(np.abs(Imol[0] - ana).max() / np.abs(ana).max())
    r = np.linspace(0.5, 4, 701)
    P = pdf(s, s * Imol[0] / Iat[0], r, 0.0, 12.0, 0.03)
    pk = r[np.argmax(P)]
    rep("diatomic I_mol vs analytic", e1 < 1e-12, "max rel. error %.1e" % e1)
    rep("diatomic PDF peak", abs(pk - 1.2) < 0.02, "%.3f A (expect 1.200)" % pk)
    # synthetic ensemble: a bent C-C-O-H chain with thermal noise; stretch C1-C2 by 1 A in half of it
    rng = np.random.default_rng(7)
    sym = ["C", "C", "O", "H"]
    base = np.array([[0, 0, 0], [1.53, 0, 0], [2.1, 1.2, 0], [3.0, 1.4, 0.3]])
    X = base[None] + 0.03 * rng.standard_normal((100, 4, 3))
    Iat, Imol = intensities(sym, X, s, amp)
    Y = X.copy()
    u = Y[:, 1] - Y[:, 0]
    u /= np.linalg.norm(u, axis=1)[:, None]
    Y[:, 1:] += 1.0 * u[:, None, :]
    _, Im2 = intensities(sym, Y, s, amp)
    dsm = s * (0.5 * (Imol.mean(0) + Im2.mean(0)) - Imol.mean(0)) / Iat[0]
    dP = pdf(s, dsm, r, 1.0, 10.0, 0.03)
    a, b = dP[np.abs(r - 1.53).argmin()], dP[(r > 2.2) & (r < 2.8)].max()
    rep("bond stretch dPDF signs", a < 0 < b, "dPDF(1.53 A) = %.3g < 0, max dPDF 2.2-2.8 A = %.3g > 0" % (a, b))
    v = PRESETS["dI_I_example"]
    raw, proc = processed_dI_I(s, Iat[0], Imol.mean(0), Im2.mean(0)[None], v)
    n = (s >= v["norm"][0]) & (s <= v["norm"][1])
    m = (s >= v["smin"]) & (s <= v["smax"])
    Iref = Iat[0] + Imol.mean(0)
    e_n = abs(_trapz(raw[0, n] * Iref[n], s[n])) / _trapz(np.abs(raw[0, n]) * Iref[n], s[n])
    e_p = np.abs(np.polynomial.polynomial.polyfit(s[m], proc[0, m], 2)).max() / np.abs(proc[0, m]).max()
    rep("dI/I normalisation + background", e_n < 1e-6 and e_p < 1e-8, "residuals %.1e, %.1e" % (e_n, e_p))
    t = np.arange(-500, 1000.1, 1.0)
    yc = irf_convolve(t, (t >= 0).astype(float)[:, None], 150.0)[:, 0]
    t50 = t[np.argmin(np.abs(yc - 0.5))]
    t10, t90 = t[np.argmin(np.abs(yc - 0.1))], t[np.argmin(np.abs(yc - 0.9))]
    rep("IRF step response", abs(t50) <= 1 and abs((t90 - t10) - 163) < 4,
        "midpoint %.0f fs, 10-90 %% rise %.0f fs (expect 0, ~163)" % (t50, t90 - t10))
    ts_ = np.arange(-50, 60.1, 1.0)
    ys = irf_convolve(ts_, np.ones((len(ts_), 3)), 190.0)
    rep("IRF kernel longer than series", ys.shape == (len(ts_), 3) and np.allclose(ys, 1), "shape %s" % (ys.shape,))
    tmp = tempfile.mkdtemp(prefix="auq_ued_")
    for el in ("C", "O", "H"):
        np.savetxt(os.path.join(tmp, "%s_3.7MeV.dat" % el), np.c_[s, camp[el].real, camp[el].imag],
                   header="s[1/A] Re f[A] Im f[A] (synthetic test table)")
    s2, amp2 = load_amplitudes(tmp, ["C", "O", "H"], 3.7)
    e_t = max(np.abs(amp2[e] - camp[e]).max() / np.abs(camp[e]).max() for e in camp)
    rep("amplitude table round trip", e_t < 1e-12, "max rel. error %.1e" % e_t)
    # end to end: one static and one stretching trajectory; the static one alone gives dsM = 0 at all times
    ref = os.path.join(tmp, "ref.xyz")
    with open(ref, "w") as f:
        for k in range(20):
            f.write("4\nref %d\n" % k + "".join("%s %.6f %.6f %.6f\n" % (e, *x) for e, x in zip(sym, X[k])))
    files = []
    for name, stretch in (("static", 0.0), ("stretch", 1.0)):
        p = os.path.join(tmp, name + ".xyz")
        with open(p, "w") as f:
            for k, tt in enumerate(np.arange(0.0, 200.1, 10.0)):
                Z = X[0].copy()
                uu = (Z[1] - Z[0]) / np.linalg.norm(Z[1] - Z[0])
                Z[1:] += stretch * min(tt / 100.0, 1.0) * uu
                f.write("4\n t= %.2f fs\n" % tt + "".join("%s %.6f %.6f %.6f\n" % (e, *x) for e, x in zip(sym, Z)))
        files.append(p)
    refgeo = read_xyz_frames(ref)
    o0 = traj_maps(load_runs([files[0]]), (refgeo[0], refgeo[2][:1]), tmp, dict(PRESETS["nominal"]), dt=10.0,
                   tmin=-300.0)
    rep("static trajectory: dsM = 0", np.abs(o0["dsM"]).max() < 1e-9, "max |dsM| %.1e" % np.abs(o0["dsM"]).max())
    pre = dict(PRESETS["dI_I_example"], E=3.7)
    o = traj_maps(load_runs(files, usable={files[1]: 150.0}), (refgeo[0], refgeo[2][:1]), tmp, pre, dt=10.0,
                  tmin=-300.0)
    n_ok = o["n_traj"][o["t"] == 100.0][0] == 2 and o["n_traj"][o["t"] == 200.0][0] == 1
    neg_ok = np.abs(o["dsM"][o["t"] < 0]).max() < 1e-12
    rep("traj mode: N(t), usable cut, t<0", n_ok and neg_ok and "dI_I_proc_irf" in o,
        "N(100 fs)=%d N(200 fs)=%d" % (o["n_traj"][o["t"] == 100.0][0], o["n_traj"][o["t"] == 200.0][0]))
    i = int(np.argmin(np.abs(o["t"] - 100.0)))
    a2 = o["dPDF"][i][np.abs(o["r"] - 1.53).argmin()]
    rep("traj mode: dPDF sign at the old bond", a2 < 0, "dPDF(1.53 A, 100 fs) = %.3g < 0" % a2)
    try:
        import scipy  # noqa: F401
        ox = iamxed_maps(load_runs(files), tmp, dt=10.0, fwhm=50.0, E=3.7)
        rep("iamxed mode: grid + smoothing", ox["s"].shape == (500,) and ox["t"][0] < 0 and
            np.abs(ox["rpdf_raw"][0]).max() < 1e-12, "s 0-%.3f 1/A, t from %.0f fs" % (ox["s"][-1], ox["t"][0]))
    except ImportError:
        print("skip iamxed mode (no scipy)")
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    print("TEST", "PASS" if ok else "FAIL")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["test", "selftest", "static", "traj"])
    ap.add_argument("--xyz")
    ap.add_argument("--amps", help="directory of amplitude tables, or 'wentzel' (qualitative)")
    ap.add_argument("--cols", default="0,1,2", help="columns of s, Re f, Im f in the tables")
    ap.add_argument("--amps-pattern", default=None, help="file name template, e.g. '{el}_{E:.1f}MeV.dat'")
    ap.add_argument("--E", type=float, default=None, help="beam energy in MeV (overrides the preset)")
    ap.add_argument("--out")
    ap.add_argument("--trajs", help="glob of multi-frame XYZ trajectory files")
    ap.add_argument("--ref", help="reference (ground-state) ensemble XYZ")
    ap.add_argument("--preset", default="nominal", choices=sorted(PRESETS))
    ap.add_argument("--preset-json", help="JSON dict of preset keys overriding --preset")
    ap.add_argument("--usable", help="JSON {trajectory file: usable t_max in fs}")
    ap.add_argument("--weights", help="JSON {trajectory file: weight}")
    ap.add_argument("--frame-dt", type=float, default=None, help="fs per frame (ignore comment-line times)")
    ap.add_argument("--dt", type=float, default=2.0)
    ap.add_argument("--tmin", type=float, default=-600.0)
    ap.add_argument("--iamxed", action="store_true", help="IAM-XED-compatible grid, reference and smoothing")
    ap.add_argument("--fwhm", type=float, default=130.0)
    ap.add_argument("--alpha", type=float, default=0.03)
    ap.add_argument("--fig")
    a = ap.parse_args()
    if a.what in ("test", "selftest"):
        raise SystemExit(0 if test() else 1)
    if not a.amps:
        raise SystemExit("--amps DIR|wentzel is required (no amplitude tables are shipped)")
    cols = tuple(int(c) for c in a.cols.split(","))
    preset = dict(PRESETS[a.preset])
    if a.preset_json:
        with open(a.preset_json) as f:
            preset.update(json.load(f))
    if a.E is not None:
        preset["E"] = a.E
    if a.what == "traj":
        files = sorted(glob.glob(a.trajs))
        if not files:
            raise SystemExit("no trajectory files match %s" % a.trajs)
        usable = json.load(open(a.usable)) if a.usable else None
        weights = json.load(open(a.weights)) if a.weights else None
        runs = load_runs(files, usable, a.frame_dt, weights)
        if a.iamxed:
            o = iamxed_maps(runs, a.amps, dt=a.dt, fwhm=a.fwhm, alpha=a.alpha, E=preset["E"], cols=cols,
                            pattern=a.amps_pattern)
        else:
            if not a.ref:
                raise SystemExit("--ref ENSEMBLE.xyz is required (or use --iamxed: reference = t = 0 mean)")
            sym0, _, X0 = read_xyz_frames(a.ref)
            o = traj_maps(runs, (sym0, X0), a.amps, preset, a.dt, a.tmin, cols, a.amps_pattern)
        out = a.out or "ued_maps.npz"
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        np.savez(out, **o)
        print("wrote %s: %d trajectories, t up to %.1f fs, E = %.2f MeV" % (out, len(files), o["t"][-1], preset["E"]))
        if a.fig and not a.iamxed:
            figure(o, a.fig)
        return
    sym, _, X = read_xyz_frames(a.xyz)
    s, amp = load_amplitudes(a.amps, sorted(set(sym)), preset["E"], cols=cols, pattern=a.amps_pattern)
    Iat, Imol = intensities(sym, X, s, amp)
    r = np.linspace(0.3, 6.0, 1141)
    sm = s * Imol.mean(0) / Iat[0]
    out = a.out or "ued_static.npz"
    np.savez(out, s=s, Iat=Iat[0], Imol_mean=Imol.mean(0), Imol_sd=Imol.std(0), sM=sm, r=r,
             pdf=pdf(s, sm, r, preset["smin"], preset["smax"], preset["k"], preset["rfac"]), E=preset["E"], n=len(X))
    print("wrote %s: %d geometries, E = %.2f MeV" % (out, len(X), preset["E"]))


if __name__ == "__main__":
    sys.exit(main())
