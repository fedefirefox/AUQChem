#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Onset delays and rise times of window traces with ONE explicit model convolved with the instrument response,
applied identically to measured and computed traces.

Theory in two lines: rise  A [1 - exp(-x/tau)] theta(x) (x) IRF and rise-fall  A [exp(-x/tau_f) - exp(-x/k)] theta(x)
(x) IRF (x = t - t0, 1/k = 1/tau_r + 1/tau_f, Gaussian IRF, closed forms with erfcx for stability); t0 and the
10/50/90 % edges are read from the FITTED curve (a rise-fall fit has interchangeable time constants). Computed traces
start at the impulsive pump (t = 0): zeros are prepended and they are convolved with the same IRF before fitting.

Usage
  onsets.py fit --csv traces.csv --models w1=rise,w2=rise_fall,w3=-rise [--sem-suffix _sem] \
                --irf-fwhm 5 --window -5 75 [--computed] [--json out.json] [--plot out]
      CSV: header t,<window>,...[,<window>_sem]; '-rise' fits -y (a bleach) and reports the physical sign
      --computed: prepend zeros before the first delay and convolve with the IRF (computed traces)
  onsets.py compare --measured m.csv --computed c.csv --models ... --irf-fwhm 5 --window-meas a b --window-calc a b
      [--ref w2] [--bootstrap-npz ens.npz --nboot 500]
      the same procedure on both; delays d_t0 = t0(w) - t0(ref) and d_t50; with an ensemble npz (t, Y[ntraj, nt] per
      window, weights) a bootstrap over trajectories gives a 68 % interval
  onsets.py selftest
Outputs: JSON (t0 +- err, t10/t50/t90, rise 10-90, parameters, validity) and an optional figure (figstyle: measured
drawn with its physical sign, fitted curves, onsets).
Pitfalls (validated): the measured fit SEM underestimates the onset error (bootstrap the sweeps or trajectories);
a computed t0 before the pump is an artefact; a window whose ESA and bleach cancel has no onset (flagged invalid);
fit only where the data exist (no extrapolated measurement); never shift the theory in time.
Tested 23 Nov 2026: selftest (synthetic rise and rise-fall traces with noise: t0 recovered within 0.5 fs, rise time
within 1 fs; computed-trace path with prepended zeros and IRF; invalid-sign detection; bootstrap interval covers
the planted delay).
Provenance: generalised from a project's onsets.py (models, edges, IRF handling, bootstrap); the experiment-specific
windows, time-axis shift and slide values are arguments now.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

import numpy as np
from scipy.optimize import curve_fit
from scipy.special import erf, erfc, erfcx

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def g_exp(t, t0, tau, s):
    """theta(t - t0) exp(-(t - t0)/tau) convolved with a normalised Gaussian of width s (numerically stable)."""
    x = np.asarray(t, float) - t0
    z = (s / tau - x / s) / np.sqrt(2)
    out = np.empty_like(x)
    pos = z > 0
    out[pos] = 0.5 * np.exp(-x[pos] ** 2 / (2 * s ** 2)) * erfcx(z[pos])
    out[~pos] = 0.5 * np.exp(s ** 2 / (2 * tau ** 2) - x[~pos] / tau) * erfc(z[~pos])
    return out


def step(t, t0, s):
    return 0.5 * (1 + erf((np.asarray(t, float) - t0) / (np.sqrt(2) * s)))


def rise(t, A, t0, tau, s):
    return A * (step(t, t0, s) - g_exp(t, t0, tau, s))


def rise_fall(t, A, t0, tr, tf, s):
    k = 1.0 / (1.0 / tr + 1.0 / tf)
    return A * (g_exp(t, t0, tf, s) - g_exp(t, t0, k, s))


MODELS = {"rise": rise, "rise_fall": rise_fall}


def edges(f, p, win):
    tt = np.linspace(win[0] - 5, win[1] + 5, 9001)
    yy = f(tt, *p)
    i = int(np.argmax(yy))
    mx = yy[i]
    q = (lambda fr: float(np.interp(fr * mx, yy[:i + 1], tt[:i + 1]))) if mx > 0 else (lambda fr: float("nan"))
    return q(0.1), q(0.5), q(0.9)


def fit_trace(t, y, e=None, model="rise", win=(-5.0, 75.0), s_irf=5.0 / 2.3548) -> dict:
    """Fit one trace (pass -y for a bleach). t0 start values and bounds are relative to the window."""
    w0, w1 = win
    t, y = np.asarray(t, float), np.asarray(y, float)
    sel = (t >= w0) & (t <= w1) & np.isfinite(y)
    t, y = t[sel], y[sel]
    if e is not None:
        e = np.asarray(e, float)[sel]
        good = e > 0
        e = np.where(good, e, np.median(e[good]) if good.any() else 1.0)
    big = max(np.abs(y).max(), 1e-12)
    f0 = MODELS[model]
    fn = lambda tt, *p: f0(tt, *p, s_irf)                     # noqa: E731
    if model == "rise_fall":
        p0, lo, hi = [2 * big, w0 + 5, 10.0, 80.0], [0, w0 - 5, 0.3, 5], [100 * big, w1 - 35, 400, 5000]
    else:
        p0, lo, hi = [big, w0 + 13, 18.0], [0, w0 - 5, 0.3], [100 * big, w1 + 5, 400]
    p, cov = curve_fit(fn, t, y, p0=p0, bounds=(lo, hi), sigma=e, absolute_sigma=e is not None, maxfev=40000)
    err = np.sqrt(np.clip(np.diag(cov), 0, None))
    t10, t50, t90 = edges(fn, p, win)
    return {"t0": float(p[1]), "t0_err": float(err[1]), "t10": t10, "t50": t50, "t90": t90, "rise_10_90": t90 - t10,
            "params": [float(x) for x in p], "model": model, "irf_sigma_fs": s_irf}


def irf_convolve(t, y, s_irf):
    """Convolve a trace on a regular grid with the normalised Gaussian IRF (edge-padded)."""
    t = np.asarray(t, float)
    dt = float(np.median(np.diff(t)))
    k = np.arange(-int(4 * s_irf / dt) - 1, int(4 * s_irf / dt) + 2) * dt
    g = np.exp(-0.5 * (k / s_irf) ** 2)
    g /= g.sum()
    yp = np.pad(np.asarray(y, float), (len(k) // 2, len(k) // 2), mode="edge")
    return np.convolve(yp, g, mode="valid")[: len(y)]


def with_prepump(t, y, t_start):
    """Computed traces start at t = 0 (impulsive pump): prepend zeros down to t_start."""
    t = np.asarray(t, float)
    dt = float(np.median(np.diff(t)))
    pre = np.arange(t[0] - dt, t_start - 1e-9, -dt)[::-1]
    return np.r_[pre, t], np.r_[np.zeros(len(pre)), np.asarray(y, float)]


def fit_computed(t, y, model, win, s_irf, sign=1.0) -> dict:
    """Computed trace: cut at the last finite value, interpolate gaps, prepend zeros, convolve with the IRF, fit."""
    t, y = np.asarray(t, float), np.asarray(y, float)
    ok = np.isfinite(y)
    if not ok.any():
        return {"valid": False, "error": "no data"}
    last = np.flatnonzero(ok)[-1] + 1
    t, y = t[:last], y[:last]
    y = np.interp(t, t[np.isfinite(y)], y[np.isfinite(y)])
    te, ye = with_prepump(t, y, win[0] - 5.0)
    yc = irf_convolve(te, ye, s_irf) * sign
    try:
        r = fit_trace(te, yc, None, model, win, s_irf)
    except Exception as exc:                                  # noqa: BLE001
        return {"valid": False, "error": repr(exc)[:120]}
    pos, neg = float(np.clip(yc, 0, None).max()), float(np.clip(-yc, 0, None).max())
    r["valid"] = bool(pos > 0 and pos >= 2.0 * neg)
    if not r["valid"]:
        r["note"] = "no rising signal of the expected sign (ESA and bleach cancel in this window)"
    return r


def parse_models(s):
    out = {}
    for it in s.split(","):
        w, m = it.split("=")
        sign = -1.0 if m.startswith("-") else 1.0
        out[w] = (m.lstrip("-"), sign)
    return out


def read_traces(path, sem_suffix="_sem"):
    with open(path) as fh:
        rows = [r for r in csv.reader(fh) if r and not r[0].startswith("#")]
    head = [x.strip() for x in rows[0]]
    a = np.array([[float(x) if x.strip() else np.nan for x in r] for r in rows[1:]])
    t = a[:, 0]
    cols = {h: a[:, i] for i, h in enumerate(head)}
    return t, {h: (cols[h], cols.get(h + sem_suffix)) for h in head[1:] if not h.endswith(sem_suffix)}


def run_fits(t, traces, models, win, s_irf, computed=False):
    out = {}
    for w, (model, sign) in models.items():
        y, e = traces[w]
        if computed:
            out[w] = fit_computed(t, y, model, win, s_irf, sign)
        else:
            try:
                out[w] = fit_trace(t, sign * y, e, model, win, s_irf)
                out[w]["valid"] = True
            except Exception as exc:                          # noqa: BLE001
                out[w] = {"valid": False, "error": repr(exc)[:120]}
        out[w]["sign"] = sign
    return out


def delays(res, ref):
    out = {}
    for w, r in res.items():
        if w != ref and r.get("valid") and res.get(ref, {}).get("valid"):
            out[w] = {"d_t0": r["t0"] - res[ref]["t0"], "d_t50": r["t50"] - res[ref]["t50"],
                      "d_t0_err": float(np.hypot(r.get("t0_err", 0), res[ref].get("t0_err", 0)))}
    return out


def plot(t, traces, res, win, s_irf, out, title="", computed=False):
    import figstyle as fs
    fig, ax = fs.figure("single")
    tt = np.linspace(win[0], win[1], 1601)
    for i, (w, (y, _)) in enumerate(traces.items()):
        r = res.get(w, {})
        if "params" not in r:
            continue
        col = fs.CAT[i % len(fs.CAT)]
        f = MODELS[r["model"]]
        yf = f(tt, *r["params"], s_irf)
        norm = max(yf.max(), 1e-12)
        tx, yx = (t, y)
        if computed:
            tx, yx = with_prepump(t, np.nan_to_num(y), win[0] - 5.0)
            yx = irf_convolve(tx, yx, s_irf)
        ax.plot(tx, yx / norm, ".", ms=2, color=col, alpha=0.6)
        ax.plot(tt, r["sign"] * yf / norm, "-", color=col, label=f"{w}: t0 {r['t0']:.1f}, rise {r['rise_10_90']:.0f} fs")
        ax.axvline(r["t0"], color=col, lw=0.6, ls="--")
    ax.axhline(0, color="0.7", lw=0.5)
    ax.set_xlim(*win)
    fs.label(ax, "delay", "normalised trace (fitted extremum = +-1)")
    ax.set_title(title)
    ax.legend()
    fs.save(fig, out, data={"t": t, **{f"y_{w}": v[0] for w, v in traces.items()}})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fit")
    p.add_argument("--csv", required=True)
    p.add_argument("--models", required=True)
    p.add_argument("--sem-suffix", default="_sem")
    p.add_argument("--irf-fwhm", type=float, required=True, help="IRF FWHM in intensity (fs)")
    p.add_argument("--window", type=float, nargs=2, default=[-5.0, 75.0])
    p.add_argument("--computed", action="store_true")
    p.add_argument("--ref")
    p.add_argument("--json")
    p.add_argument("--plot")
    p = sub.add_parser("compare")
    p.add_argument("--measured", required=True)
    p.add_argument("--computed", required=True)
    p.add_argument("--models", required=True)
    p.add_argument("--irf-fwhm", type=float, required=True)
    p.add_argument("--window-meas", type=float, nargs=2, required=True)
    p.add_argument("--window-calc", type=float, nargs=2, required=True)
    p.add_argument("--ref", required=True)
    p.add_argument("--bootstrap-npz")
    p.add_argument("--nboot", type=int, default=500)
    p.add_argument("--json")
    a = ap.parse_args(argv)
    s = a.irf_fwhm / 2.3548
    models = parse_models(a.models)
    if a.cmd == "fit":
        t, tr = read_traces(a.csv, a.sem_suffix)
        res = run_fits(t, tr, models, a.window, s, a.computed)
        rep = {"fits": res, "delays": delays(res, a.ref) if a.ref else {}}
        print(json.dumps(rep, indent=1, default=float))
        if a.json:
            open(a.json, "w").write(json.dumps(rep, indent=1, default=float))
        if a.plot:
            plot(t, tr, res, a.window, s, a.plot, computed=a.computed)
        return 0
    tm, trm = read_traces(a.measured)
    tc, trc = read_traces(a.computed)
    meas = run_fits(tm, trm, models, a.window_meas, s)
    comp = run_fits(tc, trc, models, a.window_calc, s, computed=True)
    rep = {"measured": meas, "computed": comp, "delays_measured": delays(meas, a.ref), "delays_computed": delays(comp, a.ref)}
    if a.bootstrap_npz:
        rep["bootstrap"] = bootstrap(a.bootstrap_npz, models, a.window_calc, s, a.ref, a.nboot)
    print(json.dumps({k: v for k, v in rep.items() if k.startswith("delays") or k == "bootstrap"}, indent=1, default=float))
    if a.json:
        open(a.json, "w").write(json.dumps(rep, indent=1, default=float))
    return 0


def bootstrap(npz, models, win, s, ref, nboot=500, seed=1):
    """68 % intervals of d_t0 / d_t50 by resampling trajectories (npz: t, weights, Y_<window> [ntraj, nt])."""
    d = np.load(npz)
    t, w = d["t"], d["weights"]
    rng = np.random.default_rng(seed)
    n = len(w)
    vals = {k: [] for k in models if k != ref}
    for _ in range(nboot):
        i = rng.choice(n, n, replace=True)
        ww = w[i] / w[i].sum()
        tr = {k: (np.nansum(d[f"Y_{k}"][i] * ww[:, None], axis=0), None) for k in models}
        r = run_fits(t, tr, models, win, s, computed=True)
        for k, v in delays(r, ref).items():
            vals[k].append((v["d_t0"], v["d_t50"]))
    out = {}
    for k, v in vals.items():
        if v:
            b = np.array(v)
            out[k] = {"d_t0_ci68": [float(x) for x in np.percentile(b[:, 0], [16, 84])],
                      "d_t50_ci68": [float(x) for x in np.percentile(b[:, 1], [16, 84])], "n": len(v)}
    return out


def selftest() -> int:
    import tempfile
    from pathlib import Path
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    rng = np.random.default_rng(4)
    s = 5.0 / 2.3548
    t = np.arange(-10, 80, 1.0)
    y1 = rise(t, 1.0, 12.0, 20.0, s) + rng.normal(scale=0.01, size=len(t))
    r1 = fit_trace(t, y1, np.full(len(t), 0.01), "rise", (-5, 75), s)
    check(abs(r1["t0"] - 12.0) < 0.5 and abs(r1["params"][2] - 20.0) < 1.5, f"rise: t0 {r1['t0']:.2f} (12), tau {r1['params'][2]:.1f} (20)")
    y2 = rise_fall(t, 2.0, 3.0, 10.0, 60.0, s) + rng.normal(scale=0.01, size=len(t))
    r2 = fit_trace(t, y2, None, "rise_fall", (-5, 75), s)
    check(abs(r2["t0"] - 3.0) < 0.5, f"rise-fall: t0 {r2['t0']:.2f} (3)")
    exact = edges(lambda tt, *p: rise_fall(tt, *p, s), [2.0, 3.0, 10.0, 60.0], (-5, 75))
    check(abs(r2["rise_10_90"] - (exact[2] - exact[0])) < 1.0, f"rise time read from the fitted curve {r2['rise_10_90']:.1f} fs")
    # computed trace: starts at 0, no IRF yet; underlying onset at 8 fs
    tc = np.arange(0, 70, 0.5)
    yc = np.where(tc > 8, 1 - np.exp(-(tc - 8) / 15.0), 0.0)
    rc = fit_computed(tc, yc, "rise", (-5, 75), s)
    check(rc["valid"] and abs(rc["t0"] - 8.0) < 0.5, f"computed trace (zeros + IRF): t0 {rc['t0']:.2f} (8)")
    rb = fit_computed(tc, -yc, "rise", (-5, 75), s)
    check(not rb["valid"], "wrong-sign computed trace flagged invalid")
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        ntraj = 30
        Y_ref = np.array([np.where(tc > 2 + rng.normal(0, 1), 1 - np.exp(-(tc - 2) / 12.0), 0) for _ in range(ntraj)])
        Y_b = np.array([np.where(tc > 12 + rng.normal(0, 1), 1 - np.exp(-(tc - 12) / 12.0), 0) for _ in range(ntraj)])
        np.savez(td / "ens.npz", t=tc, weights=np.ones(ntraj), Y_ref=Y_ref, Y_b=Y_b)
        bs = bootstrap(td / "ens.npz", {"ref": ("rise", 1.0), "b": ("rise", 1.0)}, (-5, 75), s, "ref", nboot=40)
        lo, hi = bs["b"]["d_t0_ci68"]
        check(lo - 1.0 < 10.0 < hi + 1.0 and hi - lo < 3.0, f"bootstrap 68 % interval of the delay [{lo:.2f}, {hi:.2f}] around 10 fs")
        with open(td / "m.csv", "w") as fh:
            fh.write("t,w1,w1_sem,w3\n")
            for k in range(len(t)):
                fh.write(f"{t[k]},{y1[k]},0.01,{-y1[k]}\n")
        main(["fit", "--csv", str(td / "m.csv"), "--models", "w1=rise,w3=-rise", "--irf-fwhm", "5",
              "--json", str(td / "o.json"), "--plot", str(td / "o")])
        o = json.load(open(td / "o.json"))
        check(abs(o["fits"]["w3"]["t0"] - o["fits"]["w1"]["t0"]) < 1e-6 and o["fits"]["w3"]["sign"] == -1.0,
              "bleach fitted on -y with the same result, physical sign kept")
        check((td / "o.png").exists(), "figure written")
    print("onsets selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    sys.exit(main())
