#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Results of the pyrazine example (examples/pyrazine_conical_intersection) from the runs of its PROMPTS.md: the
CSVs, key numbers and plots that compare_results.py checks. numpy (+ matplotlib for the plots); the build gate and
the spectrum come from skills/mctdh/scripts/vc_wavepacket.py of the same AUQChem tree.

  python make_results.py <project-root> [--parts P1,P2,P3] [--no-plots] [--reference]
  python make_results.py selftest                                                  (~2 s)

Inputs, as written by the prompts (npz keys t, P, C, C2 of vc_wavepacket.py / vc_renormalizer.py):
  models/pyr4.json, models/pyr24.json                  vc_wavepacket.py parse-op of pyr4+.op / pyr24+.op (--init 2)
  runs/P1/exact.npz, runs/P1/mctdh.npz                 4 modes, 0-120 fs
  runs/P2/mps_M40.npz, runs/P2/ttns_M20.npz            4 modes, 0-120 fs
  runs/P3/ttns_M32.npz                                 24 modes, 0-150 fs
Outputs in <project-root>/results/: pyr4_populations.csv, pyr4_autocorrelation.csv (P1-P2), pyr24_autocorrelation.csv,
  pyr24_spectrum.csv (P3), the rows of key_numbers.csv (name,value,unit; rows of other parts are kept) and
  fig_pyr4_engines.png / fig_pyr24_tree.png. Runs of other 4-mode parts that exist are plotted too (--parts P2 after
  P1 keeps the MCTDH curve); key numbers are written only for the parts asked for. The run checks (norm, energy
  drift, basis edge, self-consistency) print PASS/FAIL; a FAIL, or a check whose input is missing (no run json),
  makes the exit code 1. |a(t)| to 2 t_final comes from a(2t) = <Psi*(t)|Psi(t)> (C2). The 24-mode
  spectrum: cos^2 filter over 0-300 fs and the E prefactor on the axis of H as written (Heidelberg convention).
--reference writes key_numbers.csv with the tolerance columns of the shipped case (maintainers only).

Tested 15 Dec 2026: selftest PASS (synthetic runs: every file written with a source line, the key numbers equal the
  analytic values, a rerun of one part keeps the other parts' rows, --parts P2 keeps the MCTDH column, a failing
  self-consistency in a run's json makes the run checks fail, a run on another time grid stops with a message,
  compare_results.py passes the run against its own --reference output and fails a shifted copy).
Provenance: written for the AUQChem pyrazine example (added after 1.5.1).
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]                       # AUQChem checkout or installed plugin folder
sys.path.insert(0, str(ROOT / "skills" / "mctdh" / "scripts"))
from vc_wavepacket import VCModel, spectrum                      # noqa: E402

# name, unit, tol_abs, tol_rel, level of theory, figure, part. Tolerances: generous for an independent run (other
# Renormalizer commit, other node), tight enough that a wrong Hamiltonian (e.g. bilinears entered once) fails. The
# *_vs_exact keys are two-sided reproduction checks of the prompts' fixed settings; their upper bounds equal the
# Done-when gates of PROMPTS.md.
KEYS = [
    ("sigma_pyr4", "eV", 1e-5, "", "exact S2-band width of the pyr4+ start state (build gate)", "text", "P1"),
    ("PS2_exact_20fs", "", 1e-4, "", "4 modes, exact HO-DVR 32x32x24x20", "fig_pyr4_engines a", "P1"),
    ("PS2_exact_120fs", "", 1e-4, "", "4 modes, exact HO-DVR 32x32x24x20", "fig_pyr4_engines a", "P1"),
    ("mctdh_vs_exact_max_dPS2", "", 1.5e-4, "", "4 modes, own multi-set MCTDH SPFs (12,12,8,6), 0-120 fs", "fig_pyr4_engines b", "P1"),
    ("mps_vs_exact_max_dPS2", "", 3e-4, "", "4 modes, Renormalizer TDVP-MPS M = 40, 0-120 fs", "fig_pyr4_engines b", "P2"),
    ("ttns_vs_exact_max_dPS2", "", 1.76e-4, "", "4 modes, Renormalizer tree TN (binary) M = 20, 0-120 fs", "fig_pyr4_engines b", "P2"),
    ("sigma_pyr24", "eV", 1e-5, "", "exact S2-band width of the pyr24+ start state (build gate)", "text", "P3"),
    ("PS2_24mode_50fs", "", 0.02, "", "24 modes, Renormalizer tree TN (elroot) M = 32, dt 0.25 fs", "fig_pyr24_tree a", "P3"),
    ("PS2_24mode_150fs", "", 0.03, "", "24 modes, Renormalizer tree TN (elroot) M = 32, dt 0.25 fs", "fig_pyr24_tree a", "P3"),
    ("spec24_mean_eV", "eV", 0.01, "", "24 modes, first moment of the S2 band over 1.3-3.0 eV (convention check: prefactor, axis, sign)", "fig_pyr24_tree c", "P3"),
]
UNITS = {k[0]: k[1] for k in KEYS}
E24 = np.linspace(1.3, 3.0, 1701)
FAILED: list[str] = []                                            # runs whose checks failed
SRC = "computed with AUQChem (mctdh skill: vc_wavepacket.py, vc_renormalizer.py; Renormalizer TDVP-PS)"


def load(proj: Path, part: str, name: str):
    f = proj / "runs" / part / f"{name}.npz"
    if not f.is_file():
        raise SystemExit(f"make_results: missing {f} (run part {part} of PROMPTS.md first)")
    d = np.load(f)
    out = {k: d[k] for k in d.files}
    j = f.with_suffix(".json")
    out["meta"] = json.loads(j.read_text()) if j.is_file() else {}
    return out


def run_checks(name: str, d, edge_max=1e-3, sc_max=None):
    """Print the run checks of the prompts: norm, energy drift, basis edge, a(t)-vs-a(2t) self-consistency."""
    norm = float(np.abs(d["P"].sum(axis=1) - 1).max())
    drift = float(np.abs(d["E"] - d["E"][0]).max()) if "E" in d else float("nan")
    edge = max(d["meta"].get("edge_top2_final", {}).values(), default=float("nan"))
    sc = d["meta"].get("self_consistency_absa_direct_vs_a2t", float("nan"))
    res = {"norm": (norm, norm < 1e-6), "energy drift (eV)": (drift, drift < 1e-6),
           "max edge population (top 2 functions)": (edge, edge < edge_max)}
    if sc_max is not None:
        res["self-consistency |a| direct vs a(2t)"] = (sc, sc < sc_max)
    for k, (v, ok) in res.items():                                   # a missing value (nan) fails too
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {k} = {v:.3g}" + ("  (missing: is the run's json there?)"
                                                                     if v != v else ""))
    good = all(ok for _, ok in res.values())
    FAILED.extend([] if good else [name])
    return good


def at(t, y, t0):
    return float(np.interp(t0, t, y))


def absa_2t(d):
    return 2 * d["t"], np.abs(d["C2"])


def write_csv(path: Path, comment: list[str], cols: dict):
    with open(path, "w") as fh:
        for c in comment:
            fh.write(f"# {c}\n")
        fh.write(",".join(cols) + "\n")
        for row in zip(*cols.values()):
            fh.write(",".join(f"{v:.6g}" for v in row) + "\n")


def header(what: str, part: str, feeds: str):
    return [what, f"{SRC}; Hamiltonian: Raab, Worth, Meyer & Cederbaum, J. Chem. Phys. 110, 936 (1999), Heidelberg "
                  f"operator file.", f"Date: {date.today().isoformat()}. Part: {part}. Feeds {feeds}."]


def part_p1p2(proj: Path, parts: set, res: Path, keys: dict):
    ex = load(proj, "P1", "exact")
    t = ex["t"]
    cols = {"t_fs": t, "P_S2_exact": ex["P"][:, 1]}
    runs, mine = {}, set()
    for k, part, name in (("mctdh", "P1", "mctdh"), ("mps", "P2", "mps_M40"), ("ttns", "P2", "ttns_M20")):
        if part in parts or (proj / "runs" / part / f"{name}.npz").is_file():
            runs[k] = load(proj, part, name)
            if part in parts:
                mine.add(k)
    if "P1" in parts:
        keys["sigma_pyr4"] = VCModel.from_json(str(proj / "models" / "pyr4.json")).moments()["sigma"]
        keys["PS2_exact_20fs"] = at(t, ex["P"][:, 1], 20.0)
        keys["PS2_exact_120fs"] = at(t, ex["P"][:, 1], 120.0)
    for k in ("mps", "ttns"):
        if k in mine:
            run_checks(f"P2 {k}", runs[k], sc_max=2e-3)
    for k, d in runs.items():
        if d["t"].shape != t.shape or not np.allclose(d["t"], t):
            raise SystemExit(f"make_results: the {k} run is not on the time grid of the exact run (0-120 fs, dt 0.5 fs)")
        cols[f"P_S2_{k}"] = d["P"][:, 1]
        if k in mine:
            keys[f"{k}_vs_exact_max_dPS2"] = float(np.abs(d["P"][:, 1] - ex["P"][:, 1]).max())
    write_csv(res / "pyr4_populations.csv", header("Diabatic S2 population of 4-mode pyrazine (pyr4+) after vertical "
                                                   "excitation to S2, exact and approximate engines.", "P1-P2",
                                                   "fig_pyr4_engines a-b"), cols)
    if "P1" in parts:
        t2, a2 = absa_2t(ex)
        write_csv(res / "pyr4_autocorrelation.csv", header("|a(t)| of 4-mode pyrazine to 240 fs from a(2t) = "
                                                           "<Psi*(t)|Psi(t)>.", "P1", "fig_pyr4_engines c"),
                  {"t_fs": t2, "absa_exact": a2, "absa_mctdh": absa_2t(runs["mctdh"])[1]})
    return ex, runs


def part_p3(proj: Path, res: Path, keys: dict):
    d = load(proj, "P3", "ttns_M32")
    run_checks("P3 ttns_M32", d)
    keys["sigma_pyr24"] = VCModel.from_json(str(proj / "models" / "pyr24.json")).moments()["sigma"]
    t, P2 = d["t"], d["P"][:, 1]
    keys["PS2_24mode_50fs"] = at(t, P2, 50.0)
    keys["PS2_24mode_150fs"] = at(t, P2, 150.0)
    t2, a2 = absa_2t(d)
    write_csv(res / "pyr24_autocorrelation.csv", header("|a(t)| of 24-mode pyrazine (pyr24+) to 300 fs from a(2t) "
                                                        "= <Psi*(t)|Psi(t)>.", "P3", "fig_pyr24_tree b"),
              {"t_fs": t2, "absa_ttns": a2})
    s = spectrum(t2, d["C2"], None, E24, t2[-1], "model")
    keys["spec24_mean_eV"] = float(np.trapezoid(E24 * s, E24) / np.trapezoid(s, E24))
    write_csv(res / "pyr24_spectrum.csv", header("S2 absorption band of 24-mode pyrazine: cos^2 filter over 0-300 fs, "
                                                 "E prefactor, energy axis of H as written (incl. the ZPE 2.021 eV), "
                                                 "normalized to max 1.", "P3", "fig_pyr24_tree c"),
              {"E_eV": E24, "sigma": s})
    return d


def write_keys(res: Path, keys: dict, reference: bool):
    f = res / "key_numbers.csv"
    old = {}
    if f.is_file() and not reference:
        with open(f) as fh:
            body = [ln for ln in fh if not ln.startswith("#")]
        old = {r["name"]: r for r in csv.DictReader(body)}
    for k, v in keys.items():
        old[k] = {"name": k, "value": f"{v:.6g}", "unit": UNITS[k]}
    order = [k[0] for k in KEYS if k[0] in old] + [k for k in old if k not in UNITS]
    with open(f, "w") as fh:
        fh.write("# Headline numbers of the pyrazine S2/S1 conical-intersection example (dynamics on the published "
                 "Raab 1999 model Hamiltonian).\n")
        fh.write(f"# {SRC}. Date: {date.today().isoformat()}.\n")
        w = csv.writer(fh, lineterminator="\n")
        if reference:
            fh.write("# Column prompt: the part of PROMPTS.md that produces the number.\n")
            w.writerow(["name", "value", "unit", "tol_abs", "tol_rel", "level_of_theory", "figure", "prompt"])
            for name, unit, ta, tr, lev, fig, part in KEYS:
                if name in old:
                    w.writerow([name, old[name]["value"], unit, f"{ta:g}", tr, lev, fig, part])
        else:
            w.writerow(["name", "value", "unit"])
            for k in order:
                w.writerow([k, old[k]["value"], old[k].get("unit", "")])


def plots(res: Path, ex, runs, d24):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("make_results: matplotlib not available, plots skipped")
        return
    plt.rcParams.update({"font.size": 7, "axes.linewidth": 0.6, "lines.linewidth": 1.0, "legend.frameon": False})
    col = {"exact": "black", "mctdh": "#0072B2", "mps": "#E69F00", "ttns": "#009E73"}
    lab = {"mctdh": "own MCTDH (12,12,8,6)", "mps": "MPS M = 40", "ttns": "tree TN M = 20"}
    if ex is not None:
        fig, ax = plt.subplots(1, 3, figsize=(7.0, 2.2), constrained_layout=True)
        t = ex["t"]
        ax[0].plot(t, ex["P"][:, 1], color="black", lw=1.6, label="exact")
        for k, d in runs.items():
            ax[0].plot(d["t"], d["P"][:, 1], "--", color=col[k], label=lab[k])
            ax[1].semilogy(t, np.abs(d["P"][:, 1] - ex["P"][:, 1]) + 1e-12, color=col[k], label=lab[k])
        ax[0].set(xlabel="t (fs)", ylabel="P(S2)", title="(a) diabatic S2 population", xlim=(0, 120))
        ax[0].legend(fontsize=6)
        ax[1].set(xlabel="t (fs)", ylabel="|P(S2) - exact|", title="(b) deviation from exact", xlim=(0, 120),
                  ylim=(1e-7, 1e-2))
        if runs:
            ax[1].legend(fontsize=6, loc="upper left")
        t2, a2 = absa_2t(ex)
        ax[2].plot(t2, a2, color="black", lw=1.6, label="exact")
        if "mctdh" in runs:
            ax[2].plot(*absa_2t(runs["mctdh"]), "--", color=col["mctdh"], label=lab["mctdh"])
        ax[2].set(xlabel="t (fs)", ylabel="|a(t)|", title="(c) autocorrelation (from a(2t))", xlim=(0, 240))
        ax[2].legend(fontsize=6)
        fig.suptitle("4-mode pyrazine (pyr4+, Raab 1999 model): engines against the exact propagation", fontsize=7)
        fig.savefig(res / "fig_pyr4_engines.png", dpi=250)
        plt.close(fig)
    if d24 is not None:
        fig, ax = plt.subplots(1, 3, figsize=(7.0, 2.2), constrained_layout=True)
        ax[0].plot(d24["t"], d24["P"][:, 1], color=col["ttns"])
        ax[0].set(xlabel="t (fs)", ylabel="P(S2)", title="(a) diabatic S2 population", xlim=(0, 150), ylim=(0, 1))
        t2, a2 = absa_2t(d24)
        ax[1].plot(t2, a2, color=col["ttns"])
        ax[1].set(xlabel="t (fs)", ylabel="|a(t)|", title="(b) autocorrelation (from a(2t))", xlim=(0, 300),
                  ylim=(0, 0.12))
        ax[1].text(12, 0.112, "1 at t = 0 (off scale)", fontsize=6, va="top")
        s = spectrum(t2, d24["C2"], None, E24, t2[-1], "model")
        ax[2].plot(E24, s, color=col["ttns"])
        ax[2].set(xlabel="E (eV, H as written incl. ZPE)", ylabel="sigma (norm.)", title="(c) S2 band (cos², E prefactor)",
                  xlim=(1.3, 3.0))
        fig.suptitle("24-mode pyrazine (pyr24+, Raab 1999 model): Renormalizer tree tensor network, M = 32",
                     fontsize=7)
        fig.savefig(res / "fig_pyr24_tree.png", dpi=250)
        plt.close(fig)


def make(proj: Path, parts: set, do_plots=True, reference=False):
    res = proj / "results"
    res.mkdir(parents=True, exist_ok=True)
    keys, ex, runs, d24 = {}, None, {}, None
    FAILED.clear()
    if parts & {"P1", "P2"}:
        ex, runs = part_p1p2(proj, parts, res, keys)
    if "P3" in parts:
        d24 = part_p3(proj, res, keys)
    write_keys(res, keys, reference)
    if do_plots:
        plots(res, ex, runs, d24)
    for k, v in keys.items():
        print(f"{k} = {v:.6g} {UNITS[k]}")
    print(f"run checks: {'PASS' if not FAILED else 'FAIL (' + ', '.join(FAILED) + ')'}")
    return not FAILED


def selftest() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as td:
        proj = Path(td) / "proj"
        (proj / "models").mkdir(parents=True)
        model = {"name": "toy", "modes": ["a"], "omega_eV": [0.1], "states": ["S1", "S2"], "init_state": 1,
                 "terms": [{"c_eV": -0.4, "bra": 0, "ket": 0, "ops": []}, {"c_eV": 0.4, "bra": 1, "ket": 1, "ops": []},
                           {"c_eV": 0.1, "bra": 1, "ket": 1, "ops": [[0, 1]]}]}
        for n in ("pyr4", "pyr24"):
            (proj / "models" / f"{n}.json").write_text(json.dumps(model))
        sig = VCModel.from_json(str(proj / "models" / "pyr4.json")).moments()["sigma"]
        t = np.arange(0, 120.5, 0.5)

        def run(part, name, shift=0.0, tf=120.0):
            tt = np.arange(0, tf + 0.25, 0.5)
            p2 = 0.5 + 0.5 * np.cos(tt / 20.0) + shift
            P = np.c_[1 - p2, p2]
            C = np.exp(-tt / 40.0) * np.exp(-1j * 2.2 * tt / 0.6582119569)
            C2 = np.exp(-2 * tt / 40.0) * np.exp(-2j * 2.2 * tt / 0.6582119569)
            (proj / "runs" / part).mkdir(parents=True, exist_ok=True)
            np.savez(proj / "runs" / part / f"{name}.npz", t=tt, P=P, C=C, C2=C2, E=0 * tt)
            (proj / "runs" / part / f"{name}.json").write_text(json.dumps(
                {"edge_top2_final": {"a": 1e-8}, "self_consistency_absa_direct_vs_a2t": 1e-4}))
        run("P1", "exact")
        run("P1", "mctdh", 1e-4)
        run("P2", "mps_M40", 2e-4)
        run("P2", "ttns_M20", -3e-4)
        run("P3", "ttns_M32", tf=150.0)
        make(proj, {"P1", "P2", "P3"}, do_plots=False)
        res = proj / "results"
        files = ["pyr4_populations.csv", "pyr4_autocorrelation.csv", "pyr24_autocorrelation.csv",
                 "pyr24_spectrum.csv", "key_numbers.csv"]
        for f in files:
            txt = (res / f).read_text()
            good = txt.startswith("#") and "computed with AUQChem" in txt
            ok &= good
            print(f"{'PASS' if good else 'FAIL'}  {f} written with a source line")
        rows = {r["name"]: float(r["value"]) for r in csv.DictReader(
            ln for ln in open(res / "key_numbers.csv") if not ln.startswith("#"))}
        want = {"sigma_pyr4": sig, "PS2_exact_20fs": 0.5 + 0.5 * np.cos(1.0), "mctdh_vs_exact_max_dPS2": 1e-4,
                "ttns_vs_exact_max_dPS2": 3e-4, "PS2_24mode_150fs": 0.5 + 0.5 * np.cos(7.5)}
        for k, v in want.items():
            good = abs(rows[k] - v) < 1e-5
            ok &= good
            print(f"{'PASS' if good else 'FAIL'}  key {k} = {rows[k]:.6g} (analytic {v:.6g})")
        good = abs(rows["spec24_mean_eV"] - 2.2) < 0.02           # a Lorentzian at 2.2 eV (x E prefactor, cos^2)
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  spectrum first moment {rows['spec24_mean_eV']:.4f} eV (line at 2.2 eV)")
        make(proj, {"P3"}, do_plots=False)
        rows2 = [ln.split(",")[0] for ln in open(res / "key_numbers.csv") if not ln.startswith("#")][1:]
        good = len(rows2) == len(KEYS)
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  rerun of P3 keeps the rows of P1-P2 ({len(rows2)} rows)")
        case = Path(td) / "case"
        (case / "results").mkdir(parents=True)
        make(proj, {"P1", "P2", "P3"}, do_plots=False, reference=True)
        ref_rows = list(csv.DictReader(ln for ln in open(res / "key_numbers.csv") if not ln.startswith("#")))
        good = all(r["tol_abs"] == f"{k[2]:g}" and r["prompt"] == k[6] for r, k in zip(ref_rows, KEYS))
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  --reference key numbers parse (tolerance and part columns intact)")
        for f in files:
            (case / "results" / f).write_text((res / f).read_text())
        (case / "expected.json").write_text(json.dumps({"case": "toy", "curves": [
            {"file": "results/pyr4_populations.csv", "x": "t_fs", "y": "P_S2_exact", "metric": "max_abs",
             "tol": 5e-4, "prompt": "P1"},
            {"file": "results/pyr24_spectrum.csv", "x": "E_eV", "y": "sigma", "metric": "pearson", "tol": 0.98,
             "prompt": "P3"}]}))
        make(proj, {"P1", "P2", "P3"}, do_plots=False)
        cmp = [sys.executable, str(ROOT / "examples" / "compare_results.py"), str(case), str(proj)]
        r = subprocess.run(cmp, capture_output=True, text=True)
        good = r.returncode == 0
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  compare_results.py: run vs its own --reference output passes")
        run("P1", "exact", 2e-3)
        make(proj, {"P1", "P2"}, do_plots=False)
        r = subprocess.run(cmp, capture_output=True, text=True)
        good = r.returncode == 1
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  compare_results.py: a shifted exact population fails")
        run("P1", "exact")
        make(proj, {"P1"}, do_plots=False)
        good_p2 = make(proj, {"P2"}, do_plots=False)
        head = [ln for ln in open(res / "pyr4_populations.csv") if not ln.startswith("#")][0].strip().split(",")
        good = "P_S2_mctdh" in head and good_p2
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  --parts P2 after P1 keeps the MCTDH column; run checks pass")
        (proj / "runs" / "P2" / "ttns_M20.json").write_text(json.dumps(
            {"self_consistency_absa_direct_vs_a2t": 0.02, "edge_top2_final": {"a": 1e-8}}))
        good = make(proj, {"P2"}, do_plots=False) is False
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  a self-consistency of 0.02 in a run's json fails the run checks")
        (proj / "runs" / "P2" / "ttns_M20.json").unlink()
        good = make(proj, {"P2"}, do_plots=False) is False
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  a run without its json fails the run checks (missing input)")
        run("P2", "mps_M40", tf=150.0)
        try:
            make(proj, {"P2"}, do_plots=False)
            good = False
        except SystemExit as e:
            good = "time grid" in str(e)
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  a run on another time grid stops with a message")
    print(f"selftest {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


def main():
    if sys.argv[1:2] == ["selftest"]:
        sys.exit(selftest())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--parts", default="P1,P2,P3")
    ap.add_argument("--no-plots", action="store_true")
    ap.add_argument("--reference", action="store_true")
    a = ap.parse_args()
    parts = {p.strip().upper() if p.strip().upper().startswith("P") else f"P{p.strip()}" for p in a.parts.split(",")}
    sys.exit(0 if make(Path(a.project), parts, not a.no_plots, a.reference) else 1)


if __name__ == "__main__":
    main()
