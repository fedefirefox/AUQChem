#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Vibronic-coupling (VC) wavepacket toolkit: model + Heidelberg operator-file parser + build gate, a numerically
exact propagator, and a compact multi-set MCTDH (VMF and CMF). AUQChem mctdh skill; lessons and the validated
pyrazine benchmark: references/benchmark_pyrazine.md.

Model (dimensionless normal coordinates q, eV, fs; hbar = 0.6582119569 eV fs):
    H = sum_i w_i/2 (p_i^2 + q_i^2) 1 + sum_r c_r |bra_r><ket_r| prod_{(i,k) in ops_r} q_i^k
    model JSON: {name, modes, omega_eV, states, init_state, terms: [{c_eV, bra, ket, ops: [[mode, power], ...]}]}
    (off-diagonal terms stored in both directions; start = |init_state> x HO ground state of every mode, Condon).
Heidelberg operator files: `KE` and `0.5*w|q^2` form the harmonic part; `S1&2` is the symmetric pair |1><2| + |2><1|;
    prefactors such as `2.0*kb` are kept literally (the shipped pyrazine operators write every bilinear as 2*kb).
Build gate: <H> and sigma = sqrt(<H^2> - <H>^2) of the start state, exactly, from the term list (catches factor-2 and
    1/2 slips before any dynamics; pyrazine 24-mode: 2.40141 / 0.24953 eV, 4-mode pyr4+: 0.65026 / 0.21529 eV).
Exact engine: full HO-DVR product basis, Chebyshev expansion of exp(-iH dt) (Bessel tail < 1e-17).
MCTDH (Beck, Jaeckle, Worth & Meyer, Phys. Rep. 324, 1 (2000)): multi-set SPFs, particles = single or combined modes,
    separable part applied exactly, mean fields for the rest, rho regularized as rho + eps exp(-rho/eps);
    correlated terms with the same (bra, ket, particles) summed and refactorized (QR + SVD of the K x K core);
    VMF (all coefficients with DOP853) or CMF (second-order midpoint scheme, fixed step tau; Lanczos for A).
Observables: diabatic populations, a(t) = <Psi(0)|Psi(t)>, a(2t) = <Psi*(t)|Psi(t)> (H real symmetric, real start),
    spectrum sigma(E) ~ [prefactor] Re int a(t) exp(iEt/hbar) g(t) dt on the energy axis of H as written; prefactor:
    none (default), E on the model axis (Heidelberg autospec on an axis that includes the ZPE), or E + offset (an
    absolute photon energy). The choice changes band shapes on a model axis near 0: say which one you used.

    python vc_wavepacket.py selftest                                   (~10 s, numpy + scipy)
    python vc_wavepacket.py parse-op pyr4+.op --init 2 --out pyr4.json
    python vc_wavepacket.py moments pyr4.json
    python vc_wavepacket.py exact pyr4.json --nprim 32 32 24 20 --tf 120 --dt 0.5 --out ex
    python vc_wavepacket.py mctdh pyr4.json --nprim 32 32 24 20 --nspf 8 8 6 5 [--groups "0,1;2,3"] [--nspf1 ...]
           [--integrator vmf|cmf --tau 0.1 --eps 1e-10] --tf 120 --dt 0.5 --out mc
    python vc_wavepacket.py spectrum ex.npz --tau 30 --emin 0 --emax 1.5 [--prefactor none|model|abs --offset 4.41]
           --out spec.csv                                              (uses a(2t) if present)
Tested 15 Dec 2026 (numpy 2.2, scipy 1.15): selftest PASS (incl. the spectrum check). On the 4-mode pyrazine model
(Heidelberg pyr4+ operator): exact (32x32x24x20 HO-DVR, 983 040 amplitudes, 11 min on one core) vs the MCTDH reference
populations shipped with Renormalizer's tests: max |dP_S2| 3.5e-3 over 0-120 fs (1.4e-5 to 10 fs, 2e-4 to 30 fs); MCTDH with SPFs = primitive basis = exact to 2e-10.
(Those runs used the project versions of these engines; this file reproduces them: exact to 2e-16, MCTDH to 4e-6.)
Provenance: generalised from the tools of an open-code pyrazine MCTDH benchmark (Heidelberg operator files are public
in the MIT-licensed MPSQD repository, github.com/qiangshi-group/MPSQD, examples/tools).
"""
import argparse
import json
import re
import sys
import time

import numpy as np
from scipy.integrate import solve_ivp
from scipy.special import jv

HBAR = 0.6582119569  # eV fs


# ================================================================================================ model
class VCModel:
    def __init__(self, name, modes, omega, states, terms, init_state):
        self.name, self.modes, self.states = name, list(modes), list(states)
        self.omega = np.asarray(omega, float)
        self.nmodes, self.nstates, self.init_state = len(self.modes), len(self.states), int(init_state)
        merged = {}
        for c, b, k, ops in terms:
            key = (int(b), int(k), tuple(sorted(tuple(o) for o in ops)))
            merged[key] = merged.get(key, 0.0) + float(c)
        self.terms = [(c, b, k, ops) for (b, k, ops), c in merged.items() if c != 0.0]
        for c, b, k, ops in self.terms:
            if b != k:
                assert any(b2 == k and k2 == b and o2 == ops and abs(c2 - c) < 1e-14
                           for c2, b2, k2, o2 in self.terms), f"missing Hermitian partner of {(c, b, k, ops)}"

    def to_json(self, path):
        json.dump(dict(name=self.name, modes=self.modes, omega_eV=self.omega.tolist(), states=self.states,
                       init_state=self.init_state,
                       terms=[dict(c_eV=c, bra=b, ket=k, ops=[list(o) for o in ops]) for c, b, k, ops in self.terms]),
                  open(path, "w"), indent=1)

    @classmethod
    def from_json(cls, path):
        d = json.load(open(path))
        return cls(d["name"], d["modes"], d["omega_eV"], d["states"],
                   [(t["c_eV"], t["bra"], t["ket"], [tuple(o) for o in t["ops"]]) for t in d["terms"]], d["init_state"])

    @classmethod
    def from_op(cls, text, init_state=1, name="operator"):
        """Parse a Heidelberg MCTDH operator file (vibronic subset: KE, q, q^2, S_i&j; products of parameters)."""
        par = {}
        sec = re.search(r"PARAMETER-SECTION(.*?)end-parameter-section", text, re.S | re.I).group(1)
        for line in sec.splitlines():
            m = re.match(r"\s*(\w+)\s*=\s*([-+0-9.eEdD]+)\s*(,\s*(\w+))?", line.split("#")[0])
            if m:
                unit = (m.group(4) or "").lower()
                assert unit in ("", "ev"), f"unit {unit} not handled (convert to eV): {line}"
                par[m.group(1)] = float(m.group(2).replace("d", "e").replace("D", "e"))
        ham = re.search(r"HAMILTONIAN-SECTION(.*?)end-hamiltonian-section", text, re.S | re.I).group(1)
        dofs = []
        for line in ham.splitlines():
            if line.strip().lower().startswith("modes"):
                dofs += [d.strip() for d in line.split("|")[1:] if d.strip()]
        if "el" not in dofs:
            dofs = ["el"] + dofs
        vib = [d for d in dofs if d != "el"]

        def coef(expr):
            val = 1.0
            for f in expr.split("*"):
                f = f.strip()
                sgn = -1.0 if f.startswith("-") else 1.0
                f = f.lstrip("+-")
                val *= sgn * (float(f) if re.match(r"^[0-9.]+([eE][-+]?\d+)?$", f) else par[f])
            return val
        terms, harm, nst = [], {}, 0
        for line in ham.splitlines():
            line = line.split("#")[0].strip()
            if not line or line.lower().startswith("modes") or "|" not in line:
                continue
            parts = [p.strip() for p in line.split("|")]
            c = coef(parts[0])
            el, ops, kin = None, [], False
            for p in parts[1:]:
                k, op = p.split(None, 1)
                d, op = dofs[int(k) - 1], op.strip()
                if d == "el":
                    a, b = op[1:].split("&")
                    el = (int(a) - 1, int(b) - 1)
                    nst = max(nst, el[0] + 1, el[1] + 1)
                elif op == "KE":
                    kin = True
                    harm.setdefault(d, {})["KE"] = c
                elif op in ("q", "q^2"):
                    ops.append((vib.index(d), 1 if op == "q" else 2))
                else:
                    raise ValueError(f"operator {op} not handled: {line}")
            if kin:
                continue
            if el is None:
                assert len(ops) == 1 and ops[0][1] == 2, f"state-independent term other than 0.5*w q^2: {line}"
                harm.setdefault(vib[ops[0][0]], {})["q2"] = c
                continue
            b, k = el
            terms.append((c, b, k, ops))
            if b != k:
                terms.append((c, k, b, ops))
        omega = []
        for d in vib:      # the harmonic part must be w/2 (p^2 + q^2): KE coefficient w, q^2 coefficient w/2
            w = harm[d]["KE"]
            assert abs(harm[d]["q2"] - 0.5 * w) < 1e-12, f"mode {d}: KE and q^2 coefficients are not w and w/2"
            omega.append(w)
        names = [v[1:] if v.startswith("v") else v for v in vib]
        return cls(name, names, omega, [f"S{i + 1}" for i in range(nst)], terms, init_state)

    def moments(self):
        """Exact <H> and sigma for |init> x |0...0> (HO functions 0..3 suffice for terms up to q^2)."""
        q = np.diag(np.sqrt(np.arange(1, 4) / 2.0), 1)
        q = q + q.T
        e0 = np.eye(4)[0]
        qk = {1: q @ e0, 2: q @ q @ e0}
        vecs = [(0.5 * self.omega.sum(), self.init_state, {})]
        for c, b, k, ops in self.terms:
            if k == self.init_state:
                v = {}
                for i, p in ops:
                    assert i not in v, "repeated mode in one term"
                    v[i] = qk[p]
                vecs.append((c, b, v))
        mean = sum(c * np.prod([v @ e0 for v in vv.values()]) for c, s, vv in vecs if s == self.init_state)

        def ovl(a, b):
            if a[1] != b[1]:
                return 0.0
            out = a[0] * b[0]
            for i in set(a[2]) | set(b[2]):
                out *= a[2].get(i, e0) @ b[2].get(i, e0)
            return out
        h2 = sum(ovl(a, b) for a in vecs for b in vecs)
        return dict(ZPE=float(0.5 * self.omega.sum()), mean=float(mean), sigma=float(np.sqrt(h2 - mean ** 2)))


def ho_dvr(n):
    """n-point HO DVR (dimensionless): points x, FBR->DVR matrix T, p^2 in the DVR, ground state in the DVR."""
    i = np.arange(n - 1)
    q = np.diag(np.sqrt((i + 1) / 2.0), 1)
    x, T = np.linalg.eigh(q + q.T)
    T = T * np.sign(T[0])[None, :]
    nn = np.arange(n)
    p2 = np.diag(nn + 0.5)
    off = -0.5 * np.sqrt((nn[:-2] + 1) * (nn[:-2] + 2))
    p2[nn[:-2], nn[:-2] + 2] = off
    p2[nn[:-2] + 2, nn[:-2]] = off
    return x, T, T.T @ p2 @ T, T[0].copy()


def spectrum(t, a, tau, E, cos2_T=None, prefactor="none", offset=0.0):
    """sigma(E) ~ P(E) Re int_0^T a(t) exp(iEt/hbar) exp(-t/tau) [cos^2(pi t / 2T)] dt, normalized to max 1;
    P = 1 (prefactor "none"), E ("model": E on the axis of H as written) or E + offset ("abs")."""
    g = np.exp(-t / tau) if tau else np.ones_like(t)
    if cos2_T:
        g = g * np.cos(np.pi * t / (2 * cos2_T)) ** 2
    s = np.real(np.trapezoid(a[None, :] * g[None, :] * np.exp(1j * np.outer(E, t) / HBAR), t, axis=1))
    s = s * {"none": 1.0, "model": E, "abs": E + offset}[prefactor]
    return s / np.abs(s).max()


def apply_axis(M, A, ax):
    return np.moveaxis(np.tensordot(M, A, axes=([1], [ax])), 0, ax)


# ================================================================================================ exact
class Exact:
    def __init__(self, m: VCModel, nprim):
        self.m, self.nprim = m, tuple(int(n) for n in nprim)
        S = m.nstates
        d = [ho_dvr(n) for n in self.nprim]
        self.kin = [0.5 * m.omega[i] * d[i][2] for i in range(m.nmodes)]
        grids = np.meshgrid(*[x[0] for x in d], indexing="ij")
        V = np.zeros((S, S) + self.nprim)
        for s in range(S):
            V[s, s] += sum(0.5 * w * g ** 2 for w, g in zip(m.omega, grids))
        for c, b, k, ops in m.terms:
            f = np.full(self.nprim, c)
            for i, p in ops:
                f = f * grids[i] ** p
            V[b, k] += f
        self.V = V
        ev = np.linalg.eigvalsh(np.moveaxis(V.reshape(S, S, -1), -1, 0))
        self.Emin = ev.min() + sum(np.linalg.eigvalsh(K).min() for K in self.kin)
        self.Emax = ev.max() + sum(np.linalg.eigvalsh(K).max() for K in self.kin)
        g = d[0][3]
        for x in d[1:]:
            g = np.multiply.outer(g, x[3])
        self.psi0 = np.zeros((S,) + self.nprim, complex)
        self.psi0[m.init_state] = g

    def H(self, psi):
        out = np.einsum("ab...,b...->a...", self.V, psi)
        for i, K in enumerate(self.kin):
            out += apply_axis(K, psi, i + 1)
        return out

    def step(self, psi, dt):
        a, b = 0.505 * (self.Emax - self.Emin), 0.5 * (self.Emax + self.Emin)
        al = a * dt / HBAR
        c = jv(np.arange(int(al + 12 * al ** (1 / 3) + 30)), al)
        c = c[: int(np.nonzero(np.abs(c) > 1e-17)[0].max()) + 2]
        Hn = lambda v: (self.H(v) - b * v) / a
        t0, t1 = psi, Hn(psi)
        res = c[0] * t0 - 2j * c[1] * t1
        for k in range(2, len(c)):
            t0, t1 = t1, 2 * Hn(t1) - t0
            res = res + 2 * (-1j) ** k * c[k] * t1
        return np.exp(-1j * b * dt / HBAR) * res

    def run(self, tf, dt):
        psi, rec = self.psi0.copy(), dict(P=[], C=[], C2=[])
        for it in range(int(round(tf / dt)) + 1):
            rec["P"].append([np.vdot(p, p).real for p in psi])
            rec["C"].append(np.vdot(self.psi0, psi))
            rec["C2"].append(np.sum(psi * psi))
            if it < round(tf / dt):
                psi = self.step(psi, dt)
        out = {k: np.array(v) for k, v in rec.items()}
        out["t"] = dt * np.arange(len(out["P"]))
        return out


# ================================================================================================ MCTDH
class MCTDH:
    def __init__(self, m: VCModel, nprim, groups, nspf, eps=1e-8):
        self.m, self.eps = m, eps
        S, P = m.nstates, len(groups)
        self.S, self.P, self.groups = S, P, [list(g) for g in groups]
        self.nspf = [list(map(int, x)) for x in nspf]
        self.dvr = {i: ho_dvr(int(nprim[i])) for i in range(m.nmodes)}
        self.kin = {i: 0.5 * m.omega[i] * self.dvr[i][2] for i in range(m.nmodes)}
        self.pshape = [[len(self.dvr[i][0]) for i in g] for g in self.groups]
        self.N = [int(np.prod(s)) for s in self.pshape]
        owner = {i: p for p, g in enumerate(self.groups) for i in g}

        def pvec(p, opsm):
            grids = np.meshgrid(*[self.dvr[i][0] for i in self.groups[p]], indexing="ij")
            v = np.ones(self.pshape[p])
            for i, k in opsm:
                v = v * grids[self.groups[p].index(i)] ** k
            return v.ravel()
        self.hdiag = [[sum(0.5 * m.omega[i] * pvec(p, [(i, 2)]) for i in self.groups[p]) for p in range(P)]
                      for s in range(S)]
        self.const, corr = np.zeros(S), []
        for c, b, k, ops in m.terms:
            parts = {}
            for i, pw in ops:
                parts.setdefault(owner[i], []).append((i, pw))
            if b == k and not parts:
                self.const[b] += c
            elif b == k and len(parts) == 1:
                (p, o), = parts.items()
                self.hdiag[b][p] = self.hdiag[b][p] + c * pvec(p, o)
            else:
                corr.append((c, b, k, {p: pvec(p, o) for p, o in parts.items()}))
        self.nterms_raw = len(corr)
        self.corr = self._compress(corr)
        self.nHA = self.nMF = self.nspf_steps = 0

    @staticmethod
    def _compress(corr, tol=1e-12):
        groups = {}
        for c, b, k, pv in corr:
            groups.setdefault((b, k, tuple(sorted(pv))), []).append((c, pv))
        out = []
        for (b, k, parts), lst in groups.items():
            if len(parts) == 1:
                out.append((1.0, b, k, {parts[0]: sum(c * pv[parts[0]] for c, pv in lst)}))
            elif len(parts) == 2 and len(lst) > 1:
                p, q = parts
                Qu, Ru = np.linalg.qr(np.array([pv[p] for c, pv in lst]).T)
                Qv, Rv = np.linalg.qr(np.array([c * pv[q] for c, pv in lst]).T)
                u, sv, vt = np.linalg.svd(Ru @ Rv.T)
                for j in np.nonzero(sv > tol * sv[0])[0]:
                    out.append((sv[j], b, k, {p: Qu @ u[:, j], q: Qv @ vt[j]}))
            else:
                out += [(c, b, k, pv) for c, pv in lst]
        return out

    def hsep(self, s, p, U):
        X = U.reshape(*self.pshape[p], -1)
        out = sum(apply_axis(self.kin[i], X, a) for a, i in enumerate(self.groups[p])).reshape(U.shape)
        return out + self.hdiag[s][p][:, None] * U

    def initial(self):
        A = [np.zeros(self.nspf[s], complex) for s in range(self.S)]
        A[self.m.init_state][(0,) * self.P] = 1.0
        U = [[None] * self.P for _ in range(self.S)]
        for p in range(self.P):
            ns = [len(self.dvr[i][0]) for i in self.groups[p]]
            idx = sorted(np.ndindex(*[min(n, 12) for n in ns]), key=lambda t: (sum(t), t))
            for s in range(self.S):
                cols = []
                for t in idx[: self.nspf[s][p]]:
                    v = np.ones(1)
                    for a, i in enumerate(self.groups[p]):
                        v = np.multiply.outer(v, self.dvr[i][1][t[a]]).ravel()
                    cols.append(v)
                U[s][p] = np.array(cols).T.astype(complex)
        return A, U

    def _rinv(self, A, s, p):
        oth = [q for q in range(self.P) if q != p]
        w, V = np.linalg.eigh(np.tensordot(A[s].conj(), A[s], axes=(oth, oth)))
        w = w + self.eps * np.exp(-w / self.eps)
        return (V / w[None, :]) @ V.conj().T

    def _mats(self, U):
        ovl, Ms = {}, []
        for c, b, k, pv in self.corr:
            M = []
            for p in range(self.P):
                if p in pv:
                    M.append(U[b][p].conj().T @ (pv[p][:, None] * U[k][p]))
                elif b == k:
                    M.append(None)
                else:
                    ovl.setdefault((b, k, p), U[b][p].conj().T @ U[k][p])
                    M.append(ovl[(b, k, p)])
            Ms.append(M)
        hs = [[U[s][p].conj().T @ self.hsep(s, p, U[s][p]) for p in range(self.P)] for s in range(self.S)]
        return Ms, hs

    def HA(self, A, Ms, hs):
        out = [self.const[s] * A[s] for s in range(self.S)]
        for s in range(self.S):
            for p in range(self.P):
                out[s] = out[s] + apply_axis(hs[s][p], A[s], p)
        for (c, b, k, pv), M in zip(self.corr, Ms):
            X = A[k]
            for p in range(self.P):
                if M[p] is not None:
                    X = apply_axis(M[p], X, p)
            out[b] = out[b] + c * X
        return out

    def meanfields(self, A, Ms):
        """W[(b, p)] = [(k, vector or None, MF^T rho^-T)]: everything the SPF equation of (b, p) needs."""
        W = {(s, p): [] for s in range(self.S) for p in range(self.P)}
        rinv = {(s, p): self._rinv(A, s, p) for s in range(self.S) for p in range(self.P)}
        for (c, b, k, pv), M in zip(self.corr, Ms):
            for p in (list(pv) if b == k else range(self.P)):
                B = A[k]
                for q in range(self.P):
                    if q != p and M[q] is not None:
                        B = apply_axis(M[q], B, q)
                oth = [q for q in range(self.P) if q != p]
                MF = c * np.tensordot(A[b].conj(), B, axes=(oth, oth))
                W[(b, p)].append((k, pv.get(p), MF.T @ rinv[(b, p)].T))
        self.nMF += 1
        return W

    def dU(self, U, W):
        out = [[None] * self.P for _ in range(self.S)]
        for s in range(self.S):
            for p in range(self.P):
                X = self.hsep(s, p, U[s][p])
                for k, v, Wm in W[(s, p)]:
                    X = X + ((v[:, None] * U[k][p]) if v is not None else U[k][p]) @ Wm
                out[s][p] = (-1j / HBAR) * (X - U[s][p] @ (U[s][p].conj().T @ X))
        return out

    # packing
    def _pk(self, L):
        return np.concatenate([x.ravel() for x in L])

    def _flatU(self, U):
        return [U[s][p] for s in range(self.S) for p in range(self.P)]

    def _unU(self, v):
        U, off = [[None] * self.P for _ in range(self.S)], 0
        for s in range(self.S):
            for p in range(self.P):
                n = self.N[p] * self.nspf[s][p]
                U[s][p] = v[off:off + n].reshape(self.N[p], self.nspf[s][p])
                off += n
        return U

    def _unA(self, v):
        out, off = [], 0
        for s in range(self.S):
            n = int(np.prod(self.nspf[s]))
            out.append(v[off:off + n].reshape(self.nspf[s]))
            off += n
        return out

    def observables(self, A, U, A0, U0):
        P = [np.vdot(a, a).real for a in A]
        C = C2 = 0.0
        for s in range(self.S):
            X0, X2 = A[s], A[s]
            for p in range(self.P):
                X0 = apply_axis(U0[s][p].conj().T @ U[s][p], X0, p)
                X2 = apply_axis(U[s][p].T @ U[s][p], X2, p)
            C += np.vdot(A0[s], X0)
            C2 += np.sum(A[s] * X2)
        return P, C, C2

    def run_vmf(self, tf, dt, rtol=1e-8):
        A0, U0 = self.initial()
        nA = sum(int(np.prod(n)) for n in self.nspf)

        def f(t, y):
            A, U = self._unA(y[:nA]), self._unU(y[nA:])
            Ms, hs = self._mats(U)
            dA = [(-1j / HBAR) * x for x in self.HA(A, Ms, hs)]
            return np.concatenate([self._pk(dA), self._pk(self._flatU(self.dU(U, self.meanfields(A, Ms))))])
        y0 = np.concatenate([self._pk(A0), self._pk(self._flatU(U0))])
        te = dt * np.arange(int(round(tf / dt)) + 1)
        sol = solve_ivp(f, (0, tf), y0, method="DOP853", t_eval=te, rtol=rtol, atol=rtol * 1e-2)
        obs = [self.observables(self._unA(y[:nA]), self._unU(y[nA:]), A0, U0) for y in sol.y.T]
        return dict(t=sol.t, P=np.array([o[0] for o in obs]), C=np.array([o[1] for o in obs]),
                    C2=np.array([o[2] for o in obs]))

    def _propA(self, A, U, tau, tol=1e-12, kmax=40):
        Ms, hs = self._mats(U)
        v = self._pk(A)
        b0 = np.linalg.norm(v)
        V, al, be = [v / b0], [], []
        for j in range(kmax):
            w = self._pk(self.HA(self._unA(V[j]), Ms, hs))
            self.nHA += 1
            a = np.vdot(V[j], w).real
            w = w - a * V[j] - (be[-1] * V[j - 1] if j else 0)
            for x in V:
                w = w - np.vdot(x, w) * x
            al.append(a)
            b = np.linalg.norm(w)
            ev, Z = np.linalg.eigh(np.diag(al) + np.diag(be, 1) + np.diag(be, -1))
            c = Z @ (np.exp(-1j * ev * tau / HBAR) * Z[0].conj())
            if abs(b * c[-1]) < tol or b < 1e-14:
                return self._unA(b0 * sum(ci * x for ci, x in zip(c, V)))
            be.append(b)
            V.append(w / b)
        raise RuntimeError("Lanczos not converged: reduce tau")

    def _propU(self, U, W, tau, rtol):
        f = lambda t, v: self._pk(self._flatU(self.dU(self._unU(v), W)))
        sol = solve_ivp(f, (0, tau), self._pk(self._flatU(U)), method="DOP853", rtol=rtol, atol=rtol * 1e-2)
        self.nspf_steps += len(sol.t)
        return self._unU(sol.y[:, -1])

    def run_cmf(self, tf, dt, tau, rtol=1e-9):
        A0, U0 = self.initial()
        A, U = [a.copy() for a in A0], [[u.copy() for u in r] for r in U0]
        nsub = int(round(dt / tau))
        assert abs(nsub * tau - dt) < 1e-12, "dt must be a multiple of tau"
        rec = [self.observables(A, U, A0, U0)]
        for it in range(int(round(tf / dt))):
            for _ in range(nsub):
                W0 = self.meanfields(A, self._mats(U)[0])
                Ah, Uh = self._propA(A, U, tau / 2), self._propU(U, W0, tau / 2, rtol)
                Wm = self.meanfields(Ah, self._mats(Uh)[0])
                U, A = self._propU(U, Wm, tau, rtol), self._propA(self._propA(A, Uh, tau / 2), Uh, tau / 2)
            rec.append(self.observables(A, U, A0, U0))
        return dict(t=dt * np.arange(len(rec)), P=np.array([o[0] for o in rec]), C=np.array([o[1] for o in rec]),
                    C2=np.array([o[2] for o in rec]))


# ================================================================================================ self-test
TEST_OP = """
PARAMETER-SECTION
wt = 0.10 , ev
wc = 0.12 , ev
delta = 0.20 , ev
k1 = -0.08 , ev
k2 = 0.11 , ev
lam = 0.09 , ev
g2 = -0.01 , ev
kb = 0.006 , ev
end-parameter-section
HAMILTONIAN-SECTION
modes | el | vt | vc
1.0*wt |2 KE
1.0*wc |3 KE
0.5*wt |2 q^2
0.5*wc |3 q^2
-delta |1 S1&1
delta |1 S2&2
k1 |1 S1&1 |2 q
k2 |1 S2&2 |2 q
g2 |1 S2&2 |3 q^2
lam |1 S1&2 |3 q
2.0*kb |1 S1&2 |2 q |3 q
end-hamiltonian-section
end-operator
"""


def selftest():
    ok = True

    def check(name, val, lim):
        nonlocal ok
        good = val < lim
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  {name}: {val:.2e} (< {lim:g})", flush=True)
    m = VCModel.from_op(TEST_OP, init_state=1, name="test")
    t = {(b, k, ops): c for c, b, k, ops in m.terms}
    check("parse: 2.0*kb bilinear kept literally, S1&2 symmetric",
          abs(t[(0, 1, ((0, 1), (1, 1)))] - 0.012) + abs(t[(1, 0, ((0, 1), (1, 1)))] - 0.012), 1e-15)
    # moments vs a brute-force matrix in a product HO basis
    ex = Exact(m, (12, 12))
    psi0 = ex.psi0
    Hp = ex.H(psi0)
    mean, var = np.vdot(psi0, Hp).real, np.vdot(Hp, Hp).real - np.vdot(psi0, Hp).real ** 2
    mo = m.moments()
    check("moments: <H> vs DVR matrix", abs(mo["mean"] - mean), 2e-3)
    check("moments: sigma vs DVR matrix", abs(mo["sigma"] - np.sqrt(var)), 2e-3)
    # exact vs the analytic displaced oscillator (1 mode, 1 state)
    w, k, E = 0.1, 0.3, 0.05                  # H = E + w/2 (p^2 + q^2) + k q, start |0>
    d = VCModel("osc", ["q"], [w], ["S1"], [(k, 0, 0, [(0, 1)]), (E, 0, 0, [])], 0)
    r = Exact(d, (60,)).run(20.0, 0.5)
    S = k ** 2 / (2 * w ** 2)
    ana = np.exp(-1j * (E + w / 2 - k ** 2 / (2 * w)) * r["t"] / HBAR) * np.exp(-S * (1 - np.exp(-1j * w * r["t"] / HBAR)))
    check("exact vs analytic displaced-oscillator a(t)", float(np.abs(r["C"] - ana).max()), 1e-6)
    # MCTDH: full-SPF limit = exact, single and combined particles; CMF = VMF
    ref = Exact(m, (8, 6)).run(8.0, 0.5)
    for groups, ns, tag in (([[0], [1]], [8, 6], "single"), ([[0, 1]], [48], "combined")):
        out = MCTDH(m, (8, 6), groups, [ns, ns]).run_vmf(8.0, 0.5, rtol=1e-11)
        check(f"MCTDH full-SPF limit = exact ({tag} particles)", float(np.abs(out["P"] - ref["P"]).max()), 1e-8)
    mc = MCTDH(m, (12, 10), [[0], [1]], [[4, 3], [4, 3]], eps=1e-10)
    v = mc.run_vmf(6.0, 0.5, rtol=1e-11)
    c = mc.run_cmf(6.0, 0.5, 0.05, rtol=1e-11)
    check("MCTDH CMF(tau = 0.05 fs) vs VMF", float(np.abs(v["P"] - c["P"]).max()), 1e-5)
    check("a(2t) trick: C2(t) = C(2t) (exact engine)", float(np.abs(r["C2"][:21] - r["C"][::2][:21]).max()), 1e-10)
    # spectrum: Poisson progression of the displaced oscillator (H as written, no prefactor): lines at
    # E00 + n w with E00 = E + w/2 - k^2/(2w); for S = 4.5 the strongest is n = 4
    rl = Exact(d, (60,)).run(400.0, 0.5)
    Eg = np.linspace(-0.6, 0.6, 12001)
    sp = spectrum(2 * rl["t"], rl["C2"], 300.0, Eg)
    E00 = E + w / 2 - k ** 2 / (2 * w)
    check("spectrum: strongest line at E00 + 4w (eV)", abs(Eg[int(np.argmax(sp))] - (E00 + 4 * w)), 1e-3)
    print("selftest", "PASS" if ok else "FAIL")
    return ok


# ================================================================================================ CLI
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("selftest")
    p = sp.add_parser("parse-op")
    p.add_argument("op")
    p.add_argument("--init", type=int, default=2, help="initial electronic state (1-based)")
    p.add_argument("--out", required=True)
    p = sp.add_parser("moments")
    p.add_argument("model")
    for name in ("exact", "mctdh"):
        p = sp.add_parser(name)
        p.add_argument("model")
        p.add_argument("--nprim", type=int, nargs="+", required=True)
        p.add_argument("--tf", type=float, default=120.0)
        p.add_argument("--dt", type=float, default=0.5)
        p.add_argument("--out", required=True)
        if name == "mctdh":
            p.add_argument("--groups", default=None, help="particles, e.g. '0,1;2,3' (default one mode each)")
            p.add_argument("--nspf", type=int, nargs="+", required=True, help="SPFs per particle (initial state)")
            p.add_argument("--nspf1", type=int, nargs="+", default=None, help="SPFs per particle, other states")
            p.add_argument("--integrator", choices=["vmf", "cmf"], default="vmf")
            p.add_argument("--tau", type=float, default=0.1)
            p.add_argument("--eps", type=float, default=1e-8)
            p.add_argument("--rtol", type=float, default=1e-8)
    p = sp.add_parser("spectrum")
    p.add_argument("npz")
    p.add_argument("--tau", type=float, default=30.0)
    p.add_argument("--cos2", action="store_true", help="also apply cos^2(pi t/2T)")
    p.add_argument("--prefactor", choices=["none", "model", "abs"], default="none",
                   help="none: Re int ...; model: x E (axis of H as written); abs: x (E + --offset)")
    p.add_argument("--offset", type=float, default=0.0, help="eV added to E for --prefactor abs")
    p.add_argument("--emin", type=float, required=True)
    p.add_argument("--emax", type=float, required=True)
    p.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.cmd == "selftest":
        sys.exit(0 if selftest() else 1)
    if a.cmd == "parse-op":
        m = VCModel.from_op(open(a.op).read(), a.init - 1, name=a.op)
        m.to_json(a.out)
        print(f"{m.nmodes} modes, {m.nstates} states, {len(m.terms)} terms; moments {m.moments()}")
        return
    if a.cmd == "spectrum":
        d = np.load(a.npz)
        t, c = (2 * d["t"], d["C2"]) if "C2" in d else (d["t"], d["C"])
        E = np.linspace(a.emin, a.emax, 2000)
        np.savetxt(a.out, np.c_[E, spectrum(t, c, a.tau, E, t[-1] if a.cos2 else None, a.prefactor, a.offset)],
                   delimiter=",",
                   header="E_eV,sigma_norm")
        return
    m = VCModel.from_json(a.model)
    if a.cmd == "moments":
        print(json.dumps(m.moments()))
        return
    if len(a.nprim) == 1:
        a.nprim = a.nprim * m.nmodes
    t0 = time.time()
    if a.cmd == "exact":
        out, meta = Exact(m, a.nprim).run(a.tf, a.dt), {}
    else:
        groups = [[i] for i in range(m.nmodes)] if a.groups is None else \
            [[int(v) for v in g.split(",")] for g in a.groups.split(";")]
        nspf = [a.nspf if s == m.init_state else (a.nspf1 or a.nspf) for s in range(m.nstates)]
        eng = MCTDH(m, a.nprim, groups, nspf, eps=a.eps)
        out = eng.run_vmf(a.tf, a.dt, a.rtol) if a.integrator == "vmf" else eng.run_cmf(a.tf, a.dt, a.tau, a.rtol)
        meta = dict(groups=groups, nspf=nspf, integrator=a.integrator, eps=a.eps, terms=[eng.nterms_raw, len(eng.corr)])
    np.savez(a.out + ".npz", **out)
    meta.update(cmd=a.cmd, model=m.name, nprim=a.nprim, tf=a.tf, dt=a.dt, wall_s=time.time() - t0,
                norm_final=float(out["P"][-1].sum()))
    json.dump(meta, open(a.out + ".json", "w"), indent=1)
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
