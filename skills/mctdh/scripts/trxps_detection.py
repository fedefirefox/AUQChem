#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Detection layer of trxps_signal.py: what a lab-frame electron spectrometer sees of a core-hole-coherence TR-XPS signal.
AUQChem mctdh skill; physics in references/vibronic_models_for_core_excitation.md (TR-XPS probe) and ukrmolplus
references/dyson_coulomb_high_energy.md (two-centre interference). numpy (+ scipy through trxps_signal.real_sph).

Theory (two lines): for a randomly oriented gas with pump and probe polarised along lab eps = z, a molecule with axis R at
angle beta from eps is pumped with coupling mu sin(beta) (transition perpendicular to the axis; mu cos(beta) if parallel),
exactly per orientation, and probed with the molecular-frame polarisation sin(beta) x_m + cos(beta) z_m, so
    d(k) = sin(beta) d^perp(k_m) + cos(beta) d^par(k_m),    M_f^{kk'} = sum_n w_n d_k(k_n)* d_k'(k_n)   over the cone,
x_m = component of eps perpendicular to R, k_m = lab direction in the molecular frame. The ensemble is a Gauss-Legendre sum
over the FULL range of cos(beta): for direction-resolved detection beta and 180 - beta differ (the two emitters swap
places relative to the detector, the two-centre phase changes sign); only angle-integrated signals are symmetric, which
is why trxps_signal.py 'ro' may use the half range and the cones may not.
Ground-state XPS background: the probe also ionises the unexcited molecules (S0 amplitude c0(t) of the same pump run)
into single-core-hole cations; different final ions, so it adds incoherently, no beat, a large pedestal:
    P_GS = (E_p/2)^2 sum_g |int dt f_p(t - tau) c0(t) e^{i (E_cat,g + E - w_p) t}|^2 M_GS^g(E),  Lorentzian width gamma_eV.
Figures of merit:
    contrast_CE   max over the beat window of |beat| / incoherent part of the core-excited electrons, at the best energy;
    detector_fom  energy bins of bin_eV: m = max_tau |sum_bin beat| / sum_bin (all electrons, incl. GS), f = share of the
                  window's electrons in that bin; best bin by m^2 f; counts for a 3-sigma beat: 9/m^2 in the bin,
                  9/(m^2 f) electrons in the window per delay bin, 9/(m^2 f n) shots with n electrons per shot.
                  The S0 amplitude comes from the exact pump per orientation (the second-order depletion form
                  c0(beta, t) = 1 - sin^2 beta [1 - c0(90 deg, t)] agrees to a few %).
Detector cones: rings about the detector axis (fine rings near the axis, coarse beyond, about 1-deg azimuthal spacing),
every requested half-angle is a ring edge (exact solid angle); 0 = a single direction along the axis (per sr).
If the detector axis is not along eps, the molecule's azimuth about eps is averaged too (nphi points; exact for the axis
along eps with one point). Optional ion-coincidence cut: keep axes within +-D of the plane perpendicular to eps.
Linear molecules (or a cylindrically symmetric pumped transition) only, as the 'ro' mode.

Config: the "detection" block of the trxps_signal.py config, e.g.
  "detection": {"cones_deg": [0, 10, 60, 180], "axis": "eps", "nbeta": 32, "nphi": 36, "axis_cut_deg": null,
                "fixed_beta_deg": [90, 45], "exact_full_sphere": true, "bin_eV": 1.0, "fom_window_eV": [388, 399],
                "beat_window_fs": [0.3, 3.0], "electrons_per_shot": 10,
                "grid": {"fine_deg": 0.5, "fine_until_deg": 20, "coarse_deg": 1.0, "az_deg": 1.0},
                "gs_background": {"dipoles_perp": "gs_x/dipoles.npz", "dipoles_par": "gs_z/dipoles.npz",
                                  "channels": ["GS_A1s", "GS_B1s"], "cation_energies_eV": [408.1, 412.1], "gamma_eV": 0.12}}
  axis: "eps" | "perp" (lab x) | [x, y, z] (lab frame, eps = z). Needs dipoles_par in the main config.
Usage: imported by trxps_signal.py (run with a "detection" block; selftest runs this module's selftest too), or
  python trxps_detection.py selftest
Tested 23 Nov 2026: selftest PASS (cone solid angles to 1e-15 and an isotropic emitter to 1e-12; full-sphere products
  about eps and about a perpendicular axis vs angle-integrated to the ring-quadrature error (1e-4); full-range ensemble
  with exact products = 'ro' to machine precision; background leaves the beat unchanged); on the N2O reproduction of
  case-studies Example D (one acceptance cone along eps, 32 beta nodes, GS background, ~5 min on one core) it
  reproduces the validated project tool's detector modulation, best bin, window share, tau of the maximum and GS share
  to <= 7e-16 relative, and its exact-products full-sphere contrast bit-identically (3e-14 from the independent 'ro'
  value). The example cones are generic (60 deg); selftest PASS.
Provenance: generalised from the detection-layer tools of an open-code core-hole-coherence reproduction project (acceptance
  cones, orientation cones, lab frame, photoselection cut, GS background, detector modulation), incl. its fix of the
  half-range cos(beta) quadrature for direction-resolved detection.
"""
import numpy as np

EH = 27.211386245988
AU_FS = 0.02418884326585747


def lorentz_conv(Epe, g):
    """Row-wise convolution with a normalised Lorentzian of FWHM g (eV) on the energy grid Epe; identity for g <= 0."""
    if g <= 0:
        return lambda P: P
    x = Epe - Epe.mean()
    L = (g / (2 * np.pi)) / (x ** 2 + (g / 2) ** 2)
    L /= L.sum()
    return lambda P: np.array([np.convolve(row, L, mode="same") for row in P])


def ring_grid(halves, fine_deg=0.5, fine_until_deg=20.0, coarse_deg=1.0, az_deg=1.0):
    """Directions about +z in rings; every half-angle in `halves` is a ring edge. Returns k (n, 3), solid-angle weights w (n),
    upper ring edge (deg) of each direction. The grid stops at the largest requested half-angle."""
    hmax = max([h for h in halves if h > 0] or [0.0])
    edges = np.concatenate([np.arange(0, fine_until_deg, fine_deg), np.arange(fine_until_deg, 180.0 + 1e-9, coarse_deg),
                            [h for h in halves if 0 < h <= 180]])
    edges = np.unique(np.round(edges, 12))
    edges = edges[edges <= hmax + 1e-9]
    th, ph, w, hi_ = [], [], [], []
    for lo, hi in zip(edges[:-1], edges[1:]):
        tm = np.radians(0.5 * (lo + hi))
        nph = max(8, int(np.ceil(2 * np.pi * np.sin(tm) / np.radians(az_deg))))
        th += [tm] * nph
        ph += list((np.arange(nph) + 0.5) * 2 * np.pi / nph)
        w += [2 * np.pi * (np.cos(np.radians(lo)) - np.cos(np.radians(hi))) / nph] * nph
        hi_ += [hi] * nph
    th, ph = np.array(th), np.array(ph)
    k = np.stack([np.sin(th) * np.sin(ph), np.sin(th) * np.cos(ph), np.cos(th)], 1)
    return k, np.array(w), np.array(hi_)


def rot_z_to(axis):
    """Rotation matrix taking +z onto the unit vector `axis`."""
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    z = np.array([0.0, 0.0, 1.0])
    v, c = np.cross(z, a), z @ a
    if np.linalg.norm(v) < 1e-12:
        return np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * (1 - c) / np.linalg.norm(v) ** 2


def mol_frame(beta, phi):
    """Axis R, x_m (part of eps = z perpendicular to R) and y_m = R x x_m for an axis at polar angle beta, azimuth phi."""
    R = np.array([np.sin(beta) * np.cos(phi), np.sin(beta) * np.sin(phi), np.cos(beta)])
    xm = np.array([0.0, 0.0, 1.0]) - np.cos(beta) * R
    xm = xm / np.linalg.norm(xm) if np.linalg.norm(xm) > 1e-9 else np.array([1.0, 0, 0])
    return R, xm, np.cross(R, xm)


def amplitudes(X, kd, real_sph, chunk=4000):
    """d[chan, E, n] = sqrt(2k/pi) sum_lm (-i)^l e^{i sigma_l} I_lm Y_lm(k_n) for molecular-frame directions kd (n, 3).
    X may be one dipole dict or a list of them (the spherical harmonics are then evaluated once for all)."""
    Xs = X if isinstance(X, (list, tuple)) else [X]
    lmax = max(int(x["lmax"]) for x in Xs)
    outs = [np.zeros((x["I"].shape[0], len(x["E_eV"]), len(kd)), complex) for x in Xs]
    for s0 in range(0, len(kd), chunk):
        kk = kd[s0:s0 + chunk]
        Ys = real_sph(lmax, np.arccos(np.clip(kk[:, 2], -1, 1)), np.arctan2(kk[:, 1], kk[:, 0]))
        for x, out in zip(Xs, outs):
            Eg = x["E_eV"]
            for e in range(len(Eg)):
                out[:, e, s0:s0 + chunk] = np.sqrt(2 * np.sqrt(2 * Eg[e] / EH) / np.pi) * sum(
                    (-1j) ** l * np.exp(1j * x["sigma"][e][l]) * (x["I"][:, e, l * l:(l + 1) ** 2] @ Ys[l])
                    for l in range(int(x["lmax"]) + 1))
    return outs if isinstance(X, (list, tuple)) else outs[0]


def int_products(X, a, b):
    """Angle-integrated products (2k/pi) sum_lm I_a* I_b on the dipole energy grid."""
    return np.array([(2 * np.sqrt(2 * en / EH) / np.pi) * np.vdot(X["I"][a, e], X["I"][b, e]) for e, en in enumerate(X["E_eV"])])


def contrast_ce(Pn, Cn, win, Epe):
    """Beat contrast of the core-excited electrons: max over the window of |beat| / incoherent part, at the best energy."""
    inc = Pn - Cn
    if inc[win].max() <= 0:
        return float("nan"), float("nan")
    c = np.max(abs(Cn[win]) / np.maximum(inc[win], 1e-300), axis=0)
    ok = inc[win].max(axis=0) > 0.05 * inc[win].max()
    ib = int(np.argmax(np.where(ok, c, 0)))
    return float(c[ib]), float(Epe[ib])


def detector_fom(Pn, Cn, G, win, Epe, taus, bin_eV, wE):
    """Modulation of all electrons in energy bins of bin_eV; best bin by m^2 f (f = the bin's share of the window)."""
    tot = Pn + G
    nb = max(1, int(round(bin_eV / (Epe[1] - Epe[0]))))
    ker = np.ones(nb)
    binit = lambda P: np.array([np.convolve(r, ker, mode="same") for r in P])
    Cb, Tb = binit(Cn), binit(tot)
    m = np.max(abs(Cb[win]) / np.maximum(Tb[win], 1e-300), axis=0)
    frac = Tb[win].mean(axis=0) / tot[win][:, wE].sum(axis=1).mean()
    ib = int(np.argmax(np.where(wE, m ** 2 * frac, 0)))
    itm = int(np.argmax(np.where(win, abs(Cb[:, ib]) / np.maximum(Tb[:, ib], 1e-300), 0)))
    mb = float(m[ib])
    return dict(E_center=float(Epe[ib]), modulation=mb, frac_window=float(frac[ib]), tau_of_max_fs=float(taus[itm]),
                gs_share_at_max=float(binit(G)[itm, ib] / Tb[itm, ib]),
                counts_3sigma_in_bin=float(9 / mb ** 2) if mb > 0 else float("inf"),
                electrons_3sigma_per_delay_bin=float(9 / (mb ** 2 * frac[ib])) if mb > 0 else float("inf"))


def detect(cfg, ctx, Dperp, Dpar, gs=None):
    """Lab-frame detection: ensemble (and optional fixed orientations) for every cone. ctx = the model of
    trxps_signal.compute (time grids, pump, finals, nuclear factor, callables). Returns (arrays, summary)."""
    dc = cfg["detection"]
    if Dpar is None:
        raise SystemExit("detection needs dipoles_par (probe polarisation along the molecular axis)")
    electronic, real_sph = ctx["electronic"], ctx["real_sph"]
    t, taus, Epe, Eg = ctx["t"], ctx["taus"], ctx["Epe"], ctx["Eg"]
    E, w0, wp, mu, gam, tp, inten = (ctx[k] for k in ("E", "w0", "wp", "mu", "gam", "tp", "inten"))
    states, fnames, finals, Ef = ctx["states"], ctx["fnames"], ctx["finals"], ctx["Ef"]
    perp = ctx["pump_perp"]
    dt = t[1] - t[0]
    pre = (ctx["Ep"] / 2) ** 2 / EH
    conv_ce = ctx["conv"]
    sn = np.interp(taus, ctx["tn_fs"], ctx["s"].real) + 1j * np.interp(taus, ctx["tn_fs"], ctx["s"].imag)
    F = np.exp(-(t[None] - taus[:, None] / AU_FS) ** 2 / (2 * ctx["sp"] ** 2))
    ph = {f: np.exp(1j * np.outer(t, Ef[f - 1] + Epe / EH - w0 - wp)) for f in finals}
    chans = [str(c) for c in Dperp["chans"]]
    assert [str(c) for c in Dpar["chans"]] == chans and np.allclose(Dpar["E_eV"], Eg)
    iv = {f: [chans.index(f"{s_}_{fnames[f - 1]}") for s_ in states] for f in finals}
    gcfg = dc.get("gs_background")
    if gcfg:
        Gx, Gz = gs
        assert np.allclose(Gx["E_eV"], Eg) and np.allclose(Gz["E_eV"], Eg)
        gch = [str(c) for c in Gx["chans"]]
        gi = [gch.index(c) for c in gcfg["channels"]]
        Ecat = np.array(gcfg["cation_energies_eV"]) / EH
        phg = [np.exp(1j * np.outer(t, Ecat[j] + Epe / EH - wp)) for j in range(len(gi))]
        conv_gs = lorentz_conv(Epe, float(gcfg["gamma_eV"]))
    else:
        gi, phg, conv_gs = [], [], (lambda P: P)
    halves = [float(h) for h in dc.get("cones_deg", [0, 10, 60, 180])]
    g = dc.get("grid", {})
    kgrid, wgrid, ring = ring_grid(halves, g.get("fine_deg", 0.5), g.get("fine_until_deg", 20.0), g.get("coarse_deg", 1.0),
                                   g.get("az_deg", 1.0))
    ax = dc.get("axis", "eps")
    axv = np.array([0, 0, 1.0]) if ax == "eps" else np.array([1.0, 0, 0]) if ax == "perp" else np.asarray(ax, float)
    axv = axv / np.linalg.norm(axv)
    along = abs(abs(axv[2]) - 1) < 1e-12
    Rot = rot_z_to(axv)
    kgrid = kgrid @ Rot.T
    nphi = 1 if along else int(dc.get("nphi", 36))
    phis = np.arange(nphi) * 2 * np.pi / nphi
    masks = {h: (np.zeros(0, int) if h == 0 else np.where(ring <= h + 1e-9)[0]) for h in halves}
    win = (taus > dc.get("beat_window_fs", [0.3, 3.0])[0]) & (taus < dc.get("beat_window_fs", [0.3, 3.0])[1])
    fw = dc.get("fom_window_eV", [Epe[0], Epe[-1]])
    wE = (Epe >= fw[0]) & (Epe <= fw[1])
    bin_eV = float(dc.get("bin_eV", 1.0))
    interp = lambda y: np.interp(Epe, Eg, y.real) + 1j * np.interp(Epe, Eg, y.imag)
    exact = bool(dc.get("exact_full_sphere", False))
    if exact:
        Mx = {f: np.array([[int_products(Dperp, a, b) for b in iv[f]] for a in iv[f]]) for f in finals}
        Mz = {f: np.array([[int_products(Dpar, a, b) for b in iv[f]] for a in iv[f]]) for f in finals}
        Gxi = [int_products(Gx, j, j).real for j in gi] if gcfg else []
        Gzi = [int_products(Gz, j, j).real for j in gi] if gcfg else []

    def products(beta):
        """Cone products {h: (Mce{f: [2, 2, E]}, Mgs[g][E])} averaged over the molecule's azimuth about eps."""
        sb, cb = np.sin(beta), np.cos(beta)
        out = {h: ({f: np.zeros((2, 2, len(Eg)), complex) for f in finals}, [np.zeros(len(Eg)) for _ in gi]) for h in halves}
        for phi in phis:
            R, xm, ym = mol_frame(beta, phi)
            for sel_all, wts, hs in ((slice(None), wgrid, [h for h in halves if h > 0]), (None, None, [h for h in halves if h == 0])):
                if not hs:
                    continue
                kl = kgrid if sel_all is not None else axv[None]
                ww = wgrid if sel_all is not None else np.ones(1)
                kd = np.stack([kl @ xm, kl @ ym, kl @ R], 1)
                am = amplitudes([Dperp, Dpar] + ([Gx, Gz] if gcfg else []), kd, real_sph)
                d = am[0] * sb + am[1] * cb
                gd = (am[2] * sb + am[3] * cb) if gcfg else None
                for h in hs:
                    msk = masks[h] if h > 0 else np.arange(1)
                    wv = ww[msk] / nphi
                    Mce, Mg = out[h]
                    for f in finals:
                        for i_, a_ in enumerate(iv[f]):
                            for j_, b_ in enumerate(iv[f]):
                                Mce[f][i_, j_] += np.einsum("n,en,en->e", wv, np.conj(d[a_][:, msk]), d[b_][:, msk])
                    for jg, j in enumerate(gi):
                        Mg[jg] += np.einsum("n,en->e", wv, abs(gd[j][:, msk]) ** 2)
        return out

    def exact_products(beta):
        s2, c2 = np.sin(beta) ** 2, np.cos(beta) ** 2
        return ({f: s2 * Mx[f] + c2 * Mz[f] for f in finals}, [s2 * a + c2 * b for a, b in zip(Gxi, Gzi)])

    def signals(A, A0, Mce, Mg):
        """P (fixed geometry), its beat, P with the nuclear factor, its beat, GS XPS; all [tau, E], convolved."""
        P, Pc, Pn, Cn, G = (np.zeros((taus.size, Epe.size)) for _ in range(5))
        for f in finals:
            M = [[interp(Mce[f][i_, j_]) for j_ in range(2)] for i_ in range(2)]
            a0, a1 = A[f]
            inc = abs(a0) ** 2 * M[0][0].real[None] + abs(a1) ** 2 * M[1][1].real[None]
            cc = np.conj(a0) * a1 * M[0][1][None]
            P += pre * (inc + 2 * cc.real)
            Pc += pre * 2 * cc.real
            Pn += pre * (inc + 2 * (cc * sn[:, None]).real)
            Cn += pre * 2 * (cc * sn[:, None]).real
        for jg in range(len(gi)):
            G += pre * abs(A0[jg]) ** 2 * np.interp(Epe, Eg, Mg[jg])[None]
        return conv_ce(P), conv_ce(Pc), conv_ce(Pn), conv_ce(Cn), conv_gs(G)

    def pump(beta):
        c = electronic(E, w0, tp, inten, gam, t, mu, scale=np.sin(beta) if perp else np.cos(beta))
        A = {f: [(F * c[None, :, k + 1]) @ ph[f] * dt for k in range(2)] for f in finals}
        A0 = [(F * c[None, :, 0]) @ p_ * dt for p_ in phg]
        return A, A0

    keys = ("P", "Pcoh", "Pnuc", "Pnuc_coh", "Pgs")
    arrays, summ = {}, dict(cones_deg=halves, axis=list(map(float, axv)), n_dirs=int(len(kgrid)), nphi=nphi,
                            solid_angle_sr={f"{h:g}": float(wgrid[masks[h]].sum()) if h > 0 else 0.0 for h in halves})

    def metrics(S5):
        P, Pc, Pn, Cn, G = S5
        cval, eb = contrast_ce(Pn, Cn, win, Epe)
        det = detector_fom(Pn, Cn, G, win, Epe, taus, bin_eV, wE)
        if dc.get("electrons_per_shot"):                     # n detected electrons per shot in the window
            det["shots_3sigma_per_delay_bin"] = det["electrons_3sigma_per_delay_bin"] / float(dc["electrons_per_shot"])
        return dict(contrast_CE=cval, E_best_CE=eb, detector=det,
                    GS_over_CE_peak=float(G[win].max() / Pn[win].max()) if gcfg else 0.0)

    # ---- ensemble over the full cos(beta) range (optionally an ion-coincidence cut |cos beta| < sin D)
    nb_ = int(dc.get("nbeta", 32))
    u, wu = np.polynomial.legendre.leggauss(nb_)
    sD = np.sin(np.radians(dc["axis_cut_deg"])) if dc.get("axis_cut_deg") is not None else 1.0
    u, wu = sD * u, sD * wu / 2.0                                       # weights: fraction of the random gas
    acc = {h: [np.zeros((taus.size, Epe.size)) for _ in keys] for h in halves}
    accx = [np.zeros((taus.size, Epe.size)) for _ in keys]
    chk = 0.0
    for ub, wb in zip(u, wu):
        beta = float(np.arccos(ub))
        A, A0 = pump(beta)
        pr = products(beta)
        for h in halves:
            for q_, o_ in zip(acc[h], signals(A, A0, *pr[h])):
                q_ += wb * o_
        if exact:
            ex = exact_products(beta)
            for q_, o_ in zip(accx, signals(A, A0, *ex)):
                q_ += wb * o_
            if 180.0 in halves:
                chk = max(chk, max(float(np.max(abs(pr[180.0][0][f] - ex[0][f])) / max(np.max(abs(ex[0][f])), 1e-300))
                                   for f in finals))
    ens = {}
    for h in halves:
        ens[f"{h:g}"] = metrics(acc[h])
        arrays.update({f"det_ens_c{h:g}_{k}": v for k, v in zip(keys, acc[h])})
    if exact:
        ens["full_exact"] = metrics(accx)
        arrays.update({f"det_ens_fullexact_{k}": v for k, v in zip(keys, accx)})
        if 180.0 in halves:
            summ["full_sphere_grid_vs_exact_products"] = chk
    summ["ensemble"] = ens
    summ["ensemble_settings"] = dict(nbeta=nb_, axis_cut_deg=dc.get("axis_cut_deg"), fraction_of_gas=float(wu.sum()))
    # ---- fixed orientations
    fixed = {}
    for bdeg in dc.get("fixed_beta_deg", []):
        beta = np.radians(bdeg)
        A, A0 = pump(beta)
        pr = products(beta)
        fixed[f"{bdeg:g}"] = {f"{h:g}": metrics(signals(A, A0, *pr[h])) for h in halves}
    if fixed:
        summ["fixed_beta"] = fixed
    return arrays, summ


# --------------------------------------------------------------------------------------------------- self-test
def _toy(lmax, seed, Eg, chans, pol=None):
    """Random partial-wave dipoles with the symmetry of a linear molecule (sigma core -> continuum): probe along the
    axis ('par') gives m = 0 waves only, perpendicular ('perp', along x_m) the cos-type m = 1 waves only, so the
    perp/par cross terms vanish over the sphere. Coulomb phases are shared (seed 0)."""
    rng = np.random.default_rng(seed)
    n = (lmax + 1) ** 2
    I = rng.normal(size=(len(chans), Eg.size, n)) + 1j * rng.normal(size=(len(chans), Eg.size, n))
    I *= np.exp(-0.3 * np.repeat(np.arange(lmax + 1), 2 * np.arange(lmax + 1) + 1))[None, None]
    if pol is not None:
        keep = [l * l + l + (0 if pol == "par" else 1) for l in range(lmax + 1) if pol == "par" or l >= 1]
        mask = np.zeros(n, bool)
        mask[keep] = True
        I[..., ~mask] = 0.0
    sig = np.random.default_rng(0).uniform(-1, 1, size=(Eg.size, lmax + 1))
    return dict(E_eV=Eg, I=I, sigma=sig, chans=np.array(chans), lmax=lmax)


def selftest():
    """T1 cone solid angles + isotropic emitter (machine precision); T2 full-sphere grid products = angle-integrated;
    T3 full-range cos(beta) ensemble with exact products = trxps_signal 'ro' (half range), and a direction-resolved cone
    differs between beta and 180 - beta; T4 the GS background leaves the beat term unchanged and lowers the modulation."""
    import trxps_signal as T
    ok = True
    # T1
    halves = [5.0, 10.0, 60.0, 90.0, 180.0]
    k, w, ring = ring_grid(halves)
    dev = max(abs(w[ring <= h + 1e-9].sum() / (2 * np.pi * (1 - np.cos(np.radians(h)))) - 1) for h in halves)
    Eg = np.arange(380.0, 400.01, 2.0)
    D0 = _toy(0, 1, Eg, ["A_F1", "B_F1"])
    d = amplitudes(D0, k, T.real_sph)
    iso = 0.0
    for h in halves:
        m = ring <= h + 1e-9
        Mc = np.einsum("n,en,en->e", w[m], np.conj(d[0][:, m]), d[1][:, m])
        Mi = int_products(D0, 0, 1) * (1 - np.cos(np.radians(h))) / 2
        iso = max(iso, float(np.max(abs(Mc - Mi)) / np.max(abs(Mi))))
    t1 = dev < 1e-12 and iso < 1e-12
    print(f"T1 cone solid angles max rel. dev. {dev:.1e}; isotropic emitter cone/full = Omega/4pi to {iso:.1e} -> {'PASS' if t1 else 'FAIL'}")
    ok &= t1
    # model for T2-T4: two CE states, one final ion, lmax 3 random two-path dipoles, GS channel
    Dx, Dz = _toy(3, 2, Eg, ["A_F1", "B_F1"], "perp"), _toy(3, 3, Eg, ["A_F1", "B_F1"], "par")
    Gx, Gz = _toy(3, 4, Eg, ["GS_A"], "perp"), _toy(3, 5, Eg, ["GS_A"], "par")
    cfg = dict(states=["A", "B"], final_names=["F1"], finals=[1], ce_energies_eV=[400.0, 403.0], mu_au=[0.07, -0.07],
               gamma_ce_eV=[0.1, 0.1], final_energies_eV=[790.0], gamma_final_eV=0.2,
               pump=dict(fwhm_fs=0.3, intensity_Wcm2=1e15, w0="mid"), probe=dict(fwhm_fs=0.7, w="2w0"),
               tau_fs=[-0.5, 4.0001, 0.1], Epe_eV=[386.0, 398.0001, 0.1], t_fs=[-3.0, 8.0, 0.005], nbeta=4)
    cfg["detection"] = dict(cones_deg=[20.0, 180.0], nbeta=8, exact_full_sphere=True, bin_eV=1.0,
                            grid=dict(fine_deg=1.0, fine_until_deg=20.0, coarse_deg=2.0, az_deg=2.0),
                            gs_background=dict(channels=["GS_A"], cation_energies_eV=[401.5], gamma_eV=0.12))
    arr, summ = T.compute(cfg, Dx, Dz, gs=(Gx, Gz))
    # T2
    c2 = summ["detection"]["full_sphere_grid_vs_exact_products"]
    # same with the detector axis perpendicular to eps (rotated grid + averaging over the molecule's azimuth)
    cfgp = dict(cfg)
    cfgp["detection"] = dict(cones_deg=[180.0], axis="perp", nphi=6, nbeta=4, exact_full_sphere=True,
                             grid=cfg["detection"]["grid"])
    _, sp_ = T.compute(cfgp, Dx, Dz)
    c2 = max(c2, sp_["detection"]["full_sphere_grid_vs_exact_products"])
    t2 = c2 < 5e-3
    print(f"T2 full-sphere ring-grid products (grid about eps and about a perpendicular axis) vs angle-integrated: max rel. dev. {c2:.1e} -> {'PASS' if t2 else 'FAIL'}")
    ok &= t2
    # T3: full range with 2 nbeta nodes == 'ro' half range with nbeta nodes (exact products)
    r3 = max(float(np.max(abs(arr[f"det_ens_fullexact_{a}"] - arr[f"ro_{b}"])) / np.max(abs(arr[f"ro_{b}"])))
             for a, b in (("P", "P"), ("Pcoh", "Pcoh"), ("Pnuc", "Pnuc")))
    # a direction-resolved cone is not symmetric under beta -> 180 - beta, so a half-range cos(beta) sum would be wrong
    cfgh = dict(cfg)
    cfgh["detection"] = dict(cones_deg=[20.0], nbeta=2, fixed_beta_deg=[60.0, 120.0],
                             grid=cfg["detection"]["grid"])
    _, sh = T.compute(cfgh, Dx, Dz)
    c60 = sh["detection"]["fixed_beta"]["60"]["20"]["contrast_CE"]
    c120 = sh["detection"]["fixed_beta"]["120"]["20"]["contrast_CE"]
    asym = abs(c60 - c120) / max(c60, c120)
    t3 = r3 < 1e-10 and asym > 1e-3
    print(f"T3 full-range ensemble (exact products) vs 'ro' half range: max rel. dev. {r3:.1e}; 20-deg cone contrast at "
          f"beta 60 / 120 deg = {c60:.4f} / {c120:.4f} (direction-resolved: not symmetric) -> {'PASS' if t3 else 'FAIL'}")
    ok &= t3
    # T4: with and without the GS background
    cfgn = dict(cfg)
    cfgn["detection"] = dict(cfg["detection"])
    del cfgn["detection"]["gs_background"]
    arrn, summn = T.compute(cfgn, Dx, Dz)
    db = max(float(np.max(abs(arr[f"det_ens_c{h}_Pnuc_coh"] - arrn[f"det_ens_c{h}_Pnuc_coh"]))) for h in ("20", "180"))
    m_on = summ["detection"]["ensemble"]["20"]["detector"]["modulation"]
    m_off = summn["detection"]["ensemble"]["20"]["detector"]["modulation"]
    gs_pos = all(arr[f"det_ens_c{h}_Pgs"].min() >= -1e-30 for h in ("20", "180")) and arr["det_ens_c20_Pgs"].max() > 0
    t4 = db == 0.0 and m_on < m_off and gs_pos
    print(f"T4 GS background: beat term change {db:.1e} (must be 0); modulation of all electrons {m_on:.2e} with GS < "
          f"{m_off:.2e} without -> {'PASS' if t4 else 'FAIL'}")
    ok &= t4
    print("detection selftest:", "PASS" if ok else "FAIL")
    return bool(ok)


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] != ["selftest"]:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(0 if selftest() else 1)
