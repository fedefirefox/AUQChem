#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Steps whose SHARC dipole matrix (DM) was not computed (SHARC 4.1 restart bug).

SHARC 4.1 does not store ctrl%calc_dipole in restart.ctrl. After every restart (extend, resume, stall watchdog,
requeue, preemption) the unpatched sharc.x stops requesting DM, and output.dat repeats the last dipole matrix for the
rest of that run. Energies, SOC, gradients and overlaps (the dynamics) are unaffected, but any observable built from
SHARC's DM at a step (e.g. a signed state mapping for X-ray snapshots) is wrong there. Fixed by the restart.f90 patch
in patches/sharc of this plugin (calc_dipole = 1 on restart); runs started before the fix keep the stale DM.

A step counts as "no DM" when |DM| equals the previous step's |DM| element by element to 1e-10 (SHARC's phase
tracking flips the signs of the stale copy, so it is not bit-identical; a computed DM changes at every step).

  dm_check.py --traj DIR [--traj DIR ...] [--every N]   per trajectory: steps without DM (and how many of them fall
                                                        on the analysis grid, every N-th step)
  dm_check.py --traj DIR --step K                       exit 3 if step K has no DM (for per-snapshot jobs)
  dm_check.py selftest

Tested 2026-11-23: selftest (stale copy with sign flips detected, computed steps not); production trajectory.
Provenance: generalised from the DM check of a production SHARC + X-ray snapshot project.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
from auqlib.sharc_io import read_outdat  # noqa: E402


def stale_steps(traj: Path, atol: float = 1e-10) -> list[int]:
    st = read_outdat(Path(traj) / "output.dat")["steps"]
    return [b["step"] for a, b in zip(st, st[1:]) if np.allclose(np.abs(a["DM"]), np.abs(b["DM"]), rtol=0, atol=atol)]


def selftest() -> int:
    from auqlib.sharc_io import random_hermitian, write_outdat_header, write_outdat_step
    rng = np.random.default_rng(5)
    n = 4
    D = [np.array([random_hermitian(n, rng, 0.5) for _ in range(3)]) for _ in range(6)]
    sgn = np.diag([1.0, -1.0, 1.0, -1.0])
    D[3] = np.array([sgn @ m @ sgn for m in D[2]])          # restart after step 2: stale copy, phase-tracked signs
    D[4] = np.array([sgn @ m @ sgn for m in D[3]]) * 1.0
    c = np.zeros(n, complex); c[0] = 1
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        with open(d / "output.dat", "w") as f:
            write_outdat_header(f, [n], ["H", "H"], [1837.15, 1837.15])
            for k in range(6):
                write_outdat_step(f, k, np.eye(n), np.eye(n), D[k], np.eye(n), c, 1, 1, np.zeros((2, 3)), np.zeros((2, 3)))
        s = stale_steps(d)
    ok = s == [3, 4]
    print(("ok   " if ok else "FAIL ") + f"stale steps {s} (expected [3, 4])")
    print("dm_check selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main() -> None:
    if sys.argv[1:2] == ["selftest"]:
        sys.exit(selftest())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--traj", type=Path, action="append", required=True)
    ap.add_argument("--step", type=int, help="exit 3 if this step has no DM (one --traj)")
    ap.add_argument("--every", type=int, default=1, help="analysis grid: count stale steps that are multiples of N")
    a = ap.parse_args()
    if a.step is not None:
        if a.step > 0 and a.step in set(stale_steps(a.traj[0])):
            print(f"{a.traj[0].name}: SHARC did not compute DM at step {a.step} (restart bug) - DM-based mapping "
                  "is not possible here")
            sys.exit(3)
        return
    for t in a.traj:
        s = stale_steps(t)
        k = [x for x in s if x % a.every == 0]
        print(f"{t.name}: {len(s)} steps without DM" + (f" (first {s[0]}, last {s[-1]}), {len(k)} on the analysis grid"
                                                        if s else ""))


if __name__ == "__main__":
    main()
