#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check a replication of an AUQChem paper example against the shipped final results (stdlib only, < 1 s).

A case folder (examples/<case>/, see TEMPLATE.md) holds results/key_numbers.csv
(name,value,unit,tol_abs,tol_rel,level_of_theory,figure) and expected.json with curve checks. A replication folder
holds files with the same names (results/<file> or <file>); this tool compares them:
  scalars  |replication - reference| <= tol_abs + tol_rel * |reference|, per name of key_numbers.csv;
  curves   the replication's y is interpolated linearly onto the reference x (inside the common range) and compared by
           "max_abs" (max |dy|), "max_rel" (max |dy| / max |y_ref|) or "pearson" (r >= tol).
CSV files may start with '#' comment lines (the source header the template requires).

  python3 compare_results.py <case_dir> <replication_dir> [--upto Pn | --parts Pa,Pb]
                                                             exit 0 all PASS, 1 a check failed or a file is missing,
                                                             2 bad arguments; --upto Pn: only parts P1..Pn;
                                                             --parts P2,P3: only those parts (column / key "prompt";
                                                             rows without it always count)
  python3 compare_results.py --check-all [examples_dir]      structure of every case (files present, CSV headers name
                                                             their source, tolerances set, curves readable); exit 0/1
  python3 compare_results.py selftest

Tested 14 Dec 2026: selftest (a replication inside the tolerances passes; a shifted scalar, a distorted curve, a
  missing file, a missing name, a NaN curve, a curve covering too little of the reference range and a text value each
  fail, without a traceback; --upto (P2 or 2) skips a later prompt's missing row, which fails without it; --parts P2
  checks only part P2; a replication without a 'name' column fails; a missing reference curve fails and a missing
  case or examples folder exits 2; the structure
  check catches a CSV without a source line and a curve column that does not exist). Curves must cover 90 % of the
  reference x-range; --check-all also enforces the TEMPLATE limits (12 numbers, 4 curves, 4 plots).
Provenance: written for the AUQChem 1.4.1 paper examples.
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
import sys
import tempfile
from pathlib import Path

MIN_COVERAGE = 0.9                                      # share of the reference x-range a replication must cover
LIMITS = {"numbers": 12, "curves": 4, "plots": 4}         # examples/TEMPLATE.md
REQUIRED = ("README.md", "PROMPTS.md", "expected.json", "results/key_numbers.csv")
SOURCE_WORDS = ("computed", "generated", "et al.", "doi")


def read_csv(path: Path) -> tuple[list[str], list[dict]]:
    """Rows of a CSV with leading '#' lines; returns (comment lines, rows as dicts)."""
    comments, body = [], []
    for ln in path.read_text(errors="replace").splitlines():
        if not body and ln.startswith("#"):
            comments.append(ln)
        elif ln.strip():
            body.append(ln)
    return comments, list(csv.DictReader(io.StringIO("\n".join(body))))


def find(rep: Path, rel: str) -> Path | None:
    for cand in (rep / rel, rep / Path(rel).name):
        if cand.is_file():
            return cand
    return None


def interp(xs: list[float], ys: list[float], x: float) -> float:
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            t = 0.0 if xs[i + 1] == xs[i] else (x - xs[i]) / (xs[i + 1] - xs[i])
            return ys[i] + t * (ys[i + 1] - ys[i])
    raise ValueError("outside range")


def num(v) -> float:
    x = float(v)
    if not math.isfinite(x):
        raise ValueError(f"non-finite value {v!r}")
    return x


def series(path: Path, xcol: str, ycol: str) -> tuple[list[float], list[float]]:
    _, rows = read_csv(path)
    if rows and (xcol not in rows[0] or ycol not in rows[0]):
        raise KeyError(f"{path.name} has no column {xcol!r} or {ycol!r}")
    pts = sorted((num(r[xcol]), num(r[ycol])) for r in rows
                 if r.get(xcol) not in (None, "") and r.get(ycol) not in (None, ""))
    return [p[0] for p in pts], [p[1] for p in pts]


def compare_curve(ref: Path, rep: Path, spec: dict) -> tuple[bool, str]:
    xr, yr = series(ref, spec["x"], spec["y"])
    xp, yp = series(rep, spec["x"], spec["y"])
    if len(xr) < 2 or len(xp) < 2:
        return False, "fewer than 2 points"
    lo, hi = max(xr[0], xp[0]), min(xr[-1], xp[-1])
    span = xr[-1] - xr[0]
    if span > 0 and (hi - lo) / span < MIN_COVERAGE:
        return False, f"covers {max(hi - lo, 0) / span:.0%} of the reference range (needs {MIN_COVERAGE:.0%})"
    pairs = [(y, interp(xp, yp, x)) for x, y in zip(xr, yr) if lo <= x <= hi]
    if len(pairs) < 3:
        return False, "fewer than 3 common points"
    metric, tol = spec.get("metric", "max_abs"), float(spec["tol"])
    if metric == "pearson":
        a, b = [p[0] for p in pairs], [p[1] for p in pairs]
        ma, mb = sum(a) / len(a), sum(b) / len(b)
        sa = math.sqrt(sum((v - ma) ** 2 for v in a)); sb = math.sqrt(sum((v - mb) ** 2 for v in b))
        r = sum((u - ma) * (v - mb) for u, v in zip(a, b)) / (sa * sb) if sa and sb else 0.0
        return r >= tol, f"pearson r = {r:.4f} (>= {tol})"
    dev = max(abs(u - v) for u, v in pairs)
    if metric == "max_rel":
        scale = max(abs(u) for u, _ in pairs) or 1.0
        return dev / scale <= tol, f"max rel. dev. {dev / scale:.3g} (<= {tol})"
    return dev <= tol, f"max abs. dev. {dev:.3g} (<= {tol})"


def prompt_no(v) -> int:
    m = re.match(r"\s*P?(\d+)\s*$", str(v or ""), re.I)
    return int(m.group(1)) if m else 0


def selected(prompt, upto: int, parts: set) -> bool:
    n = prompt_no(prompt)
    if parts:
        return n == 0 or n in parts
    return not upto or n <= upto


def compare(case: Path, rep: Path, upto: int = 0, parts: set | None = None) -> int:
    bad, parts = 0, parts or set()
    for need in (case / "results/key_numbers.csv", case / "expected.json"):
        if not need.is_file():
            print(f"compare_results: {need} not found (is {case} a case folder?)"); return 2
    _, ref_rows = read_csv(case / "results/key_numbers.csv")
    rp = find(rep, "results/key_numbers.csv")
    rep_list = read_csv(rp)[1] if rp else []
    if rp and rep_list and "name" not in rep_list[0]:
        print("FAIL  the replication's key_numbers.csv has no 'name' column"); bad += 1
        rep_list = []
    rep_rows = {r.get("name"): r for r in rep_list}
    if not rp:
        print("FAIL  key_numbers.csv missing in the replication"); bad += 1
    skipped = 0
    for r in ref_rows:
        if not selected(r.get("prompt"), upto, parts):
            skipped += 1
            continue
        name = r.get("name")
        got = rep_rows.get(name)
        if got is None:
            if rp:
                print(f"FAIL  {name}: missing"); bad += 1
            continue
        try:
            ref = num(r["value"])
            tol = num(r.get("tol_abs") or 0) + num(r.get("tol_rel") or 0) * abs(ref)
            d = abs(num(got.get("value")) - ref)
        except (TypeError, ValueError) as e:
            print(f"FAIL  {name}: {e}"); bad += 1
            continue
        ok = d <= tol
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {num(got['value']):g} vs {ref:g} {r.get('unit', '')} "
              f"(|d| {d:.3g} <= {tol:.3g})")
    spec = json.loads((case / "expected.json").read_text())
    for c in spec.get("curves", []):
        if not selected(c.get("prompt"), upto, parts):
            skipped += 1
            continue
        p = find(rep, c["file"])
        if not p:
            print(f"FAIL  curve {c['file']}: missing in the replication"); bad += 1; continue
        try:
            ok, msg = compare_curve(case / c["file"], p, c)
        except (KeyError, ValueError, TypeError, OSError) as e:
            ok, msg = False, str(e)
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'}  curve {c['file']} {c['y']}({c['x']}): {msg}")
    later = (f", {skipped} outside parts {','.join(f'P{n}' for n in sorted(parts))} not checked" if parts
             else f", {skipped} after P{upto} not checked" if upto else "")
    print(f"compare_results ({spec.get('case', case.name)}): {'PASS' if not bad else 'FAIL'} ({bad} failed{later})")
    return 0 if not bad else 1


def check_case(case: Path) -> list[str]:
    bad = [f"{case.name}: missing {f}" for f in REQUIRED if not (case / f).is_file()]
    if bad:
        return bad
    for f in sorted((case / "results").rglob("*.csv")):
        com, rows = read_csv(f)
        if not any(w in ln.lower() for ln in com for w in SOURCE_WORDS):
            bad.append(f"{f.relative_to(case.parent)}: no '#' source line (computed with AUQChem ... / a citation)")
        if not rows:
            bad.append(f"{f.relative_to(case.parent)}: no data rows")
    _, rows = read_csv(case / "results/key_numbers.csv")
    for r in rows:
        if not (r.get("tol_abs") or r.get("tol_rel")):
            bad.append(f"{case.name}/results/key_numbers.csv: '{r.get('name')}' has no tolerance")
        try:
            num(r.get("value"))
        except (TypeError, ValueError):
            bad.append(f"{case.name}/results/key_numbers.csv: '{r.get('name')}' has no numeric value")
    if len(rows) > LIMITS["numbers"]:
        bad.append(f"{case.name}: {len(rows)} key numbers > {LIMITS['numbers']}")
    plots = [f for f in (case / "results").rglob("*") if f.suffix.lower() in (".png", ".jpg", ".pdf", ".svg")]
    if len(plots) > LIMITS["plots"]:
        bad.append(f"{case.name}: {len(plots)} plots > {LIMITS['plots']}")
    try:
        spec = json.loads((case / "expected.json").read_text())
        if len(spec.get("curves", [])) > LIMITS["curves"]:
            bad.append(f"{case.name}: {len(spec['curves'])} curves > {LIMITS['curves']}")
        for c in spec.get("curves", []):
            xs, _ = series(case / c["file"], c["x"], c["y"])
            if len(xs) < 3:
                bad.append(f"{case.name}/{c['file']}: fewer than 3 points")
            num(c["tol"])
    except (ValueError, KeyError, OSError) as e:
        bad.append(f"{case.name}/expected.json: {e}")
    for img in (case / "results").rglob("*"):
        if img.suffix.lower() in (".png", ".jpg", ".pdf", ".svg") and img.stat().st_size > 1.5e6:
            bad.append(f"{img.relative_to(case.parent)}: {img.stat().st_size / 1e6:.1f} MB > 1.5 MB")
    return bad


def check_all(root: Path) -> int:
    if not root.is_dir():
        print(f"compare_results --check-all: {root} is not a directory"); return 2
    cases = sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith((".", "_")))
    bad = [b for c in cases for b in check_case(c)]
    for b in bad:
        print(b)
    print(f"compare_results --check-all: {len(cases)} case(s), {'PASS' if not bad else 'FAIL'} ({len(bad)} problem(s))")
    return 0 if not bad else 1


def selftest() -> int:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "examples"; case = root / "toy"; (case / "results").mkdir(parents=True)
        hdr = "# toy numbers, computed with AUQChem (selftest), 14 Dec 2026\n"
        (case / "README.md").write_text("toy\n"); (case / "PROMPTS.md").write_text("P1\n")
        (case / "results/key_numbers.csv").write_text(hdr + "name,value,unit,tol_abs,tol_rel,level_of_theory,figure\n"
                                                      "E1,4.10,eV,0.05,,toy,1\nratio,2.0,,,0.1,toy,1\n")
        (case / "results/key_numbers.csv").write_text(
            hdr + "name,value,unit,tol_abs,tol_rel,level_of_theory,figure,prompt\n"
            "E1,4.10,eV,0.05,,toy,1,P1\nratio,2.0,,,0.1,toy,1,P2\nlate,7.0,,0.1,,toy,1,P5\n")
        (case / "results/curve.csv").write_text(hdr + "t,s\n" + "".join(f"{i},{math.sin(i / 3):.6f}\n" for i in range(30)))
        (case / "expected.json").write_text(json.dumps({"case": "toy", "curves": [
            {"file": "results/curve.csv", "x": "t", "y": "s", "metric": "max_abs", "tol": 0.05},
            {"file": "results/curve.csv", "x": "t", "y": "s", "metric": "pearson", "tol": 0.98}]}))
        rep = Path(td) / "rep"; (rep / "results").mkdir(parents=True)

        def write_rep(e1, ratio, amp, drop=None):
            (rep / "results/key_numbers.csv").write_text(
                hdr + "name,value\n" + (f"E1,{e1}\n" if drop != "E1" else "") + f"ratio,{ratio}\n")
            (rep / "results/curve.csv").write_text(hdr + "t,s\n" + "".join(
                f"{i + 0.5},{amp * math.sin((i + 0.5) / 3):.6f}\n" for i in range(29)))
            if drop != "late":
                with open(rep / "results/key_numbers.csv", "a") as fh:
                    fh.write("late,7.05\n")
        out = {}
        for label, args in {"ok": (4.12, 2.1, 1.0), "scalar": (4.30, 2.1, 1.0), "curve": (4.12, 2.1, 0.5),
                            "missing_name": (4.12, 2.1, 1.0, "E1")}.items():
            write_rep(*args)
            out[label] = compare(case, rep)
        write_rep(4.12, 2.1, 1.0, "late")
        out["upto_skips_late"] = compare(case, rep, upto=2)
        out["late_missing"] = compare(case, rep)
        (rep / "results/key_numbers.csv").write_text(hdr + "name,value\nratio,2.1\n")
        out["parts_P2_only"] = compare(case, rep, parts={2})
        out["parts_P1_missing"] = compare(case, rep, parts={1})
        (rep / "results/key_numbers.csv").write_text(hdr + "label,value\nE1,4.12\nratio,2.1\nlate,7.0\n")
        out["no_name_column"] = compare(case, rep)
        write_rep(4.12, 2.1, 1.0)
        (rep / "results/curve.csv").write_text(hdr + "t,s\n" + "".join(f"{i},nan\n" for i in range(30)))
        out["nan_curve"] = compare(case, rep)
        (rep / "results/curve.csv").write_text(hdr + "t,s\n0,0\n1,0.33\n2,0.62\n")
        out["short_curve"] = compare(case, rep)
        (rep / "results/key_numbers.csv").write_text(hdr + "name,value\nE1,n/a\nratio,2.1\nlate,7.0\n")
        (rep / "results/curve.csv").write_text(hdr + "t,s\n" + "".join(f"{i},{math.sin(i / 3):.6f}\n" for i in range(30)))
        out["text_value"] = compare(case, rep)
        (rep / "results/curve.csv").unlink()
        out["missing_file"] = compare(case, rep)
        struct_ok = check_all(root)
        (case / "results/bare.csv").write_text("a,b\n1,2\n")
        struct_bad = check_all(root)
        spec_bad = json.loads((case / "expected.json").read_text())
        spec_bad["curves"].append({"file": "results/curve.csv", "x": "t", "y": "nope", "metric": "max_abs", "tol": 0.1})
        (case / "expected.json").write_text(json.dumps(spec_bad))
        struct_col = check_all(root)
        spec_bad["curves"] = spec_bad["curves"][:2]
        (case / "expected.json").write_text(json.dumps(spec_bad))
        missing_dir = check_all(Path(td) / "nope")
        (case / "results/curve_ref_missing.csv").unlink(missing_ok=True)
        spec_m = json.loads((case / "expected.json").read_text())
        spec_m["curves"].append({"file": "results/curve_ref_missing.csv", "x": "t", "y": "s", "metric": "max_abs", "tol": 1})
        (case / "expected.json").write_text(json.dumps(spec_m))
        write_rep(4.12, 2.1, 1.0)
        (rep / "results/curve_ref_missing.csv").write_text(hdr + "t,s\n0,0\n1,1\n2,2\n")
        out["missing_ref_curve"] = compare(case, rep)
        spec_m["curves"] = spec_m["curves"][:-1]
        (case / "expected.json").write_text(json.dumps(spec_m))
        out["not_a_case"] = compare(Path(td) / "nope", rep)
        ok = (missing_dir == 2 and out == {"ok": 0, "scalar": 1, "curve": 1, "missing_name": 1, "upto_skips_late": 0, "late_missing": 1,
                      "parts_P2_only": 0, "parts_P1_missing": 1, "no_name_column": 1,
                      "nan_curve": 1, "short_curve": 1, "text_value": 1, "missing_file": 1,
                      "missing_ref_curve": 1, "not_a_case": 2}
              and prompt_no("2") == 2 and prompt_no("P12") == 12 and prompt_no("x") == 0 and struct_col == 1
              and struct_ok == 0 and struct_bad == 1)
        print("compare_results selftest:", "PASS" if ok else f"FAIL {out} {struct_ok} {struct_bad}")
        return 0 if ok else 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["selftest"]:
        sys.exit(selftest())
    if a and a[0] == "--check-all":
        sys.exit(check_all(Path(a[1]) if len(a) > 1 else Path(__file__).resolve().parent))
    upto, parts = 0, set()
    for opt in ("--upto", "--parts"):
        if opt in a:
            i = a.index(opt)
            vals = a[i + 1].split(",") if i + 1 < len(a) else []
            nums = [prompt_no(v) for v in vals]
            if not vals or 0 in nums:
                print(f"{opt} needs part ids such as P2 (or 2){' separated by commas' if opt == '--parts' else ''}")
                sys.exit(2)
            del a[i:i + 2]
            if opt == "--upto":
                upto = nums[0]
            else:
                parts = set(nums)
    if upto and parts:
        print("use either --upto or --parts"); sys.exit(2)
    if len(a) != 2:
        print(__doc__); sys.exit(2)
    sys.exit(compare(Path(a[0]), Path(a[1]), upto, parts))
