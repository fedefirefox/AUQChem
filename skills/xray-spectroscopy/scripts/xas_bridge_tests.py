# SPDX-License-Identifier: Apache-2.0
"""Synthetic tests of the snapshot bridge (xas_bridge.py): ordering, signed mapping, sign algebra, gates, intruders,
overlap mapping, input generation, from-traj and the coherent absorption. No OpenMolcas, no cluster (~10 s).

Run: python xas_bridge.py selftest      (or python xas_bridge_tests.py)
Each test builds a planted model (VAL basis, CAS' = signed permutation of VAL, MIX = XMS rotation of CAS', SHARC = MIX
with hidden phases) and checks the bridge output against an independent evaluation of the planted truth.
Tested 23 Nov 2026: all tests pass for the two state sets STATE_SETS.
Provenance: the 10 pytest tests of a bridge project (one state set) and 4 of an earlier bridge, parametrised and
extended (W orthonormality, input generation, from-traj with a stale-DM step).
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xas_bridge as X  # noqa: E402

STATE_SETS = ([6, 0, 5], [5, 0, 4])


def _rand_orth(rng, k):
    return np.linalg.qr(rng.normal(size=(k, k)))[0]


def _hermitian(rng, n, scale):
    a = (rng.normal(size=(n, n)) + 1j * rng.normal(size=(n, n))) * scale
    h = a + a.conj().T
    np.fill_diagonal(h, 0.0)
    return h


def build_model(states, seed=7, ncs=4, nct=3, so=False):
    rng = np.random.default_rng(seed)
    NS, NT = states[0], states[2]
    nsf = sum(states)
    comps = X.molcas_components(states)
    idx = {c: k for k, c in enumerate(comps)}
    sfi = X.sf_index(states)
    blocks = {0: list(range(NS)), 2: list(range(NS, nsf))}
    D_val = np.zeros((3, nsf, nsf))
    for r in blocks.values():
        for c in range(3):
            m = rng.normal(size=(len(r), len(r)))
            D_val[c][np.ix_(r, r)] = m + m.T
    SOC_val = _hermitian(rng, len(comps), 1e-3)
    E_val = np.concatenate([np.sort(rng.uniform(0, 0.2, NS)), np.sort(rng.uniform(0.1, 0.25, NT))]) - 500.0
    sigma = np.arange(nsf)
    for r in blocks.values():
        sigma[r] = np.array(r)[rng.permutation(len(r))]
    s_true = rng.choice([-1.0, 1.0], size=nsf)
    D_cas = D_val[:, sigma][:, :, sigma] * s_true[None, :, None] * s_true[None, None, :]
    inv = {v: k for k, v in sfi.items()}
    cas2val = np.array([idx[(c[0], inv[sigma[sfi[c[:2]]]][1], c[2])] for c in comps])
    sc = np.array([s_true[sfi[c[:2]]] for c in comps])
    SOC_cas = SOC_val[np.ix_(cas2val, cas2val)] * sc[:, None] * sc[None, :]
    E_cas = E_val[sigma]
    E_cas_c = np.array([E_cas[sfi[c[:2]]] for c in comps])
    A = {"sf_energies": E_cas, "sf_dip": D_cas, "hso": np.diag(E_cas_c).astype(complex) + SOC_cas}
    W = {0: _rand_orth(rng, NS), 2: _rand_orth(rng, NT)}
    n = 2 * nsf
    S = np.eye(n)
    S[0:NS, NS:2 * NS] = W[0]
    S[NS:2 * NS, 0:NS] = W[0].T
    o = 2 * NS
    S[o:o + NT, o + NT:o + 2 * NT] = W[2]
    S[o + NT:o + 2 * NT, o:o + NT] = W[2].T
    O = {"overlaps": S}
    p_true = rng.choice([-1.0, 1.0], size=nsf)
    Wc = X.component_expansion(states, W)
    pc = np.array([p_true[sfi[c[:2]]] for c in comps])
    S_mix = (Wc.conj().T @ SOC_cas @ Wc) * pc[:, None] * pc[None, :]
    H_mol = np.diag(E_cas_c + 0.003).astype(complex) + S_mix
    Wsf = np.zeros((nsf, nsf))
    for mi, r in blocks.items():
        Wsf[np.ix_(r, r)] = W[mi]
    D_mix_sf = np.einsum("ji,cjk,kl->cil", Wsf, D_cas, Wsf) * p_true[None, :, None] * p_true[None, None, :]
    D_mol = np.zeros((3, len(comps), len(comps)))
    for a_, ca in enumerate(comps):
        for b_, cb in enumerate(comps):
            if ca[0] == cb[0] and ca[2] == cb[2]:
                D_mol[:, a_, b_] = D_mix_sf[:, sfi[ca[:2]], sfi[cb[:2]]]
    c_mch = rng.normal(size=len(comps)) + 1j * rng.normal(size=len(comps))
    st = {"states": np.array(states), "H": X.to_sharc(H_mol, states), "DM": X.to_sharc(D_mol.astype(complex), states),
          "c_mch": c_mch / np.linalg.norm(c_mch), "time_fs": 0.0, "step": 0}
    core_comps = [(0, k, 0.0) for k in range(ncs)] + [(2, k, ms) for k in range(nct) for ms in (1.0, 0.0, -1.0)]
    nB = nsf + ncs + nct
    D_B = np.zeros((3, nB, nB))
    D_B[:, :nsf, :nsf] = D_val
    for k in range(ncs):
        for j in blocks[0]:
            v = rng.normal(size=3)
            D_B[:, nsf + k, j] = v
            D_B[:, j, nsf + k] = v
    for k in range(nct):
        for j in blocks[2]:
            v = rng.normal(size=3)
            D_B[:, nsf + ncs + k, j] = v
            D_B[:, j, nsf + ncs + k] = v
    Ecore = np.concatenate([8.5 + rng.uniform(0, 0.2, ncs), 8.55 + rng.uniform(0, 0.2, nct)]) - 500.0
    B = {"sf_energies": np.concatenate([E_val, Ecore]), "sf_dip": D_B}
    if so:
        n_all = len(comps) + len(core_comps)
        H_B = np.zeros((n_all, n_all), dtype=complex)
        H_B[:len(comps), :len(comps)] = np.diag([E_val[sfi[c[:2]]] for c in comps]) + SOC_val
        core_E = np.array([Ecore[c[1]] if c[0] == 0 else Ecore[ncs + c[1]] for c in core_comps])
        H_B[len(comps):, len(comps):] = np.diag(core_E) + _hermitian(rng, len(core_comps), 2e-3)
        Eb, Ub = np.linalg.eigh(H_B)
        B.update(hso=H_B, so_coeff=Ub, so_energies_abs=Eb, so_eigen_residual=0.0)
    truth = {"p": p_true, "s": s_true, "sigma": sigma, "W": W, "core_comps": core_comps}
    return st, A, O, B, truth


def true_t(states, st, B, truth, ncs, nct, so, mch=False):
    nsf = sum(states)
    comps = X.molcas_components(states)
    idx = {c: k for k, c in enumerate(comps)}
    sfi = X.sf_index(states)
    inv = {v: k for k, v in sfi.items()}
    E, V = np.linalg.eigh(st["H"])
    if mch:
        V = np.eye(len(comps))
    nval = len(comps)
    Xk = np.zeros((nval, V.shape[1]), dtype=complex)
    for a_, (mi, i, ms) in enumerate(X.sharc_components(states)):
        for j in range(states[mi]):
            jg = sfi[(mi, j)]
            Xk[idx[(mi, inv[truth["sigma"][jg]][1], ms)], :] += (truth["p"][sfi[(mi, i)]] * truth["W"][mi][j, i]
                                                               * truth["s"][jg] * V[a_, :])
    cc = truth["core_comps"]
    if so:
        U = B["so_coeff"]
        w = np.sum(np.abs(U[nval:, :]) ** 2, axis=0)
        Uf = U[nval:, np.where(w > 0.99)[0]]
    else:
        Uf = np.eye(len(cc))
    t = np.zeros((3, Uf.shape[1], V.shape[1]), dtype=complex)
    for n_, c in enumerate(cc):
        csf = nsf + (c[1] if c[0] == 0 else ncs + c[1])
        for m_, vc in enumerate(comps):
            if c[0] == vc[0] and c[2] == vc[2]:
                t += np.conj(Uf[n_, :])[None, :, None] * B["sf_dip"][:, csf, sfi[vc[:2]]][:, None, None] * Xk[m_, :][None, None, :]
    return t


def _check(res, tt, key):
    k = np.unravel_index(np.argmax(np.abs(tt)), tt.shape)
    g = np.real(res[key][k] / tt[k])            # one global sign of the wavefunction phase is arbitrary
    assert abs(abs(g) - 1) < 1e-8, g
    assert np.abs(res[key] - g * tt).max() < 1e-8


# ---------------------------------------------------------------------------- tests (each takes the state set)
def test_ordering(S):
    ns, nt = S[0], S[2]
    sh = X.sharc_components(S)
    assert sh[:ns] == [(0, k, 0) for k in range(ns)]
    assert sh[ns:ns + nt] == [(2, k, -1.0) for k in range(nt)]
    assert sh[ns + 2 * nt:ns + 3 * nt] == [(2, k, 1.0) for k in range(nt)]
    x = np.diag(np.arange(float(ns + 3 * nt)))
    assert np.allclose(X.to_sharc(X.to_molcas(x, S), S), x)


def test_recover_signs_components(S):
    p_true = np.array([1, -1, 1, -1, -1, 1.0])
    edges = [(0, 1, -1, 1.0), (1, 2, -1, 2.0), (3, 4, 1, 1.0), (4, 5, -1, 0.5)]
    p, worst, missing, comps = X.recover_signs(6, edges, roots=[0, 3])
    assert missing == [3, 4, 5] and comps == [[0, 1, 2], [3, 4, 5]] and worst == 0.0
    assert np.all(p[:3] == p_true[:3]) and np.all(p[3:] * p[3] == p_true[3:] * p_true[3])


def test_mapping_spin_free(S):
    for seed in (1, 7, 23):
        st, A, O, B, truth = build_model(S, seed, so=False)
        res, diag = X.compute_bridge(st, A, O, B, [4, 3], so=False)
        assert diag["mapping_ok"], diag["gate_checks"]
        assert not diag["val_vs_cas"]["soc_edges"] and diag["val_vs_cas"]["blocks_connected"]
        assert diag["val_sigma"] == truth["sigma"].tolist()
        for mch, key in ((False, "t_diag"), (True, "t_mch")):
            tt = true_t(S, st, B, truth, 4, 3, so=False, mch=mch)
            for m in (1, 3):                       # SF blocks are signed independently: check each multiplicity
                sel = res["core_label"][:, 0] == m
                _check({key: res[key][:, sel]}, tt[:, sel], key)
        assert np.allclose(res["f_mch"], X.xm.fosc_ev(res["omega_mch"], res["t_mch"]))


def test_mapping_spin_orbit(S):
    for seed in (2, 11):
        st, A, O, B, truth = build_model(S, seed, so=True)
        res, diag = X.compute_bridge(st, A, O, B, [4, 3], so=True)
        assert diag["mapping_ok"], diag["gate_checks"]
        assert diag["val_vs_cas"]["soc_edges"]
        _check(res, true_t(S, st, B, truth, 4, 3, so=True), "t_diag")
        _check(res, true_t(S, st, B, truth, 4, 3, so=True, mch=True), "t_mch")
        assert abs(diag["norm_wavepacket"] - 1) < 1e-10


def test_hidden_phase_recovered(S):
    st, A, O, B, truth = build_model(S, 5)
    res, diag = X.compute_bridge(st, A, O, B, [4, 3])
    p = np.array(diag["sharc_phases"])
    assert np.all(p * p[0] == truth["p"] * truth["p"][0])
    assert diag["sharc_vs_recomputed"]["dipole_residual"] < 1e-10 and diag["sharc_vs_recomputed"]["soc_residual"] < 1e-10


def test_W_orthonormality(S):
    st, A, O, B, truth = build_model(S, 9)
    _, diag = X.compute_bridge(st, A, O, B, [4, 3])
    assert max(diag["W_orthonormality"].values()) < 1e-6


def test_gate_fails_on_wrong_jobmix(S):
    st, A, O, B, truth = build_model(S, 3)
    NS = S[0]
    O2 = {"overlaps": O["overlaps"].copy()}
    O2["overlaps"][0:NS, NS:2 * NS] = _rand_orth(np.random.default_rng(99), NS)   # overlaps of a different snapshot
    _, diag = X.compute_bridge(st, A, O2, B, [4, 3])
    assert not diag["mapping_ok"]


def test_so_model_and_per_sf_lines(S):
    om = np.array([[160.0], [161.0]])
    f = np.array([[0.3], [0.6]])
    o2, f2 = X.xm.so_model_lines(om, f)
    assert np.allclose(o2[:, 0, 0], [159.6, 160.8]) and np.allclose(f2.sum(axis=0), f)
    res = {"core_label": np.array([[1, 0, 0.0], [3, 0, 1.0], [3, 0, 0.0], [3, 0, -1.0]]),
           "omega_mch": np.full((4, 1), 2.0), "f_mch": np.array([[1.0], [0.1], [0.2], [0.3]])}
    lines = X.per_sf_lines(res, 0)
    assert lines[0] == (1, 0, 2.0, 1.0) and abs(lines[1][3] - 0.6) < 1e-12


def test_read_rassi_undoes_sfs_signs(S):
    import h5py
    n = 3
    D = np.zeros((3, n, n))
    D[0] = [[1.0, 0.5, 0.2], [0.5, 2.0, 0.3], [0.2, 0.3, 3.0]]
    with tempfile.TemporaryDirectory() as td:
        with h5py.File(Path(td) / "x.rassi.h5", "w") as h:
            h["SFS_ENERGIES"] = np.array([-1.0, -0.9, -0.8])
            h["SFS_EDIPMOM"] = D
            h["SFS_COEFFICIENTS"] = np.diag([1.0, -1.0, 1.0])
            h.attrs["STATE_SPINMULT"] = np.array([1, 1, 1])
        r = X.read_rassi(Path(td) / "x.rassi.h5")
    assert r["sfs_purity"] == 1.0 and np.allclose(r["sf_dip"][0, 0, 1], -0.5) and np.allclose(r["sf_dip"][0, 0, 2], 0.2)


def test_reduce_val_drops_intruders(S):
    st, A, O, B, truth = build_model(S, 5, so=False)
    ns, nt = S[0], S[2]
    E, D = B["sf_energies"], B["sf_dip"]
    rows = list(range(len(E)))
    newE = list(E)
    for pos in sorted({0: 3, 2: ns + 1 + 2}.values(), reverse=True):
        ref = rows[pos - 1]
        newE.insert(pos, E[ref] + 1e-4)
        rows.insert(pos, -1)
    newE = np.array(newE)
    N = len(newE)
    D2 = np.zeros((3, N, N))
    real = [k for k, r in enumerate(rows) if r >= 0]
    D2[np.ix_(range(3), real, real)] = D
    for k, r in enumerate(rows):
        if r < 0:
            D2[:, k, k] = 25.0                           # intruder: very different permanent dipole
    B2 = dict(B, sf_energies=newE, sf_dip=D2)
    Br, info = X.reduce_val(B2, A, S, 1)
    assert len(info["S"]["dropped"]) == 1 and len(info["T"]["dropped"]) == 1, info
    assert np.allclose(Br["sf_energies"], E) and np.allclose(Br["sf_dip"], D)
    r1, d1 = X.compute_bridge(st, A, O, B, [4, 3], so=False)
    r2, d2 = X.compute_bridge(st, A, O, Br, [4, 3], so=False)
    assert d2["mapping_ok"] and np.allclose(r1["f_mch"], r2["f_mch"])


def test_overlap_mapping_equals_permutation(S):
    ns, nt = S[0], S[2]
    st, A, O, B, truth = build_model(S, 11, so=False)
    sig, s = truth["sigma"], truth["s"]
    ovl = {}
    for mi, r in ((0, list(range(ns))), (2, list(range(ns, ns + nt)))):
        M = np.zeros((len(r), len(r)))
        for jj, j in enumerate(r):
            M[sig[j] - r[0], jj] = s[j]
        ovl[mi] = M
    r1, d1 = X.compute_bridge(st, A, O, B, [4, 3], so=False)
    r2, d2 = X.compute_bridge(st, A, O, B, [4, 3], so=False, val_ovl=ovl)
    assert d2["mapping_ok"] and d2["val_vs_cas"]["method"] == "overlap" and d2["val_sigma"] == truth["sigma"].tolist()
    assert np.allclose(r1["f_mch"], r2["f_mch"]) and np.allclose(r1["f_diag"], r2["f_diag"])
    rng = np.random.default_rng(3)
    noisy = {mi: 0.97 * M + 0.02 * rng.normal(size=M.shape) for mi, M in ovl.items()}
    r3, d3 = X.compute_bridge(st, A, O, B, [4, 3], so=False, val_ovl=noisy)
    assert d3["mapping_ok"] and min(d3["val_vs_cas"]["overlap_min_sv"].values()) > 0.9
    assert np.abs(r3["f_mch"] - r1["f_mch"]).max() < 0.1 * r1["f_mch"].max()


def test_coherent_absorption(S):
    st, A, O, B, truth = build_model(S, 7, so=False)
    res, diag = X.compute_bridge(st, A, O, B, [4, 3], so=False)
    grid = np.linspace(res["omega_diag"].min() - 2, res["omega_diag"].max() + 2, 1501)
    d1 = np.zeros_like(res["d"])
    d1[0] = 1.0
    sp = X.snapshot_spectrum(res, grid, 0.05, "iso", d=d1)
    assert np.abs(sp["coherence"]).max() < 1e-12 * max(np.abs(sp["full"]).max(), 1)     # one state: no coherence
    sp2 = X.snapshot_spectrum(res, grid, 0.05, "iso")
    assert np.abs(sp2["coherence"]).max() > 1e-6 and np.all(sp2["population"] >= -1e-12)
    eps = [1.0, 0.0, 0.0]
    sx = X.snapshot_spectrum(res, grid, 0.05, "par", eps, d=d1)
    sy = X.snapshot_spectrum(res, grid, 0.05, "par", [0, 1.0, 0], d=d1)
    sz = X.snapshot_spectrum(res, grid, 0.05, "par", [0, 0, 1.0], d=d1)
    assert np.allclose((sx["full"] + sy["full"] + sz["full"]) / 3, sp["full"])          # iso = mean of x, y, z


# ---------------------------------------------------------------------------- input generation and from-traj
def _fake_casp(path, nb_extra=4):
    """C1 CASP h5: centres S1, C2, H3; AOs S 1s 2s 3s 2p(x3) 3p(x3), C 1s 2s 2p(x3), H 1s 2s, S 4s; MOs = AOs (S = 1),
    ordered so that inactive = [S1s, S2s, S2p x3, C1s] + active [S3s, S3p x3] + virtuals (last: S 4s)."""
    import h5py
    ao = []                                          # (centre 1-based, shell, l, m)
    ao += [(1, 1, 0, 0), (1, 2, 0, 0), (1, 3, 0, 0)] + [(1, 1, 1, m) for m in (1, -1, 0)] + [(1, 2, 1, m) for m in (1, -1, 0)]
    ao += [(2, 1, 0, 0), (2, 2, 0, 0)] + [(2, 1, 1, m) for m in (1, -1, 0)]
    ao += [(3, 1, 0, 0), (3, 2, 0, 0), (1, 4, 0, 0)]
    nb = len(ao)
    mo_order = [0, 1, 3, 4, 5, 9,       # inactive: S1s S2s S2p(3) C1s
                2, 6, 7, 8,             # active: S3s S3p(3)
                10, 11, 12, 13, 14, 15, 16]  # virtual: C2s C2p(3) H1s H2s S4s
    C = np.eye(nb)[mo_order]
    with h5py.File(path, "w") as h:
        h.attrs["NSYM"] = 1
        h.attrs["NBAS"] = np.array([nb])
        h["MO_VECTORS"] = C.reshape(-1)
        h["AO_OVERLAP_MATRIX"] = np.eye(nb).reshape(-1)
        h["BASIS_FUNCTION_IDS"] = np.array(ao)
        h["CENTER_LABELS"] = np.array([b"S1", b"C2", b"H3"])
        h["MO_TYPEINDICES"] = np.array([b"i"] * 6 + [b"2"] * 4 + [b"s"] * 7)
        h["MO_ENERGIES"] = np.zeros(nb)
    return mo_order


def test_input_generation(S):
    cfg = X.load_config(None)
    cfg["dynamics"].update(states=[2, 0, 1], inactive=6, ras2=4, nactel=6)
    cfg["probes"] = {"K": {"element": "S", "shells": ["1s"], "n3": 2, "ras3": {"method": "hrich", "pool": 7},
                           "core_roots": [3, 0, 2], "so": False, "ejob": True, "valextra": 1},
                     "L23": {"element": "S", "shells": ["2p"], "n3": 1, "ras3": {"method": "lowest"},
                             "core_roots": [3, 3], "so": True, "ejob": True, "valextra": 0}}
    with tempfile.TemporaryDirectory() as td:
        snap = Path(td) / "snap"
        (snap / "A").mkdir(parents=True)
        (snap / "geom.xyz").write_text("3\n\nS 0 0 0\nC 0 0 1.8\nH 0 1 2.5\n")
        for tag in ("S", "T"):
            _fake_casp(snap / "A" / f"CASP_{tag}.rasscf.h5")
        ns = type("A", (), {})()
        ns.snap, ns.probe, ns.n3, ns.ncore, ns.so, ns.ras3, ns.valextra, ns.variant = snap, "K", None, None, False, None, None, None
        var = X.cmd_input_b(ns, cfg)
        vj = json.loads((snap / var / "variant.json").read_text())
        assert vj["orbitals"]["S"]["ras1"] == [1], vj["orbitals"]            # S 1s = MO 1 (by n, l, not by index)
        assert vj["orbitals"]["S"]["ras3"] == [15, 17], vj["orbitals"]       # the most S-rich (S 4s) + the most H-rich (H 1s)
        txt = (snap / var / "B" / "xas_B.input").read_text()
        assert "NROFJOBIPHS\n 4 3 2 3 2\n" in txt and " EJOB\n" in txt and "SUBSets = 5" in txt and "SPINORBIT" not in txt
        assert txt.count("HEXS") == 2 and "Nactel = 8 1 1" in txt and "Inactive = 5" in txt
        o = X.morb.read_inporb(snap / var / "B" / "VAL_S.RasOrb")
        assert o["index"][0] == "iiiii12222" + "33" + "sssss" and o["rulers"] == [1], o["index"]
        ns.probe = "L23"
        var2 = X.cmd_input_b(ns, cfg)
        vj2 = json.loads((snap / var2 / "variant.json").read_text())
        assert vj2["orbitals"]["T"]["ras1"] == [3, 4, 5] and vj2["core_roots"] == [3, 0, 3]
        assert "SPINORBIT" in (snap / var2 / "B" / "xas_B.input").read_text()
        ns.probe = "bad"
        cfg["probes"]["bad"] = dict(cfg["probes"]["K"], shells=["3d"])
        try:
            X.cmd_input_b(ns, cfg)
            raise AssertionError("a missing core shell must be refused")
        except SystemExit:
            pass
        shutil_copy = __import__("shutil").copy2
        shutil_copy(snap / "geom.xyz", snap / "A" / "geom.xyz")
        X.cmd_input_a(type("A", (), {"snap": snap})(), cfg)
        ta = (snap / "A" / "xas_A.input").read_text()
        assert "NROFJOBIPHS\n 4 2 2 1 1\n" in ta and "STOVerlaps" in ta and ta.count("CIONLY") == 2


def test_from_traj_stale_dm(S):
    from auqlib import sharc_io
    with tempfile.TemporaryDirectory() as td:
        traj = Path(td) / "traj"
        (traj / "restart").mkdir(parents=True)
        sharc_io._fake_outdat(traj / "output.dat", [2, 0, 1], nsteps=3, stale_at=2)
        for step in range(3):
            for m in (1, 3):
                (traj / "restart" / f"MOLCAS.{m}.JobIph.{step}").write_text("x")
        cfg = X.load_config(None)
        ns = type("A", (), {})()
        ns.traj, ns.out, ns.every, ns.tmax, ns.only_step, ns.restart_dir = traj, None, 1, None, None, None
        X.cmd_from_traj(ns, cfg)
        st2 = np.load(traj / "xas" / "step_000002" / "state.npz", allow_pickle=True)
        st1 = np.load(traj / "xas" / "step_000001" / "state.npz", allow_pickle=True)
        assert bool(st2["dm_stale"]) and not bool(st1["dm_stale"])
        assert (traj / "xas" / "step_000001" / "JOBMIX_T").exists() and list(st1["states"]) == [2, 0, 1]
        assert abs(np.vdot(st1["c_mch"], st1["c_mch"]) - 1) < 1e-12


TESTS = [test_ordering, test_recover_signs_components, test_mapping_spin_free, test_mapping_spin_orbit,
         test_hidden_phase_recovered, test_W_orthonormality, test_gate_fails_on_wrong_jobmix, test_so_model_and_per_sf_lines,
         test_read_rassi_undoes_sfs_signs, test_reduce_val_drops_intruders, test_overlap_mapping_equals_permutation,
         test_coherent_absorption]
ONCE = [test_input_generation, test_from_traj_stale_dm]


def run() -> int:
    nfail = 0
    for S in STATE_SETS:
        for t in TESTS:
            try:
                t(S)
                print(f"PASS {t.__name__} {S}")
            except Exception:                         # noqa: BLE001
                nfail += 1
                print(f"FAIL {t.__name__} {S}")
                traceback.print_exc()
    for t in ONCE:
        try:
            t(STATE_SETS[0])
            print(f"PASS {t.__name__}")
        except Exception:                             # noqa: BLE001
            nfail += 1
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print("xas_bridge selftest:", "PASS" if nfail == 0 else f"FAIL ({nfail})")
    return 0 if nfail == 0 else 1


if __name__ == "__main__":
    sys.exit(run())
