#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Time-resolved XPS of a core-hole coherence: pump (two core-excited states A, B) + delayed probe that ionises a
second core electron into common final ions f (two-site double core holes). AUQChem mctdh skill; method:
references/vibronic_models_for_core_excitation.md (TR-XPS probe) and ukrmolplus references/dyson_coulomb_high_energy.md
(dipoles, two-centre interference). numpy only (+ the dipole files).

Electronic TDSE at fixed geometry (rotating frame at the pump carrier w0, RWA, Condon dipoles), states S0, A, B:
    i c0' = sum_k W_k c_k,   i c_k' = (E_k - w0 - i Gamma_k/2) c_k + W_k c0,   W_k = -mu_k E0 f(t)/2   (exact 3x3 steps)
Probe (first order; carrier w_p, Gaussian, intensity FWHM tprobe):
    a_{f,lm}(E, tau) = i (E_p/2) sum_k d^{kf}_{lm}(E) A_k(E, tau),   A_k = int dt f_p(t - tau) c_k(t) e^{i Delta_f t},
    Delta_f = E_f + E - w0 - w_p,   P_f(E, tau) = (E_p/2)^2 sum_kk' A_k* A_k' M_f^{kk'}(E)
  i.e. the scalar few-level formula (Rodriguez-Cuenca et al., PRL 132, 263202 (2024), SM Eq. 12) generalised to several
  final ions and to partial-wave channels; the k != k' terms are the coherence (beat) term. M from the dipole files:
    mf   aligned molecules, photoelectron along --mf direction:  M = d^{k}(k^)* d^{k'}(k^)
    int  aligned molecules, photoelectrons integrated over directions: M = (2k/pi) sum_lm I^k_lm* I^k'_lm
    ro   random orientation, lab-frame total yield (needs the dipoles for eps along the axis too): the pump is rerun for
         every axis-polarisation angle beta (coupling mu sin(beta) for a pump transition perpendicular to the axis, mu
         cos(beta) for a parallel one) and M(beta) = sin^2(beta) M_perp + cos^2(beta) M_par (cross terms vanish by
         symmetry for a linear molecule); Gauss-Legendre in cos(beta). Linear (or symmetric-top-like) molecules only.
         Half range of cos(beta) only because the total yield is symmetric under beta -> 180 - beta.
    det  lab-frame detection (optional "detection" block, trxps_detection.py): acceptance cones about eps or any lab
         axis, exact pump per orientation over the FULL cos(beta) range (direction-resolved signals are not symmetric),
         fixed orientations, an ion-coincidence axis cut, the ground-state XPS background of the unexcited molecules
         and the detector figure of merit (bin modulation m, best bin by m^2 f, counts for a 3-sigma beat).
Final-ion decay: Lorentzian of FWHM gamma_final_eV on the photoelectron energy.
Nuclear motion (optional): the coherence term is multiplied by s(tau) = chi_AB^nuc(tau) / [c_A* c_B]_el(tau), from a
  nuclear pump run with the SAME pulse (core_coherence_grid.py pump, file pump_no_decay.csv, computed with +|mu|), times
  the magnitudes of extra separable overlaps (e.g. both bend components: CSVs with columns t_fs, chi_abs).
  *_Pnuc: linear in chi (SM Eq. 27 of the PRL; consistent with a Condon probe). *_Pnuc_sq: coherence damped by |s|^2
  (the coherent part of the purity), a diagnostic variant only.
SIGNS: mu_A, mu_B must be signed and come from the same CE vectors as the Dyson orbitals (one RASSI each against one CE
  JobMix); with |mu| the beat phase can be off by pi.

Config (JSON), e.g.
  {"states": ["A", "B"], "final_names": ["F1", "F2"], "finals": [1, 2],
   "ce_energies_eV": [400.0, 403.6], "mu_au": [0.07, -0.07], "gamma_ce_eV": [0.15, 0.12],
   "final_energies_eV": [812.0, 813.3], "gamma_final_eV": 0.27,
   "dipoles_perp": "dipoles_x/dipoles.npz", "dipoles_par": "dipoles_z/dipoles.npz", "pump_dipole_axis": "perp",
   "mf_direction": [1, 0, 0],
   "pump": {"fwhm_fs": 0.3, "intensity_Wcm2": 1e16, "w0": "tune"}, "probe": {"fwhm_fs": 0.7, "w": "2w0"},
   "nuclear": "pump/pump_no_decay.csv", "extra_overlaps": ["bendA1.csv", "bendA2.csv"],
   "tau_fs": [-1.0, 8.0001, 0.05], "Epe_eV": [386.0, 400.0001, 0.02], "t_fs": [-4.0, 12.0, 0.002], "nbeta": 10,
   "lmax_truncate": null, "detection": {...see trxps_detection.py...}}
  Energies relative to the S0 minimum; dipole channels are named "<state>_<final_name>" (dyson_coulomb_dipoles.py).
  Relative paths are relative to the config file. w0: tune (equal A/B populations) | mid | value in eV.
  lmax_truncate L: zero all partial waves above L in every dipole file (partial-wave convergence check of the result).
Usage
  python trxps_signal.py selftest        scalar model: beat period = 2 pi hbar / dE and full contrast, then the detection
                                         self-test T1-T4 of trxps_detection.py (~1 min)
  python trxps_signal.py run config.json --out DIR   -> DIR/trxps.npz ({mf,int,ro}_{P,Pcoh,Pnuc,Pnuc_sq}[tau, E],
                                         det_* with a detection block) + summary.json
Tested 18 Nov 2026: selftest PASS; reproduces the project tool on the published N2O case to machine precision (<= 4e-16; case-studies, Example D).
Tested 23 Nov 2026: mf/int/ro outputs of the published N2O case unchanged by the detection extension (bit-identical
  arrays and summary); detection layer as in trxps_detection.py.
Provenance: generalised from the TR-XPS tool of an open-code core-hole-coherence reproduction project.
"""
import argparse
import json
import os

import numpy as np

EH = 27.211386245988
AU_FS = 0.02418884326585747
I_AU = 3.50944758e16
HBAR_EVFS = 0.6582119569


def real_sph(lmax, theta, phi):
    from scipy import special as sp
    out = []
    for l in range(lmax + 1):
        Ys = [np.real(sp.sph_harm_y(l, 0, theta, phi))]
        for m in range(1, l + 1):
            Y = sp.sph_harm_y(l, m, theta, phi)
            Ys.append(np.sqrt(2) * (-1) ** m * Y.real)
            Ys.insert(0, np.sqrt(2) * (-1) ** m * Y.imag)
        out.append(np.array(Ys))
    return out


def electronic(E, w0, tp, inten, gam, t, mu, scale=1.0):
    """Exact (3x3 exponential per step) RWA TDSE for S0 + 2 CE states on the time grid t (a.u.)."""
    sig = tp / (2 * np.sqrt(np.log(2))) / AU_FS
    E0 = np.sqrt(inten / I_AU)
    c = np.zeros((t.size, 3), complex)
    c[0, 0] = 1.0
    for n in range(t.size - 1):
        dt = t[n + 1] - t[n]
        tm = 0.5 * (t[n] + t[n + 1])
        w = -0.5 * E0 * scale * np.exp(-tm ** 2 / (2 * sig ** 2))
        H = np.array([[0, w * mu[0], w * mu[1]], [w * mu[0], E[0] - w0 - 0.5j * gam[0], 0],
                      [w * mu[1], 0, E[1] - w0 - 0.5j * gam[1]]], complex)
        lam, V = np.linalg.eig(H)
        c[n + 1] = V @ (np.exp(-1j * lam * dt) * np.linalg.solve(V, c[n]))
    return c


def tune(E, tp, inten, t, mu):
    lo, hi = E[0], E[1]
    for _ in range(40):
        w0 = 0.5 * (lo + hi)
        c = electronic(E, w0, tp, inten, (0.0, 0.0), t, mu)
        if abs(c[-1, 1]) > abs(c[-1, 2]):
            lo = w0
        else:
            hi = w0
    return 0.5 * (lo + hi)


def dipole_products(D, states, fnames, f, mode, mf_dir=None):
    """M_f^{kk'}(E) (nE, 2, 2) from a dipole file (dict-like: E_eV, I[chan, E, lm], sigma[E, l], chans, lmax)."""
    chans = [str(c) for c in D["chans"]]
    Eg, I, lmax = D["E_eV"], D["I"], int(D["lmax"])
    iv = [chans.index(f"{s}_{fnames[f - 1]}") for s in states]
    out = np.zeros((len(Eg), 2, 2), complex)
    if mode == "mf":
        d = np.asarray(mf_dir, float) / np.linalg.norm(mf_dir)
        Ys = real_sph(lmax, np.array([np.arccos(d[2])]), np.array([np.arctan2(d[1], d[0])]))
    for e, en in enumerate(Eg):
        k = np.sqrt(2 * en / EH)
        if mode == "int":
            v = [I[i, e] for i in iv]
            for i_ in range(2):
                for j_ in range(2):
                    out[e, i_, j_] = (2 * k / np.pi) * np.vdot(v[i_], v[j_])
        else:
            sig = D["sigma"][e]
            dd = [np.sqrt(2 * k / np.pi) * sum((-1j) ** l * np.exp(1j * sig[l]) * (Ys[l][:, 0] @ I[i, e][l * l:(l + 1) ** 2])
                                               for l in range(lmax + 1)) for i in iv]
            for i_ in range(2):
                for j_ in range(2):
                    out[e, i_, j_] = np.conj(dd[i_]) * dd[j_]
    return out


def compute(cfg, Dperp, Dpar=None, nuc=None, extra=(), gs=None):
    """Core of the method; Dperp/Dpar dipole dicts, nuc = (t_fs, chi) of the nuclear pump run, extra = [(t_fs, |chi|)],
    gs = (GS dipoles perp, par) for the ground-state XPS background of the detection layer."""
    E = np.array(cfg["ce_energies_eV"]) / EH
    mu = np.array(cfg["mu_au"], float)
    gam = np.array(cfg.get("gamma_ce_eV", [0.0, 0.0])) / EH
    Ef = np.array(cfg["final_energies_eV"]) / EH
    states, fnames = cfg["states"], cfg["final_names"]
    finals = cfg.get("finals", list(range(1, len(Ef) + 1)))
    tp, inten = cfg["pump"]["fwhm_fs"], cfg["pump"]["intensity_Wcm2"]
    t = np.arange(*cfg.get("t_fs", [-4.0, 12.0, 0.002])) / AU_FS
    w0s = cfg["pump"].get("w0", "tune")
    w0 = (tune(E, tp, inten, t[(t > -2 / AU_FS) & (t < 2 / AU_FS)], np.abs(mu)) if w0s == "tune"
          else 0.5 * (E[0] + E[1]) if w0s == "mid" else float(w0s) / EH)
    c_dec = electronic(E, w0, tp, inten, gam, t, mu)
    c_nod_p = electronic(E, w0, tp, inten, (0.0, 0.0), t, np.abs(mu))     # +|mu|: the convention of the nuclear run
    pw = cfg["probe"].get("w", "2w0")
    wp = 2 * w0 if pw == "2w0" else float(pw) / EH
    sp = cfg["probe"]["fwhm_fs"] / (2 * np.sqrt(np.log(2))) / AU_FS
    Ep = np.sqrt(cfg["probe"].get("intensity_Wcm2", inten) / I_AU)
    if nuc is not None:
        tn_fs, chin = nuc
        el = np.conj(c_nod_p[:, 1]) * c_nod_p[:, 2]
        tn = tn_fs / AU_FS
        s_el = np.interp(tn, t, el.real) + 1j * np.interp(tn, t, el.imag)
        s = np.where(abs(s_el) > 1e-8, chin / np.where(abs(s_el) > 1e-8, s_el, 1), 1.0)
        for te, ce in extra:
            s = s * np.interp(tn_fs, te, ce / ce[0])
    else:
        tn_fs, s = np.array([-1e9, 1e9]), np.ones(2, complex)
    taus = np.arange(*cfg.get("tau_fs", [-1.0, 8.0001, 0.05]))
    Epe = np.arange(*cfg.get("Epe_eV", [386.0, 400.0001, 0.02]))
    Eg = Dperp["E_eV"]
    ph = {f: np.exp(1j * np.outer(t, Ef[f - 1] + Epe / EH - w0 - wp)) for f in finals}
    interpM = lambda M: np.array([[np.interp(Epe, Eg, M[:, i_, j_].real) + 1j * np.interp(Epe, Eg, M[:, i_, j_].imag)
                                   for j_ in range(2)] for i_ in range(2)])

    def signal(cdec, Ms):
        Ptot, Pcoh, Pnuc, Pnsq = (np.zeros((taus.size, Epe.size)) for _ in range(4))
        pre = (Ep / 2) ** 2 / EH                                             # density per eV
        for f in finals:
            Mi = Ms[f]
            for it, tau in enumerate(taus):
                fp = np.exp(-(t - tau / AU_FS) ** 2 / (2 * sp ** 2))
                A = [(fp * cdec[:, k + 1]) @ ph[f] * (t[1] - t[0]) for k in range(2)]
                inc = sum(abs(A[k]) ** 2 * Mi[k, k].real for k in range(2))
                coh = 2 * np.real(np.conj(A[0]) * A[1] * Mi[0, 1])
                sn = np.interp(tau, tn_fs, s.real) + 1j * np.interp(tau, tn_fs, s.imag)
                cohn = 2 * np.real(np.conj(A[0]) * A[1] * Mi[0, 1] * sn)
                Ptot[it] += pre * (inc + coh)
                Pcoh[it] += pre * coh
                Pnuc[it] += pre * (inc + cohn)
                Pnsq[it] += pre * (inc + coh * abs(sn) ** 2)
        return Ptot, Pcoh, Pnuc, Pnsq

    g = cfg.get("gamma_final_eV", 0.0)
    if g > 0:
        x = Epe - Epe.mean()
        L = (g / (2 * np.pi)) / (x ** 2 + (g / 2) ** 2)
        L /= L.sum()
        conv = lambda P: np.array([np.convolve(row, L, mode="same") for row in P])
    else:
        conv = lambda P: P
    res = {}
    for mode in ("int", "mf"):
        Ms = {f: interpM(dipole_products(Dperp, states, fnames, f, mode, cfg.get("mf_direction", [1, 0, 0]))) for f in finals}
        res[mode] = dict(zip(("P", "Pcoh", "Pnuc", "Pnuc_sq"), (conv(P) for P in signal(c_dec, Ms))))
    fac = {}
    if Dpar is not None:
        assert [str(c) for c in Dpar["chans"]] == [str(c) for c in Dperp["chans"]] and np.allclose(Dpar["E_eV"], Eg)
        Mx = {f: interpM(dipole_products(Dperp, states, fnames, f, "int")) for f in finals}
        Mz = {f: interpM(dipole_products(Dpar, states, fnames, f, "int")) for f in finals}
        u, wu = np.polynomial.legendre.leggauss(2 * cfg.get("nbeta", 10))
        sel = u > 0
        u, wu = u[sel], wu[sel] / wu[sel].sum()
        acc = [np.zeros((taus.size, Epe.size)) for _ in range(4)]
        perp = cfg.get("pump_dipole_axis", "perp") == "perp"
        for ub, wb in zip(u, wu):
            cb = electronic(E, w0, tp, inten, gam, t, mu, scale=np.sqrt(1 - ub ** 2) if perp else ub)
            for q_, o_ in zip(acc, signal(cb, {f: (1 - ub ** 2) * Mx[f] + ub ** 2 * Mz[f] for f in finals})):
                q_ += wb * o_
        res["ro"] = dict(zip(("P", "Pcoh", "Pnuc", "Pnuc_sq"), (conv(P) for P in acc)))
        e0 = int(np.argmin(abs(Epe - cfg.get("report_energy_eV", Epe.mean()))))
        fac = {f"perp_F{f}": float(abs(Mx[f][0, 1, e0]) / np.sqrt(Mx[f][0, 0, e0].real * Mx[f][1, 1, e0].real)) for f in finals}
        fac.update({f"par_F{f}": float(abs(Mz[f][0, 1, e0]) / np.sqrt(Mz[f][0, 0, e0].real * Mz[f][1, 1, e0].real)) for f in finals})
    lines = {f"{s_}->{fnames[f - 1]}": float((wp - (Ef[f - 1] - E[i])) * EH) for i, s_ in enumerate(states) for f in finals}
    summ = dict(w0_eV=w0 * EH, wp_eV=wp * EH, lines_eV=lines, mu_au=list(map(float, mu)), finals=finals,
                pops_after_pump=[float(x) for x in abs(c_dec[np.argmin(abs(t - 1.0 / AU_FS))]) ** 2],
                interference_factor=fac)
    arrays = dict(taus=taus, Epe=Epe, w0_eV=w0 * EH, wp_eV=wp * EH, Ef_eV=Ef * EH, E_CE_eV=E * EH,
                  pops_t_fs=t * AU_FS, pops_dec=abs(c_dec) ** 2,
                  **{f"{m}_{k}": v for m, d in res.items() for k, v in d.items()})
    if cfg.get("detection"):
        import trxps_detection
        ctx = dict(t=t, taus=taus, Epe=Epe, Eg=Eg, E=E, w0=w0, wp=wp, mu=mu, gam=gam, tp=tp, inten=inten, Ef=Ef,
                   finals=finals, states=states, fnames=fnames, sp=sp, Ep=Ep, tn_fs=tn_fs, s=s, conv=conv,
                   pump_perp=cfg.get("pump_dipole_axis", "perp") == "perp", electronic=electronic, real_sph=real_sph)
        darr, dsum = trxps_detection.detect(cfg, ctx, Dperp, Dpar, gs)
        arrays.update(darr)
        summ["detection"] = dsum
    return arrays, summ


def truncate_lmax(D, L):
    """Copy of a dipole dict with all partial waves above l = L set to zero."""
    D = dict(D)
    D["I"] = np.array(D["I"]).copy()
    D["I"][..., (L + 1) ** 2:] = 0.0
    return D


def load_csv_cols(path, *names):
    with open(path) as fh:
        head = fh.readline().strip().lstrip("#").split(",")
    a = np.loadtxt(path, delimiter=",", skiprows=1)
    return [a[:, head.index(n)] for n in names]


def run(a):
    cfg = json.load(open(a.config))
    base = os.path.dirname(os.path.abspath(a.config))
    path = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
    Dperp = dict(np.load(path(cfg["dipoles_perp"])))
    Dpar = dict(np.load(path(cfg["dipoles_par"]))) if cfg.get("dipoles_par") else None
    nuc = None
    if cfg.get("nuclear"):
        tn, cr, ci = load_csv_cols(path(cfg["nuclear"]), "t_fs", "chi_re", "chi_im")
        nuc = (tn, cr + 1j * ci)
    extra = [tuple(load_csv_cols(path(p), "t_fs", "chi_abs")) for p in cfg.get("extra_overlaps", [])]
    gcfg = (cfg.get("detection") or {}).get("gs_background")
    gs = (dict(np.load(path(gcfg["dipoles_perp"]))), dict(np.load(path(gcfg["dipoles_par"])))) if gcfg else None
    if cfg.get("lmax_truncate") is not None:
        L = int(cfg["lmax_truncate"])
        Dperp = truncate_lmax(Dperp, L)
        Dpar = truncate_lmax(Dpar, L) if Dpar is not None else None
        gs = tuple(truncate_lmax(g, L) for g in gs) if gs else None
    arrays, summ = compute(cfg, Dperp, Dpar, nuc, extra, gs)
    os.makedirs(a.out, exist_ok=True)
    np.savez(os.path.join(a.out, "trxps.npz"), **arrays)
    json.dump(summ, open(os.path.join(a.out, "summary.json"), "w"), indent=1)
    print(json.dumps(summ, indent=1))


def selftest():
    """Scalar two-path model (lmax 0, equal real dipoles: full interference), equal |mu|, no decay, carrier at the
    midpoint: at the midpoint photoelectron energy the beat period must be 2 pi hbar / dE and the contrast ~1."""
    dE = 3.6
    Eg = np.arange(390.0, 400.01, 1.0)
    D = dict(E_eV=Eg, I=np.ones((2, Eg.size, 1)), sigma=np.zeros((Eg.size, 1)), chans=np.array(["A_F1", "B_F1"]), lmax=0)
    cfg = dict(states=["A", "B"], final_names=["F1"], finals=[1], ce_energies_eV=[400.0, 400.0 + dE], mu_au=[0.07, 0.07],
               gamma_ce_eV=[0.0, 0.0], final_energies_eV=[810.0], gamma_final_eV=0.0,
               pump=dict(fwhm_fs=0.3, intensity_Wcm2=1e15, w0="mid"), probe=dict(fwhm_fs=0.7, w="2w0"),
               tau_fs=[0.0, 8.0001, 0.02], Epe_eV=[390.0, 400.0001, 0.02])
    arr, summ = compute(cfg, D)
    lines = sorted(summ["lines_eV"].values())
    ie = int(np.argmin(abs(arr["Epe"] - 0.5 * (lines[0] + lines[1]))))
    tau, P, Pc = arr["taus"], arr["int_P"][:, ie], arr["int_Pcoh"][:, ie]
    sel = tau > 1.0
    z = np.where(np.diff(np.sign(Pc[sel])) != 0)[0]
    tz = tau[sel][z] - Pc[sel][z] * (tau[sel][z + 1] - tau[sel][z]) / (Pc[sel][z + 1] - Pc[sel][z])
    period = 2 * np.mean(np.diff(tz))
    expect = 2 * np.pi * HBAR_EVFS / dE
    con = (P[sel].max() - P[sel].min()) / (P[sel].max() + P[sel].min())
    ok = abs(period / expect - 1) < 1e-2 and con > 0.95
    print(f"selftest: beat period {period:.4f} fs (2 pi hbar/dE = {expect:.4f}), contrast {con:.3f} -> {'PASS' if ok else 'FAIL'}")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["selftest", "run"])
    ap.add_argument("config", nargs="?")
    ap.add_argument("--out", default="trxps")
    a = ap.parse_args()
    if a.mode == "selftest":
        import trxps_detection
        ok = selftest()
        ok = trxps_detection.selftest() and ok
        raise SystemExit(0 if ok else 1)
    run(a)


if __name__ == "__main__":
    main()
