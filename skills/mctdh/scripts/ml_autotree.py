#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""ML-MCTDH trees for vibronic-coupling models (the model JSON of vc_wavepacket.py): built automatically from the
Hamiltonian by the published Heidelberg rules, or the published pyrazine trees of Vendrell & Meyer 2011. AUQChem mctdh
skill; rules, sources and lessons: references/ml_mctdh.md.

Automatic tree (rules quoted in references/ml_mctdh.md §5, after Vendrell & Meyer 2011; the numbers 90 %, the grid
cap, maxmodes and the clustering are our own choices):
  * system-bath separation at the top: "system" = the modes carrying a fraction sys_frac of the band width of the
    initial state (kappa^2 of the initial state + lambda^2 of the interstate couplings), "bath" = the rest;
  * bottom layer: combine strongly coupled modes (|beta| intrastate + |mu| interstate bilinears) into combined modes,
    with a product-grid cap and at most `maxmodes` modes ("keep correlated DOF close in the tree");
  * upper layers: agglomerative clustering of the groups by their mean mutual coupling, <= `branch` children per node;
  * electronic coordinate: a node of its own at the top next to the vibrational node (as in the published ML runs), or
    grouped with the system node (--el-with-coupling; "group the electronic DOF with the coordinates that control the
    non-adiabatic coupling", VM p. 23).
  SPF numbers start at n0 (clamped to the node's product dimension); ml_mctdh.py auto grows them (a probe), and the
  production run uses the grown tree from t = 0.
Published pyrazine trees: VM Fig. 9 and Table I (ML-1 ... ML-8, 24-mode Raab model; the HO-DVR grids of Larsson &
  Tannor 2017 Table I); the coefficient counts reproduce Table I exactly (selftest).

    python ml_autotree.py selftest                                               (~7 s)
    python ml_autotree.py model.json --nprim ... --out tree.json [--n0 4 --cap 6000 --maxmodes 4 --branch 3]
    python ml_autotree.py pyrazine-vm2011 --rung 8 --out ML-8.json           (modes named as in the pyr24+ operator)
Tested 21 Dec 2026: selftest PASS (synthetic 6-mode model: every coordinate once, caps, system modes, coupled modes
  combined, the tree propagates with ml_mctdh.py; the eight published pyrazine trees reproduce Table I).
Provenance: written for an open-code pyrazine ML-MCTDH reproduction.
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vc_wavepacket import VCModel                                        # noqa: E402


# ------------------------------------------------------------------------------------------------- automatic tree
def couplings(m: VCModel):
    """Per-mode band-width weight w_i (eV^2) and the pairwise bilinear coupling matrix W_ij (eV)."""
    nm, s0 = m.nmodes, m.init_state
    w, W = np.zeros(nm), np.zeros((nm, nm))
    for c, b, k, ops in m.terms:
        o = {}
        for i, p in ops:
            o[i] = o.get(i, 0) + p
        if b > k:                                    # each Hermitian pair once (terms are stored both ways)
            continue
        if len(o) == 1:
            (i, p), = o.items()
            if p == 1 and ((b == k == s0) or b < k):
                w[i] += c * c
        elif len(o) == 2 and all(p == 1 for p in o.values()):
            i, j = sorted(o)
            W[i, j] += abs(c)
            W[j, i] += abs(c)
    return w, W


def build(m: VCModel, nprim, n0=4, cap=6000, maxmodes=4, branch=3, sys_frac=0.9, el_with_coupling=False):
    w, W = couplings(m)
    nm = m.nmodes
    order = np.argsort(-w)
    cum = np.cumsum(w[order]) / max(w.sum(), 1e-300)
    system = set(order[:int(np.searchsorted(cum, sys_frac) + 1)].tolist())
    groups = []
    for part in (sorted(system), sorted(set(range(nm)) - system)):
        g = [[i] for i in part]
        while True:                                   # greedy: merge the most strongly coupled pair within the caps
            best, bi, bj = 0.0, -1, -1
            for a in range(len(g)):
                for b in range(a + 1, len(g)):
                    if np.prod([nprim[i] for i in g[a] + g[b]]) > cap or len(g[a]) + len(g[b]) > maxmodes:
                        continue
                    s = np.mean([W[i, j] for i in g[a] for j in g[b]])
                    if s > best:
                        best, bi, bj = s, a, b
            if bi < 0:
                break
            g[bi] = g[bi] + g[bj]
            del g[bj]
        groups.append(g)

    def leafnode(gr):
        return {"n": int(min(n0, np.prod([nprim[i] for i in gr]))), "children": [m.modes[i] for i in gr]}

    def upper(children):
        return {"n": int(min(n0, np.prod([c["n"] for c in children]))), "children": children}

    def cluster(gs):
        nodes = [(gr, leafnode(gr)) for gr in gs]
        while len(nodes) > branch:
            best, bi, bj = -1.0, 0, 1
            for a in range(len(nodes)):
                for b in range(a + 1, len(nodes)):
                    s = np.mean([W[i, j] for i in nodes[a][0] for j in nodes[b][0]])
                    if s > best:
                        best, bi, bj = s, a, b
            merged = (nodes[bi][0] + nodes[bj][0], upper([nodes[bi][1], nodes[bj][1]]))
            nodes = [x for k, x in enumerate(nodes) if k not in (bi, bj)] + [merged]
        return nodes[0][1] if len(nodes) == 1 else upper([x[1] for x in nodes])

    sys_tree = cluster(groups[0])
    bath_tree = cluster(groups[1]) if groups[1] else None
    if el_with_coupling:
        sys_el = {"n": int(min(n0, m.nstates * sys_tree["n"])), "children": [sys_tree, "el"]}
        tree = {"n": 1, "children": [sys_el] + ([bath_tree] if bath_tree else [])}
    else:
        vib = {"n": m.nstates, "children": [sys_tree] + ([bath_tree] if bath_tree else [])}
        tree = {"n": 1, "children": [vib, {"n": m.nstates, "children": ["el"]}]}
    info = dict(system=[m.modes[i] for i in sorted(system)],
                groups=[[m.modes[i] for i in gr] for g in groups for gr in g],
                band_weight={m.modes[i]: float(w[i]) for i in order})
    return tree, info


def leaves(spec):
    out = []
    for c in spec["children"]:
        out += [c] if isinstance(c, str) else leaves(c)
    return out


def ncoef(spec, dims):
    """Sum over nodes of n_z x prod(children dims): the Heidelberg 'tot. coef' (dims: leaf name -> size)."""
    tot = 0
    def rec(s):
        nonlocal tot
        p = s["n"]
        for c in s["children"]:
            p *= dims[c] if isinstance(c, str) else c["n"]
            if not isinstance(c, str):
                rec(c)
        tot += p
    rec(spec)
    return tot


# ------------------------------------------------------------------------------------------------- published trees
# Vendrell & Meyer, J. Chem. Phys. 134, 044135 (2011), Fig. 9 and Table I; grids: Larsson & Tannor, J. Chem. Phys.
# 147, 044103 (2017), Table I (the same DVR as VM). Mode names as in the Heidelberg pyr24+ operator file (no "v").
VM_GRID = {"10a": 40, "6a": 32, "1": 20, "9a": 12, "8a": 8, "2": 4, "6b": 8, "8b": 24, "4": 24, "5": 8, "3": 8,
           "16a": 24, "12": 20, "13": 4, "19b": 72, "18b": 80, "18a": 6, "14": 20, "19a": 6, "17a": 6, "20b": 6,
           "16b": 32, "11": 6, "7b": 4, "el": 2}
VM_Q = {1: ["10a", "6a"], 2: ["1", "9a", "8a"], 3: ["2", "6b", "8b"], 4: ["4", "5", "3"], 5: ["16a", "12", "13"],
        6: ["19b", "18b"], 7: ["18a", "14", "19a", "17a"], 8: ["20b", "16b", "11", "7b"]}
VM_TABLE1 = {  # rung: ([N1, N2, N3, N4, (N5 of Q6, Q7, Q8)], tot. coef, CPU h:m in 2011)
    2: ([12, 13, 10, 8, (8, 8, 8)], 206660, "33:48"), 3: ([14, 14, 11, 8, (12, 8, 8)], 238054, "57:12"),
    4: ([16, 16, 13, 10, (13, 10, 10)], 294820, "113:54"), 5: ([25, 25, 11, 8, (12, 8, 8)], 288324, "135:31"),
    6: ([25, 25, 13, 10, (13, 10, 10)], 337408, "252:31"), 7: ([30, 30, 18, 12, (15, 12, 13)], 456584, "725:29"),
    8: ([32, 32, 21, 12, (17, 12, 14)], 512560, "1123:38")}


def vm2011_tree(rung):
    """ML-k tree of Vendrell & Meyer 2011 (top: vibrational node + el node, 2 SPFs each; system {10a,6a,1,9a,8a} and
    bath at the next layer). ML-1 has a sixth layer below the second bath branch (all its nodes 2 SPFs)."""
    def node(n, children):
        return {"n": n, "children": children}
    if rung == 1:
        system = node(4, [node(4, VM_Q[1]), node(4, VM_Q[2])])
        b1 = node(3, [node(2, VM_Q[3]), node(2, VM_Q[4]), node(2, VM_Q[5])])
        b2 = node(3, [node(3, [node(2, ["19b"]), node(2, ["18b"])]),
                      node(2, [node(2, ["18a", "14"]), node(2, ["19a", "17a"])]),
                      node(2, [node(2, ["20b", "11", "7b"]), node(2, ["16b"])])])
        return node(1, [node(2, [system, node(4, [b1, b2])]), node(2, ["el"])])
    N1, N2, N3, N4, N5 = VM_TABLE1[rung][0]
    system = node(N1, [node(N2, VM_Q[1]), node(N2, VM_Q[2])])
    b1 = node(N3, [node(N4, VM_Q[3]), node(N4, VM_Q[4]), node(N4, VM_Q[5])])
    b2 = node(N3, [node(N5[0], VM_Q[6]), node(N5[1], VM_Q[7]), node(N5[2], VM_Q[8])])
    return node(1, [node(2, [system, node(N1, [b1, b2])]), node(2, ["el"])])


# ------------------------------------------------------------------------------------------------- selftest + CLI
def synthetic_model():
    """6 modes, 2 states: a, b tune S2 strongly, c couples S1-S2 (lambda), (d, e) strongly bilinearly coupled, f weak."""
    w = [0.10, 0.12, 0.09, 0.05, 0.06, 0.08]
    terms = [(-0.3, 0, 0, []), (0.3, 1, 1, []), (0.15, 1, 1, [(0, 1)]), (-0.12, 1, 1, [(1, 1)]),
             (0.10, 0, 1, [(2, 1)]), (0.10, 1, 0, [(2, 1)]), (0.01, 1, 1, [(3, 1)]), (0.008, 1, 1, [(4, 1)]),
             (0.004, 1, 1, [(5, 1)]), (0.03, 0, 0, [(3, 1), (4, 1)]), (0.03, 1, 1, [(3, 1), (4, 1)]),
             (0.002, 1, 1, [(4, 1), (5, 1)])]
    return VCModel("synthetic", list("abcdef"), w, ["S1", "S2"], terms, 1)


def selftest():
    from ml_mctdh import MLMCTDH
    ok = True

    def check(label, good):
        nonlocal ok
        ok &= bool(good)
        print(f"{'PASS' if good else 'FAIL'}  {label}")

    m = synthetic_model()
    nprim = (8, 8, 8, 6, 6, 6)
    tree, info = build(m, nprim, n0=3, cap=64, maxmodes=2)
    check(f"every coordinate exactly once ({sorted(leaves(tree))})", sorted(leaves(tree)) == sorted(m.modes + ["el"]))
    check(f"groups within the caps ({info['groups']})",
          all(np.prod([nprim[m.modes.index(x)] for x in g]) <= 64 and len(g) <= 2 for g in info["groups"]))
    check(f"system = the band-carrying modes a, b, c ({info['system']})", set(info["system"]) == {"a", "b", "c"})
    check("the strongly coupled pair (d, e) is combined", ["d", "e"] in info["groups"] or ["e", "d"] in info["groups"])
    out, _ = MLMCTDH(m, nprim, tree).run(2.0, 0.5, rtol=1e-8, atol=1e-10)
    check(f"the automatic tree propagates (norm-1 {np.abs(out['norm'] - 1).max():.1e})", np.abs(out["norm"] - 1).max() < 1e-6)
    for k in range(1, 9):
        n = ncoef(vm2011_tree(k), VM_GRID)
        ref = 22444 if k == 1 else VM_TABLE1[k][1]
        check(f"pyrazine ML-{k} (Vendrell & Meyer 2011): {n} coefficients = Table I {ref}", n == ref)
    print(f"selftest {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


def main():
    if sys.argv[1:2] == ["selftest"]:
        sys.exit(selftest())
    if sys.argv[1:2] == ["pyrazine-vm2011"]:
        ap = argparse.ArgumentParser(prog="ml_autotree.py pyrazine-vm2011")
        ap.add_argument("--rung", type=int, required=True, choices=range(1, 9))
        ap.add_argument("--out", required=True)
        a = ap.parse_args(sys.argv[2:])
        t = vm2011_tree(a.rung)
        json.dump(t, open(a.out, "w"))
        print(f"ML-{a.rung}: {ncoef(t, VM_GRID)} coefficients; HO-DVR grid per mode: {VM_GRID}")
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--nprim", type=int, nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n0", type=int, default=4)
    ap.add_argument("--cap", type=int, default=6000)
    ap.add_argument("--maxmodes", type=int, default=4)
    ap.add_argument("--branch", type=int, default=3)
    ap.add_argument("--sys-frac", type=float, default=0.9)
    ap.add_argument("--el-with-coupling", action="store_true")
    a = ap.parse_args()
    m = VCModel.from_json(a.model)
    nprim = a.nprim * m.nmodes if len(a.nprim) == 1 else a.nprim
    tree, info = build(m, nprim, a.n0, a.cap, a.maxmodes, a.branch, a.sys_frac, a.el_with_coupling)
    json.dump(tree, open(a.out, "w"), indent=1)
    json.dump(info, open(os.path.splitext(a.out)[0] + "_info.json", "w"), indent=1)
    print("system:", info["system"])
    print("bottom groups:", info["groups"])


if __name__ == "__main__":
    main()
