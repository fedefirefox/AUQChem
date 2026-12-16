#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Step 0 -> step 1 consistency of a SHARC trajectory (its first time step).

SHARC carries the coefficients from one step to the next with the MCH overlap matrix S_ij = <i(t0)|j(t1)>
(phase-corrected), so the MCH Hamiltonian of step 1 must be the one of step 0 seen through S, H1 ~ S^+ H0 S, up to
the physical change in one step. In a production SOC ensemble the off-diagonal residual had a median of 8 meV and
99 % below 20 meV over > 2000 later steps (up to 0.24 eV at spin-orbit crossings with meV gaps), but 270-640 meV at
step 0 -> 1 in every trajectory run while the QM wrapper saved the wrong step-0 reference (signs applied twice: the
prepared superposition was scrambled within 0.2 fs, spin-orbit populations jumped by up to 0.94). Also printed: the
largest population change of the diagonal states.

  check_step1.py --traj DIR [--limit-ev 0.1]     exit 0 PASS, 1 FAIL (stop the trajectory), 3 step 1 not written yet
  check_step1.py selftest

Tested 2026-11-23: selftest (consistent step, scrambled overlaps, one step only); production SOC trajectory (PASS,
same residual as the project tool). Provenance: generalised from the step-1 guard of a production SHARC project.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
from auqlib.sharc_io import HARTREE_EV, read_outdat  # noqa: E402

LIMIT_EV = 0.1


def residual(s0: dict, s1: dict) -> float:
    """max |H1 - S^+ H0 S| over the off-diagonal elements (eV), S orthonormalised (polar factor)."""
    u, _, vt = np.linalg.svd(s1["S"])
    S = u @ vt
    X = s1["H"] - S.conj().T @ s0["H"] @ S
    np.fill_diagonal(X, 0.0)
    return float(np.abs(X).max() * HARTREE_EV)


def check(traj: Path, limit_ev: float = LIMIT_EV) -> tuple[int, str]:
    steps = read_outdat(traj / "output.dat", max_steps=2)["steps"] if (traj / "output.dat").exists() else []
    if len(steps) < 2:
        return 3, "step 1 not written yet"
    r = residual(steps[0], steps[1])
    dp = float(np.abs(np.abs(steps[1]["coeff_diag"]) ** 2 - np.abs(steps[0]["coeff_diag"]) ** 2).max())
    ok = r < limit_ev
    msg = (f"step 0 -> 1: |H1 - S^+ H0 S| (off-diagonal) {r * 1000:.0f} meV (limit {limit_ev * 1000:.0f}), "
           f"largest population change {dp:.3f}: "
           + ("PASS" if ok else "FAIL: SHARC's step-1 overlaps do not belong to the step-0 states (prepared "
                                "superposition scrambled at the first step; check the step-0 overlap reference)"))
    return (0 if ok else 1), msg


def selftest() -> int:
    from auqlib.sharc_io import random_hermitian, write_outdat_header, write_outdat_step
    rng = np.random.default_rng(11)
    n = 6
    H0 = random_hermitian(n, rng, 0.01) + np.diag(np.linspace(0, 0.3, n))
    Q, _ = np.linalg.qr(rng.normal(size=(n, n)))
    S = Q * 0.999                                                      # nearly unitary overlap
    H1 = Q.T @ H0 @ Q + random_hermitian(n, rng, 1e-5)                 # one physical step: tiny change
    c = np.zeros(n, complex); c[0] = 1
    res = []
    for name, steps, expect in [("consistent step", [(H0, np.eye(n)), (H1, S)], 0),
                                ("scrambled overlaps", [(H0, np.eye(n)), (H1, np.diag(rng.choice([-1., 1.], n)) @ np.eye(n)[::-1])], 1),
                                ("one step only", [(H0, np.eye(n))], 3)]:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            with open(d / "output.dat", "w") as f:
                write_outdat_header(f, [n], ["H", "H"], [1837.15, 1837.15])
                for k, (H, Sk) in enumerate(steps):
                    write_outdat_step(f, k, H, np.eye(n), np.zeros((3, n, n)), Sk, c, 1, 1, np.zeros((2, 3)), np.zeros((2, 3)))
            rc, msg = check(d)
        print(("ok   " if rc == expect else "FAIL ") + f"{name}: exit {rc} | {msg}")
        res.append(rc == expect)
    print("check_step1 selftest:", "PASS" if all(res) else "FAIL")
    return 0 if all(res) else 1


def main() -> None:
    if sys.argv[1:2] == ["selftest"]:
        sys.exit(selftest())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--traj", type=Path, required=True)
    ap.add_argument("--limit-ev", type=float, default=LIMIT_EV)
    a = ap.parse_args()
    rc, msg = check(a.traj, a.limit_ev)
    print(msg)
    sys.exit(rc)


if __name__ == "__main__":
    main()
