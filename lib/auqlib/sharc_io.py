# SPDX-License-Identifier: Apache-2.0
"""SHARC 4.x ASCII readers/writers, SHARC <-> OpenMolcas spin-component ordering and sign recovery (numpy only).

The one SHARC I/O library of AUQChem: used by the sharc tools (traj_guard.py, check_step0.py, check_step1.py,
dm_check.py, the mock runner test) and by the X-ray bridge (xas_bridge.py, assemble_xas.py).

Theory in two lines: SHARC orders MCH spin components by (multiplicity, M_S ascending, state); RASSI/SHARC_MOLCAS by
(multiplicity, state, M_S descending); SHARC_MOLCAS maps one onto the other with a pure permutation (no phases).
Relative state signs p_i = +-1 follow from pair estimates r_ij ~ p_i p_j (dipole or SOC ratios) by a maximum-weight
spanning tree; the worst |r - p_i p_j| over significant edges and the connected components are the gate.

Usage
    from auqlib import sharc_io as sio
    comps = sio.molcas_components([3, 0, 2])     # [(mult_index, state, M_S), ...] in RASSI order
    Xm = sio.to_molcas(X_sharc, states); Xs = sio.to_sharc(X_molcas, states)
    q = sio.read_qmout("QM.out")                  # states, H, DM, S
    od = sio.read_outdat("output.dat")            # header + complete steps (H, U, DM, S, coeff_diag, c_mch, geometry)
    rows = sio.read_lis("output.lis")             # (step, t_fs, diag, MCH, Ekin, Epot, Etot); overflow -> nan
    p, worst, missing, comps = sio.recover_signs(n, sio.sign_edges(states, D_a, D_b, S_a, S_b), roots=[0])
    stale = sio.stale_dm_steps(od)               # steps whose DM is a stale copy (SHARC 4.1 restart bug)
    writers: write_qmout, write_outdat_header, write_outdat_step, write_lis_row (synthetic files for tests and mocks)
    python sharc_io.py selftest
Inputs: SHARC 4.x ASCII files. Outputs: numpy arrays / dicts.

Tested 23 Nov 2026: selftest (ordering for three state sets, round trips of synthetic QM.out/output.dat/output.lis,
truncated last step, sign recovery of a random +-1 pattern and with two components, stale-DM detection); the same
functions run inside xas_bridge.py (regression against two production bridges recorded there) and the sharc tools
(regression against a production SOC ensemble recorded in skills/sharc/references/scripts_sharc.md).
Provenance: merged in 1.0 from the readers of a production SHARC/OpenMolcas K-edge project and the shared
libraries of two snapshot-bridge projects (ordering, readers, sign recovery) and a DM-check tool.
"""
from __future__ import annotations

import heapq
import math
import re
import sys
from itertools import product
from pathlib import Path

import numpy as np

HARTREE_EV = 27.211386245988
AU_TIME_FS = 0.02418884326585747
BOHR_ANG = 0.529177210903


# ============================================================================ ordering
def ms_list(mult_index: int) -> list[float]:
    """M_S values of multiplicity index mi (0 = singlet) in RASSI/SHARC_MOLCAS order (descending)."""
    return sorted({sum(x) for x in product([0.5, -0.5], repeat=mult_index)}, reverse=True)


_ms_list = ms_list          # old private name (sharc tools before 1.0)


def nmstates(states) -> int:
    """Number of spin components for SHARC's states list ([n_singlets, n_doublets, n_triplets, ...])."""
    return sum((m + 1) * s for m, s in enumerate(states))


def molcas_components(states) -> list[tuple[int, int, float]]:
    """(mult_index, state, M_S) of every spin component in MOLCAS/RASSI order."""
    return [(mi, s, ms) for mi, n in enumerate(states) for s in range(n) for ms in ms_list(mi)]


def sharc_perm(states) -> np.ndarray:
    """perm[k] = MOLCAS index of SHARC component k: X_sharc = X_molcas[np.ix_(perm, perm)]."""
    c = molcas_components(states)
    return np.array(sorted(range(len(c)), key=lambda k: (c[k][0], c[k][2], c[k][1])), dtype=int)


def sharc_components(states) -> list[tuple[int, int, float]]:
    c = molcas_components(states)
    return [c[i] for i in sharc_perm(states)]


def sf_index(states) -> dict:
    """(mult_index, state) -> spin-free index in JobIph order (all singlets, then doublets, ...)."""
    out, k = {}, 0
    for mi, n in enumerate(states):
        for s in range(n):
            out[(mi, s)] = k
            k += 1
    return out


def sf_blocks(states) -> dict:
    """{mult_index: range of SF indices} for the multiplicities with states."""
    out, off = {}, 0
    for mi, n in enumerate(states):
        if n:
            out[mi] = range(off, off + n)
        off += n
    return out


def to_molcas(x, states):
    """Reorder a SHARC-ordered vector (n,), matrix (n,n) or stack (c,n,n) to MOLCAS order."""
    perm = sharc_perm(states)
    x = np.asarray(x)
    out = np.zeros_like(x)
    if x.ndim == 1:
        out[perm] = x
    elif x.ndim == 2:
        out[np.ix_(perm, perm)] = x
    else:
        for c in range(x.shape[0]):
            out[c][np.ix_(perm, perm)] = x[c]
    return out


def to_sharc(x, states):
    """Reorder a MOLCAS-ordered vector, matrix or stack to SHARC order."""
    perm = sharc_perm(states)
    x = np.asarray(x)
    if x.ndim == 1:
        return x[perm]
    if x.ndim == 2:
        return x[np.ix_(perm, perm)]
    return np.array([y[np.ix_(perm, perm)] for y in x])


def component_expansion(states, blocks: dict) -> np.ndarray:
    """Expand per-multiplicity SF matrices T_m[new, old] to spin components (MOLCAS order)."""
    comps = molcas_components(states)
    idx = {c: k for k, c in enumerate(comps)}
    T = np.zeros((len(comps), len(comps)), dtype=complex)
    for (mi, s_old, ms), col in idx.items():
        for s_new in range(states[mi]):
            T[idx[(mi, s_new, ms)], col] = blocks[mi][s_new, s_old]
    return T


def sf_from_components(X, states):
    """Spin-free (c, nsf, nsf) from component (c, n, n) matrices (MOLCAS order), read at the highest M_S."""
    comps = molcas_components(states)
    idx = {c: k for k, c in enumerate(comps)}
    sfi = sf_index(states)
    out = np.zeros((X.shape[0], sum(states), sum(states)), dtype=X.dtype)
    for mi, n in enumerate(states):
        if n:
            ms0 = ms_list(mi)[0]
            for i in range(n):
                for j in range(n):
                    out[:, sfi[(mi, i)], sfi[(mi, j)]] = X[:, idx[(mi, i, ms0)], idx[(mi, j, ms0)]]
    return out


def spin_character(V, states, mult_index: int = 0):
    """Weight of multiplicity `mult_index` in each eigenvector (columns of V, SHARC order)."""
    s = np.array([c[0] == mult_index for c in sharc_components(states)])
    return np.sum(np.abs(V[s, :]) ** 2, axis=0)


def mult_letter(mi: int) -> str:
    return {0: "S", 1: "D", 2: "T", 3: "Q"}.get(mi, f"M{mi + 1}")


# ============================================================================ files
def _complex_rows(lines, start, nrow):
    a = np.array([[float(v) for v in lines[start + k].split()] for k in range(nrow)])
    return a[:, 0::2] + 1j * a[:, 1::2]


def _fmt_complex(M) -> str:
    return "\n".join(" ".join(f"{z.real: .13E} {z.imag: .13E}" for z in row) for row in np.atleast_2d(M)) + "\n"


def read_qmout(path) -> dict:
    """states, H (SHARC order, complex), DM (3, n, n), overlap S if present, from a SHARC QM.out."""
    lines = Path(path).read_text().splitlines()
    out: dict = {}
    i = 0
    while i < len(lines):
        s = lines[i]
        if s.startswith("states "):
            out["states"] = [int(x) for x in s.split()[1:]]
        if s.startswith("! 1 Hamiltonian Matrix"):
            n = int(lines[i + 1].split()[0])
            out["H"] = _complex_rows(lines, i + 2, n)
            i += 2 + n
            continue
        if s.startswith("! 2 Dipole Moment Matrices"):
            m = re.search(r"\(3x(\d+)x", s)
            n = int(m.group(1)) if m else int(lines[i + 1].split()[0])
            dm, j = [], i + 1
            for _ in range(3):
                dm.append(_complex_rows(lines, j + 1, n))
                j += 1 + n
            out["DM"] = np.array(dm)
            i = j
            continue
        if s.startswith("! 6 Overlap matrix"):
            n = int(lines[i + 1].split()[0])
            out["S"] = _complex_rows(lines, i + 2, n)
            i += 2 + n
            continue
        i += 1
    if "H" not in out:
        raise ValueError(f"{path}: no Hamiltonian block")
    return out


def write_qmout(path, states, H, DM=None, S=None, natom=1) -> None:
    """Minimal SHARC QM.out (H, optional DM and overlap) for tests and mocks."""
    n = nmstates(states)
    with open(path, "w") as f:
        f.write(f"! 0 Basic information\nstates {' '.join(map(str, states))}\nnmstates {n}\nnatom {natom}\nnpc 0\n"
                f"charges {' '.join('0' for _ in states)}\n")
        f.write(f"! 1 Hamiltonian Matrix ({n}x{n}, complex)\n{n} {n}\n" + _fmt_complex(H) + "\n")
        if DM is not None:
            f.write(f"! 2 Dipole Moment Matrices (3x{n}x{n}, complex)\n")
            for c, lab in enumerate("XYZ"):
                f.write(f"{n} {n} pol {lab}\n" + _fmt_complex(DM[c]))
            f.write("\n")
        if S is not None:
            f.write(f"! 6 Overlap matrix ({n}x{n}, complex)\n{n} {n}\n" + _fmt_complex(S) + "\n")
        f.write("! 8 Runtime\n0.0\n")


def read_qmin(path) -> dict:
    """Geometry (Angstrom), symbols and keywords (step, savedir, unit) of a SHARC QM.in."""
    qi = Path(path).read_text().splitlines()
    nat = int(qi[0])
    sym = [ln.split()[0] for ln in qi[2:2 + nat]]
    xyz = np.array([[float(x) for x in ln.split()[1:4]] for ln in qi[2:2 + nat]])
    kv = {ln.split()[0].lower(): ln.split()[1:] for ln in qi[2 + nat:] if ln.split()}
    unit = (kv.get("unit", ["angstrom"])[0]).lower()
    if unit.startswith("bohr"):
        xyz = xyz * BOHR_ANG
    return {"symbols": sym, "xyz_ang": xyz, "keys": kv}


def read_outdat(path, max_steps: int | None = None) -> dict:
    """SHARC ASCII output.dat -> {"header": states, natom, nmstates, dtstep, ezero, elements, masses, ...;
    "steps": complete steps only (a running job's last one may be cut): H, U, DM (3,n,n), S, coeff_diag,
    c_mch = U c_diag, state_diag/state_mch, geom_bohr, veloc_au, time_fs}."""
    if max_steps is None:
        lines = Path(path).read_text().splitlines()
    else:
        lines, seen = [], 0
        with open(path) as f:
            for ln in f:
                seen += ln.startswith("! 0 Step")
                if seen > max_steps:
                    break
                lines.append(ln.rstrip("\n"))
    hdr: dict = {}
    i = 0
    while i < len(lines) and "End of settings" not in lines[i]:
        parts = lines[i].split()
        if len(parts) >= 2:
            if parts[0] == "nstates_m":
                hdr["states"] = [int(x) for x in parts[1:]]
            elif parts[0] in ("natom", "nsteps", "nsubsteps", "maxmult"):
                hdr[parts[0]] = int(parts[1])
            elif parts[0] in ("dtstep", "ezero"):
                hdr[parts[0]] = float(parts[1])
        i += 1
    if "states" not in hdr or "natom" not in hdr:
        return {"header": hdr, "steps": []}
    natom = hdr["natom"]
    n = hdr["nmstates"] = nmstates(hdr["states"])
    while i < len(lines) and "End of header array data" not in lines[i]:
        if lines[i].startswith("! Elements"):
            hdr["elements"] = [lines[i + 1 + k].split()[0] for k in range(natom)]
        if lines[i].startswith("! Atomic masses"):
            hdr["masses"] = [float(lines[i + 1 + k].split()[0]) for k in range(natom)]
        i += 1
    steps, cur = [], None
    while i < len(lines):
        s = lines[i]
        if s.startswith("! 0 Step"):
            cur = {"step": int(lines[i + 1].split()[0]), "DM": []}
            steps.append(cur)
            i += 2
            continue
        if cur is None or not s.startswith("!"):
            i += 1
            continue
        try:
            if s.startswith("! 1 Hamiltonian"):
                cur["H"] = _complex_rows(lines, i + 1, n); i += 1 + n; continue
            if s.startswith("! 2 U matrix"):
                cur["U"] = _complex_rows(lines, i + 1, n); i += 1 + n; continue
            if s.startswith("! 3 Dipole moments"):
                cur["DM"].append(_complex_rows(lines, i + 1, n)); i += 1 + n; continue
            if s.startswith("! 4 Overlap"):
                cur["S"] = _complex_rows(lines, i + 1, n); i += 1 + n; continue
            if s.startswith("! 5 Coefficients"):
                cur["coeff_diag"] = _complex_rows(lines, i + 1, n)[:, 0]; i += 1 + n; continue
            if s.startswith("! 8 states"):
                a, b = lines[i + 1].split()[:2]
                cur["state_diag"], cur["state_mch"] = int(a), int(b); i += 2; continue
            if s.startswith("! 11 Geometry"):
                cur["geom_bohr"] = np.array([[float(v) for v in lines[i + 1 + k].split()] for k in range(natom)])
                i += 1 + natom; continue
            if s.startswith("! 12 Velocities"):
                cur["veloc_au"] = np.array([[float(v) for v in lines[i + 1 + k].split()] for k in range(natom)])
                i += 1 + natom; continue
        except (IndexError, ValueError):
            break                                   # truncated last step (job still running)
        i += 1
    done = [st for st in steps if all(k in st for k in ("H", "U", "coeff_diag", "geom_bohr")) and len(st["DM"]) == 3]
    for st in done:
        st["DM"] = np.array(st["DM"])
        st["time_fs"] = st["step"] * hdr.get("dtstep", 0.0) * AU_TIME_FS
        st["c_mch"] = st["U"] @ st["coeff_diag"]       # SHARC: c_MCH = U c_diag
    return {"header": hdr, "steps": done}


def write_outdat_header(f, states, elements, masses, dtstep_au=8.2682746670364224, ezero=0.0, nsteps=10) -> None:
    """Header of a synthetic SHARC 4.1 output.dat (tests and mocks)."""
    natom = len(elements)
    f.write("SHARC_version 4.1\nmethod 0\nintegrator 2\n"
            f"maxmult {len(states)}\nnstates_m {' '.join(map(str, states))}\nnatom {natom}\n"
            f"dtstep {dtstep_au:.16f}\nnsteps {nsteps}\nnsubsteps 25\nezero {ezero:.12f}\nwrite_overlap 1\n"
            "************************************* End of settings *************************************\n")
    f.write("! Elements\n" + "".join(f"{e} \n" for e in elements))
    f.write("! Atomic masses\n" + "".join(f" {m:.13E}\n" for m in masses))
    f.write("********************************* End of header array data ********************************\n")


def write_outdat_step(f, step, H, U, DM, S, coeff_diag, sdiag, smch, geom_bohr, veloc_au, ekin_au=0.0) -> None:
    """One step of a synthetic SHARC 4.1 output.dat."""
    n = H.shape[0]
    f.write(f"! 0 Step\n{step:12d}\n")
    f.write("! 1 Hamiltonian (MCH) in a.u.\n" + _fmt_complex(H))
    f.write("! 2 U matrix\n" + _fmt_complex(U))
    for c, lab in enumerate("XYZ"):
        f.write(f"! 3 Dipole moments {lab} (MCH) in a.u.\n" + _fmt_complex(DM[c]))
    f.write("! 4 Overlap matrix (MCH)\n" + _fmt_complex(S))
    f.write("! 5 Coefficients (diag)\n" + _fmt_complex(np.asarray(coeff_diag).reshape(n, 1)))
    f.write("! 6 Hopping Probabilities (diag)\n" + "\n".join(" 0.0" for _ in range(n)) + "\n")
    f.write(f"! 7 Ekin (a.u.)\n {ekin_au:.13E}\n! 8 states (diag, MCH)\n {sdiag} {smch}\n")
    f.write("! 9 Random number\n 0.5\n! 10 Runtime (sec)\n 1\n")
    f.write("! 11 Geometry in a.u.\n" + "".join(" ".join(f"{v: .13E}" for v in r) + "\n" for r in geom_bohr))
    f.write("! 12 Velocities in a.u.\n" + "".join(" ".join(f"{v: .13E}" for v in r) + "\n" for r in veloc_au))


def read_lis(path) -> list[tuple]:
    """(step, t_fs, diag_state, mch_state, Ekin, Epot, Etot) per data line of output.lis (eV).
    Fortran overflow fields ('*****') and nan become nan, so a blown-up step is seen, not skipped."""
    p = Path(path)
    out = []
    if not p.exists():
        return out
    for ln in p.read_text(errors="replace").splitlines():
        f = ln.split()
        if not f or ln.lstrip().startswith("#") or len(f) < 7:
            continue
        try:
            step, t = int(f[0]), float(f[1])
        except ValueError:
            continue
        vals = []
        for x in f[2:7]:
            try:
                vals.append(float(x))
            except ValueError:
                vals.append(math.nan)
        ds = int(vals[0]) if math.isfinite(vals[0]) else -1
        ms = int(vals[1]) if math.isfinite(vals[1]) else -1
        out.append((step, t, ds, ms, vals[2], vals[3], vals[4]))
    return out


def write_lis_row(f, step, t_fs, sdiag, smch, ekin, epot, etot=None):
    """One data line of a synthetic output.lis (eV)."""
    etot = ekin + epot if etot is None else etot
    f.write(f"{step:10d} {t_fs:14.4f} {sdiag:7d} {smch:7d} {ekin:14.6f} {epot:14.6f} {etot:14.6f}"
            f" {0.0:14.6f} {0.0:14.6f} {1.0:14.6f} {0.0:14.6f} {0.0:14.6f} {1:12d}\n")


def stale_dm_steps(od: dict) -> list[int]:
    """Steps whose |DM| equals the previous step's element by element (SHARC 4.1 restarts stopped requesting dipoles;
    the stale copy has phase-tracked signs, so compare magnitudes). A computed DM changes at every step."""
    st = od["steps"]
    return [b["step"] for a, b in zip(st, st[1:]) if np.allclose(np.abs(a["DM"]), np.abs(b["DM"]), rtol=0, atol=1e-10)]


# ============================================================================ sign recovery
def pair_ratio(a, b):
    """Least-squares real r with a ~ r b, and the weight |b|^2."""
    a, b = np.ravel(a), np.ravel(b)
    w = float(np.real(np.vdot(b, b)))
    return (0.0, 0.0) if w < 1e-30 else (float(np.real(np.vdot(b, a)) / w), w)


def recover_signs(nodes: int, edges, roots=(0,)):
    """p in {+1,-1}^nodes from edges (i, j, r ~ p_i p_j, w): maximum-weight spanning tree grown from each root in turn
    (p_root = +1), then from any unreached node. Returns (p, worst |r - p_i p_j| on significant edges,
    nodes not connected to roots[0], list of connected components). A non-empty `missing` is a gate failure for
    callers that need all signs relative to roots[0] (check_step0.py)."""
    adj = {k: [] for k in range(nodes)}
    for i, j, r, w in edges:
        if w > 0:
            adj[i].append((w, j, r))
            adj[j].append((w, i, r))
    p = np.zeros(nodes)
    comps = []
    for root in list(roots) + list(range(nodes)):
        if p[root]:
            continue
        p[root] = 1.0
        seen = {root}
        heap = [(-w, root, j, r) for (w, j, r) in adj[root]]
        heapq.heapify(heap)
        while heap:
            _, i, j, r = heapq.heappop(heap)
            if p[j]:
                continue
            p[j] = p[i] * (1.0 if r >= 0 else -1.0)
            seen.add(j)
            for (w2, k, r2) in adj[j]:
                if not p[k]:
                    heapq.heappush(heap, (-w2, j, k, r2))
        comps.append(sorted(seen))
    missing = [k for k in range(nodes) if k not in comps[0]] if comps else []
    wmax = max((w for *_, w in edges), default=1.0)
    worst = max((abs(r - p[i] * p[j]) for i, j, r, w in edges if w > 1e-4 * wmax), default=0.0)
    return p, float(worst), missing, comps


def sign_edges(states, D_a, D_b, S_a=None, S_b=None, use_dm=True):
    """Edges (i, j, r_ij ~ p_i p_j, weight) between SF states comparing (D_b, S_b) with (D_a, S_a).
    D: (3, nsf, nsf) SF dipoles (same multiplicity only); S: spin-orbit matrix in MOLCAS component order (diagonal
    ignored; None = dipole edges only). use_dm=False: SOC edges only (steps without dipoles, dm_check.py)."""
    comps = molcas_components(states)
    idx = {c: k for k, c in enumerate(comps)}
    inv = {v: k for k, v in sf_index(states).items()}
    nsf = sum(states)
    edges = []
    for i in range(nsf):
        for j in range(i + 1, nsf):
            (mi, si), (mj, sj) = inv[i], inv[j]
            num = den = 0.0
            if mi == mj and use_dm:
                r, w = pair_ratio(D_b[:, i, j], D_a[:, i, j])
                num += r * w
                den += w
            if S_a is not None:
                ci = [idx[c] for c in comps if c[:2] == (mi, si)]
                cj = [idx[c] for c in comps if c[:2] == (mj, sj)]
                r, w = pair_ratio(S_b[np.ix_(ci, cj)], S_a[np.ix_(ci, cj)])
                num += r * w
                den += w
            if den > 0:
                edges.append((i, j, num / den, den))
    return edges


def relative_residual(A, B) -> float:
    return float(np.abs(A - B).max() / max(np.abs(A).max(), np.abs(B).max(), 1e-30))


def offdiag(M):
    M = np.array(M, copy=True)
    np.fill_diagonal(M, 0.0)
    return M


def random_hermitian(n, rng, scale=1e-2):
    """Random Hermitian n x n matrix (tests and mocks)."""
    A = rng.normal(size=(n, n)) + 1j * rng.normal(size=(n, n))
    return scale * (A + A.conj().T) / 2


# ============================================================================ selftest
def _fake_outdat(path, states, nsteps=3, stale_at=2, seed=0):
    """Compact synthetic output.dat with a stale-DM copy (sign-flipped) at step `stale_at`."""
    rng = np.random.default_rng(seed)
    n = nmstates(states)
    nat = 2
    L = ["SHARC_version 4.1", "method", f"nstates_m {' '.join(map(str, states))}", f"natom {nat}", "maxmult 3",
         "dtstep 20.6706", "ezero 0.0", "*** End of settings ***", "! Elements", "H", "H", "*** End of header array data"]
    dm_prev = None

    def mat(M):
        return [" ".join(f"{v.real: .8E} {v.imag: .8E}" for v in row) for row in M]
    for k in range(nsteps):
        H = np.diag(rng.normal(size=n)).astype(complex)
        U = np.eye(n, dtype=complex)
        DM = rng.normal(size=(3, n, n)).astype(complex) if k != stale_at else -dm_prev
        dm_prev = DM
        c = np.zeros(n, complex)
        c[0] = 1.0
        L += ["! 0 Step", f"{k}", "! 1 Hamiltonian (MCH) in a.u.", *mat(H), "! 2 U matrix", *mat(U)]
        for x in range(3):
            L += [f"! 3 Dipole moments {x}", *mat(DM[x])]
        L += ["! 5 Coefficients (diag)", *[f"{v.real: .8E} {v.imag: .8E}" for v in c], "! 8 states (diag, MCH)", "1 1",
              "! 11 Geometry in a.u.", "0.0 0.0 0.0", "0.0 0.0 1.4"]
    Path(path).write_text("\n".join(L) + "\n")


def selftest() -> int:
    import tempfile
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    # ordering
    for st in ([6, 0, 5], [5, 0, 4]):
        ns, nt = st[0], st[2]
        sh = sharc_components(st)
        check(sh[:ns] == [(0, k, 0) for k in range(ns)] and sh[ns:ns + nt] == [(2, k, -1.0) for k in range(nt)]
              and sh[ns + 2 * nt:ns + 3 * nt] == [(2, k, 1.0) for k in range(nt)], f"SHARC order for states {st}")
        x = np.diag(np.arange(ns + 3 * nt, dtype=float))
        check(np.allclose(to_sharc(to_molcas(x, st), st), x), f"to_molcas/to_sharc round trip {st}")
        check(molcas_components(st)[ns:ns + 3] == [(2, 0, 1.0), (2, 0, 0.0), (2, 0, -1.0)], f"RASSI order {st}")
    check(ms_list(1) == [0.5, -0.5] and len(molcas_components([1, 2, 1])) == 1 + 4 + 3 == nmstates([1, 2, 1]),
          "doublets / mixed multiplicities")
    rng = np.random.default_rng(7)
    states = [3, 0, 2]
    n = nmstates(states)
    X = rng.normal(size=(n, n))
    check(n == 9 and np.allclose(to_molcas(to_sharc(X, states), states), X), "permutation round trip (dense)")

    # sign recovery: two components with roots, and a random pattern from dipoles + SOC
    p_true = np.array([1, -1, 1, -1, -1, 1.0])
    edges = [(0, 1, -1, 1.0), (1, 2, -1, 2.0), (3, 4, 1, 1.0), (4, 5, -1, 0.5)]
    p, worst, missing, comps = recover_signs(6, edges, roots=[0, 3])
    check(missing == [3, 4, 5] and comps == [[0, 1, 2], [3, 4, 5]] and worst == 0.0, "recover_signs: two components")
    check(np.all(p[:3] == p_true[:3]) and np.all(p[3:] * p[3] == p_true[3:] * p_true[3]), "recover_signs: signs")
    nsf = sum(states)
    p_true = rng.choice([-1.0, 1.0], size=nsf)
    p_true[0] = 1.0
    comps_m = molcas_components(states)
    sfi = sf_index(states)
    pc = np.array([p_true[sfi[(c[0], c[1])]] for c in comps_m])
    S_a = random_hermitian(n, rng)
    D_a = np.array([random_hermitian(n, rng) for _ in range(3)])
    S_b = S_a * pc[:, None] * pc[None, :]
    D_b = D_a * pc[None, :, None] * pc[None, None, :]
    edges = sign_edges(states, sf_from_components(D_a, states), sf_from_components(D_b, states), S_a, S_b)
    p, worst, missing, _ = recover_signs(nsf, edges)
    check(np.array_equal(p, p_true) and worst < 1e-12 and not missing, f"recover_signs from DM+SOC {p.astype(int)}")
    e_dm = sign_edges(states, sf_from_components(D_a, states), sf_from_components(D_b, states))
    check(len(e_dm) == 4 and len(edges) == 10, "sign_edges: dipole edges within a multiplicity only without SOC")

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # QM.out / output.dat / output.lis round trips (writers + readers)
        H = random_hermitian(n, rng)
        DM = np.array([random_hermitian(n, rng) for _ in range(3)])
        write_qmout(td / "QM.out", states, H, DM, natom=2)
        q = read_qmout(td / "QM.out")
        check(q["states"] == states and np.allclose(q["H"], H) and np.allclose(q["DM"], DM), "QM.out round trip")
        U = np.linalg.eigh(H)[1]
        c = np.zeros(n, complex)
        c[0] = 1
        with open(td / "output.dat", "w") as f:
            write_outdat_header(f, states, ["H", "H"], [1837.15, 1837.15])
            for k in range(2):
                write_outdat_step(f, k, H, U, DM, np.eye(n), c, 1, 1, np.zeros((2, 3)), np.zeros((2, 3)))
            f.write("! 0 Step\n           2\n! 1 Hamiltonian (MCH) in a.u.\n 0.1 0.0\n")   # truncated last step
        od = read_outdat(td / "output.dat")
        check(od["header"]["states"] == states and od["header"]["elements"] == ["H", "H"]
              and len(od["header"]["masses"]) == 2, "output.dat header (writer format)")
        check(len(od["steps"]) == 2 and np.allclose(od["steps"][1]["U"], U) and np.allclose(od["steps"][0]["DM"], DM)
              and np.allclose(od["steps"][0]["c_mch"], U @ c), "output.dat steps, truncated last step dropped, c_mch")
        check(abs(od["steps"][1]["time_fs"] - 0.2) < 1e-6, "time axis from dtstep (writer format)")
        check(read_outdat(td / "output.dat", max_steps=1)["steps"][0]["step"] == 0, "max_steps")
        with open(td / "output.lis", "w") as f:
            f.write("# header\n")
            write_lis_row(f, 0, 0.0, 1, 1, 0.5, 4.0)
            f.write("         1         0.2000       1       1  ************       4.000000       4.500000\n")
        r = read_lis(td / "output.lis")
        check(len(r) == 2 and math.isnan(r[1][4]) and r[0][6] == 4.5, "output.lis: overflow field -> nan")
        # stale-DM detection on the compact synthetic format
        f2 = td / "output2.dat"
        _fake_outdat(f2, [2, 0, 1], nsteps=3, stale_at=2)
        od = read_outdat(f2)
        check(len(od["steps"]) == 3 and od["header"]["nmstates"] == 5 and od["header"]["elements"] == ["H", "H"],
              "output.dat: header and steps (compact format)")
        check(stale_dm_steps(od) == [2], f"stale DM step detected {stale_dm_steps(od)}")
        check(abs(od["steps"][1]["time_fs"] - 20.6706 * AU_TIME_FS) < 1e-9, "time axis from dtstep")
        (td / "QM.in").write_text("2\n\nH 0 0 0\nH 0 0 1.4\nunit bohr\nstep 0\n")
        qi = read_qmin(td / "QM.in")
        check(qi["symbols"] == ["H", "H"] and abs(qi["xyz_ang"][1, 2] - 1.4 * BOHR_ANG) < 1e-12, "QM.in (bohr)")
    print("sharc_io selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    print(__doc__)
    sys.exit(2)
