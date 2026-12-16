#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Hop-consistency gate for a SHARC ensemble: hops INTO states that hold (almost) no electronic population.

In fewest-switches surface hopping the active state should follow the electronic population: a hop goes to a state
whose population is growing. At exact crossings with states that are not coupled at all (symmetry-forbidden couplings,
Delta S = 2, highly degenerate manifolds) the diagonal (spin-orbit) representation can switch the active state into a
state that holds ~0 population; with energy-based decoherence (EDC) the wavefunction is then drained into that state,
so the populations follow the wrong active state. In a production LVC ensemble this produced a spurious quartet
population of 0.14 at 50 fs (87 % of the switches into the spin manifold went into states with < 5 % population); the
MCH-representation rerun of the same launches gave 0.01 and passed this gate. The gate counts, for every hop (change of
the active state in the representation the run hops in), the population of the NEW active state at the first recorded
time at or after the hop, and flags hops with population < --thr.

  hop_consistency.py --traj DIR [DIR ...] [--thr 0.05] [--max-frac 0.05] [--rep auto|diag|mch] [--list 10]
      exit 0 PASS (flagged fraction <= max-frac), 1 FAIL, 3 no usable trajectory
  hop_consistency.py selftest

Inputs per trajectory: input (surf keyword -> representation), output.lis (active state every step),
output_data/coeff_diag.out or coeff_MCH.out (data_extractor.x; records every output_dat_steps steps - paired by time).
Tested 2026-12-04: selftest (consistent hops, a hop into an empty state, MCH representation, time pairing at
output_dat_steps 2); read-only regression on two production LVC ensembles (diagonal-representation set FAIL, its
MCH-representation rerun PASS; numbers in references/scripts_sharc.md). Provenance: generalised from a project's
character-based gate (which needed the model; this one needs only SHARC's outputs).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
from auqlib.sharc_io import read_lis, write_lis_row  # noqa: E402


def representation(traj: Path) -> str:
    """'mch' if the input says surf mch, else 'diag' (SHARC's default: surf sharc / diagonal)."""
    inp = traj / "input"
    if inp.exists():
        for ln in inp.read_text(errors="replace").splitlines():
            f = ln.split()
            if f and f[0].lower() == "surf" and len(f) > 1:
                return "mch" if f[1].lower() == "mch" else "diag"
    return "diag"


def populations(traj: Path, rep: str):
    """(t_fs, P[record, state]) from data_extractor's coeff file of the hopping representation."""
    f = traj / "output_data" / ("coeff_MCH.out" if rep == "mch" else "coeff_diag.out")
    if not f.exists():
        return None, None
    c = np.loadtxt(f, ndmin=2)
    return c[:, 0], c[:, 2::2] ** 2 + c[:, 3::2] ** 2


def check(traj: Path, thr: float = 0.05, rep: str = "auto") -> dict | None:
    rep = representation(traj) if rep == "auto" else rep
    lis = read_lis(traj / "output.lis"); t, P = populations(traj, rep)
    if not lis or t is None:
        return None
    col = 3 if rep == "mch" else 2                       # read_lis: (step, t, diag, mch, Ekin, Epot, Etot)
    hops, flagged = 0, []
    for a, b in zip(lis[:-1], lis[1:]):
        if b[col] != a[col] and b[col] > 0 and a[col] > 0:
            hops += 1
            k = int(np.searchsorted(t, b[1] - 1e-6))      # first record at or after the hop
            if k >= len(t):
                continue
            p = float(P[k, b[col] - 1])
            if p < thr:
                flagged.append(dict(t_fs=b[1], from_state=a[col], to_state=b[col], population=round(p, 4)))
    return dict(traj=str(traj), rep=rep, hops=hops, flagged=flagged)


def run(dirs, thr, max_frac, rep, nlist):
    res = [r for r in (check(Path(d), thr, rep) for d in dirs) if r]
    if not res:
        print("no usable trajectory (need input, output.lis, output_data/coeff_*.out)"); return 3
    n = sum(r["hops"] for r in res); m = sum(len(r["flagged"]) for r in res)
    bad = [r for r in res if r["flagged"]]; frac = m / n if n else 0.0
    print(f"{len(res)} trajectories ({', '.join(sorted({r['rep'] for r in res}))} representation): {n} hops, {m} into states "
          f"with population < {thr:g} ({100 * frac:.1f} %), in {len(bad)} trajectories -> {'PASS' if frac <= max_frac else 'FAIL'} "
          f"(max {100 * max_frac:g} %)")
    for r in bad[:nlist]:
        for f in r["flagged"][:3]:
            print(f"  {Path(r['traj']).name}: t {f['t_fs']:.2f} fs, {f['from_state']} -> {f['to_state']}, population {f['population']}")
    return 0 if frac <= max_frac else 1


def _write(d: Path, rep: str, rows, coeff_t, coeff_P):
    d.mkdir(parents=True); (d / "output_data").mkdir()
    (d / "input").write_text(f"surf {'mch' if rep == 'mch' else 'sharc'}\n")
    with open(d / "output.lis", "w") as f:
        for i, (t, s) in enumerate(rows):
            write_lis_row(f, i, t, s, s, 0.1, 1.0)
    name = "coeff_MCH.out" if rep == "mch" else "coeff_diag.out"
    with open(d / "output_data" / name, "w") as f:
        for t, p in zip(coeff_t, coeff_P):
            amp = np.sqrt(p)
            f.write(f"{t:.4f} {p.sum():.6f} " + " ".join(f"{a:.6f} 0.0" for a in amp) + "\n")


def selftest() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # A: diag rep, two hops into populated states (output_dat_steps 2: records at 0, 0.5, 1.0)
        rows = [(0.0, 1), (0.25, 1), (0.5, 2), (0.75, 2), (1.0, 3)]
        _write(tmp / "A", "diag", rows, [0.0, 0.5, 1.0], [np.array([0.9, 0.1, 0.0]), np.array([0.3, 0.7, 0.0]), np.array([0.1, 0.3, 0.6])])
        # B: diag rep, a hop into a state with 1 % population
        rows = [(0.0, 1), (0.25, 3), (0.5, 3)]
        _write(tmp / "B", "diag", rows, [0.0, 0.25, 0.5], [np.array([0.99, 0.0, 0.01])] * 3)
        # C: MCH rep, legitimate hop
        rows = [(0.0, 2), (0.25, 1)]
        _write(tmp / "C", "mch", rows, [0.0, 0.25], [np.array([0.2, 0.8]), np.array([0.6, 0.4])])
        a, b, c = (check(tmp / x) for x in "ABC")
        ok = a["hops"] == 2 and not a["flagged"] and b["hops"] == 1 and len(b["flagged"]) == 1 and c["rep"] == "mch" and not c["flagged"]
        ok &= run([tmp / "A", tmp / "C"], 0.05, 0.05, "auto", 5) == 0 and run([tmp / "A", tmp / "B"], 0.05, 0.05, "auto", 5) == 1
        ok &= run([tmp / "nothing"], 0.05, 0.05, "auto", 5) == 3
    print("selftest", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--traj", nargs="+", required=True); ap.add_argument("--thr", type=float, default=0.05)
    ap.add_argument("--max-frac", type=float, default=0.05); ap.add_argument("--rep", choices=["auto", "diag", "mch"], default="auto")
    ap.add_argument("--list", type=int, default=10); ap.add_argument("--json")
    a = ap.parse_args()
    rc = run(a.traj, a.thr, a.max_frac, a.rep, a.list)
    if a.json:
        Path(a.json).write_text(json.dumps([check(Path(d), a.thr, a.rep) for d in a.traj], indent=1, default=str) + "\n")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
