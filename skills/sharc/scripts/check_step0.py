#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Verify that SHARC's step-0 MCH states are the states a prepared (coherent) initial state was built for.

Compares output.dat step 0 (H with SOC, dipoles) with the prepared single point (QM.out of the same geometry):
energies, dipoles and SOC must agree up to the relative signs of the spin-free MCH states. Those signs are arbitrary
(XMS-CASPT2 at SHARC's step 0 can return a state with the opposite sign) and are absorbed into the coefficients,
c_k -> p_k c_k. Then the wavefunction: SHARC's step-0 MCH coefficients U c_diag must equal the sign-corrected
prepared coefficients. SHARC's diagonal basis has LAPACK's eigenvector phases, so with --fix a mismatch is repaired
by writing coeff = U_SHARC^+ c_MCH (exit 2: restart the trajectory from step 0, once or twice at most).

  check_step0.py --traj DIR [--fix] [--prepared prep/QM.out] [--coeff-mch coeff_mch] [--coeff coeff]
      exit 0 PASS; 1 FAIL (other states than prepared: drop this initial condition); 2 FIXED (rerun step 0);
      3 output.dat has no complete step yet
  check_step0.py selftest

Inputs (relative to DIR unless absolute): output.dat (SHARC ASCII), the prepared QM.out, coeff_mch (prepared MCH
coefficients in SHARC component order, one 're im' line per component). Without coeff_mch only the states are checked.

Tested 2026-11-23: selftest (sign flips absorbed -> PASS; diagonal-basis phase mismatch -> FAIL, --fix -> exit 2,
rerun with the rewritten coeff -> PASS; different states -> FAIL), and on a production SOC trajectory (PASS).
Provenance: generalised from the step-0 check of a production SO-XMS-CASPT2 SHARC project (coherent launch).
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
from auqlib.sharc_io import (HARTREE_EV, read_outdat, read_qmout, recover_signs, relative_residual,  # noqa: E402
                      sf_from_components, sf_index, sharc_components, sign_edges, to_molcas)


def read_coeff(path: Path) -> np.ndarray:
    return np.array([complex(float(x.split()[0]), float(x.split()[1])) for x in path.read_text().splitlines() if x.strip()])


def check(traj: Path, fix=False, prepared="prep/QM.out", coeff_mch="coeff_mch", coeff="coeff",
          tol_dip=1e-3, tol_e_ev=1e-3) -> tuple[int, str]:
    rp = lambda p: Path(p) if Path(p).is_absolute() else traj / p  # noqa: E731
    if not (traj / "output.dat").exists():
        return 3, "no output.dat yet"
    od = read_outdat(traj / "output.dat", max_steps=1)
    if not od["steps"]:
        return 3, "output.dat has no complete step yet"
    s0, states = od["steps"][0], od["header"]["states"]
    prep = read_qmout(rp(prepared))
    Dp = sf_from_components(to_molcas(prep["DM"], states), states)
    Ds = sf_from_components(to_molcas(s0["DM"], states), states)
    Hp, Hs = to_molcas(prep["H"], states), to_molcas(s0["H"], states)
    for M in (Hp, Hs):
        np.fill_diagonal(M, 0.0)
    p, worst, missing, _ = recover_signs(sum(states), sign_edges(states, Dp, Ds, Hp, Hs))
    res_d = relative_residual(np.real(Ds), np.real(Dp * p[None, :, None] * p[None, None, :]))
    dd = np.diag(s0["H"]).real - np.diag(prep["H"]).real
    de = float(np.abs(dd - dd.mean()).max() * HARTREE_EV)
    msg = [f"relative signs SHARC/prepared: {p.astype(int).tolist()}  dipole residual {res_d:.1e}  "
           f"energy spread {de:.2e} eV  unconnected {missing}"]
    if res_d > tol_dip or de > tol_e_ev or missing:
        msg.append("FAIL: SHARC's step-0 states differ from the prepared ones (energies/dipoles/SOC do not match even "
                   "after sign changes); use another initial condition")
        return 1, "\n".join(msg)
    if np.any(p != p[0]):
        msg.append("same states as prepared; the sign flips are absorbed into the coefficients")
    cm = rp(coeff_mch)
    if cm.exists():
        sfi = sf_index(states)
        c_prep = np.array([p[sfi[(mi, s)]] for mi, s, _ in sharc_components(states)]) * read_coeff(cm)
        c_sharc = s0["U"] @ s0["coeff_diag"]
        ov = abs(np.vdot(c_prep, c_sharc))
        msg.append(f"wavefunction overlap |<prepared|SHARC step 0>| = {ov:.6f}")
        if ov < 1 - 1e-6:
            if not fix:
                msg.append("FAIL: SHARC's step-0 wavefunction is not the prepared superposition (diagonal-basis phases)")
                return 1, "\n".join(msg)
            c_new = s0["U"].conj().T @ c_prep
            with open(rp(coeff), "w") as g:
                for z in c_new:
                    g.write(f"{z.real: .16e} {z.imag: .16e}\n")
            dpop = np.abs(np.abs(c_new) ** 2 - np.abs(s0["coeff_diag"]) ** 2).max()
            msg.append(f"FIXED: coeff rewritten in SHARC's diagonal basis (max population change {dpop:.1e}) -> "
                       "restart from step 0")
            return 2, "\n".join(msg)
    msg.append("PASS: the prepared initial state is SHARC's own step-0 wavefunction" if cm.exists()
               else "PASS: same states as prepared (no coeff_mch: wavefunction not checked)")
    return 0, "\n".join(msg)


# ----------------------------------------------------------------------------- self-test
def selftest() -> int:
    from auqlib.sharc_io import nmstates, random_hermitian, write_outdat_header, write_outdat_step, write_qmout
    rng = np.random.default_rng(3)
    states = [2, 0, 1]
    n = nmstates(states)
    comps = sharc_components(states); sfi = sf_index(states)
    H = random_hermitian(n, rng, 0.02) + np.diag(np.linspace(0, 0.2, n))
    # a physical SOC/dipole structure is not needed for the sign logic, only the p_i p_j transformation
    D = np.array([random_hermitian(n, rng, 0.5) for _ in range(3)])
    p = np.array([1.0, -1.0, -1.0]); pc = np.array([p[sfi[(c[0], c[1])]] for c in comps])
    ezero = -100.0
    Hs = H * pc[:, None] * pc[None, :]                      # output.dat: relative to ezero; QM.out: absolute
    Ds = D * pc[None, :, None] * pc[None, None, :]
    c_mch = rng.normal(size=n) + 1j * rng.normal(size=n); c_mch /= np.linalg.norm(c_mch)
    w, U = np.linalg.eigh(Hs)
    U = U * np.exp(1j * rng.uniform(0, 2 * np.pi, n))[None, :]        # LAPACK-like arbitrary phases
    results = []

    def run(name, coeff_diag, U_out, Hout, fix, expect):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "prep").mkdir()
            write_qmout(d / "prep" / "QM.out", states, H + ezero * np.eye(n), D)
            (d / "coeff_mch").write_text("".join(f"{z.real: .16e} {z.imag: .16e}\n" for z in c_mch))
            with open(d / "output.dat", "w") as f:
                write_outdat_header(f, states, ["H", "H"], [1837.15, 1837.15], ezero=ezero)
                write_outdat_step(f, 0, Hout, U_out, Ds, np.eye(n), coeff_diag, 1, 1, np.zeros((2, 3)), np.zeros((2, 3)))
            rc, msg = check(d, fix=fix)
            new = read_coeff(d / "coeff") if (d / "coeff").exists() else None
        ok = rc == expect
        print(("ok   " if ok else "FAIL ") + f"{name}: exit {rc} (expected {expect}) | {msg.splitlines()[-1]}")
        results.append(ok)
        return new

    c_target = pc * c_mch                                   # prepared state in SHARC's sign convention
    good = U.conj().T @ c_target
    run("sign flips absorbed, consistent coefficients", good, U, Hs, False, 0)
    bad_phase = good * np.exp(1j * np.array([0.0, 0.7, 0, 0, 1.3]))
    run("diagonal-basis phase mismatch", bad_phase, U, Hs, False, 1)
    new = run("phase mismatch with --fix", bad_phase, U, Hs, True, 2)
    run("rerun with the rewritten coeff", new, U, Hs, False, 0)
    Hwrong = Hs + np.diag(rng.normal(0, 0.01, n))
    run("different states (energies)", good, U, Hwrong, False, 1)
    ok = all(results)
    print("check_step0 selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main() -> None:
    if sys.argv[1:2] == ["selftest"]:
        sys.exit(selftest())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--traj", type=Path, required=True)
    ap.add_argument("--fix", action="store_true", help="rewrite coeff in SHARC's diagonal basis if only phases differ")
    ap.add_argument("--prepared", default="prep/QM.out")
    ap.add_argument("--coeff-mch", default="coeff_mch")
    ap.add_argument("--coeff", default="coeff")
    ap.add_argument("--tol-dipole", type=float, default=1e-3, help="relative dipole residual (default 1e-3)")
    ap.add_argument("--tol-energy", type=float, default=1e-3, help="energy spread in eV (default 1e-3)")
    a = ap.parse_args()
    rc, msg = check(a.traj, a.fix, a.prepared, a.coeff_mch, a.coeff, a.tol_dipole, a.tol_energy)
    print(msg)
    sys.exit(rc)


if __name__ == "__main__":
    main()
