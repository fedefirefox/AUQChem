#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Assemble core-level spectra from snapshot-bridge results (result.npz of xas_bridge.py): ground-state spectrum and
its constrained fit to a measured static spectrum, the ensemble (Wigner) pump-off reference, and transient
Delta-A(E, t) maps with full / population / coherence parts, probe polarisation and window traces.

Theory in two lines: impulsive probe of |Psi(t)> = sum_k d_k |k>: A(w) = -w Im sum_f S_f B_f(w) (xas_math.absorption;
k = l terms = population part); Delta-A(E, t) = f_exc [A(E; Psi(t), R(t)) - A_S0(E; R(0))] with the bleach taken at
each trajectory's OWN start geometry (photoselected), E_exp = E_calc + shift, a Gaussian instrument width on top of
the Lorentzian core-hole width. Population mode instead weights each SHARC MCH component's lines by |c_k|^2 and, with
a pump dipole, by the photoselection weight 0.6(1 + 2 cos^2 a) (parallel pump/probe).

Subcommands
  ground   --results V1/result.npz [V2/...] [--labels a,b] [--measured static.csv] [--pre-edge lo hi] [--fit-range lo hi]
           [--fwhm-range 0.2 1.0] [--step-range lo hi] [--step-width 0.4] [--lorentz-fwhm 0.1] [--shift0 S]
           [--main-peak-ev E] [--use-ref] --out DIR
           fit y = A G(E - shift; Gaussian FWHM) + B step(E - E0) + C to the (pre-edge-subtracted) measured spectrum,
           per variant; recommended.json = best rms; without a measured spectrum: shift from --main-peak-ev
  ensemble-gs --results "dir/ic_*/V/result.npz" [same fit options] --out DIR
           mean over geometries (pump-off reference); the shift and the residual instrument width are refitted
  traj     --snaps "TRAJ/xas/step_*/V/result.npz" --shift S --gauss W --grid lo hi n [--lorentz-fwhm 0.1]
           [--mode coherent|population] [--eps x,y,z | --eps-json f.json:key] [--pump-geometry parallel|iso]
           [--start-state k] [--windows name=lo:hi ...] [--gs-ref ens.npz] [--contiguous 2] [--fexc 1.0]
           [--measured-traces m.csv] --out TRAJ/xas_V.npz
  plot     --npz TRAJ/xas_V.npz [--measured-traces m.csv]     redraw the figure from the npz (no recomputation)
  selftest
Inputs: result.npz (t_diag/omega_diag/d and t_mch/omega_mch/f_mch; the older t/omega/d layout is read too), the
snapshot's state.npz (population mode), measured CSV files (energy, value[, error]) and traces CSV (t, window columns).
Outputs: JSON summaries, npz maps/traces, figures (PNG + PDF + _data.npz via figstyle; the measured reference is drawn
whenever given). Snapshots with mapping_ok = False are dropped and listed, never interpolated over silently.
Pitfalls (validated): an unconstrained edge step lands on the peak (keep --step-range above the bound resonances);
use the calculation-axis line energies with the calculation grid (E_calc = E_exp - shift); a Wigner-ensemble pump-off
reference can make a window look positive where the own-start reference cancels it; after archiving, use `plot`.
Tested 23 Nov 2026: selftest (2-state snapshots vs the analytic Lorentzian Delta-A; population = full without
coherences; coherence part present for a superposition; dropped failing snapshot; static fit recovers a planted shift
and width to 0.02 eV; population mode with photoselection weights). The coherent algebra is the production assembly
of a production case (xas_math.absorption), regressed through xas_bridge.
Provenance: generalised from two projects' assemble_xas.py (a coherent full/population/coherence assembly with the
shift/width fit, and a population-weighted assembly with photoselection); windows, grids, IRF-free maps and the
experiment files are arguments now.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from auqlib import xas_math as xm  # noqa: E402

# ============================================================================ inputs
def load_result(path) -> dict:
    r = dict(np.load(path, allow_pickle=True))
    if "t_diag" not in r and "t" in r:                # older layout (diag states only)
        r["t_diag"], r["omega_diag"] = r["t"], r["omega"]
    r["_path"] = str(path)
    return r


def read_csv_columns(path):
    """numeric CSV with an optional header line -> (names, 2D array)."""
    rows, names = [], None
    with open(path) as fh:
        for row in csv.reader(fh):
            if not row or row[0].strip().startswith("#"):
                continue
            try:
                rows.append([float(x) for x in row])
            except ValueError:
                names = [x.strip() for x in row]
    a = np.array(rows)
    return (names or [f"c{k}" for k in range(a.shape[1])]), a


def mapping_ok(r, path) -> bool:
    if "mapping_ok" in r:
        return bool(r["mapping_ok"])
    dj = Path(path).parent / "diagnostics.json"
    return bool(json.loads(dj.read_text()).get("mapping_ok", False)) if dj.exists() else True


# ============================================================================ spectra
def ground_state(res, grid, lorentz_fwhm, use_ref=False):
    """Lorentzian-broadened isotropic ground-state spectrum on the calculation axis."""
    gam = 0.5 * lorentz_fwhm
    if use_ref:
        return xm.absorption_probe(grid, res["ref_omega"][:, None], res["ref_t"][:, :, None], np.array([1.0]), gam)[0]
    d = np.zeros(res["omega_diag"].shape[1], complex)
    d[0] = 1.0
    return xm.absorption_probe(grid, res["omega_diag"], res["t_diag"], d, gam)[0]


def fit_static(grid, lor, e, od, fit_range, fwhm_range, step_range, step_width, shift0):
    """Fit y = A*G(E - shift; fwhm) + B*step(E - E0) + C (A > 0; fwhm and E0 inside their ranges)."""
    from scipy.optimize import minimize
    m = (e > fit_range[0]) & (e < fit_range[1])
    x, y = e[m], od[m]

    def solve(p):
        shift, fwhm, e0 = p
        if not (fwhm_range[0] < fwhm < fwhm_range[1] and step_range[0] < e0 < step_range[1]):
            return 1e9, None, None
        g = xm.gaussian_broaden(grid, lor, fwhm)
        comp = np.interp(x, grid + shift, g / g.max())
        M = np.vstack([comp, 0.5 + np.arctan((x - e0) / step_width) / np.pi, np.ones_like(x)]).T
        coef, *_ = np.linalg.lstsq(M, y, rcond=None)
        if coef[0] <= 0:
            return 1e9, None, None
        r = y - M @ coef
        return float(r @ r), coef, M @ coef

    best = None
    w0 = 0.5 * (fwhm_range[0] + fwhm_range[1])
    for s0 in shift0 + np.arange(-1.5, 1.51, 0.25):
        for e0 in np.linspace(step_range[0], step_range[1], 5)[1:-1]:
            res = minimize(lambda p: solve(p)[0], [s0, w0, e0], method="Nelder-Mead",
                           options={"xatol": 1e-4, "fatol": 1e-12, "maxiter": 4000})
            if best is None or res.fun < best.fun:
                best = res
    chi2, coef, model = solve(best.x)
    r2 = 1 - chi2 / float(np.sum((y - y.mean()) ** 2))
    out = {"shift_eV": float(best.x[0]), "gauss_fwhm_eV": float(best.x[1]), "step_eV": float(best.x[2]),
           "amplitude": float(coef[0]), "step_height": float(coef[1]), "offset": float(coef[2]),
           "rms": float(np.sqrt(chi2 / len(y))), "r2": float(r2), "fit_range_eV": list(fit_range)}
    out["at_bound"] = [k for k, v, (lo, hi) in (("gauss_fwhm_eV", out["gauss_fwhm_eV"], fwhm_range),
                                                ("step_eV", out["step_eV"], step_range))
                       if min(v - lo, hi - v) < 0.02 * (hi - lo)]
    return out, (x, model)


def measured_static(a):
    if not a.measured:
        return None
    _, d = read_csv_columns(a.measured)
    e, od = d[:, 0], d[:, 1]
    if a.pre_edge:
        pre = (e > a.pre_edge[0]) & (e < a.pre_edge[1])
        od = od - np.polyval(np.polyfit(e[pre], od[pre], 1), e)
    return e, od


def _plot_ground(curves, meas, out, models=None, windows=None):
    import figstyle as fs
    fig, ax = fs.figure("onehalf")
    th = [(x, y, lab) for lab, (x, y) in curves.items()]
    if meas is not None:
        e, od = meas
        sel = (e >= min(c[0].min() for c in curves.values())) & (e <= max(c[0].max() for c in curves.values()))
        ref = od[sel].max() if sel.any() else od.max()
        fs.theory_vs_measured(ax, th, measured=(e[sel], od[sel] / ref, "measured (static, norm.)"))
    else:
        fs.theory_vs_measured(ax, th)
    for lab, (xm_, ym_) in (models or {}).items():
        ax.plot(xm_, ym_ / (ref if meas is not None else 1), ":", color="0.4", lw=0.8, label=f"fit model {lab}")
    for (lo, hi) in (windows or {}).values():
        ax.axvspan(lo, hi, color="0.85", alpha=0.4, lw=0)
    fs.label(ax, "energy", "absorption")
    ax.legend()
    data = {**{f"x_{k}": v[0] for k, v in curves.items()}, **{f"y_{k}": v[1] for k, v in curves.items()}}
    if meas is not None:
        data.update(measured_E=meas[0], measured_y=meas[1])
    fs.save(fig, out, data=data)


def cmd_ground(a):
    paths = [p for g in a.results for p in sorted(glob.glob(g))]
    labels = a.labels.split(",") if a.labels else [Path(p).parent.name for p in paths]
    meas = measured_static(a)
    summary, curves, models = {}, {}, {}
    for lab, p in zip(labels, paths):
        r = load_result(p)
        ok = mapping_ok(r, p)
        w0 = r["ref_omega"] if a.use_ref else r["omega_diag"][:, 0]
        grid = np.linspace(w0.min() - 8, w0.max() + 8, 4001)
        lor = ground_state(r, grid, a.lorentz_fwhm, a.use_ref)
        d = {"mapping_ok": ok, "file": p}
        if meas is not None:
            shift0 = a.shift0 if a.shift0 is not None else float(meas[0][np.argmax(meas[1])] - grid[np.argmax(lor)])
            fit, mod = fit_static(grid, lor, meas[0], meas[1], a.fit_range, a.fwhm_range, a.step_range, a.step_width, shift0)
            d["fit"] = fit
            models[lab] = mod
            g = xm.gaussian_broaden(grid, lor, fit["gauss_fwhm_eV"])
            curves[lab] = (grid + fit["shift_eV"], g / g.max())
            print(f"{lab:16s} mapping_ok={ok} shift {fit['shift_eV']:+.3f} eV width {fit['gauss_fwhm_eV']:.3f} eV step "
                  f"{fit['step_eV']:.2f} eV rms {fit['rms']:.4g} R2 {fit['r2']:.3f}" + (f"  AT BOUND {fit['at_bound']}" if fit["at_bound"] else ""))
        else:
            if a.main_peak_ev is None:
                raise SystemExit("give --measured or --main-peak-ev")
            g = xm.gaussian_broaden(grid, lor, 0.35)
            d["shift_eV"] = float(a.main_peak_ev - grid[np.argmax(g)])
            curves[lab] = (grid + d["shift_eV"], g / g.max())
            print(f"{lab:16s} mapping_ok={ok} shift {d['shift_eV']:+.3f} eV (strongest peak -> {a.main_peak_ev} eV)")
        summary[lab] = d
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "ground_summary.json").write_text(json.dumps(summary, indent=1))
    good = {k: v for k, v in summary.items() if v["mapping_ok"]}
    if good:
        best = min(good, key=lambda k: good[k]["fit"]["rms"]) if meas is not None else next(iter(good))
        rec = {"variant": best, "shift_eV": good[best]["fit"]["shift_eV"] if meas is not None else good[best]["shift_eV"],
               "gauss_fwhm_eV": good[best]["fit"]["gauss_fwhm_eV"] if meas is not None else None,
               "criterion": "lowest rms of the constrained fit to the measured static spectrum" if meas is not None
               else "strongest peak aligned to --main-peak-ev (no measured spectrum)"}
        (out / "recommended.json").write_text(json.dumps(rec, indent=1))
        print(f"recommended: {rec}")
    _plot_ground(curves, meas, out / "ground_state", models)


def cmd_ensemble_gs(a):
    paths = [p for g in a.results for p in sorted(glob.glob(g))]
    rs = [load_result(p) for p in paths]
    rs = [r for r, p in zip(rs, paths) if mapping_ok(r, p)]
    if not rs:
        raise SystemExit("no usable results")
    key = (lambda r: r["ref_omega"]) if a.use_ref else (lambda r: r["omega_diag"][:, 0])
    grid = np.linspace(min(key(r).min() for r in rs) - 8, max(key(r).max() for r in rs) + 8, 4001)
    lor = np.mean([ground_state(r, grid, a.lorentz_fwhm, a.use_ref) for r in rs], axis=0)
    meas = measured_static(a)
    fit = None
    if meas is not None:
        shift0 = a.shift0 if a.shift0 is not None else float(meas[0][np.argmax(meas[1])] - grid[np.argmax(lor)])
        fit, _ = fit_static(grid, lor, meas[0], meas[1], a.fit_range, a.fwhm_range, a.step_range, a.step_width, shift0)
    shift = fit["shift_eV"] if fit else (a.shift0 or 0.0)
    width = fit["gauss_fwhm_eV"] if fit else 0.35
    gs = xm.gaussian_broaden(grid, lor, width)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    np.savez(out / "ensemble_gs.npz", energy_eV=grid + shift, energy_calc_eV=grid, absorption=gs, n=len(rs), shift_eV=shift,
             gauss_fwhm_eV=width, lorentz_fwhm_eV=a.lorentz_fwhm)
    (out / "ensemble_gs.json").write_text(json.dumps({"n": len(rs), "fit": fit, "shift_eV": shift, "gauss_fwhm_eV": width}, indent=1))
    print(f"{len(rs)} geometries -> {out / 'ensemble_gs.npz'}; shift {shift:+.3f} eV, width {width:.3f} eV")
    _plot_ground({f"ensemble ({len(rs)})": (grid + shift, gs / gs.max())}, meas, out / "ensemble_gs")


# ============================================================================ trajectory maps
def snapshot_lines_population(r, st, mu_pump, geometry, fwhm_g, fwhm_l, grid_calc, d_override=None):
    """Population mode: sum_c |c_c|^2 x lines of MCH component c (weighted by photoselection) broadened (Voigt)."""
    P = np.abs(np.asarray(st["c_mch"] if d_override is None else d_override)) ** 2
    y = np.zeros_like(grid_calc)
    for c in np.where(P > 1e-6)[0]:
        f = r["f_mch"][:, c]
        if mu_pump is not None and geometry != "iso":
            f = f * xm.kappa(r["t_mch"][:, :, c], mu_pump, geometry)
        y += P[c] * xm.broaden_sticks(grid_calc, r["omega_mch"][:, c], f, fwhm_g, fwhm_l)
    return y


def parse_windows(items):
    out = {}
    for it in items or []:
        name, rng = it.split("=")
        lo, hi = rng.split(":")
        out[name] = (float(lo), float(hi))
    return out


def traj_maps(paths, a):
    lo, hi, n = a.grid
    grid_exp = np.linspace(lo, hi, int(n))
    grid_calc = grid_exp - a.shift
    gam = 0.5 * a.lorentz_fwhm
    rs, dropped = [], []
    for p in paths:
        r = load_result(p)
        (rs if mapping_ok(r, p) else dropped).append((p, r))
    if not rs:
        raise SystemExit("no snapshot passed the mapping gate")
    rs.sort(key=lambda pr: float(pr[1]["time_fs"]))
    if a.contiguous:
        t = np.array([float(r["time_fs"]) for _, r in rs])
        gaps = np.where(np.diff(t) > a.contiguous + 1e-9)[0]
        if len(gaps):
            rs = rs[:gaps[0] + 1]
    p0, r0 = rs[0]
    if float(r0["time_fs"]) > 1e-9:
        print(f"WARNING: no result at t = 0: the bleach uses the S0 spectrum at t = {float(r0['time_fs']):.2f} fs")
    eps = None
    if a.eps:
        eps = np.array([float(x) for x in a.eps.split(",")])
    elif a.eps_json:
        f, key = a.eps_json.split(":")
        eps = np.array(json.loads(Path(f).read_text())[key], float)
    maps = {}
    times = np.array([float(r["time_fs"]) for _, r in rs])
    if a.mode == "coherent":
        probes = ["iso"] + (["par"] if eps is not None else [])
        d0 = np.zeros(r0["omega_diag"].shape[1], complex)
        d0[0] = 1.0
        for pr in probes:
            kw = dict(probe=pr, eps=eps)
            gs = xm.absorption_probe(grid_calc, r0["omega_diag"], r0["t_diag"], d0, gam, **kw)[0]
            gs = xm.gaussian_broaden(grid_calc, gs, a.gauss)
            full, pop = [], []
            for _, r in rs:
                fu, po = xm.absorption_probe(grid_calc, r["omega_diag"], r["t_diag"], r["d"], gam, **kw)
                full.append(xm.gaussian_broaden(grid_calc, fu, a.gauss) - gs)
                pop.append(xm.gaussian_broaden(grid_calc, po, a.gauss) - gs)
            maps[f"full_{pr}"] = a.fexc * np.array(full)
            maps[f"pop_{pr}"] = a.fexc * np.array(pop)
            maps[f"coh_{pr}"] = maps[f"full_{pr}"] - maps[f"pop_{pr}"]
    else:
        sts = [dict(np.load(Path(p).parent.parent / "state.npz", allow_pickle=True)) for p, _ in rs]
        k0 = a.start_state if a.start_state is not None else int(np.argmax(np.abs(sts[0]["c_mch"]) ** 2))
        mu = np.real(sts[0]["DM"][:, 0, k0]) if a.pump_geometry != "iso" else None
        e0 = np.zeros(len(sts[0]["c_mch"]))
        e0[0] = 1.0
        # the bleach: S0 lines at the own start geometry, weighted by the same photoselection as the excited lines
        gs = snapshot_lines_population(r0, sts[0], mu, a.pump_geometry, a.gauss, a.lorentz_fwhm, grid_calc, d_override=e0)
        y = [snapshot_lines_population(r, s, mu, a.pump_geometry, a.gauss, a.lorentz_fwhm, grid_calc) - gs for (_, r), s in zip(rs, sts)]
        maps[f"pop_{a.pump_geometry}"] = a.fexc * np.array(y)
    win = parse_windows(a.windows)
    traces = {f"{k}__{w}": m[:, (grid_exp >= lo_) & (grid_exp <= hi_)].mean(axis=1) for k, m in maps.items()
              for w, (lo_, hi_) in win.items()}
    if a.gs_ref:
        g = np.load(a.gs_ref)
        ref = np.interp(grid_exp, g["energy_eV"], g["absorption"])
        if "full_iso" in maps:
            maps["full_iso_ensref"] = maps["full_iso"] + a.fexc * (gs_iso_exp(rs[0][1], grid_calc, gam, a.gauss) - ref)
    return dict(time_fs=times, energy_eV=grid_exp, shift_eV=a.shift, gauss_fwhm_eV=a.gauss, lorentz_fwhm_eV=a.lorentz_fwhm,
                mode=a.mode, fexc=a.fexc, dropped=np.array([p for p, _ in dropped]),
                windows=json.dumps(win), **{f"dA_{k}": v for k, v in maps.items()}, **{f"trace_{k}": v for k, v in traces.items()})


def gs_iso_exp(r0, grid_calc, gam, gauss):
    d0 = np.zeros(r0["omega_diag"].shape[1], complex)
    d0[0] = 1.0
    return xm.gaussian_broaden(grid_calc, xm.absorption_probe(grid_calc, r0["omega_diag"], r0["t_diag"], d0, gam)[0], gauss)


def ls_factor(tc, yc, tm, ym, sem=None):
    """Least-squares factor k minimising |ym - k yc| where both exist (no extrapolation of the measurement)."""
    yi = np.interp(tm, tc, yc, left=np.nan, right=np.nan)
    ok = np.isfinite(yi) & np.isfinite(ym)
    w = 1.0 / np.maximum(sem[ok], 1e-12) ** 2 if sem is not None else np.ones(ok.sum())
    den = float(np.sum(w * yi[ok] ** 2))
    return float(np.sum(w * yi[ok] * ym[ok]) / den) if den > 0 else np.nan


def plot_traj(x, out, measured_traces=None):
    import figstyle as fs
    keys = [k[3:] for k in x if k.startswith("dA_") and not k.endswith("ensref")]
    main = next((k for k in ("full_par", "full_iso", "pop_parallel", "pop_iso") if k in keys), keys[0])
    parts = [main] + [k for k in (main.replace("full", "pop"), main.replace("full", "coh")) if k in keys and k != main]
    t, E = x["time_fs"], x["energy_eV"]
    fig, axs = fs.figure("double", aspect=0.32, ncols=len(parts) + 1)
    lo, hi = fs.symmetric_limits(x[f"dA_{main}"])
    win = json.loads(str(x["windows"]))
    for ax, k in zip(axs, parts):
        im = ax.pcolormesh(E, t, x[f"dA_{k}"], cmap=fs.DIVERGING, vmin=lo, vmax=hi, shading="auto")
        ax.set_title(k.replace("_", " "))
        for (a_, b_) in win.values():
            ax.axvline(a_, color="k", lw=0.4, ls="--")
            ax.axvline(b_, color="k", lw=0.4, ls="--")
        fs.label(ax, "energy", "delay")
    fig.colorbar(im, ax=axs[len(parts) - 1], fraction=0.05, label="computed " + fs.LABELS["dA"])
    ax = axs[-1]
    meas = None
    if measured_traces:
        names, m = read_csv_columns(measured_traces)
        meas = {n: (m[:, 0], m[:, i]) for i, n in enumerate(names) if i > 0}
    data = {"t": t}
    for i, w in enumerate(win):
        yc = x[f"trace_{main}__{w}"]
        col = fs.CAT[i % len(fs.CAT)]
        k = 1.0
        if meas and w in meas:
            k = ls_factor(t, yc, *meas[w])
            ax.plot(meas[w][0], meas[w][1], color=col, lw=0.8, ls="--", label=f"{w} measured")
        if not np.isfinite(k) or k <= 0:        # a factor never flips a sign
            k = 1.0
        ax.plot(t, k * yc, color=col, label=f"{w} computed x {k:.3g}")
        data[f"trace_{w}"] = yc
    ax.axhline(0, color="0.6", lw=0.5)
    fs.label(ax, "delay", "window " + fs.LABELS["dA"])
    ax.legend()
    fs.save(fig, out, data={**data, "E": E, f"dA_{main}": x[f"dA_{main}"]})


def cmd_traj(a):
    paths = sorted(glob.glob(a.snaps))
    if not paths:
        raise SystemExit(f"no results match {a.snaps}")
    x = traj_maps(paths, a)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez(out, **x)
    print(f"{len(x['time_fs'])} delays ({x['time_fs'].min():.1f}-{x['time_fs'].max():.1f} fs) -> {out}; dropped "
          f"{len(x['dropped'])} (mapping_ok False): {[Path(p).parent.parent.name for p in x['dropped']]}")
    if not a.no_plot:
        plot_traj(x, out.with_suffix(""), a.measured_traces)


def cmd_plot(a):
    x = dict(np.load(a.npz, allow_pickle=True))
    plot_traj(x, Path(a.npz).with_suffix(""), a.measured_traces)
    print(f"redrawn {Path(a.npz).with_suffix('.png')}")


def parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("ground", "ensemble-gs"):
        p = sub.add_parser(name)
        p.add_argument("--results", nargs="+", required=True)
        p.add_argument("--labels")
        p.add_argument("--measured")
        p.add_argument("--pre-edge", type=float, nargs=2)
        p.add_argument("--fit-range", type=float, nargs=2, default=[-1e9, 1e9])
        p.add_argument("--fwhm-range", type=float, nargs=2, default=[0.2, 1.0])
        p.add_argument("--step-range", type=float, nargs=2, default=[-1e9, 1e9])
        p.add_argument("--step-width", type=float, default=0.4)
        p.add_argument("--lorentz-fwhm", type=float, default=0.1)
        p.add_argument("--shift0", type=float)
        p.add_argument("--main-peak-ev", type=float)
        p.add_argument("--use-ref", action="store_true", help="the S0 lines straight from stage B (ref_*)")
        p.add_argument("--out", required=True)
    p = sub.add_parser("traj")
    p.add_argument("--snaps", required=True, help="glob of result.npz files of one trajectory and variant")
    p.add_argument("--shift", type=float, required=True)
    p.add_argument("--gauss", type=float, default=0.35)
    p.add_argument("--lorentz-fwhm", type=float, default=0.1)
    p.add_argument("--grid", type=float, nargs=3, required=True)
    p.add_argument("--mode", choices=["coherent", "population"], default="coherent")
    p.add_argument("--eps")
    p.add_argument("--eps-json")
    p.add_argument("--pump-geometry", choices=["parallel", "perpendicular", "iso"], default="parallel")
    p.add_argument("--start-state", type=int)
    p.add_argument("--windows", nargs="*", default=[])
    p.add_argument("--gs-ref")
    p.add_argument("--contiguous", type=float, help="interim maps: stop at the first gap longer than this (fs)")
    p.add_argument("--fexc", type=float, default=1.0)
    p.add_argument("--measured-traces")
    p.add_argument("--no-plot", action="store_true")
    p.add_argument("--out", required=True)
    p = sub.add_parser("plot")
    p.add_argument("--npz", required=True)
    p.add_argument("--measured-traces")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    {"ground": cmd_ground, "ensemble-gs": cmd_ensemble_gs, "traj": cmd_traj, "plot": cmd_plot}[a.cmd](a)
    return 0


# ============================================================================ selftest
def _write_snap(root, k, time_fs, d, ok=True, om=(290.0, 291.0), seed=0):
    rng = np.random.default_rng(seed)
    t = np.zeros((3, 2, 2), complex)
    t[:, 0, 0], t[:, 1, 1], t[:, 0, 1] = [0.1, 0, 0], [0, 0.05, 0], [0.08, 0, 0]   # final 0 reachable from both states
    omega = np.array([[om[0], om[0] - 2.0], [om[1], om[1] - 2.0]])
    snap = Path(root) / f"step_{k:06d}"
    (snap / "V").mkdir(parents=True, exist_ok=True)
    c = np.asarray(d, complex)
    np.savez(snap / "V" / "result.npz", time_fs=time_fs, mapping_ok=ok, t_diag=t, omega_diag=omega, d=c, t_mch=t,
             omega_mch=omega, f_mch=xm.fosc_ev(omega, t))
    np.savez(snap / "state.npz", c_mch=c, DM=np.tile(np.eye(2), (3, 1, 1)).astype(complex) + 0 * rng.normal())
    return t, omega


def selftest() -> int:
    import tempfile
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        t, om = _write_snap(td, 0, 0.0, [1, 0])
        _write_snap(td, 1, 1.0, [0, 1])
        _write_snap(td, 2, 2.0, np.array([1, 1]) / np.sqrt(2))
        _write_snap(td, 3, 3.0, [0, 1], ok=False)
        argv = ["traj", "--snaps", str(td / "step_*/V/result.npz"), "--shift", "0", "--gauss", "0", "--grid", "286", "294", "1601",
                "--lorentz-fwhm", "0.2", "--windows", "a=289.5:290.5", "b=287:288.5", "--out", str(td / "xas.npz"), "--no-plot"]
        main(argv)
        x = np.load(td / "xas.npz", allow_pickle=True)
        E = x["energy_eV"]
        gam = 0.1

        def lor(k):                                      # analytic: A(w) = w sum_f |t_fk|^2 gam / ((w - w_fk)^2 + gam^2) / 3
            return sum(E * np.sum(np.abs(t[:, f, k]) ** 2) / 3 * gam / ((E - om[f, k]) ** 2 + gam ** 2) for f in range(2))
        check(np.allclose(x["dA_full_iso"][1], lor(1) - lor(0), atol=1e-10), "Delta-A of the excited snapshot = analytic Lorentzians")
        check(np.allclose(x["dA_full_iso"][:2], x["dA_pop_iso"][:2]), "population = full without coherences")
        check(np.abs(x["dA_coh_iso"][2]).max() > 1e-3, "coherence part present for a superposition")
        check(len(x["time_fs"]) == 3 and len(x["dropped"]) == 1, "snapshot with mapping_ok False dropped and listed")
        tr = x["trace_full_iso__a"]
        check(abs(tr[1] - (lor(1) - lor(0))[(E >= 289.5) & (E <= 290.5)].mean()) < 1e-12, "window trace = ROI mean of the map")
        # population mode with photoselection
        main(["traj", "--snaps", str(td / "step_*/V/result.npz"), "--shift", "0", "--gauss", "0.2", "--grid", "286", "294",
              "1601", "--mode", "population", "--pump-geometry", "parallel", "--windows", "a=289.5:290.5",
              "--out", str(td / "pop.npz"), "--no-plot"])
        y = np.load(td / "pop.npz", allow_pickle=True)
        check("dA_pop_parallel" in y.files and y["dA_pop_parallel"].shape == (3, 1601), "population mode with photoselection")
        # static fit: planted shift 3.1 eV, Gaussian 0.45 eV, step at 296 eV
        grid = np.linspace(282, 300, 4001)
        r = {"omega_diag": np.array([[290.0], [291.5], [293.0]]), "t_diag": np.array([[[0.1], [0.06], [0.03]], [[0], [0], [0]], [[0], [0], [0]]], complex)}
        lorz = ground_state(r, grid, 0.1)
        g = xm.gaussian_broaden(grid, lorz, 0.45)
        e = np.linspace(285, 302, 400)
        od = 0.8 * np.interp(e, grid + 3.1, g / g.max()) + 0.2 * (0.5 + np.arctan((e - 298.0) / 0.4) / np.pi) + 0.05
        fit, _ = fit_static(grid, lorz, e, od, (286, 301), (0.2, 1.0), (296.5, 300.0), 0.4, 3.0)
        check(abs(fit["shift_eV"] - 3.1) < 0.02 and abs(fit["gauss_fwhm_eV"] - 0.45) < 0.02 and fit["r2"] > 0.999,
              f"static fit recovers shift {fit['shift_eV']:.3f} (3.1) and width {fit['gauss_fwhm_eV']:.3f} (0.45)")
        # figure (measured traces drawn)
        (td / "m.csv").write_text("t,a,b\n" + "\n".join(f"{tt},{0.5 * tt},{-0.1 * tt}" for tt in np.arange(0, 3.1, 0.5)) + "\n")
        main(["plot", "--npz", str(td / "xas.npz"), "--measured-traces", str(td / "m.csv")])
        check((td / "xas.png").exists() and (td / "xas_data.npz").exists(), "figure + data file written")
        check(ls_factor(np.array([0, 1, 2.0]), np.array([0, 1, 2.0]), np.array([0, 1, 2, 3.0]), np.array([0, 2, 4, 99.0])) == 2.0,
              "least-squares factor only where both traces exist")
    print("assemble_xas selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    sys.exit(main())
