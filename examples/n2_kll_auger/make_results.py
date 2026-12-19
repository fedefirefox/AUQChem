#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Results of the N2 KLL Auger example (examples/n2_kll_auger) from the runs of its PROMPTS.md: the CSVs, key
numbers and plots that compare_results.py checks. numpy (+ matplotlib for the plots). The published line positions
are read from skills/auger/references/examples/n2_kll_cryan2012_reference.csv of the same AUQChem tree (cited
there); no measured data are written here.

  python make_results.py <project-root> [--parts P1,P2] [--no-plots] [--reference]
  python make_results.py selftest                                                  (~3 s)

Inputs, as written by the prompts:
  runs/P1/states/results_mcguire.json      auger_mol.py collect --oca mcguire (equilibrium geometry)
  runs/P1/assign/n2_kll_assignment.csv     auger_assign.py --tag n2_kll
  runs/P1/assign/n2_kll_scores.json        auger_assign.py --tag n2_kll
  runs/P2/spectrum/12_auger_spectrum_data.csv, auger_spectrum_scores.json, auger_line_widths.csv   auger_spectrum.py
Outputs in <project-root>/results/: n2_kll_lines.csv, n2_kll_sticks.csv (P1), n2_kll_spectrum.csv (P2), the rows of
  key_numbers.csv (name,value,unit; rows of other parts are kept) and fig_n2_kll_lines.png (P1) /
  fig_n2_kll_spectrum.png (P2). The run checks (all 9 measured lines assigned, G5: 1s IE within 0.5 eV of the
  measured 409.98 eV, a second-row K-shell lifetime above 1 fs) print PASS/FAIL; a FAIL or a missing input makes the
  exit code 1. The spectrum r against the measured curve is printed when auger_spectrum.py had --measured.
--reference writes key_numbers.csv with the tolerance columns of the shipped case (maintainers only).

Tested 19 Dec 2026: selftest PASS (synthetic runs: every file written with a source line, the key numbers equal the
  inputs, a rerun of one part keeps the other part's rows, a missing assigned state makes the run checks fail,
  compare_results.py passes the run against its own --reference output and fails a copy shifted by 0.2 eV).
  Shipped results: built from the production run of case-studies Example D (equilibrium + R +- 0.02 A, McGuire
  table) through the shipped auger_assign.py / auger_spectrum.py, with the same numbers as Example D.
Provenance: written for the AUQChem N2 KLL Auger example (added in 1.6.2).
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REF = ROOT / "skills" / "auger" / "references" / "examples" / "n2_kll_cryan2012_reference.csv"
DATE = "2026-12-19"
SRC = ("computed with AUQChem (auger skill: auger_mol.py, AugerOca with the McGuire table of PyPI auger-oca 2.0.0, "
       "auger_assign.py, auger_spectrum.py; MS-RASPT2(IPEA 0, imag 0.25)/ANO-RCC-VQZP, DKH2, localized N 1s hole)")
IE_EXP = 409.98      # N2 N 1s IE, as tabulated by Huang & Evangelista, J. Chem. Theory Comput. 2024 (G5 only)
STATES = {"X1Sg+": "X", "1Pu": "1Pu", "1Sg+(2su-2)": "1Sg2su"}
# name: (unit, tol_abs, tol_rel, level of theory, figure, part)
KEYS = {
    "IE_1s": ("eV", 0.05, "", "MS-RASPT2/ANO-RCC-VQZP, relaxed localized N 1s hole (G5: measured 409.98 eV)", "text", "P1"),
    "gamma_total": ("meV", "", 0.05, "OCA widths summed, McGuire table (lifetime 7.0 fs)", "text", "P1"),
    "KE_X": ("eV", 0.05, "", "KE of the X 1Sg+ line, unshifted", "fig_n2_kll_lines", "P1"),
    "KE_1Pu": ("eV", 0.05, "", "KE of the 1Pu line, unshifted", "fig_n2_kll_lines", "P1"),
    "KE_1Sg2su": ("eV", 0.05, "", "KE of the 1Sg+ (2su)-2 line, unshifted", "fig_n2_kll_lines", "P1"),
    "median_abs_dKE_robust": ("eV", 0.03, "", "median |KE - Cryan 2012| over the 4 lines both experiments agree on", "fig_n2_kll_lines", "P1"),
    "rms_rel_all": ("eV", 0.03, "", "RMS of KE relative to X vs Cryan 2012, all 9 lines", "fig_n2_kll_lines", "P1"),
    "rms_rel_all_sorensen": ("eV", 0.05, "", "the same vs Sorensen 2008 (their older assignment)", "fig_n2_kll_lines", "P1"),
    "mean_signed_dKE": ("eV", 0.03, "", "mean KE - Cryan 2012 over the 9 lines (no shift applied)", "fig_n2_kll_lines", "P1"),
    "shift_robust": ("eV", 0.03, "", "the one labelled shift (minus the mean error of the 4 robust lines)", "fig_n2_kll_spectrum", "P2"),
    "fwhm_vib_X": ("eV", 0.1, "", "reflection-approximation FWHM of X 1Sg+, R +- 0.02 A", "fig_n2_kll_spectrum", "P2"),
    "fwhm_vib_1Pu": ("eV", 0.1, "", "reflection-approximation FWHM of 1Pu, R +- 0.02 A", "fig_n2_kll_spectrum", "P2"),
}


def rows(path: Path) -> list[dict]:
    return list(csv.DictReader(ln for ln in open(path) if ln.strip() and not ln.startswith("#")))


def reference() -> list[dict]:
    out = []
    for r in rows(REF):
        r["ke_exp"] = float(r["ke_exp"]); r["ke_exp2"] = float(r["ke_exp2"]) if r.get("ke_exp2") else None
        r["robust"] = str(r.get("robust", "0")).strip() in ("1", "true", "yes")
        out.append(r)
    return out


def header(what: str, fig: str) -> list[str]:
    return [what, f"{SRC}. Date: {DATE}.", f"Feeds {fig}."]


def write_csv(path: Path, head: list[str], cols: list[str], data: list[list]):
    with open(path, "w", newline="") as fh:
        for h in head:
            fh.write(f"# {h}\n")
        w = csv.writer(fh, lineterminator="\n"); w.writerow(cols); w.writerows(data)


def need(path: Path, missing: list) -> bool:
    if not path.is_file():
        missing.append(str(path)); return False
    return True


def part1(proj: Path, res: Path, keys: dict, checks: list, missing: list):
    st, asg_f, sc_f = (proj / "runs/P1/states/results_mcguire.json", proj / "runs/P1/assign/n2_kll_assignment.csv",
                       proj / "runs/P1/assign/n2_kll_scores.json")
    if not all([need(st, missing), need(asg_f, missing), need(sc_f, missing)]):
        return None
    R = json.loads(st.read_text()); S = json.loads(sc_f.read_text()); A = rows(asg_f)
    lines = R["lines"]; summ = R.get("summary", {})
    g_tot = summ.get("gamma_total_eV")
    g_tot = 1000.0 * g_tot if g_tot is not None else sum(float(l["gamma_meV"]) for l in lines)
    ie = float(summ["IE_1s_eV"])
    irr = lambda l: l.get("irrep_label", l.get("irrep"))  # noqa: E731
    sticks = sorted(([round(float(l["KE_eV"]), 4), round(float(l["gamma_meV"]), 5), l["mult"], irr(l), int(l["root"])]
                     for l in lines if 340.0 <= float(l["KE_eV"]) <= 375.0), key=lambda x: -x[0])
    write_csv(res / "n2_kll_sticks.csv", header("All computed N2 KLL lines in 340-375 eV (KE, OCA partial width).",
              "fig_n2_kll_spectrum"), ["KE_eV", "gamma_meV", "mult", "irrep", "root"], sticks)
    assigned = [a for a in A if str(a.get("assigned", "True")) in ("True", "true", "1")]
    write_csv(res / "n2_kll_lines.csv", header("The 9 computed lines assigned (spin, irrep, hole vector) to the measured "
              "N2 KLL lines of Cryan et al., J. Phys. B 45, 055601 (2012), Table 1 (published values not repeated here).",
              "fig_n2_kll_lines"), ["state", "mult", "irrep", "root", "KE_calc_eV", "gamma_meV", "dominant_root_weight"],
              [[a["state"], a["mult"], a["irrep"], a["root"], a["KE_calc"], a.get("gamma_meV_sum", ""),
                a.get("dominant_root_weight", "")] for a in assigned])
    by = {a["state"]: a for a in assigned}
    keys.update(IE_1s=ie, gamma_total=g_tot, median_abs_dKE_robust=S["median_abs_err_robust_eV"],
                rms_rel_all=S["rms_rel_all_eV"], rms_rel_all_sorensen=S["rms_rel_all_exp2_eV"],
                mean_signed_dKE=S["mean_signed_err_eV"])
    for st_name, k in STATES.items():
        if st_name in by:
            keys[f"KE_{k}"] = float(by[st_name]["KE_calc"])
    ref = reference()
    checks.append(("all 9 measured lines assigned", len(assigned) == len(ref) == 9))
    checks.append((f"G5 1s IE {ie:.2f} eV within 0.5 eV of the measured {IE_EXP}", abs(ie - IE_EXP) < 0.5))
    tau = 658.2119569 / g_tot if g_tot > 0 else 0.0            # fs, hbar = 658.21 meV fs
    checks.append((f"K-shell lifetime {tau:.1f} fs > 1 fs (a defective integral table gives < 1 fs)", tau > 1.0))
    return dict(assigned=by, sticks=sticks, ref=ref)


def part2(proj: Path, res: Path, keys: dict, checks: list, missing: list, p1):
    d = proj / "runs/P2/spectrum"
    spec_f, sc_f, w_f = d / "12_auger_spectrum_data.csv", d / "auger_spectrum_scores.json", d / "auger_line_widths.csv"
    if not all([need(spec_f, missing), need(sc_f, missing), need(w_f, missing)]):
        return None
    S = json.loads(sc_f.read_text())
    data = [ln.split(",") for ln in spec_f.read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    data = [[float(x) for x in r[:3]] for r in data if r[0].replace(".", "", 1).isdigit()]
    data = [r for r in data if 350.0 <= r[0] <= 370.0]
    top = max(r[1] for r in data) or 1.0; top2 = max(r[2] for r in data) or 1.0
    write_csv(res / "n2_kll_spectrum.csv", header("Computed N2 KLL spectrum, 350-370 eV: OCA intensities, Lorentzian "
              "FWHM = Gamma_total, Gaussian FWHM = sqrt(FWHM_vib^2 + 0.13^2) eV (reflection approximation over R +- 0.02 A); "
              "normalized to 1. I_shifted: the one labelled shift of the robust lines.", "fig_n2_kll_spectrum"),
              ["KE_eV", "I_unshifted", "I_shifted"], [[f"{r[0]:.3f}", round(r[1] / top, 4), round(r[2] / top2, 4)] for r in data])
    keys["shift_robust"] = float(S["global_shift_eV"])
    W = rows(w_f)
    if p1:
        for st_name, k in (("X1Sg+", "X"), ("1Pu", "1Pu")):
            a = p1["assigned"].get(st_name)
            for w in W:
                if a and w["mult"] == a["mult"] and w["irrep"] == a["irrep"] and str(w["root"]) == str(a["root"]):
                    keys[f"fwhm_vib_{k}"] = float(w["fwhm_vib"])
    else:
        missing.append("P1 results (the line widths are matched to the assigned states)")
    r0, r1 = S.get("r_unshifted_density"), S.get("r_shifted_density")
    if r0 is not None:
        print(f"spectrum vs your measured curve: r = {r0:.3f} unshifted, {r1:.3f} shifted {S['global_shift_eV']:+.3f} eV "
              "(shipped run: 0.870 / 0.928)")
    return dict(spec=data, top=top, top2=top2, scores=S)


def write_keys(res: Path, keys: dict, parts: set, reference: bool):
    f = res / "key_numbers.csv"
    old = {r["name"]: r for r in rows(f)} if f.is_file() and not reference else {}
    for name, v in keys.items():
        if KEYS[name][5] in parts:
            old[name] = dict(name=name, value=f"{v:.6g}")
    with open(f, "w", newline="") as fh:
        fh.write("# Headline numbers of the N2 KLL normal Auger example (N 1s ionization, N2 2+ final states).\n")
        fh.write(f"# {SRC}. Date: {DATE}.\n# Column prompt: the part of PROMPTS.md that produces the number.\n")
        cols = ["name", "value", "unit", "tol_abs", "tol_rel", "level_of_theory", "figure", "prompt"] if reference \
            else ["name", "value", "unit"]
        w = csv.writer(fh, lineterminator="\n"); w.writerow(cols)
        for name in KEYS:
            if name in old:
                u, ta, tr, lot, fig, p = KEYS[name]
                w.writerow([name, old[name]["value"], u, ta, tr, lot, fig, p] if reference else [name, old[name]["value"], u])


def plots(res: Path, p1, p2):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 7, "axes.linewidth": 0.6})
    ref = reference()
    if p1:
        a = p1["assigned"]
        order = sorted((s for s in a), key=lambda s: -float(a[s]["KE_calc"]))
        rr = {r["state"]: r for r in ref}
        fig, ax = plt.subplots(figsize=(6.4, 2.6), dpi=200)
        x = range(len(order))
        d1 = [float(a[s]["KE_calc"]) - rr[s]["ke_exp"] for s in order]
        d2 = [float(a[s]["KE_calc"]) - rr[s]["ke_exp2"] if rr[s]["ke_exp2"] else None for s in order]
        ax.axhspan(-0.3, 0.3, color="0.92", lw=0, label="±0.3 eV")
        ax.axhline(0, color="0.5", lw=0.5)
        ax.plot([i for i, v in zip(x, d2) if v is not None], [v for v in d2 if v is not None], "o", mfc="none",
                mec="0.45", ms=4, label="vs Sorensen et al. 2008 (older assignment)")
        ax.plot(list(x), d1, "o", color="#1f6fb4", ms=4.5, label="vs Cryan et al. 2012")
        for i, s in enumerate(order):
            if rr[s]["robust"]:
                ax.plot(i, d1[i], "o", mfc="none", mec="k", ms=8, mew=0.8)
        ax.plot([], [], "o", mfc="none", mec="k", ms=8, mew=0.8, label="robust: both experiments agree within 0.2 eV")
        lab = {"X1Sg+": r"X $^1\Sigma_g^+$", "3Su+": r"$^3\Sigma_u^+$", "1Pu": r"$^1\Pi_u$", "3Pg": r"$^3\Pi_g$",
               "1Sg+(1pu-2)": r"$^1\Sigma_g^+(1\pi_u^{-2})$", "1Dg": r"$^1\Delta_g$", "1Pg": r"$^1\Pi_g$",
               "1Su+": r"$^1\Sigma_u^+$", "1Sg+(2su-2)": r"$^1\Sigma_g^+(2\sigma_u^{-2})$"}
        ax.set_xticks(list(x)); ax.set_xticklabels([lab.get(s, s) for s in order], rotation=25, ha="right")
        ax.set_ylabel(r"KE$_{\rm calc}$ − KE$_{\rm exp}$ (eV)"); ax.set_ylim(-1.6, 1.3)
        ax.legend(fontsize=5.5, frameon=False, loc="upper center", ncol=4, handletextpad=0.3, columnspacing=1.0)
        ax.set_title("N$_2$ KLL Auger lines, MS-RASPT2/ANO-RCC-VQZP, no shift: computed minus the published line "
                     "positions (Cryan 2012 Table 1)", fontsize=6.5)
        fig.tight_layout(); fig.savefig(res / "fig_n2_kll_lines.png"); plt.close(fig)
    if p2:
        fig, ax = plt.subplots(figsize=(6.4, 3.4), dpi=200)
        xs = [r[0] for r in p2["spec"]]
        ax.plot(xs, [r[1] / p2["top"] for r in p2["spec"]], color="#1f6fb4", lw=1.3, label="computed, unshifted")
        ax.plot([x + p2["scores"]["global_shift_eV"] for x in xs], [r[1] / p2["top"] for r in p2["spec"]], color="#1f6fb4",
                lw=0.8, ls="--", label=f"computed, one shift {p2['scores']['global_shift_eV']:+.2f} eV")
        if p1:
            gmax = max(s[1] for s in p1["sticks"] if 350 <= s[0] <= 370) or 1.0
            for s in p1["sticks"]:
                if 350 <= s[0] <= 370:
                    ax.vlines(s[0], 0, 0.55 * s[1] / gmax, color="#1f6fb4" if s[2] == "singlet" else "#d62728", lw=0.9)
            ax.plot([], [], color="#1f6fb4", lw=0.9, label="lines, singlet (∝ OCA width)")
            ax.plot([], [], color="#d62728", lw=0.9, label="lines, triplet")
        short = {"X1Sg+": "X", "3Su+": "³Σu⁺", "1Pu": "¹Πu", "3Pg": "³Πg", "1Sg+(1pu-2)": "¹Σg⁺", "1Dg": "¹Δg",
                 "1Pg": "¹Πg", "1Su+": "¹Σu⁺", "1Sg+(2su-2)": "¹Σg⁺(2σu⁻²)"}
        for r in ref:
            ax.plot(r["ke_exp"], 1.09, "v", color="0.15", ms=4)
            if r["ke_exp2"]:
                ax.plot(r["ke_exp2"], 1.17, "v", color="0.65", ms=3.5)
        at = {}
        for r in ref:                                       # one label per published position (two share 363.0 eV)
            at.setdefault(round(r["ke_exp"], 2), []).append(short.get(r["state"], r["state"]))
        for k, (ke, names) in enumerate(sorted(at.items())):
            ax.text(ke, 1.23 + (0.08 if k % 2 else 0.0), ", ".join(names), fontsize=5.2, ha="center", va="bottom")
        ax.plot([], [], "v", color="0.15", ms=4, label="published: Cryan 2012, Table 1")
        ax.plot([], [], "v", color="0.65", ms=3.5, label="published: Sorensen 2008")
        r0, r1 = p2["scores"].get("r_unshifted_density"), p2["scores"].get("r_shifted_density")
        note = (f"against the measured spectrum (Cryan et al. 2012, Fig. 5; not shipped): r = {r0:.2f} unshifted, "
                f"{r1:.2f} with the one shift" if r0 is not None else "no measured spectrum supplied in this run")
        ax.set_xlim(352, 370); ax.set_ylim(0, 1.45); ax.set_xlabel("Auger electron kinetic energy (eV)")
        ax.set_ylabel("intensity (normalized)"); ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
        ax.legend(fontsize=5.3, frameon=False, loc="upper left", bbox_to_anchor=(0.0, 0.83))
        ax.set_title("N$_2$ KLL normal Auger after N 1s ionization: MS-RASPT2/ANO-RCC-VQZP + OCA (McGuire table), "
                     f"nothing fitted\n{note}", fontsize=6.3)
        fig.tight_layout(); fig.savefig(res / "fig_n2_kll_spectrum.png"); plt.close(fig)


def make(proj: Path, parts: set, do_plots=True, reference=False) -> int:
    res = proj / "results"; res.mkdir(parents=True, exist_ok=True)
    keys, checks, missing = {}, [], []
    p1 = part1(proj, res, keys, checks, missing) if "P1" in parts else None
    if "P2" in parts and p1 is None and (proj / "runs/P1/assign/n2_kll_assignment.csv").is_file():
        p1 = part1(proj, res, {}, [], [])                   # P2 alone: P1's assignment for the line widths
    p2 = part2(proj, res, keys, checks, missing, p1) if "P2" in parts else None
    write_keys(res, keys, parts, reference)
    if do_plots:
        plots(res, p1 if "P1" in parts or p2 else None, p2)
    for what, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {what}")
    for m in missing:
        print(f"FAIL  missing input: {m}")
    return 0 if all(ok for _, ok in checks) and not missing else 1


def selftest() -> int:
    sys.path.insert(0, str(HERE.parent))
    import compare_results  # noqa: E402
    ref = reference()
    fails = 0
    with tempfile.TemporaryDirectory() as td:
        def build(proj: Path, dke=0.0, drop=None):
            (proj / "runs/P1/states").mkdir(parents=True); (proj / "runs/P1/assign").mkdir(parents=True)
            (proj / "runs/P2/spectrum").mkdir(parents=True)
            lines, asg = [], []
            for k, r in enumerate(ref):
                irr = r["irreps"].split("+")[0]
                ke = r["ke_exp"] + 0.15 + dke
                lines.append(dict(mult=r["mult"], irrep_label=irr, root=k + 1, KE_eV=ke, gamma_meV=10.0, holes={}))
                if r["state"] != drop:
                    asg.append([True, r["state"], r["mult"], irr, k + 1, round(ke, 4), 10.0, 0.99])
            (proj / "runs/P1/states/results_mcguire.json").write_text(json.dumps(
                dict(lines=lines, summary=dict(IE_1s_eV=409.6 + dke, gamma_total_eV=0.09))))
            with open(proj / "runs/P1/assign/n2_kll_assignment.csv", "w") as fh:
                fh.write("assigned,state,mult,irrep,root,KE_calc,gamma_meV_sum,dominant_root_weight\n")
                for a in asg:
                    fh.write(",".join(map(str, a)) + "\n")
            (proj / "runs/P1/assign/n2_kll_scores.json").write_text(json.dumps(dict(
                median_abs_err_robust_eV=0.15 + dke, rms_rel_all_eV=0.2, rms_rel_all_exp2_eV=0.7, mean_signed_err_eV=0.15 + dke)))
            with open(proj / "runs/P2/spectrum/12_auger_spectrum_data.csv", "w") as fh:
                fh.write("# KE_eV,calc_unshifted,calc_shifted\n")
                for i in range(2001):
                    e = 350 + 0.01 * i
                    y = sum(2.718 ** (-((e - r["ke_exp"] - dke) / 0.4) ** 2) for r in ref)
                    fh.write(f"{e:.2f},{y:.6f},{y:.6f}\n")
            (proj / "runs/P2/spectrum/auger_spectrum_scores.json").write_text(json.dumps(dict(global_shift_eV=-0.15)))
            with open(proj / "runs/P2/spectrum/auger_line_widths.csv", "w") as fh:
                fh.write("mult,irrep,root,KE0,KE_mean,slope_eV_per_A,fwhm_vib,gamma_meV,tracked\n")
                for k, r in enumerate(ref):
                    fh.write(f"{r['mult']},{r['irreps'].split('+')[0]},{k + 1},0,0,0,0.5,10,True\n")
        case, rep, bad, shifted = (Path(td) / n for n in ("case", "rep", "bad", "shifted"))
        for p in (case, rep, bad, shifted):
            p.mkdir()
        build(case)
        rc_ref = make(case, {"P1", "P2"}, do_plots=False, reference=True)
        (case / "README.md").write_text("toy\n"); (case / "PROMPTS.md").write_text("P1\nP2\n")
        shutil.copy(HERE / "expected.json", case / "expected.json")
        build(rep)
        rc_rep = make(rep, {"P1"}, do_plots=False) | make(rep, {"P2"}, do_plots=False)
        keep = {r["name"] for r in rows(rep / "results/key_numbers.csv")}
        ok_rows = keep == set(KEYS)
        build(bad, drop="1Pg")
        rc_bad = make(bad, {"P1"}, do_plots=False)
        build(shifted, dke=0.2)
        make(shifted, {"P1", "P2"}, do_plots=False)
        cmp_ok = compare_results.compare(case, rep)
        cmp_shift = compare_results.compare(case, shifted)
        heads = all(next(open(f)).startswith("#") for f in (rep / "results").glob("*.csv"))
        out = dict(ref_run=rc_ref, rep_run=rc_rep, rows_kept=ok_rows, missing_state_fails=rc_bad, sources=heads,
                   compare_self=cmp_ok, compare_shifted=cmp_shift)
        want = dict(ref_run=0, rep_run=0, rows_kept=True, missing_state_fails=1, sources=True, compare_self=0,
                    compare_shifted=1)
        for k in want:
            good = out[k] == want[k]
            fails += not good
            print(f"{'PASS' if good else 'FAIL'}  {k}: {out[k]} (want {want[k]})")
    print("selftest", "PASS" if not fails else "FAIL")
    return 0 if not fails else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("project", help="<project-root>, or 'selftest'")
    ap.add_argument("--parts", default="P1,P2")
    ap.add_argument("--no-plots", action="store_true")
    ap.add_argument("--reference", action="store_true", help="write the tolerance columns (maintainers only)")
    a = ap.parse_args(argv)
    if a.project == "selftest":
        return selftest()
    return make(Path(a.project), {p.strip().upper() for p in a.parts.split(",") if p.strip()}, not a.no_plots, a.reference)


if __name__ == "__main__":
    sys.exit(main())
