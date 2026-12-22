#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Multilayer MCTDH (ML-MCTDH) for vibronic-coupling models (the model JSON of vc_wavepacket.py), written from the
equations as given by Vendrell & Meyer 2011 (§II; arXiv:1012.4625) in the single-hole notation of the pyTTN paper
(Lindoy et al. 2025, §II). The multilayer formulation itself is Wang & Thoss 2003 and Manthe 2008 (cited, not consulted
here). AUQChem mctdh skill; the Heidelberg scheme, the trees and the lessons: references/ml_mctdh.md.

Wavefunction: a tree. Leaves are physical coordinates (HO-DVR modes and the electronic coordinate "el", single-set as
in the published ML runs). Every node z holds A_z[a_1, ..., a_k, j] (a_c: SPFs of child c or primitive functions of a
leaf; j = 1..n_z); the root has n = 1. Non-root A_z have orthonormal columns.
Equations of motion (g = 0), hbar in eV fs:
  root:    i hbar dA/dt = sum_r (x_c h_r^c) A
  node z:  i hbar dA_z/dt = (1 - P_z) sum_{r in z} [(x_c h_r^c) A_z] (rho_z^-1 M_r^z)^T,  P_z = A_z A_z^+
  h_r^z = A_z^+ (x_c h_r^c) A_z (bottom-up), M_r^z = <G_i|h_r^out|G_j>, rho_z = <G_i|G_j> (top-down),
  rho regularized as rho + eps exp(-rho/eps). Terms only inside z enter with coefficient 1; terms only outside z are
  projected out. The right-hand side caches operator signatures per node (terms identical inside / outside a subtree).
Initial state: a Hartree product (HO ground states, the initial electronic state). Unoccupied SPFs: HO eigenfunctions
  for single modes (what the Heidelberg x-multiplication + Gram-Schmidt gives for an HO ground state); for combined
  modes and upper layers the lowest-excitation products of the children's SPFs (our choice: the Heidelberg one is not
  documented).
Integrator: variable mean field (VMF), DOP853 stepped directly with dense output (only the current state in memory),
  checkpoint every 10 fs and --resume (refused if the checkpoint belongs to another model, grid, tree, dt or
  integrator). "adams" is LSODA (Adams, switching to BDF with a dense Jacobian when it detects stiffness: small trees
  only). Automatic SPF growth (`auto`), inspired by the Heidelberg dynamicWF option (Mendive-Tapia & Meyer 2020): a node
  whose smallest natural population exceeds --thr grows; use it as a probe, then run the grown tree from t = 0 (growth
  cannot recover correlation lost before it).
Observables: diabatic populations, energy, a(t) = <Psi(0)|Psi(t)>, a(2t) = <Psi*(t)|Psi(t)>, natural populations per
  node, basis-edge populations per mode, the a(t)-vs-a(2t) self-consistency.

    python ml_mctdh.py selftest                                                   (~30 s, numpy + scipy)
    python ml_mctdh.py model.json --nprim ... --tree tree.json --tf 150 --dt 0.5 --rtol 1e-7 --atol 1e-9 --out X [--resume]
    python ml_mctdh.py auto model.json --nprim ... --tree start.json --tf 60 --thr 1e-5 --nmax 32 --max-coef N --out P
Tree JSON: a leaf is a coordinate name; a node is {"n": nspf, "children": [...]}; the root has n = 1
  (ml_autotree.py builds one from the Hamiltonian, or writes the published pyrazine trees).
Tested 21 Dec 2026: selftest PASS (synthetic 2-mode model: full-SPF limit = exact for 2- and 3-layer trees; cached RHS
  = term-by-term RHS; Dirac-Frenkel residual of truncated trees orthogonal to the tangent space; SPF growth leaves the
  state unchanged; the root's two node children grow; coefficient caps respected; resume = uninterrupted, and refused
  for another dt; adaptive run conserves norm and energy). On 4-mode pyrazine: full-SPF limit = exact to 4e-10; truncated trees converge monotonically;
  24-mode pyrazine with the published ML-1 / ML-2 trees: references/ml_mctdh.md.
Provenance: written for an open-code pyrazine ML-MCTDH reproduction (the published Heidelberg scheme, no Heidelberg code).
"""
import json
import os
import sys
import time

import numpy as np
from scipy.integrate import solve_ivp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vc_wavepacket import HBAR, TEST_OP, Exact, VCModel, ho_dvr   # noqa: E402


# ------------------------------------------------------------------------------------------------- tree + operator
class Tree:
    """Tree from a nested spec: a leaf is a coordinate name (str); a node is {"n": nspf, "children": [...]}.
    The root's n is 1. Nodes are numbered in pre-order; leaves are kept separately."""

    def __init__(self, spec):
        self.nodes, self.leaves = [], []           # node: dict(n, children=[("leaf", name) | ("node", idx)], parent)
        self._build(spec, None)
        assert self.nodes[0]["n"] == 1, "the root must have n = 1"
        self.post = list(range(len(self.nodes)))[::-1]   # children before parents (pre-order reversed)
        for z, nd in enumerate(self.nodes):
            nd["leaves"] = self._leaves_under(z)

    def _build(self, spec, parent):
        z = len(self.nodes)
        nd = dict(n=int(spec["n"]), children=[], parent=parent)
        self.nodes.append(nd)
        for ch in spec["children"]:
            if isinstance(ch, str):
                nd["children"].append(("leaf", ch))
                self.leaves.append(ch)
            else:
                nd["children"].append(("node", self._build(ch, z)))
        return z

    def _leaves_under(self, z):
        out = set()
        for kind, c in self.nodes[z]["children"]:
            out |= {c} if kind == "leaf" else self._leaves_under(c)
        return out


def build_operator(model: VCModel, nprim):
    """Sum of products for the vibronic-coupling model on HO-DVR primitives (same primitives as vc_wavepacket.Exact).
    Returns (leaf_dims, terms, prim) with terms = [{leaf: matrix}], all coefficients folded into the el matrix."""
    S = model.nstates
    prim, dims, terms = {}, {"el": S}, []
    for i, name in enumerate(model.modes):
        x, T, p2, g0 = ho_dvr(int(nprim[i]))
        prim[name] = dict(x=x, T=T, g0=g0)
        dims[name] = len(x)
        terms.append({name: 0.5 * model.omega[i] * (p2 + np.diag(x ** 2))})    # w/2 (p^2 + q^2), el = 1
    groups = {}
    for c, b, k, ops in model.terms:
        key = tuple(sorted(ops))
        groups.setdefault(key, np.zeros((S, S)))[b, k] += c
    for ops, E in groups.items():
        t = {"el": E}
        for i, p in ops:
            name = model.modes[i]
            d = np.diag(prim[name]["x"] ** p)
            t[name] = t[name] @ d if name in t else d
        terms.append(t)
    return dims, terms, prim


def lowest_configs(dims, n):
    """The n configurations with the lowest excitation (sum of indices), lexicographic within a level, without
    enumerating the full product space."""
    out, s = [], 0
    while len(out) < n and s <= sum(d - 1 for d in dims):
        def comps(k, rem):                       # tuples of length k, entries < dims, summing to rem
            if k == len(dims) - 1:
                if rem < dims[k]:
                    yield (rem,)
                return
            for a in range(min(rem, dims[k] - 1) + 1):
                for rest in comps(k + 1, rem - a):
                    yield (a,) + rest
        for c in sorted(comps(0, s)):
            out.append(c)
            if len(out) == n:
                break
        s += 1
    return out


# ------------------------------------------------------------------------------------------------- engine
def apply_axis(M, X, ax):
    """(M acting on axis ax of X), as a broadcast matmul on the (pre, d, post) view: no transposed copies."""
    sh = X.shape
    pre = int(np.prod(sh[:ax])) if ax else 1
    Y = np.matmul(M, np.ascontiguousarray(X).reshape(pre, sh[ax], -1))
    return Y.reshape(sh[:ax] + (M.shape[0],) + sh[ax + 1:])


def hole_contract(a3, Y, Mp, ax):
    """M[i, j] = sum_{pre, post} a3[pre, i, post] * (Y Mp^T)[pre, j, post] for the child on axis ax, where
    a3 = conj(A_p) viewed as (pre, n_c, post) and the last axis of Y is the parent's SPF index."""
    Yp = (np.ascontiguousarray(Y).reshape(-1, Y.shape[-1]) @ Mp.T).reshape(Y.shape[:-1] + (Mp.shape[0],))
    b3 = Yp.reshape(a3.shape[0], a3.shape[1], -1)
    if a3.shape[0] == 1:
        return a3[0] @ b3[0].T
    return np.matmul(a3, b3.transpose(0, 2, 1)).sum(axis=0)


class MLMCTDH:
    def __init__(self, model: VCModel, nprim, tree_spec, eps=1e-8):
        self.m, self.eps = model, eps
        self.spec, self.nprim = json.loads(json.dumps(tree_spec)), list(nprim)
        self.tree = Tree(tree_spec)
        self.dims, self.terms, self.prim = build_operator(model, nprim)
        tr = self.tree
        assert set(tr.leaves) == set(self.dims), f"tree leaves {sorted(tr.leaves)} != coordinates {sorted(self.dims)}"
        self.nt = len(self.terms)
        self.tleaves = [set(t) for t in self.terms]
        # per node: terms acting inside its subtree, and the subset acting also outside (needing a mean field)
        self.inside, self.mixed = [], []
        for z, nd in enumerate(tr.nodes):
            ins = [r for r in range(self.nt) if self.tleaves[r] & nd["leaves"]]
            self.inside.append(ins)
            self.mixed.append([r for r in ins if not self.tleaves[r] <= nd["leaves"]])
        self.shapes = []
        for nd in tr.nodes:
            ch = [self.dims[c] if k == "leaf" else tr.nodes[c]["n"] for k, c in nd["children"]]
            self.shapes.append(tuple(ch) + (nd["n"],))
        self.sizes = [int(np.prod(s)) for s in self.shapes]
        self.ncoef = sum(self.sizes)
        self.nfev = 0
        self._build_signatures()

    # --- operator signatures (term caching): a term restricted to a node's subtree (inner) or to its complement
    # (outer); nodes compute h, X once per distinct inner signature and M once per distinct outer signature.
    def _build_signatures(self):
        tr = self.tree
        self.leafops = {l: [] for l in self.dims}            # per leaf: list of (matrix, diagonal or None)
        self.opid = [dict() for _ in range(self.nt)]
        for r, t in enumerate(self.terms):
            for l, Mx in t.items():
                for k, (M0, _) in enumerate(self.leafops[l]):
                    if M0.shape == Mx.shape and np.array_equal(M0, Mx):
                        break
                else:
                    k = len(self.leafops[l])
                    off = Mx - np.diag(np.diag(Mx))
                    self.leafops[l].append((Mx, np.diag(Mx).copy() if not off.any() else None))
                self.opid[r][l] = k
        nN = len(tr.nodes)
        self.isig, self.isig_of = [[] for _ in range(nN)], [dict() for _ in range(nN)]
        for z in tr.post:
            idx = {}
            for r in self.inside[z]:
                key = []
                for kind, c in tr.nodes[z]["children"]:
                    if kind == "leaf":
                        key.append(self.opid[r].get(c, -1))
                    else:
                        key.append(self.isig_of[c].get(r, -1))
                key = tuple(key)
                if key not in idx:
                    idx[key] = len(self.isig[z])
                    self.isig[z].append(key)
                self.isig_of[z][r] = idx[key]
        self.osig, self.osig_of = [[] for _ in range(nN)], [dict() for _ in range(nN)]
        for p, nd in enumerate(tr.nodes):                       # pre-order
            for ax, (kind, c) in enumerate(nd["children"]):
                if kind == "leaf":
                    continue
                idx = {}
                for r in self.mixed[c]:
                    sib = []
                    for bx, (k2, c2) in enumerate(nd["children"]):
                        if bx == ax:
                            sib.append(-1)
                        elif k2 == "leaf":
                            sib.append(self.opid[r].get(c2, -1))
                        else:
                            sib.append(self.isig_of[c2].get(r, -1))
                    key = (self.osig_of[p].get(r, -1), tuple(sib))
                    if key not in idx:
                        idx[key] = len(self.osig[c])
                        self.osig[c].append(key)
                    self.osig_of[c][r] = idx[key]
        # EOM groups: per node, inner signature -> (identity multiplicity, {outer signature: multiplicity})
        self.eom = []
        for z in range(nN):
            g = {}
            for r in self.inside[z]:
                s = self.isig_of[z][r]
                ent = g.setdefault(s, [0, {}])
                if r in self.osig_of[z]:
                    o = self.osig_of[z][r]
                    ent[1][o] = ent[1].get(o, 0) + 1
                else:
                    ent[0] += 1
            self.eom.append(g)

    def _apply_leaf(self, Y, ax, leaf, k):
        Mx, dg = self.leafops[leaf][k]
        if dg is not None:
            shp = [1] * Y.ndim
            shp[ax] = dg.size
            return Y * dg.reshape(shp)
        return apply_axis(Mx, Y, ax)

    def deriv(self, A):
        """Right-hand side with operator-signature caching (same equations as deriv_ref)."""
        self.nfev += 1
        tr = self.tree
        nN = len(tr.nodes)
        h, X = [None] * nN, [None] * nN
        for z in tr.post:                                       # bottom-up
            nd, Az = tr.nodes[z], A[z]
            n = nd["n"]
            Ac = Az.reshape(-1, n).conj().T
            hz, Xz = [], []
            for key in self.isig[z]:
                Y = Az
                for ax, ((kind, c), k) in enumerate(zip(nd["children"], key)):
                    if k < 0:
                        continue
                    Y = self._apply_leaf(Y, ax, c, k) if kind == "leaf" else apply_axis(h[c][k], Y, ax)
                Xz.append(Y)
                hz.append(Ac @ Y.reshape(-1, n))
            h[z], X[z] = hz, Xz
        rho, M = [None] * nN, [None] * nN                       # top-down
        rho[0] = np.ones((1, 1), complex)
        for p, nd in enumerate(tr.nodes):
            Ap = A[p]
            for ax, (kind, c) in enumerate(nd["children"]):
                if kind == "leaf":
                    continue
                nc = Ap.shape[ax]
                pre = int(np.prod(Ap.shape[:ax])) if ax else 1
                a3 = Ap.conj().reshape(pre, nc, -1)
                def hole(Y, Mp):
                    return hole_contract(a3, Y, Mp, ax)
                rho[c] = hole(Ap, rho[p])
                cache, Mc = {}, []
                for op, sib in self.osig[c]:
                    if sib not in cache:
                        Y = Ap
                        for bx, ((k2, c2), k) in enumerate(zip(nd["children"], sib)):
                            if k < 0:
                                continue
                            Y = self._apply_leaf(Y, bx, c2, k) if k2 == "leaf" else apply_axis(h[c2][k], Y, bx)
                        cache[sib] = Y
                    Mc.append(hole(cache[sib], M[p][op] if op >= 0 else rho[p]))
                M[c] = Mc
        dA = [None] * nN
        Y0 = None
        for s, (mult, outs) in self.eom[0].items():
            Y0 = X[0][s] * mult if Y0 is None else Y0 + X[0][s] * mult
        dA[0] = Y0 * (-1j / HBAR)
        for z in range(1, nN):
            n = tr.nodes[z]["n"]
            Ri = self.reg_inv(rho[z])
            Y = np.zeros_like(A[z])
            for s, (mult, outs) in self.eom[z].items():
                if mult:
                    Y = Y + X[z][s] * mult
                if outs:
                    Msum = sum(M[z][o] * c for o, c in outs.items())
                    Y = Y + np.tensordot(X[z][s], Ri @ Msum, axes=([X[z][s].ndim - 1], [1]))
            F = A[z].reshape(-1, n)
            Yf = Y.reshape(-1, n)
            Yf = Yf - F @ (F.conj().T @ Yf)
            dA[z] = (Yf * (-1j / HBAR)).reshape(A[z].shape)
        return dA

    # --- packing
    def pack(self, A):
        return np.concatenate([a.ravel() for a in A])

    def unpack(self, y):
        A, o = [], 0
        for s, n in zip(self.shapes, self.sizes):
            A.append(y[o:o + n].reshape(s))
            o += n
        return A

    # --- initial Hartree product (HO eigenfunctions as unoccupied SPFs, the usual choice)
    def initial(self):
        tr, A = self.tree, [None] * len(self.tree.nodes)
        for z in tr.post:
            nd, shp = tr.nodes[z], self.shapes[z]
            cands = []                                   # per child: orthonormal candidate columns, first = occupied
            for kind, c in nd["children"]:
                if kind == "leaf" and c == "el":
                    s0 = self.m.init_state
                    order = [s0] + [s for s in range(self.dims["el"]) if s != s0]
                    cands.append(np.eye(self.dims["el"])[:, order])
                elif kind == "leaf":
                    cands.append(self.prim[c]["T"].T.copy())    # HO eigenfunctions in the DVR (column 0 = ground)
                else:
                    cands.append(np.eye(tr.nodes[c]["n"]))
            dims = shp[:-1]
            confs = lowest_configs(dims, nd["n"])
            assert len(confs) == nd["n"], f"node {z}: {nd['n']} SPFs > {int(np.prod(dims))} configurations"
            Az = np.zeros(shp, complex)
            for j, cf in enumerate(confs):
                v = np.ones(1)
                for ci, idx in enumerate(cf):
                    v = np.multiply.outer(v, cands[ci][:, idx]) if ci else cands[ci][:, idx]
                Az[..., j] = v
            A[z] = Az
        return A

    # --- recursive quantities
    def hmats(self, A, terms=None):
        """Bottom-up: h[z][r] = A_z^+ (x_c h_r^c) A_z and the applied tensors X[z][r] = (x_c h_r^c) A_z."""
        tr = self.tree
        h = [dict() for _ in tr.nodes]
        X = [dict() for _ in tr.nodes]
        for z in tr.post:
            nd, Az = tr.nodes[z], A[z]
            flatA = Az.reshape(-1, nd["n"])
            for r in (self.inside[z] if terms is None else [r for r in terms if r in set(self.inside[z])]):
                Y = Az
                for ax, (kind, c) in enumerate(nd["children"]):
                    if kind == "leaf":
                        if c in self.terms[r]:
                            Y = apply_axis(self.terms[r][c], Y, ax)
                    elif r in h[c]:
                        Y = apply_axis(h[c][r], Y, ax)
                X[z][r] = Y
                h[z][r] = flatA.conj().T @ Y.reshape(-1, nd["n"])
        return h, X

    def meanfields(self, A, h):
        """Top-down: rho[z] and M[z][r] for the terms acting inside and outside z."""
        tr = self.tree
        rho = [None] * len(tr.nodes)
        M = [dict() for _ in tr.nodes]
        rho[0] = np.ones((1, 1), complex)
        for p, nd in enumerate(tr.nodes):                  # pre-order: parents first
            Ap = A[p]
            for ax, (kind, c) in enumerate(nd["children"]):
                if kind == "leaf":
                    continue
                rho[c] = self._contract_hole(Ap, ax, {}, rho[p])
                for r in self.mixed[c]:
                    ops = {}
                    for bx, (k2, c2) in enumerate(nd["children"]):
                        if bx == ax:
                            continue
                        if k2 == "leaf":
                            if c2 in self.terms[r]:
                                ops[bx] = self.terms[r][c2]
                        elif r in h[c2]:
                            ops[bx] = h[c2][r]
                    Mp = M[p][r] if r in M[p] else rho[p]
                    M[c][r] = self._contract_hole(Ap, ax, ops, Mp)
        return rho, M

    @staticmethod
    def _contract_hole(Ap, ax, ops, Mp):
        Y = Ap
        for bx, O in ops.items():
            Y = apply_axis(O, Y, bx)
        Y = np.tensordot(Y, Mp, axes=([Y.ndim - 1], [1]))      # last axis: sum_l Y[..., l] Mp[k, l]
        a = np.moveaxis(Ap, ax, 0).reshape(Ap.shape[ax], -1)
        b = np.moveaxis(Y, ax, 0).reshape(Ap.shape[ax], -1)
        return a.conj() @ b.T

    def reg_inv(self, rho):
        w, U = np.linalg.eigh(rho)
        w = np.clip(w.real, 0, None)
        return (U / (w + self.eps * np.exp(-w / self.eps))) @ U.conj().T

    # --- equations of motion, reference implementation (term by term; used to check deriv)
    def deriv_ref(self, A):
        tr = self.tree
        h, X = self.hmats(A)
        rho, M = self.meanfields(A, h)
        dA = [None] * len(tr.nodes)
        dA[0] = sum(X[0][r] for r in self.inside[0]) * (-1j / HBAR)
        for z in range(1, len(tr.nodes)):
            n = tr.nodes[z]["n"]
            Ri = self.reg_inv(rho[z])
            Y = np.zeros_like(A[z])
            mixed = set(self.mixed[z])
            for r in self.inside[z]:
                if r in mixed:
                    Y = Y + np.tensordot(X[z][r], Ri @ M[z][r], axes=([X[z][r].ndim - 1], [1]))
                else:
                    Y = Y + X[z][r]
            F = A[z].reshape(-1, n)
            Yf = Y.reshape(-1, n)
            Yf = Yf - F @ (F.conj().T @ Yf)
            dA[z] = (Yf * (-1j / HBAR)).reshape(A[z].shape)
        return dA

    # --- observables
    def expect_el(self, A, E):
        """<Psi| E (x) 1 |Psi> for an electronic matrix E."""
        tmp_terms, self.terms = self.terms, [{"el": E}]
        tmp_in, self.inside = self.inside, [[0] if "el" in nd["leaves"] else [] for nd in self.tree.nodes]
        try:
            h, X = self.hmats(A)
            val = (A[0].reshape(-1).conj() @ X[0][0].reshape(-1)).real
        finally:
            self.terms, self.inside = tmp_terms, tmp_in
        return val

    def energy(self, A):
        h, X = self.hmats(A)
        return float(sum((A[0].reshape(-1).conj() @ X[0][r].reshape(-1)).real for r in self.inside[0]))

    def overlap(self, B, A, conj_bra=True):
        """<B|A> (conj_bra) or sum B A without conjugation (for a(2t) = <Psi*|Psi>)."""
        tr = self.tree
        S = [None] * len(tr.nodes)
        for z in tr.post:
            nd = tr.nodes[z]
            Y = A[z]
            for ax, (kind, c) in enumerate(nd["children"]):
                if kind == "node":
                    Y = apply_axis(S[c], Y, ax)           # S[c][a, b] = <B_c a | A_c b>
            Bz = (B[z].conj() if conj_bra else B[z]).reshape(-1, nd["n"])
            S[z] = Bz.T @ Y.reshape(-1, nd["n"])
        return complex(S[0][0, 0])

    def densities(self, A):
        """Top-down density matrices rho[z] (z > 0) of every node."""
        tr = self.tree
        rho = [None] * len(tr.nodes)
        rho[0] = np.ones((1, 1), complex)
        for p, nd in enumerate(tr.nodes):
            Ap = A[p]
            for ax, (kind, c) in enumerate(nd["children"]):
                if kind == "node":
                    pre = int(np.prod(Ap.shape[:ax])) if ax else 1
                    rho[c] = hole_contract(Ap.conj().reshape(pre, Ap.shape[ax], -1), Ap, rho[p], ax)
        return rho

    def natpops(self, A):
        rho = self.densities(A)
        return {z: np.sort(np.linalg.eigvalsh(rho[z]).real)[::-1] for z in range(1, len(self.tree.nodes))}

    def edge_populations(self, A, top=2):
        """Population of the top HO functions of every mode (basis adequacy), from the leaf reduced densities."""
        rho, out = self.densities(A), {}
        for z, nd in enumerate(self.tree.nodes):
            Az = A[z]
            for ax, (kind, c) in enumerate(nd["children"]):
                if kind == "leaf" and c != "el":
                    pre = int(np.prod(Az.shape[:ax])) if ax else 1
                    r = hole_contract(Az.conj().reshape(pre, Az.shape[ax], -1), Az, rho[z], ax)   # DVR, [i, j]
                    T = self.prim[c]["T"]                                                       # T[n, k]: HO n
                    out[c] = float(np.real(np.diag(T.conj() @ r @ T.T))[-top:].sum())
        return out

    def run_identity(self, dt, rtol, atol, method):
        """What a checkpoint must match to be resumed: model (hash of omega, initial state and terms; not the mode names),
        grid, tree, eps, dt, integrator. A model that differs only in its mode names would be accepted."""
        import hashlib
        h = hashlib.sha256(json.dumps([list(map(float, self.m.omega)), self.m.init_state,
                                       sorted((float(c), int(b), int(k), [list(map(int, o)) for o in ops])
                                              for c, b, k, ops in self.m.terms)]).encode()).hexdigest()[:16]
        return dict(model=h, nprim=list(map(int, self.nprim)), tree=self.spec, eps=self.eps, dt=float(dt),
                    rtol=rtol, atol=atol, method=method)

    # --- propagation (VMF, all coefficients together)
    def run(self, tf, dt, rtol=1e-8, atol=1e-10, method="DOP853", checkpoint=None, checkpoint_fs=10.0, resume=False):
        """VMF propagation. method: an explicit Runge-Kutta (DOP853, RK45) or "adams" = LSODA (variable-order Adams
        predictor-corrector, the family of the Heidelberg VMF default ABM, but switching to BDF with a dense Jacobian when
        it detects stiffness: small trees only; complex coefficients split into real and imaginary parts).
        Memory: the integrator is stepped directly and the observables are evaluated at the output times from its dense
        output, so only the current state is held (ML-8: 8 MB per vector). With checkpoint=<path>, the outputs so far
        and the current state are written every checkpoint_fs, and resume=True continues from that file."""
        from scipy.integrate import DOP853, LSODA, RK45
        A0 = self.initial()
        y0 = self.pack(A0)
        t_eval = dt * np.arange(int(round(tf / dt)) + 1)
        S = self.m.nstates
        t0 = time.time()
        keys = ("P", "C", "C2", "E", "norm", "natmin")
        out = {k: [] for k in keys}
        N = y0.size
        cplx = method != "adams"
        to_y = (lambda y: y) if cplx else (lambda y: y[:N] + 1j * y[N:])

        def f(t, x):
            d = self.pack(self.deriv(self.unpack(to_y(x))))
            return d if cplx else np.concatenate([d.real, d.imag])

        last = {}

        def record(y):
            last["y"] = y
            A = self.unpack(y)
            npz = self.natpops(A)
            out["natmin"].append([npz[z][-1] / max(npz[z][0], 1e-300) for z in range(1, len(self.tree.nodes))])
            out["P"].append([self.expect_el(A, np.diag(np.eye(S)[s])) for s in range(S)])
            out["C"].append(self.overlap(A0, A))
            out["C2"].append(self.overlap(A, A, conj_bra=False))
            out["E"].append(self.energy(A))
            out["norm"].append(self.overlap(A, A).real)

        tstart, ystart, k = 0.0, y0, 1
        ident = self.run_identity(dt, rtol, atol, method)
        if resume and checkpoint and os.path.exists(checkpoint):
            ck = np.load(checkpoint, allow_pickle=False)
            old = json.loads(str(ck["identity"])) if "identity" in ck.files else {}
            bad = sorted(kk for kk in ident if old.get(kk) != ident[kk])
            if bad:
                raise SystemExit(f"resume refused: the checkpoint {checkpoint} belongs to another run (differs in "
                                 f"{', '.join(bad)}); remove it or rerun with the same settings")
            for kk in keys:
                out[kk] = list(ck[kk])
            k, tstart, ystart = len(out["P"]), float(ck["t_state"]), ck["y_state"]
            last["y"] = ck["y_last_out"] if "y_last_out" in ck.files else ystart    # a checkpoint may come before an output
            self.nfev = int(ck["nfev"])
            if k > len(t_eval):
                raise SystemExit(f"resume refused: the checkpoint already reaches {tstart:.2f} fs > tf = {t_eval[-1]} fs")
        else:
            record(y0)
        Solver = {"DOP853": DOP853, "RK45": RK45, "adams": LSODA}[method]
        xs = ystart if cplx else np.concatenate([ystart.real, ystart.imag])
        if k == len(t_eval):                                  # the checkpoint already covers the window
            out = {kk: np.array(v) for kk, v in out.items()}
            out["t"] = t_eval
            self.final = self.unpack(ck["y_last_out"] if "y_last_out" in ck.files else ystart)   # the state at tf
            return out, dict(ncoef=self.ncoef, nterms=self.nt, nfev=self.nfev, wall_s=time.time() - t0, eps=self.eps,
                             rtol=rtol, atol=atol, method=method, resumed_from_fs=tstart)
        solver = Solver(f, tstart, xs, t_eval[-1], rtol=rtol, atol=atol)
        last_ck = tstart
        while k < len(t_eval):
            msg = solver.step()
            assert solver.status != "failed", msg
            if k < len(t_eval) and t_eval[k] <= solver.t:
                dense = solver.dense_output()
                while k < len(t_eval) and t_eval[k] <= solver.t:
                    record(to_y(dense(t_eval[k])))
                    k += 1
            if checkpoint and (solver.t - last_ck >= checkpoint_fs or k == len(t_eval)):
                tmp = checkpoint + ".tmp.npz"
                np.savez(tmp, t_state=solver.t, y_state=to_y(solver.y), nfev=self.nfev, t=t_eval[:k],
                         identity=np.array(json.dumps(ident, sort_keys=True)), y_last_out=last["y"],
                         **{kk: np.array(out[kk]) for kk in keys})
                os.replace(tmp, checkpoint)
                last_ck = solver.t
        out = {kk: np.array(v) for kk, v in out.items()}
        out["t"] = t_eval
        meta = dict(ncoef=self.ncoef, nterms=self.nt, nfev=self.nfev, wall_s=time.time() - t0, eps=self.eps,
                    rtol=rtol, atol=atol, method=method, resumed_from_fs=tstart)
        self.final = self.unpack(to_y(solver.y)) if abs(solver.t - t_eval[-1]) < 1e-9 else self.unpack(
            to_y(solver.dense_output()(t_eval[-1])))
        return out, meta


# ------------------------------------------------------------------------------------------------- automatic SPF growth
def _spec_set_n(spec, path, n):
    """Copy of a tree spec with the node at `path` (child indices from the root) given n SPFs."""
    spec = json.loads(json.dumps(spec))
    s = spec
    for i in path:
        s = s["children"][i]
    s["n"] = n
    return spec


def _node_paths(spec):
    """Pre-order list of child-index paths, matching Tree's node numbering."""
    out = []
    def rec(s, path):
        out.append(path)
        for i, c in enumerate(s["children"]):
            if not isinstance(c, str):
                rec(c, path + (i,))
    rec(spec, ())
    return out


def grow_spf(eng, A, z, rng=None):
    """Return (new engine, new A) with one more SPF at node z (z > 0). The new SPF is orthogonal to the old ones,
    built from the Hamiltonian's action on the most populated SPF of z (random if that lies in the span); the parent
    gets a zero slice for it, so the wavefunction is unchanged."""
    rng = rng or np.random.default_rng(0)
    tr, spec = eng.tree, eng.spec
    path = _node_paths(spec)[z]
    n = tr.nodes[z]["n"]
    dims = eng.shapes[z][:-1]
    assert n + 1 <= int(np.prod(dims)), f"node {z} is complete"
    F = A[z].reshape(-1, n)
    rho = eng.densities(A)[z]
    j = int(np.argmax(np.real(np.diag(rho))))
    d = eng.deriv(A)[z].reshape(-1, n)[:, j]                  # (1 - P) H phi_j / (i hbar): outside the span
    v = d - F @ (F.conj().T @ d)
    if np.linalg.norm(v) < 1e-10:
        v = rng.standard_normal(F.shape[0]) + 1j * rng.standard_normal(F.shape[0])
        v = v - F @ (F.conj().T @ v)
    v = v - F @ (F.conj().T @ v)                              # twice for orthogonality
    v /= np.linalg.norm(v)
    new = MLMCTDH(eng.m, eng.nprim, _spec_set_n(spec, path, n + 1), eps=eng.eps)
    B = [a.copy() for a in A]
    B[z] = np.concatenate([F, v[:, None]], axis=1).reshape(dims + (n + 1,))
    p = tr.nodes[z]["parent"]
    ax = [i for i, (k, c) in enumerate(tr.nodes[p]["children"]) if k == "node" and c == z][0]
    pad = list(A[p].shape)
    pad[ax] = 1
    B[p] = np.concatenate([A[p], np.zeros(pad, complex)], axis=ax)
    new.nfev = eng.nfev
    return new, B


def _parent_axis(eng, z):
    p = eng.tree.nodes[z]["parent"]
    return p, [i for i, (k, c) in enumerate(eng.tree.nodes[p]["children"]) if k == "node" and c == z][0]


def comp_bound(eng, z):
    """n_z cannot exceed the product of its children's dimensions (the node is then complete)."""
    return int(np.prod(eng.shapes[z][:-1]))


def sib_bound(eng, z):
    """The rank of rho_z is at most n_parent * prod(sibling dimensions): SPFs beyond it stay unoccupied."""
    p, ax = _parent_axis(eng, z)
    return int(np.prod([d for i, d in enumerate(eng.shapes[p][:-1]) if i != ax])) * eng.tree.nodes[p]["n"]


def growth_bound(eng, z):
    """Largest useful n_z: min(comp_bound, sib_bound)."""
    return min(comp_bound(eng, z), sib_bound(eng, z))


def node_inc(eng, z):
    """Coefficients added by one more SPF at z: a column of A_z and a slice of the parent tensor."""
    p, ax = _parent_axis(eng, z)
    return int(np.prod(eng.shapes[z][:-1])) + int(np.prod(eng.shapes[p])) // eng.shapes[p][ax]


def _grow_both(eng, A, A0, z):
    """One more SPF at z for the propagated state A and, with a zero parent slice, for the reference state A0."""
    p, ax = _parent_axis(eng, z)
    new, A = grow_spf(eng, A, z)
    A0 = [a.copy() for a in A0]
    A0[z] = np.concatenate([A0[z], A[z][..., -1:]], axis=-1)        # unoccupied in A0: any column
    pad = list(A0[p].shape)
    pad[ax] = 1
    A0[p] = np.concatenate([A0[p], np.zeros(pad, complex)], axis=ax)
    return new, A, A0


def run_adaptive(model, nprim, spec, tf, dt, thr=1e-5, nmax=64, rtol=1e-7, atol=1e-9, eps=1e-8, log=print,
                 max_coef=None):
    """VMF propagation with automatic SPF growth, inspired by the Heidelberg dynamicWF option (Mendive-Tapia & Meyer
    2020; references/ml_mctdh.md §5) but not the same rule: after every integrator step, a node whose smallest natural
    population exceeds thr gets one SPF per decade above thr, built from (1 - P) H phi of its most populated SPF
    (grow_spf), bounded by nmax, by completeness and by the rank its siblings allow; when the siblings bound it (the
    root's two children always bound each other), the smallest sibling grows first. max_coef caps the total number of
    coefficients (memory). The propagation continues from the identical state. Returns (out, meta, engine): the
    observables as in MLMCTDH.run, the growth events and the final tree (meta["final_tree"]), which the production
    run then uses from t = 0 (growth during a run cannot recover correlation lost before it)."""
    from scipy.integrate import DOP853
    eng = MLMCTDH(model, nprim, spec, eps=eps)
    A0 = eng.initial()
    A = [a.copy() for a in A0]
    t_eval = dt * np.arange(int(round(tf / dt)) + 1)
    S = model.nstates
    keys = ("P", "C", "C2", "E", "norm")
    out = {k: [] for k in keys}
    out["natmin_by_time"] = []
    events = []
    t0w = time.time()

    def record(e, A, A0):
        out["P"].append([e.expect_el(A, np.diag(np.eye(S)[s])) for s in range(S)])
        out["C"].append(e.overlap(A0, A))
        out["C2"].append(e.overlap(A, A, conj_bra=False))
        out["E"].append(e.energy(A))
        out["norm"].append(e.overlap(A, A).real)

    record(eng, A, A0)
    out["natmin_by_time"].append({})
    k, t = 1, 0.0
    while k < len(t_eval):
        solver = DOP853(lambda tt, y, e=eng: e.pack(e.deriv(e.unpack(y))), t, eng.pack(A), t_eval[-1],
                        rtol=rtol, atol=atol)
        grown = False
        while k < len(t_eval) and not grown:
            solver.step()
            assert solver.status != "failed"
            if t_eval[k] <= solver.t:                            # outputs inside this step
                dense = solver.dense_output()
                while k < len(t_eval) and t_eval[k] <= solver.t:
                    Ak = eng.unpack(dense(t_eval[k]))
                    record(eng, Ak, A0)
                    out["natmin_by_time"].append({z: float(v[-1]) for z, v in eng.natpops(Ak).items()})
                    k += 1
            if k >= len(t_eval):
                break
            A, t = eng.unpack(solver.y), solver.t                # growth check after every step
            npz = eng.natpops(A)
            cand = [z for z, v in npz.items() if v[-1] > thr and eng.tree.nodes[z]["n"] < min(nmax, comp_bound(eng, z))]
            for z in cand:
                n_old = eng.tree.nodes[z]["n"]
                nadd = max(1, int(np.floor(np.log10(npz[z][-1] / thr))) + 1)     # one per decade above thr
                added = 0
                for _ in range(nadd):
                    nz = eng.tree.nodes[z]["n"]
                    if nz + 1 > min(nmax, comp_bound(eng, z)):
                        break
                    if nz + 1 > sib_bound(eng, z):               # siblings bound z (e.g. the root's two children):
                        s_ = [c for k2, c in eng.tree.nodes[eng.tree.nodes[z]["parent"]]["children"]
                              if k2 == "node" and c != z and eng.tree.nodes[c]["n"] < min(nmax, comp_bound(eng, c))]
                        if not s_:
                            break
                        c = min(s_, key=lambda x: eng.tree.nodes[x]["n"])        # grow the smallest sibling first
                        if max_coef and eng.ncoef + node_inc(eng, c) + node_inc(eng, z) > max_coef:
                            break                                # the cap must leave room for z as well
                        ns = eng.tree.nodes[c]["n"]
                        eng, A, A0 = _grow_both(eng, A, A0, c)
                        grown = True                             # the engine changed: restart the integrator
                        events.append(dict(t_fs=float(t), node=int(c), n_from=ns, n_to=ns + 1, natpop=None,
                                           reason=f"bound of node {z}"))
                        log(f"t = {t:.2f} fs: node {c} {ns} -> {ns + 1} SPFs (so that node {z} can grow)")
                        if nz + 1 > sib_bound(eng, z):
                            break
                    if max_coef and eng.ncoef + node_inc(eng, z) > max_coef:
                        break
                    eng, A, A0 = _grow_both(eng, A, A0, z)
                    grown = True
                    added += 1
                if added:
                    events.append(dict(t_fs=float(t), node=int(z), n_from=n_old, n_to=n_old + added,
                                       natpop=float(npz[z][-1])))
                    log(f"t = {t:.2f} fs: node {z} {n_old} -> {n_old + added} SPFs (smallest NP {npz[z][-1]:.1e})")
                    grown = True
    out = {kk: np.array(v) for kk, v in out.items() if kk != "natmin_by_time"} | {"natmin_by_time": out["natmin_by_time"]}
    out["t"] = t_eval
    meta = dict(ncoef_final=eng.ncoef, nfev=eng.nfev, wall_s=time.time() - t0w, thr=thr, nmax=nmax, rtol=rtol,
                atol=atol, eps=eps, max_coef=max_coef, events=events, final_tree=eng.spec)
    eng.final = A
    return out, meta, eng


# ------------------------------------------------------------------------------------------------- CLI + selftest
def selftest():
    """Synthetic 2-mode, 2-state model (vc_wavepacket TEST_OP): full-SPF limit = exact (2- and 3-layer trees), cached RHS
    = reference RHS, SPF growth exact, resume = uninterrupted, adaptive growth conserves norm and energy."""
    m, nprim = VCModel.from_op(TEST_OP, 1), (10, 8)
    ref = Exact(m, nprim).run(5.0, 0.5)
    trees = {"2-layer": {"n": 1, "children": ["el", {"n": 80, "children": ["t", "c"]}]},
             "3-layer": {"n": 1, "children": [{"n": 20, "children": [{"n": 10, "children": ["t"]}, "el"]},
                                              {"n": 8, "children": ["c"]}]}}
    ok = True

    def check(label, v, lim):
        nonlocal ok
        good = v < lim
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  {label}: {v:.2e} (< {lim:g})")

    for tag, tr in trees.items():
        out, _ = MLMCTDH(m, nprim, tr).run(5.0, 0.5, rtol=1e-10, atol=1e-12)
        for name, v in (("P", np.abs(out["P"] - ref["P"]).max()), ("a(t)", np.abs(out["C"] - ref["C"]).max()),
                        ("a(2t)", np.abs(out["C2"] - ref["C2"]).max())):
            check(f"full-SPF {tag} = exact, max |d{name}|", v, 1e-8)
    # signature-cached right-hand side = term-by-term reference, on a random orthonormal state of a truncated tree
    small = {"n": 1, "children": [{"n": 5, "children": [{"n": 4, "children": ["t"]}, "el"]},
                                  {"n": 4, "children": ["c"]}]}
    e = MLMCTDH(m, nprim, small)
    rng = np.random.default_rng(3)
    A = e.initial()
    for z in range(len(A)):
        X = A[z] + 0.3 * (rng.standard_normal(A[z].shape) + 1j * rng.standard_normal(A[z].shape))
        A[z] = X / np.linalg.norm(X) if z == 0 else np.linalg.qr(X.reshape(-1, e.tree.nodes[z]["n"]))[0].reshape(A[z].shape)
    d1, d2 = e.deriv(A), e.deriv_ref(A)
    check("cached RHS = reference RHS (rel.)", max(np.abs(a - b).max() for a, b in zip(d1, d2)) /
          max(np.abs(b).max() for b in d2), 1e-12)
    # SPF growth leaves the wavefunction unchanged
    e2, B = grow_spf(e, A, 1)
    n1 = e2.tree.nodes[1]["n"]
    check("grow_spf: |<B|B> - <A|A>|", abs(e2.overlap(B, B) - e.overlap(A, A)), 1e-12)
    check("grow_spf: |dE| (eV)", abs(e2.energy(B) - e.energy(A)), 1e-12)
    check("grow_spf: SPFs orthonormal", np.abs(B[1].reshape(-1, n1).conj().T @ B[1].reshape(-1, n1) - np.eye(n1)).max(), 1e-10)
    # checkpoint + resume = uninterrupted
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        ck = os.path.join(td, "ck.npz")
        full, _ = MLMCTDH(m, nprim, small).run(6.0, 0.5, rtol=1e-9, atol=1e-11)
        MLMCTDH(m, nprim, small).run(3.0, 0.5, rtol=1e-9, atol=1e-11, checkpoint=ck, checkpoint_fs=1.0)
        part, meta = MLMCTDH(m, nprim, small).run(6.0, 0.5, rtol=1e-9, atol=1e-11, checkpoint=ck, resume=True)
        check(f"resume from {meta['resumed_from_fs']:.1f} fs = uninterrupted, max |dP|", np.abs(full["P"] - part["P"]).max(), 1e-6)
    # adaptive SPF growth: grows, conserves norm and energy
    o, meta, _ = run_adaptive(m, nprim, {"n": 1, "children": [{"n": 2, "children": [{"n": 2, "children": ["t"]}, "el"]},
                                                            {"n": 2, "children": ["c"]}]},
                              4.0, 0.5, thr=1e-5, nmax=20, rtol=1e-9, atol=1e-11, log=lambda s: None)
    check("run_adaptive: SPFs grown (events > 0 -> 0 means FAIL)", 0.0 if meta["events"] else 1.0, 0.5)
    check("run_adaptive: norm conserved", np.abs(o["norm"] - 1).max(), 1e-6)
    check("run_adaptive: energy conserved (eV)", float(np.ptp(o["E"])), 1e-6)
    # Dirac-Frenkel on truncated trees: the residual dPsi/dt - H Psi/(i hbar) of the engine's right-hand side, mapped to
    # the full space, must be orthogonal to the tangent space of the tree (this exercises mean fields, densities and
    # projectors, which the full-SPF tests above do not)
    mt, npt = VCModel.from_op(TEST_OP, 1), (6, 5)
    ext = Exact(mt, npt)
    trunc = {"el inside a node, one-child nodes": {"n": 1, "children": [{"n": 4, "children": [{"n": 3, "children": ["t"]}, "el"]},
                                                                       {"n": 3, "children": [{"n": 3, "children": ["c"]}]}]},
             "leaf under the root": {"n": 1, "children": ["el", {"n": 3, "children": ["t"]}, {"n": 2, "children": ["c"]}]}}
    for tag, tr in trunc.items():
        e = MLMCTDH(mt, npt, tr)
        A = e.initial()
        for z in range(len(A)):
            X = A[z] + 0.5 * (rng.standard_normal(A[z].shape) + 1j * rng.standard_normal(A[z].shape))
            A[z] = X / np.linalg.norm(X) if z == 0 else np.linalg.qr(X.reshape(-1, e.tree.nodes[z]["n"]))[0].reshape(A[z].shape)
        psi = _full_psi(e, A)
        dA = e.deriv(A)
        dpsi = sum(_full_psi(e, [dA[w] if w == z else A[w] for w in range(len(A))]) for z in range(len(A)))
        target = ext.H(psi) * (-1j / HBAR)
        Tcols = []
        for z in range(len(A)):
            for idx in range(A[z].size):
                E = np.zeros(A[z].size, complex)
                E[idx] = 1
                Tcols.append(_full_psi(e, [E.reshape(A[z].shape) if w == z else A[w] for w in range(len(A))]).ravel())
        Tm = np.array(Tcols).T
        res = np.abs(Tm.conj().T @ (dpsi - target).ravel()).max() / np.abs(Tm.conj().T @ target.ravel()).max()
        check(f"Dirac-Frenkel residual on a truncated tree ({tag}), relative", res, 1e-9)
    # growth when the root has two node children (they bound each other's rank): both must grow
    o, meta, _ = run_adaptive(m, nprim, {"n": 1, "children": [{"n": 2, "children": [{"n": 2, "children": ["t"]}, "el"]},
                                                            {"n": 2, "children": ["c"]}]},
                              2.0, 0.5, thr=1e-8, nmax=10, rtol=1e-9, atol=1e-11, log=lambda s: None)
    grown = {ev["node"] for ev in meta["events"]}
    check(f"run_adaptive: the root's two node children both grow (nodes grown {sorted(grown)})",
          0.0 if {1, 3} <= grown else 1.0, 0.5)
    two = {"n": 1, "children": [{"n": 2, "children": [{"n": 2, "children": ["t"]}, "el"]}, {"n": 2, "children": ["c"]}]}
    bad, n_start = [], MLMCTDH(m, nprim, two).ncoef
    for cap in range(n_start, n_start + 124, 4):      # caps that stop a node right after its sibling grew
        try:
            _, mt_, _ = run_adaptive(m, nprim, two, 1.0, 0.5, thr=1e-8, nmax=10, rtol=1e-8, atol=1e-10,
                                     log=lambda s: None, max_coef=cap)
            if mt_["ncoef_final"] > cap:
                bad.append(cap)
        except Exception:                             # noqa: BLE001 - any failure counts
            bad.append(cap)
    check(f"run_adaptive with max_coef {n_start}..{n_start + 120}: no failure, cap respected (failing caps {bad})",
          float(len(bad)), 0.5)
    # resume refuses a checkpoint of another run (here: another time step)
    with tempfile.TemporaryDirectory() as td:
        ck = os.path.join(td, "ck.npz")
        MLMCTDH(m, nprim, small).run(2.0, 0.5, rtol=1e-9, atol=1e-11, checkpoint=ck, checkpoint_fs=1.0)
        try:
            MLMCTDH(m, nprim, small).run(4.0, 0.25, rtol=1e-9, atol=1e-11, checkpoint=ck, resume=True)
            refused = False
        except SystemExit as err:
            refused = "dt" in str(err)
        check("resume refuses a checkpoint with another dt", 0.0 if refused else 1.0, 0.5)
    print(f"selftest {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


def _full_psi(eng, A):
    """The full wavefunction (states, modes...) of a tree state, by direct contraction (for tests)."""
    tr = eng.tree

    def rec(z):
        cur, labels, k = A[z], [], 0
        for kind, c in tr.nodes[z]["children"]:
            if kind == "leaf":
                labels.append(c)
                k += 1
            else:
                sub, sl = rec(c)
                cur = np.tensordot(cur, sub, axes=([k], [sub.ndim - 1]))
                nn = sub.ndim - 1
                cur = np.moveaxis(cur, list(range(cur.ndim - nn, cur.ndim)), list(range(k, k + nn)))
                labels += sl
                k += nn
        return cur, labels
    T, lab = rec(0)
    order = ["el"] + list(eng.m.modes)
    return np.moveaxis(T, [lab.index(o) for o in order], list(range(len(order))))[..., 0]


def main_auto(argv):
    """ml_mctdh.py auto model.json --nprim ... --tree start.json --tf 50 --thr 1e-5 --nmax 32 --max-coef 250000 --out X
    -> X.npz, X.json (events, final tree) and X_tree.json (the grown tree, for the production run from t = 0)."""
    import argparse
    ap = argparse.ArgumentParser(prog="ml_mctdh.py auto")
    ap.add_argument("model")
    ap.add_argument("--nprim", type=int, nargs="+", required=True)
    ap.add_argument("--tree", required=True)
    ap.add_argument("--tf", type=float, default=50.0)
    ap.add_argument("--dt", type=float, default=0.5)
    ap.add_argument("--thr", type=float, default=1e-5)
    ap.add_argument("--nmax", type=int, default=32)
    ap.add_argument("--max-coef", type=int, default=None)
    ap.add_argument("--rtol", type=float, default=1e-7)
    ap.add_argument("--atol", type=float, default=1e-9)
    ap.add_argument("--eps", type=float, default=1e-8)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    m = VCModel.from_json(a.model)
    nprim = a.nprim * m.nmodes if len(a.nprim) == 1 else a.nprim
    out, meta, eng = run_adaptive(m, nprim, json.load(open(a.tree)), a.tf, a.dt, thr=a.thr, nmax=a.nmax, rtol=a.rtol,
                                  atol=a.atol, eps=a.eps, max_coef=a.max_coef)
    np.savez(a.out + ".npz", **{k: v for k, v in out.items() if k != "natmin_by_time"})
    json.dump(meta, open(a.out + ".json", "w"), indent=1)
    json.dump(meta["final_tree"], open(a.out + "_tree.json", "w"))
    print(json.dumps({k: meta[k] for k in ("ncoef_final", "nfev", "wall_s")} | {"events": len(meta["events"])}))


def main():
    import argparse
    if sys.argv[1:2] == ["selftest"]:
        sys.exit(selftest())
    if sys.argv[1:2] == ["auto"]:
        return main_auto(sys.argv[2:])
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--nprim", type=int, nargs="+", required=True, help="one per mode, in the model's mode order")
    ap.add_argument("--tree", required=True, help="tree JSON file")
    ap.add_argument("--tf", type=float, default=120.0)
    ap.add_argument("--dt", type=float, default=0.5)
    ap.add_argument("--eps", type=float, default=1e-8)
    ap.add_argument("--rtol", type=float, default=1e-8)
    ap.add_argument("--atol", type=float, default=1e-10)
    ap.add_argument("--method", default="DOP853", help="DOP853 | RK45 | adams")
    ap.add_argument("--resume", action="store_true", help="continue from <out>.ckpt.npz")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    m = VCModel.from_json(a.model)
    nprim = a.nprim * m.nmodes if len(a.nprim) == 1 else a.nprim
    eng = MLMCTDH(m, nprim, json.load(open(a.tree)), eps=a.eps)
    out, meta = eng.run(a.tf, a.dt, rtol=a.rtol, atol=a.atol, method=a.method, checkpoint=a.out + ".ckpt.npz",
                        resume=a.resume)
    np.savez(a.out + ".npz", **out)
    meta.update(model=a.model, nprim=list(nprim), tree=json.load(open(a.tree)), tf=a.tf, dt=a.dt,
                natpop_min={str(z): float(v[-1]) for z, v in eng.natpops(eng.final).items()},
                natpop_ratio_max_over_time={str(z + 1): float(v) for z, v in enumerate(out["natmin"].max(axis=0))},
                edge_top2_final=eng.edge_populations(eng.final),
                self_consistency_absa_direct_vs_a2t=float(np.abs(np.abs(out["C"][::2]) -      # a(t_2j) vs a(2 t_j)
                                                                 np.abs(out["C2"][:len(out["C"][::2])])).max())
                if len(out["C"]) > 2 else None)
    json.dump(meta, open(a.out + ".json", "w"), indent=1)
    print(json.dumps({k: meta[k] for k in ("ncoef", "nterms", "nfev", "wall_s")}))


if __name__ == "__main__":
    main()
