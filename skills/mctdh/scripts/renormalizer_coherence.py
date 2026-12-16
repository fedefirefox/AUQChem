#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""MCTDH-type engine for a core-hole coherence with Renormalizer (TDVP-MPS, Apache-2.0; github shuaigroup/Renormalizer):
two uncoupled core-excited states A, B, coherent (impulsive Condon) launch. AUQChem mctdh skill; install:
setup_dynamics_env.sh; lessons (no MPS surgery, expand the bond dimension once, chi sign): references/packages_and_setup.md.

Model (dimensionless S0 normal coordinates q_i, eV in the parameter files, a.u. inside Renormalizer):
    H = sum_i 1/2 w_i p_i^2 + sum_{s in A,B} |s><s| V_s(q),   V_s = polynomial sum of products
    (model JSON from fit_sop_model.py: omega_eV, states, pot{gs, A, B}: [[coef_eV, [powers]], ...])
Initial state: electronic (|A> + |B>)/sqrt(2) x chi0(q), chi0 = S0 vibrational ground state (imaginary-time TDVP).
Observable: chi12(t) = <psi| a+_A a_B |psi> = <chi_A(t)|chi_B(t)>, purity = 1/2 + 2|chi12|^2 (norms 1/2 each).
    python renormalizer_coherence.py test          T9: 2 displaced oscillators (2 modes) vs the analytic overlap (~5 s)
    python renormalizer_coherence.py run --model model.json --out DIR [--tmax 10 --dt 0.02 --nbas 40 --bond 16]
Run with the Python of the venv built by setup_dynamics_env.sh.
Tested 18 Nov 2026 (Renormalizer commit 3507afde, numpy 2.2, scipy 1.15): T9 PASS; on the published N2O stretch model it
agrees with the exact grid on the identical polynomial to |d chi12| <= 2e-3 (~15 s).
Provenance: generalised from the MPS-dynamics tool of an open-code core-hole-coherence reproduction project.
"""
import argparse
import json
import logging
import os

import numpy as np

logging.disable(logging.INFO)
from renormalizer.model import Model, basis as ba          # noqa: E402
from renormalizer.model.op import Op                        # noqa: E402
from renormalizer.mps import Mps, Mpo                       # noqa: E402
from renormalizer.utils import EvolveConfig, CompressConfig, CompressCriteria, EvolveMethod  # noqa: E402
from renormalizer.utils.constant import ev2au, fs2au        # noqa: E402

HBAR_EVFS = 0.6582119569


def poly_ops(terms, modes, factor_ev, eop=None):
    """terms: list of (coef_eV, (n1, n2, ...)) -> Ops; x^n in dimensionless q (BasisSHO x is mass-weighted: q*sqrt(1/w))."""
    ops = []
    for c, powers in terms:
        op = None
        for m, n in zip(modes, powers):
            if n == 0:
                continue
            o = Op(f"x^{n}" if n > 1 else "x", m["name"])
            op = o if op is None else op * o
        coef = c * factor_ev * ev2au * np.prod([m["w"] ** (0.5 * n) for m, n in zip(modes, powers)])
        if op is None:
            op = Op.identity(modes[0]["name"])
        op = op * coef
        if eop is not None:
            op = eop * op
        ops.append(op)
    return ops


def build(modes, pots, nbas, with_e=True):
    """modes: [{name, w (a.u.)}]; pots: {state: [(coef_eV, powers)]}; BasisSHO uses mass-weighted x, so x = q / sqrt(w)."""
    ham = []
    for m in modes:
        ham.append(Op("p^2", m["name"], 0.5))
    basis = []
    if with_e:
        states = list(pots)
        basis.append(ba.BasisMultiElectron(states, [0] * len(states)))
        for s, terms in pots.items():
            ham += poly_ops(terms, modes, 1.0, Op(r"a^\dagger a", [s, s]))
    else:
        (s, terms), = pots.items()
        ham += poly_ops(terms, modes, 1.0)
    for m in modes:
        basis.append(ba.BasisSHO(m["name"], m["w"], nbas, dvr=False))
    return Model(basis, ham)


def relax_launch(modes, s0_terms, states, nbas, bond, dtau_fs=0.05, nmax=600, tol=1e-9):
    """Coherent launch without MPS surgery: |psi> = (|A> + |B>)/sqrt(2) (x) chi0, with chi0 from imaginary-time
    evolution under H_relax = sum_s |s><s| (T + V_S0) (electronic part untouched). Returns (mps, zero-point energy eV)."""
    model_r = build(modes, {s: s0_terms for s in states}, nbas)
    mpo_r = Mpo(model_r)
    mps = Mps.hartree_product_state(model_r, condition={states[0]: [2 ** -0.5] * len(states)})
    mps.evolve_config = EvolveConfig(EvolveMethod.tdvp_ps)
    mps.compress_config = CompressConfig(CompressCriteria.fixed, max_bonddim=bond)
    mps = mps.expand_bond_dimension(mpo_r, include_ex=False)   # TDVP-PS cannot grow the bond dimension itself
    e_old = float(mps.expectation(mpo_r))
    for it in range(nmax):
        mps = mps.evolve(mpo_r, -1j * dtau_fs * fs2au)
        mps.normalize("mps_and_coeff")
        e = float(mps.expectation(mpo_r))
        if abs(e - e_old) < tol:
            break
        e_old = e
    return mps, e / ev2au


def evolve(model, mps, tmax_fs, dt_fs, bond):
    mpo = Mpo(model)
    coh = Mpo(model, Op(r"a^\dagger a", [model.basis[0].dofs[0], model.basis[0].dofs[1]]))
    mps.evolve_config = EvolveConfig(EvolveMethod.tdvp_ps)
    mps.compress_config = CompressConfig(CompressCriteria.fixed, max_bonddim=bond)
    if max(mps.bond_dims) < 2:                                 # expand once (re-expanding an expanded MPS asserts)
        mps = mps.expand_bond_dimension(mpo, include_ex=False)
    ts, chi = [0.0], [complex(mps.expectation(coh))]
    for n in range(int(round(tmax_fs / dt_fs))):
        mps = mps.evolve(mpo, dt_fs * fs2au)
        ts.append((n + 1) * dt_fs)
        chi.append(complex(mps.expectation(coh)))
    # <psi| a+_A a_B |psi> = <chi_A|chi_B> = chi12 directly (checked against the exact grid, 18 Nov 2026:
    # Im chi12 < 0 first, as e^{-i dE t} and SM Fig. S2; an earlier extra conj() flipped the sign)
    return np.array(ts), np.array(chi)


def run_test():
    """Two modes (w = 0.16, 0.27 eV), S0 harmonic; A/B linear shifts; compare |chi12| with the analytic overlap."""
    w = [0.16, 0.27]
    modes = [dict(name="q1", w=w[0] * ev2au), dict(name="q2", w=w[1] * ev2au)]
    harm = [(0.5 * w[0], (2, 0)), (0.5 * w[1], (0, 2))]
    k_a, k_b = [0.10, 0.05], [-0.05, 0.30]
    pots = {"A": harm + [(k_a[0], (1, 0)), (k_a[1], (0, 1))],
            "B": harm + [(k_b[0], (1, 0)), (k_b[1], (0, 1))]}
    model = build(modes, pots, 30)
    mps, e0 = relax_launch(modes, harm, ["A", "B"], 30, 8)
    ts, chi = evolve(model, mps, 6.0, 0.02, 8)
    S2 = np.prod([np.exp(-((k_b[i] - k_a[i]) / w[i]) ** 2 * (1 - np.cos(w[i] * ts / HBAR_EVFS))) for i in range(2)],
                 axis=0)
    err = np.max(np.abs((2 * np.abs(chi)) ** 2 - S2))
    print(f"T9 Renormalizer: E0(S0) = {e0:.5f} eV (exact {0.5 * sum(w):.5f}); max | |S|^2 - analytic | = {err:.2e} "
          f"-> {'PASS' if err < 1e-3 else 'FAIL'}")
    return err < 1e-3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["test", "run"])
    ap.add_argument("--model")
    ap.add_argument("--out")
    ap.add_argument("--tmax", type=float, default=10.0)
    ap.add_argument("--dt", type=float, default=0.02)
    ap.add_argument("--nbas", type=int, default=40)
    ap.add_argument("--bond", type=int, default=16)
    a = ap.parse_args()
    if a.mode == "test":
        raise SystemExit(0 if run_test() else 1)
    M = json.load(open(a.model))
    modes = [dict(name=f"q{i + 1}", w=wv * ev2au) for i, wv in enumerate(M["omega_eV"])]
    states = M.get("states", [k for k in M["pot"] if k != "gs"])
    model = build(modes, {s: [tuple((c, tuple(p))) for c, p in M["pot"][s]] for s in states}, a.nbas)
    mps, e0 = relax_launch(modes, [tuple((c, tuple(p))) for c, p in M["pot"]["gs"]], states, a.nbas, a.bond)
    ts, chi = evolve(model, mps, a.tmax, a.dt, a.bond)
    os.makedirs(a.out, exist_ok=True)
    pur = 0.5 + 2 * np.abs(chi) ** 2
    np.savetxt(os.path.join(a.out, "renorm.csv"), np.column_stack([ts, chi.real, chi.imag, np.abs(chi), pur]),
               delimiter=",", header="t_fs,chi_re,chi_im,chi_abs,purity", comments="")
    json.dump(dict(e0_eV=e0, nbas=a.nbas, bond=a.bond, dt_fs=a.dt), open(os.path.join(a.out, "renorm.json"), "w"))
    print(f"Renormalizer: zero-point energy {e0:.4f} eV; purity at 2/4/7 fs: "
          f"{[round(float(np.interp(x, ts, pur)), 3) for x in (2, 4, 7)]}")


if __name__ == "__main__":
    main()
