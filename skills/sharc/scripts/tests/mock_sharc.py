#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""A fake sharc.x for testing run_trajectory.slurm without SHARC, OpenMolcas or a cluster.

  mock_sharc.py input                 run (or continue, if the input starts with 'restart') a 3-singlet trajectory
  mock_sharc.py --setup-step0 DIR     write prep/QM.out, coeff_mch, coeff and prep/restart_seed/ for MOCK_MODE=step0

MOCK_MODE: finish | jump (Etot +0.3 eV at step 5) | failat (QM failure while computing step 4, every run) |
stall (first run hangs after step 2) | badctrl (restart.ctrl with garbage army_ants) | step0 (diagonal-basis phases:
coeff read from ./coeff, U with LAPACK-like phases) | handoff (S0 with a 1.5 eV gap). MOCK_STEP_SEC: time per step.
Writes output.lis, output.dat (auqlib.sharc_io format), restart.ctrl after step 0, restart/MOLCAS.1.JobIph.<step>.
Tested 2026-11-23 through tests/test_runner_mock.sh. Provenance: written for the AUQChem runner test.
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.environ.get("AUQ_LIB") or str(Path(__file__).resolve().parents[4] / "lib"))
import numpy as np  # noqa: E402

from auqlib.sharc_io import (HARTREE_EV, random_hermitian, read_lis, write_lis_row, write_outdat_header,  # noqa: E402
                      write_outdat_step, write_qmout)

N = 3
PHI = np.array([0.0, 1.0, 2.0])


def model(mode):
    gap = 1.5 if mode == "handoff" else 0.3
    H = np.diag([0.0, gap / HARTREE_EV, (gap + 0.2) / HARTREE_EV]).astype(complex)
    DM = np.array([random_hermitian(N, np.random.default_rng(c), 0.5) for c in range(3)])
    U = np.diag(np.exp(1j * PHI)) if mode == "step0" else np.eye(N, dtype=complex)
    return H, DM, U


def ctrl(bad: bool) -> str:
    lines = ["2", "<traj>", "0", "0", "0", "2 ! eeom", "1 ! neom", "0 ! calc_phases", "-1", "-1", "-1", "1", "0",
             "0", "1 ! hopping_procedure", "F", "300.0", "1.0", "1", "21845" if bad else "0", "0 ! thermostat"]
    return "\n".join(lines) + "\n"


def setup_step0(d: Path) -> None:
    H, DM, _ = model("step0")
    (d / "prep" / "restart_seed").mkdir(parents=True, exist_ok=True)
    (d / "prep" / "restart_seed" / "MOLCAS.1.JobIph.0").write_text("seed\n")
    write_qmout(d / "prep" / "QM.out", [N], H, DM, natom=2)
    c = np.array([0.6, 0.8j, 0.0])
    for f in ("coeff_mch", "coeff"):           # coeff = c_mch: wrong in SHARC's (phased) diagonal basis
        (d / f).write_text("".join(f"{z.real: .16e} {z.imag: .16e}\n" for z in c))


def main() -> int:
    if sys.argv[1] == "--setup-step0":
        setup_step0(Path(sys.argv[2])); return 0
    mode = os.environ.get("MOCK_MODE", "finish")
    dt_step = float(os.environ.get("MOCK_STEP_SEC", "0.2"))
    inp = Path(sys.argv[1]).read_text().splitlines()
    kv = {ln.split()[0]: ln.split()[1:] for ln in inp if ln.split()}
    tmax, dt = float(kv["tmax"][0]), float(kv["stepsize"][0])
    restart = inp[0].strip() == "restart"
    runs = int(Path(".mock_runs").read_text()) + 1 if Path(".mock_runs").exists() else 1
    Path(".mock_runs").write_text(str(runs))
    H, DM, U = model(mode)
    c = np.array([1.0, 0, 0], complex)
    if Path("coeff").exists():
        c = np.array([complex(float(x.split()[0]), float(x.split()[1])) for x in Path("coeff").read_text().splitlines()])
    rows = read_lis("output.lis") if restart else []
    start = rows[-1][0] + 1 if rows else 0
    if start == 0:
        Path("output.lis").write_text("#  mock output.lis\n")
        with open("output.dat", "w") as f:
            write_outdat_header(f, [N], ["H", "H"], [1837.15, 1837.15])
    Path("restart").mkdir(exist_ok=True)
    smch = 1 if mode == "handoff" else 2
    k = start
    while k * dt <= tmax + 1e-9:
        if mode == "failat" and k == 4:
            m = Path(os.environ["SCRATCH_ROOT"]) / "traj" / "master"
            m.mkdir(parents=True, exist_ok=True)
            (m / "MOLCAS.out").write_text("... RASSCF: No convergence after 200 iterations\n--- Stop Module: rasscf\n")
            (m / "MOLCAS.input").write_text("&RASSCF\n")
            sys.stderr.write("QM call failed\n"); return 1
        if mode == "stall" and runs == 1 and k == 3:
            time.sleep(3600)
        time.sleep(dt_step)
        epot = 4.0 + (0.3 if mode == "jump" and k >= 5 else 0.0)
        with open("output.lis", "a") as f:
            write_lis_row(f, k, k * dt, smch, smch, 0.5, epot)
        with open("output.dat", "a") as f:
            write_outdat_step(f, k, H, U, DM, np.eye(N), c, smch, smch, np.full((2, 3), 0.01 * k), np.full((2, 3), 1e-4))
        Path(f"restart/MOLCAS.1.JobIph.{k}").write_text("x\n")
        if k == start and not Path("restart.ctrl").exists():
            Path("restart.ctrl").write_text(ctrl(mode == "badctrl"))
            Path("restart.traj").write_text("x\n")
        k += 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
