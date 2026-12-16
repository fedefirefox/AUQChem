#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Renormalizer engines (Apache-2.0; github shuaigroup/Renormalizer) for a vibronic-coupling model JSON of
vc_wavepacket.py: TDVP-MPS (TD-DMRG) or a tree tensor network state (TTNS = the ML-MCTDH wavefunction format), both
with the projector-splitting TDVP integrator (TDVP-PS) at a fixed bond dimension. AUQChem mctdh skill; lessons:
references/benchmark_pyrazine.md and references/packages_and_setup.md.

Mapping: BasisMultiElectron(states) + BasisSHO(mode, w, n) per mode; BasisSHO's x is mass-weighted, so q^k = w^(k/2) x^k;
    w/2 (p^2 + q^2) -> 1/2 p_x^2 + w^2/2 x^2; atomic units inside, eV/fs outside.
Bond dimension: expand the Hartree product once (expand_bond_dimension / expand_bond_dimension_general), since TDVP-PS
    cannot grow it. Tree: electronic node at the root and a binary tree of contracted single-mode SPFs ("elroot"), or
    Renormalizer's binary/ternary MCTDH trees. Site / leaf order: --order (strongly coupled modes next to each other).
    Choose the tree by size: binary for a few modes; elroot is the tree run at 24 modes (binary was not run there).
    On 4-mode pyrazine at M = 20 elroot is 5e-3 from exact against 3e-4 for binary; its a(t)-vs-a(2t)
    self-consistency (0.019 vs 8e-4) flags it. [validated 15 Dec 2026, 4-mode pyrazine, M = 20]
Overlaps: Mps.dot does not conjugate (<a|b> = a.conj().dot(b)); TTNS.overlap(bra) = <bra|self>.
Output npz: t, P (diabatic), C = <Psi(0)|Psi(t)>, C2 = <Psi*(t)|Psi(t)> = a(2t), E; json: cost, final bond dims,
    edge population of the top two HO functions per mode and <n> per mode (basis adequacy), and the self-consistency
    max ||a(t)| - |a(2t) trick|| (equal for the exact wavefunction; a convergence indicator of an approximate one: quote it
    with any a(2t)-based comparison).

    python vc_renormalizer.py selftest                    (~5 s; needs renormalizer, e.g. via setup_dynamics_env.sh)
    python vc_renormalizer.py run model.json --engine mps|ttns --nbas 32 32 24 20 --M 20 --tf 120 --dt 0.25 --out X
Tested 15 Dec 2026 (Renormalizer commit 3507afde): selftest PASS (P, a(t), a(2t) and the a(t)-vs-a(2t) self-consistency vs the exact engine). The
benchmark numbers in references/benchmark_pyrazine.md came from the project version of this driver (same calls):
4-mode pyrazine, basis 32 32 24 20, 0-120 fs: MPS M = 20 / 40 within 3e-4 / 2e-4 of exact; tree TN M = 20 within 4e-4
(stage 1 used Renormalizer's binary tree with the electronic site as a leaf, the 24-mode runs the "elroot" tree).
Provenance: generalised from the tools of an open-code pyrazine MCTDH benchmark.
"""
import argparse
import json
import logging
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vc_wavepacket import TEST_OP, Exact, VCModel   # noqa: E402

logging.disable(logging.INFO)
from renormalizer.model import Model, Op, basis as ba            # noqa: E402
from renormalizer.mps import Mps, Mpo                              # noqa: E402
from renormalizer.mps.mps import expand_bond_dimension_general     # noqa: E402
from renormalizer.tn import BasisTree, TTNO, TTNS, TreeNodeBasis   # noqa: E402
from renormalizer.utils import CompressConfig, CompressCriteria, EvolveConfig, EvolveMethod  # noqa: E402
from renormalizer.utils.constant import ev2au, fs2au                # noqa: E402


def rn_terms(m: VCModel):
    w = m.omega * ev2au
    terms = []
    for i, name in enumerate(m.modes):
        terms += [Op("p^2", name, 0.5), Op("x^2", name, 0.5 * w[i] ** 2)]
    for c, b, k, ops in m.terms:
        e = Op(r"a^\dagger a", m.states[b]) if b == k else Op(r"a^\dagger a", [m.states[b], m.states[k]])
        fac = c * ev2au
        if not ops:
            terms.append(e * fac)
            continue
        sym, dofs = [], []
        for i, p in ops:
            sym.append("x" if p == 1 else f"x^{p}")
            dofs.append(m.modes[i])
            fac *= w[i] ** (p / 2)
        terms.append(e * Op(" ".join(sym), dofs) * fac)
    return terms


def run(m: VCModel, engine, nbas, M, tf, dt, dtout, tree="elroot", order=None):
    w = m.omega * ev2au
    basis = [ba.BasisMultiElectron(m.states, [0] * m.nstates)] + \
        [ba.BasisSHO(n, w[i], int(nbas[i])) for i, n in enumerate(m.modes)]
    if order:
        assert sorted(order) == sorted(m.modes)
        basis = [basis[0]] + [basis[1 + m.modes.index(n)] for n in order]
    terms, cond, st = rn_terms(m), {m.states[m.init_state]: 1}, m.states
    if engine == "mps":
        rm = Model(basis, terms)
        H = Mpo(rm)
        psi = Mps.hartree_product_state(rm, condition=cond)
        psi0 = psi.copy()
        psi.compress_config = CompressConfig(CompressCriteria.fixed, max_bonddim=M)
        psi = psi.expand_bond_dimension(H, include_ex=False)
        ops = [Mpo(rm, Op(r"a^\dagger a", s)) for s in st]
        ovl, c2 = (lambda x: complex(psi0.conj().dot(x))), (lambda x: complex(x.dot(x)))
        rdm = lambda x: {basis[i].dofs[0]: r for i, r in x.calc_1site_rdm().items() if i > 0}
    else:
        if tree == "elroot":
            root = TreeNodeBasis([basis[0]])
            root.add_child(BasisTree.binary_mctdh(basis[1:], contract_primitive=True).root)
            bt = BasisTree(root)
        else:
            bt = getattr(BasisTree, f"{tree}_mctdh")(basis, contract_primitive=True)
        H = TTNO(bt, terms)
        psi = TTNS(bt, cond)
        psi0 = psi.copy()
        psi.compress_config = CompressConfig(CompressCriteria.fixed, max_bonddim=M)
        psi = expand_bond_dimension_general(psi, H, ex_mps=None)
        ops = [TTNO(bt, Op(r"a^\dagger a", s)) for s in st]
        ovl = lambda x: complex(x.overlap(psi0))

        def c2(x):
            xc = x.copy()
            for node in xc.node_list:
                node.tensor = node.tensor.conj()
            return complex(x.overlap(xc))
        rdm = lambda x: x.calc_1dof_rdm([b.dofs[0] for b in basis[1:]])
    psi.evolve_config = EvolveConfig(EvolveMethod.tdvp_ps)
    rec = dict(t=[], P=[], C=[], C2=[], E=[])

    def record(t, x):
        rec["t"].append(t)
        rec["P"].append([float(np.real(x.expectation(o))) for o in ops])
        rec["C"].append(ovl(x))
        rec["C2"].append(c2(x))
        rec["E"].append(float(np.real(x.expectation(H))) / ev2au)
    t0 = time.time()
    record(0.0, psi)
    nsub = int(round(dtout / dt))
    for it in range(int(round(tf / dtout))):
        for _ in range(nsub):
            psi = psi.evolve(H, dt * fs2au)
        record((it + 1) * dtout, psi)
    out = {k: np.array(v) for k, v in rec.items()}
    t2 = 2 * out["t"]
    msk = t2 <= out["t"][-1]
    selfcons = (float(np.abs(np.interp(t2[msk], out["t"], np.abs(out["C"])) - np.abs(out["C2"][msk])).max())
                if msk.sum() > 1 else None)
    r = rdm(psi)
    diag = {n: np.real(np.diag(np.asarray(r[n]))) for n in m.modes}
    meta = dict(engine=engine, tree=tree if engine == "ttns" else None, nbas=list(map(int, nbas)), M=M, dt=dt,
                wall_s=time.time() - t0, bond_dims=list(map(int, np.ravel(psi.bond_dims))),
                self_consistency_absa_direct_vs_a2t=selfcons,
                edge_top2_final={n: float(d[-2:].sum()) for n, d in diag.items()},
                n_mean_final={n: float((np.arange(len(d)) * d).sum()) for n, d in diag.items()})
    return out, meta


def selftest():
    m = VCModel.from_op(TEST_OP, init_state=1, name="test")
    ref = Exact(m, (16, 14)).run(6.0, 0.5)
    ok = True
    for eng in ("mps", "ttns"):
        out, meta = run(m, eng, (16, 14), 14, 6.0, 0.1, 0.5)
        dp, dc = float(np.abs(out["P"] - ref["P"]).max()), float(np.abs(out["C"] - ref["C"]).max())
        dc2 = float(np.abs(out["C2"] - ref["C2"]).max())
        good = dp < 1e-6 and dc < 1e-4 and dc2 < 1e-4 and meta["self_consistency_absa_direct_vs_a2t"] < 1e-6
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  {eng.upper()} vs exact (2 states, 2 modes, 6 fs): max|dP| {dp:.1e}, "
              f"max|dC| {dc:.1e}, max|dC2| (a(2t)) {dc2:.1e}, self-consistency "
              f"{meta['self_consistency_absa_direct_vs_a2t']:.1e}", flush=True)
    print("selftest", "PASS" if ok else "FAIL")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("selftest")
    p = sp.add_parser("run")
    p.add_argument("model")
    p.add_argument("--engine", choices=["mps", "ttns"], required=True)
    p.add_argument("--nbas", type=int, nargs="+", required=True)
    p.add_argument("--M", type=int, required=True)
    p.add_argument("--tree", default="elroot", choices=["elroot", "binary", "ternary"],
                   help="binary for a few modes (4-mode pyrazine: binary 3e-4, elroot 5e-3 from exact); elroot was run at 24")
    p.add_argument("--order", default=None, help="comma-separated mode names")
    p.add_argument("--tf", type=float, default=120.0)
    p.add_argument("--dt", type=float, default=0.25)
    p.add_argument("--dtout", type=float, default=0.5)
    p.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.cmd == "selftest":
        sys.exit(0 if selftest() else 1)
    m = VCModel.from_json(a.model)
    nbas = a.nbas * m.nmodes if len(a.nbas) == 1 else a.nbas
    out, meta = run(m, a.engine, nbas, a.M, a.tf, a.dt, a.dtout, a.tree, a.order.split(",") if a.order else None)
    np.savez(a.out + ".npz", **out)
    json.dump(meta, open(a.out + ".json", "w"), indent=1)
    print(json.dumps({k: meta[k] for k in ("engine", "M", "dt", "wall_s")}))


if __name__ == "__main__":
    main()
