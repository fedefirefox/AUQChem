# SPDX-License-Identifier: Apache-2.0
"""One reader for OpenMolcas RASSI and RASSCF HDF5 files (spin-free and spin-orbit states, signed/complex dipoles).

Theory in two lines: RASSI writes spin-free (SF) eigenstates of the state-interaction problem (SFS_*) and, with
SPINORBIT, spin-orbit (SO) states = eigenvectors U of H_SO in the basis of SF spin components |S M_S i> (M_S = S..-S,
RASSI order); the electric dipole is spin-free, so mu_SO = U^H (mu_SF x delta_SS' delta_MM') U.

Usage
    from auqlib import molcas_h5 as mh
    r = mh.read_rassi("x.rassi.h5")                    # dict; r["quirks"] lists what was detected and repaired
    r = mh.read_rassi("x.rassi.h5", undo_sfs_signs=True)   # SF quantities in the INPUT-state (JobIph root) phases
    mu_so = mh.so_dipoles(r); f = mh.fosc(dE, mu)       # rebuilt SO dipoles (this build writes SOS_EDIPMOM as zeros)
    v = mh.validate(r, log="x.log")                      # hermiticity, printed-vs-recomputed f, SO residuals
    s = mh.read_rasscf("x.rasscf.h5"); occ = mh.ras_occupations(s)   # per-root RAS1/2/3 electron counts
    python molcas_h5.py info x.rassi.h5 [--log x.log] [--json out.json]
    python molcas_h5.py selftest
Quirks of the v26.06 build (b65003763) handled by DETECTION, never by assumption:
  - SFS_EDIPMOM stored (3,n,n) or (n,n,3);  SOS_EDIPMOM_REAL/IMAG written as zeros -> rebuilt from SFS_EDIPMOM;
  - SOS_COEFFICIENTS stored as U, U^T, U* or U^H -> the variant that diagonalises H_SO is used (residual reported).
    In this build the file holds U^H: reading it as U^T (an earlier project convention) gives the right |mu| but
    conjugated phases and Rayleigh energies off by ~1e-4 relative (residual 8e-5 instead of 4e-14);
  - HSO_MATRIX with or without the SF energies on its diagonal -> detected, energies added when missing;
  - SFS_COEFFICIENTS row/column orientation -> the one orthonormal in the ORIGINAL_OVERLAPS metric;
    eigenstate signs vs the input states (diagonal of C) can be undone (undo_sfs_signs);
  - SFS_TRANSITION_DENSITIES all zero without TRD1, only i <= j stored -> detected / transposed on read;
  - symmetry: AO_OVERLAP_MATRIX and MO_VECTORS are flat per-irrep blocks -> block-diagonal matrices, MOs as rows
    (row/column orientation per block from C S C^T = 1).
Inputs: OpenMolcas .rassi.h5 / .rasscf.h5 (+ optional RASSI log for printed oscillator strengths).
Outputs: Python dicts; `info` prints a state table and the validation (JSON optional).
Tested 23 Nov 2026: selftest on synthetic fixtures (every quirk above planted and recovered). Regression read-only
on a production 344-SF / 976-SO RASSI with symmetry (a production case): SOS_COEFFICIENTS detected as U^H (residual 3.8e-14),
SOS_EDIPMOM zeros and missing TRD1 detected, printed f reproduced to 5.0e-9 relative on 8551 SF and 114982 SO pairs;
and on C1 snapshot RASSI files of two production bridges (via xas_bridge.py; references/scripts_openmolcas.md).
Provenance: merges five project readers (a snapshot-bridge read_rassi with sign undo, a fixed-geometry analysis
reader with orientation/validation, an optical-spectrum SOS reader, an SO-state helper, and a U-orientation check).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

HARTREE_EV = 27.211386245988
SPIN_LETTER = {1: "S", 2: "D", 3: "T", 4: "Q", 5: "P", 6: "H"}


# ============================================================================ small helpers
def _dec(x) -> str:
    return x.decode().strip() if isinstance(x, (bytes, np.bytes_)) else str(x).strip()


def _attr(h, key, default=None):
    return np.asarray(h.attrs[key]) if key in h.attrs else default


def components_first(a, n: int | None = None) -> np.ndarray:
    """Dipole-like array as (3, n, n) whether stored (3, n, n) or (n, n, 3)."""
    a = np.asarray(a)
    if a.ndim != 3:
        raise ValueError(f"dipole array of shape {a.shape}")
    if a.shape[0] == 3 and (n is None or a.shape[1:] == (n, n)):
        return a
    if a.shape[-1] == 3 and (n is None or a.shape[:2] == (n, n)):
        return np.moveaxis(a, -1, 0)
    raise ValueError(f"cannot interpret dipole array of shape {a.shape} for n={n}")


def fosc(dE_hartree, mu) -> np.ndarray:
    """Length-gauge oscillator strength f = 2/3 dE |mu|^2 (a.u.); mu has the 3 components on axis 0."""
    return 2.0 / 3.0 * np.asarray(dE_hartree) * np.sum(np.abs(np.asarray(mu)) ** 2, axis=0)


def block_diag_from_flat(flat, nbas) -> np.ndarray:
    """Per-irrep square blocks stored one after the other (OpenMolcas symmetry layout) -> block-diagonal matrix."""
    flat = np.asarray(flat).reshape(-1)
    N = int(sum(nbas))
    out = np.zeros((N, N))
    off = o = 0
    for nb in nbas:
        nb = int(nb)
        out[o:o + nb, o:o + nb] = flat[off:off + nb * nb].reshape(nb, nb)
        off += nb * nb
        o += nb
    if off != flat.size:
        raise ValueError(f"flat array of {flat.size} elements does not match per-irrep blocks {list(nbas)}")
    return out


def spin_components(mult) -> list[tuple[int, float, float]]:
    """(sf index, S, M_S) of every spin component in RASSI order (M_S = S, S-1, ..., -S)."""
    out = []
    for i, m in enumerate(np.asarray(mult).astype(int)):
        s = (m - 1) / 2.0
        out += [(i, s, s - k) for k in range(m)]
    return out


def job_blocks(lroot, mult=None, irreps=None) -> np.ndarray:
    """0-based JobIph index of every SF state, inferred from STATE_LROOT restarting (or spin/irrep changing)."""
    lroot = np.asarray(lroot).astype(int)
    job = np.zeros(len(lroot), dtype=int)
    for k in range(1, len(lroot)):
        new = lroot[k] <= lroot[k - 1]
        if mult is not None and mult[k] != mult[k - 1]:
            new = True
        if irreps is not None and irreps[k] != irreps[k - 1]:
            new = True
        job[k] = job[k - 1] + (1 if new else 0)
    return job


# ============================================================================ basis / orbitals
def basis_info(h) -> dict:
    """AO basis of an open OpenMolcas h5: nbas per irrep, block-diagonal AO overlap, basis-function ids, centres."""
    nbas = [int(x) for x in np.atleast_1d(_attr(h, "NBAS", [0]))]
    out = {"nsym": int(np.atleast_1d(_attr(h, "NSYM", [len(nbas)]))[0]), "nbas": nbas, "nbas_total": int(sum(nbas))}
    if "AO_OVERLAP_MATRIX" in h:
        out["S"] = block_diag_from_flat(h["AO_OVERLAP_MATRIX"][()], nbas)
    for key, name in (("BASIS_FUNCTION_IDS", "ids"), ("CENTER_ATNUMS", "atnums"), ("CENTER_COORDINATES", "coords_bohr"),
                      ("CENTER_CHARGES", "charges"), ("MLTPL_ORIG", "mltpl_origin")):
        if key in h:
            out[name] = np.asarray(h[key][()])
    if "CENTER_LABELS" in h:
        out["centers"] = [_dec(x) for x in h["CENTER_LABELS"][()]]
    if "IRREP_LABELS" in h.attrs:
        out["irrep_labels"] = [_dec(x) for x in h.attrs["IRREP_LABELS"]]
    else:
        out["irrep_labels"] = [f"irrep{k + 1}" for k in range(len(nbas))]
    return out


def mo_matrix(h, S=None, nbas=None) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """MO coefficients with one MO per ROW (C[mo, ao], block-diagonal over irreps), the irrep (0-based) of each MO and
    the list of per-block orientations ('rows' or 'cols' as stored), chosen by C S C^T = 1 in each block."""
    nbas = nbas or [int(x) for x in np.atleast_1d(h.attrs["NBAS"])]
    flat = np.asarray(h["MO_VECTORS"][()]).reshape(-1)
    N = int(sum(nbas))
    C = np.zeros((N, N))
    irrep = np.zeros(N, dtype=int)
    how = []
    off = o = 0
    for k, nb in enumerate(nbas):
        blk = flat[off:off + nb * nb].reshape(nb, nb)
        Sb = S[o:o + nb, o:o + nb] if S is not None else np.eye(nb)
        dev_r = np.abs(blk @ Sb @ blk.T - np.eye(nb)).max() if nb else 0.0
        dev_c = np.abs(blk.T @ Sb @ blk - np.eye(nb)).max() if nb else 0.0
        if dev_c < dev_r - 1e-12:
            blk = blk.T
            how.append("cols")
        else:
            how.append("rows")
        C[o:o + nb, o:o + nb] = blk
        irrep[o:o + nb] = k
        off += nb * nb
        o += nb
    return C, irrep, how


def read_rasscf(path, ci: bool = False) -> dict:
    """RASSCF (or SCF/guessorb) h5: root energies, per-root active density matrices, MO energies/occupations/type
    indices, MOs (rows), AO basis. `active` = global MO indices in the order of DENSITY_MATRIX (irrep by irrep,
    RAS1, RAS2, RAS3 inside each irrep); ci=True also loads CI_VECTORS (roots x CSFs)."""
    import h5py
    out: dict = {"path": str(path)}
    with h5py.File(path, "r") as h:
        out.update(basis_info(h))
        out["module"] = _dec(np.atleast_1d(_attr(h, "MOLCAS_MODULE", [b""]))[0])
        for key in ("NACTEL", "NHOLE1", "NELEC3", "SPINMULT", "LSYM", "NROOTS", "NCONF"):
            v = _attr(h, key)
            if v is not None:
                out[key.lower()] = int(np.atleast_1d(v)[0])
        for key, name in (("ROOT_ENERGIES", "root_energies"), ("MO_ENERGIES", "mo_energies"),
                          ("MO_OCCUPATIONS", "mo_occupations"), ("DENSITY_MATRIX", "density"),
                          ("SPINDENSITY_MATRIX", "spin_density"), ("SUPSYM_IRREP_INDICES", "supsym")):
            if key in h:
                out[name] = np.asarray(h[key][()])
        if "STATE_WEIGHT" in h.attrs:
            out["state_weight"] = np.asarray(h.attrs["STATE_WEIGHT"])
        if "MO_TYPEINDICES" in h:
            out["mo_types"] = [_dec(x) for x in h["MO_TYPEINDICES"][()]]
        if "MO_VECTORS" in h:
            out["C"], out["mo_irrep"], out["mo_orientation"] = mo_matrix(h, out.get("S"), out["nbas"])
        if ci and "CI_VECTORS" in h:
            out["ci_vectors"] = np.asarray(h["CI_VECTORS"][()])
    if "mo_types" in out:
        T = out["mo_types"]
        irr = out.get("mo_irrep", np.zeros(len(T), dtype=int))
        act = []
        for k in range(len(out["nbas"])):
            for t in "123":
                act += [i for i in range(len(T)) if irr[i] == k and T[i] == t]
        out["active"] = act
        out["active_types"] = [T[i] for i in act]
    if "mo_energies" in out:
        out["orbital_energies_present"] = bool(np.any(np.asarray(out["mo_energies"]) != 0))
    return out


def ras_occupations(rs: dict) -> dict:
    """Electron count of RAS1, RAS2, RAS3 per root (from the diagonal of DENSITY_MATRIX)."""
    D = rs.get("density")
    if D is None:
        raise ValueError(f"{rs.get('path')}: no DENSITY_MATRIX")
    D = np.asarray(D)
    if D.ndim == 2:
        D = D[None]
    types = np.array(rs["active_types"])
    if D.shape[1] != len(types):
        raise ValueError(f"{rs.get('path')}: density of {D.shape[1]} active orbitals vs {len(types)} typed active MOs")
    diag = np.array([np.diag(d) for d in D])
    return {t: diag[:, types == t].sum(axis=1) for t in "123"}


# ============================================================================ RASSI
def _detect_sfs_coeff(C, S):
    """Columns = SFS states in the input-state basis: the orientation orthonormal in the overlap metric."""
    n = C.shape[0]
    S = np.eye(n) if S is None or np.asarray(S).shape != (n, n) else np.asarray(S)
    dc = float(np.abs(C.T @ S @ C - np.eye(n)).max())
    dr = float(np.abs(C @ S @ C.T - np.eye(n)).max())
    if dc < 1e-10 and dr < 1e-10 and np.abs(C - C.T).max() > 1e-10:
        how = "ambiguous (overlap = 1): columns assumed"
    else:
        how = "columns" if dc <= dr else "rows (transposed)"
    return (C if dc <= dr else C.T), how, min(dc, dr)


def _detect_so_coeff(R, H):
    """(U, name, residual, energies): the variant of the stored SOS_COEFFICIENTS that diagonalises H."""
    best = None
    nH = max(np.linalg.norm(H), 1e-30)
    for name, X in (("U", R), ("U^T", R.T), ("U*", R.conj()), ("U^H", R.conj().T)):
        ev = np.real(np.einsum("ij,ik,kj->j", X.conj(), H, X))
        res = float(np.linalg.norm(H @ X - X * ev[None, :]) / nH)
        if best is None or res < best[2]:
            best = (X, name, res, ev)
    return best


def read_rassi(path, undo_sfs_signs: bool = False, so: bool = True, so_dipoles_stored: bool = True) -> dict:
    """Read a RASSI h5. Keys (present when the file has the data):
      sf_energies (n), sf_dip (3,n,n), mult, irreps (1-based), irrep_labels, lroot, job, nstate, overlaps,
      sfs_coeff (columns = SFS states in input states), sfs_signs, sfs_purity (min |C_kk|), sfs_dominant,
      hso (ncomp x ncomp complex; SF energies on the diagonal, added if the file lacks them), components,
      so_coeff (columns = SO states), so_coeff_convention, so_eigen_residual, so_energies_abs, so_energies_file,
      so_dip_stored (3,N,N) if nonzero, sos_edipmom ('absent'|'zero'|'stored'), trd ('absent'|'zero'|'present'),
      quirks (list of detected deviations), basis (AO info).
    undo_sfs_signs: multiply SF dipoles / HSO / SO coefficients by the signs of the RASSI eigenstates relative to the
    input states, so that every quantity refers to the JobIph roots with their own phases (the bridge needs this)."""
    import h5py
    out: dict = {"path": str(path), "quirks": []}
    with h5py.File(path, "r") as h:
        out["basis"] = basis_info(h)
        out["irrep_labels"] = out["basis"]["irrep_labels"]
        if "SFS_ENERGIES" in h:
            E = np.asarray(h["SFS_ENERGIES"][()]).reshape(-1)
            n = len(E)
            out["sf_energies"], out["nstate"] = E, n
            if "SFS_EDIPMOM" in h:
                raw = np.asarray(h["SFS_EDIPMOM"][()])
                out["sf_dip"] = components_first(raw, n)
                if raw.shape != (3, n, n):
                    out["quirks"].append(f"SFS_EDIPMOM stored as {raw.shape}: moved to (3, n, n)")
            if "SFS_COEFFICIENTS" in h:
                S = np.asarray(h["ORIGINAL_OVERLAPS"][()]) if "ORIGINAL_OVERLAPS" in h else None
                C, how, dev = _detect_sfs_coeff(np.asarray(h["SFS_COEFFICIENTS"][()]), S)
                out["sfs_coeff"], out["sfs_coeff_orientation"], out["sfs_coeff_orthonormality"] = C, how, dev
                if how.startswith("rows"):
                    out["quirks"].append("SFS_COEFFICIENTS stored transposed (rows = SFS states)")
            for key, name in (("STATE_SPINMULT", "mult"), ("STATE_IRREPS", "irreps"), ("STATE_LROOT", "lroot")):
                if key in h.attrs:
                    out[name] = np.asarray(h.attrs[key]).astype(int)
        if "ORIGINAL_OVERLAPS" in h:
            out["overlaps"] = np.asarray(h["ORIGINAL_OVERLAPS"][()])
        if so and "HSO_MATRIX_REAL" in h:
            out["hso"] = np.asarray(h["HSO_MATRIX_REAL"][()]) + 1j * np.asarray(h["HSO_MATRIX_IMAG"][()])
        if so and "SOS_COEFFICIENTS_REAL" in h:
            out["so_coeff_raw"] = np.asarray(h["SOS_COEFFICIENTS_REAL"][()]) + 1j * np.asarray(h["SOS_COEFFICIENTS_IMAG"][()])
        if so and "SOS_ENERGIES" in h:
            out["so_energies_file"] = np.asarray(h["SOS_ENERGIES"][()]).reshape(-1)
        if so and "SOS_EDIPMOM_REAL" in h:
            d = np.asarray(h["SOS_EDIPMOM_REAL"][()]) + 1j * (np.asarray(h["SOS_EDIPMOM_IMAG"][()]) if "SOS_EDIPMOM_IMAG" in h else 0)
            if not np.any(d):
                out["sos_edipmom"] = "zero"
                out["quirks"].append("SOS_EDIPMOM written as zeros: use so_dipoles() (rebuilt from SFS_EDIPMOM)")
            else:
                out["sos_edipmom"] = "stored"
                if so_dipoles_stored:
                    out["so_dip_stored"] = components_first(d, d.shape[1] if d.shape[0] == 3 else d.shape[0])
        else:
            out["sos_edipmom"] = "absent"
        if "SFS_TRANSITION_DENSITIES" in h:
            ds = h["SFS_TRANSITION_DENSITIES"]
            n_chk = min(ds.shape[0], 3)
            nz = any(np.any(ds[i, j]) for i in range(n_chk) for j in range(i, n_chk))
            out["trd"] = "present" if nz else "zero"
            if not nz:
                out["quirks"].append("SFS_TRANSITION_DENSITIES all zero (RASSI without TRD1)")
        else:
            out["trd"] = "absent"
    n = out.get("nstate", 0)
    if "mult" not in out and n:
        out["mult"] = np.ones(n, dtype=int)
    if "lroot" in out:
        out["job"] = job_blocks(out["lroot"], out.get("mult"), out.get("irreps"))
    # eigenstate signs and purity relative to the input states (RASSI EJOB: ~ +-identity)
    if "sfs_coeff" in out:
        d = np.diag(out["sfs_coeff"])
        out["sfs_signs"] = np.where(d < 0, -1.0, 1.0)
        out["sfs_purity"] = float(np.abs(d).min()) if d.size else 1.0
        out["sfs_dominant"] = np.argmax(np.abs(out["sfs_coeff"]), axis=0)
    elif n:
        out["sfs_signs"], out["sfs_purity"] = np.ones(n), 1.0
    if n:
        out["components"] = spin_components(out["mult"])
    # H_SO: diagonal with or without the SF energies
    if "hso" in out:
        comps = out["components"]
        if out["hso"].shape[0] != len(comps):
            raise ValueError(f"{path}: HSO {out['hso'].shape} vs {len(comps)} spin components")
        e_c = np.array([out["sf_energies"][c[0]] for c in comps])
        hd = np.real(np.diag(out["hso"]))
        if np.abs(hd).max() < 1e-10 * max(np.abs(e_c).max(), 1.0):
            out["hso"] = out["hso"] + np.diag(e_c)
            out["hso_diagonal"] = "added SF energies (file had SOC only)"
            out["quirks"].append("HSO_MATRIX without SF energies on the diagonal: added")
        elif np.abs(hd - e_c).max() < 1e-6:
            out["hso_diagonal"] = "SF energies"
        else:
            out["hso_diagonal"] = f"other (max |diag - E_SF| = {np.abs(hd - e_c).max():.2e} Eh)"
    if "hso" in out and "so_coeff_raw" in out:
        U, name, res, ev = _detect_so_coeff(out.pop("so_coeff_raw"), out["hso"])
        out["so_coeff"], out["so_coeff_convention"], out["so_eigen_residual"], out["so_energies_abs"] = U, name, res, ev
        out["so_unitarity"] = float(np.abs(U.conj().T @ U - np.eye(U.shape[1])).max())
        if name != "U":
            out["quirks"].append(f"SOS_COEFFICIENTS stored as {name} of the eigenvector matrix")
        if "so_energies_file" in out:
            a, b = np.sort(ev - ev.min()), np.sort(out["so_energies_file"] - out["so_energies_file"].min())
            out["so_energy_check"] = float(np.abs(a - b).max()) if len(a) == len(b) else float("nan")
    elif "so_coeff_raw" in out:
        out["so_coeff"] = out.pop("so_coeff_raw")
        out["so_coeff_convention"] = "as stored (no HSO to check)"
    if undo_sfs_signs and "sfs_signs" in out:
        s = out["sfs_signs"]
        if "sf_dip" in out:
            out["sf_dip"] = out["sf_dip"] * s[None, :, None] * s[None, None, :]
        if "components" in out:
            sc = np.array([s[c[0]] for c in out["components"]])
            if "hso" in out:
                out["hso"] = out["hso"] * sc[:, None] * sc[None, :]
            if "so_coeff" in out:
                out["so_coeff"] = out["so_coeff"] * sc[:, None]
        out["sfs_signs_undone"] = True
    return out


def so_dipoles(r: dict, U=None) -> np.ndarray:
    """SO transition dipoles U^H (mu_SF x delta_SS' delta_MM') U, (3, N, N) complex; U defaults to r['so_coeff']."""
    U = r["so_coeff"] if U is None else U
    comps = r["components"]
    sf = np.array([c[0] for c in comps])
    S = np.array([c[1] for c in comps])
    M = np.array([c[2] for c in comps])
    same = (S[:, None] == S[None, :]) & (M[:, None] == M[None, :])
    Uh = U.conj().T
    return np.array([Uh @ (r["sf_dip"][x][np.ix_(sf, sf)] * same) @ U for x in range(3)])


def so_composition(r: dict) -> np.ndarray:
    """Weight of every SF state in every SO state, (n_sf, N_so): |U|^2 summed over M_S."""
    U = r["so_coeff"]
    sf = np.array([c[0] for c in r["components"]])
    W = np.abs(U) ** 2
    return np.array([W[sf == i].sum(axis=0) for i in range(r["nstate"])])


class TransitionDensities:
    """AO (transition) densities of a RASSI with TRD1, C1 only: get(i, j) = nbas x nbas (i > j by transposition)."""

    def __init__(self, path):
        import h5py
        self.h = h5py.File(path, "r")
        b = basis_info(self.h)
        if b["nsym"] != 1:
            self.h.close()
            raise NotImplementedError("transition densities with symmetry are stored per irrep pair; use C1 (Group = Nosym)")
        self.nb = b["nbas_total"]
        self.ds = self.h["SFS_TRANSITION_DENSITIES"]

    def _mat(self, raw):
        raw = np.asarray(raw).reshape(-1)
        nb = self.nb
        if raw.size == nb * nb:
            return raw.reshape(nb, nb)
        if raw.size == nb * (nb + 1) // 2:
            M = np.zeros((nb, nb))
            M[np.tril_indices(nb)] = raw
            return M + np.tril(M, -1).T
        raise ValueError(f"density of size {raw.size} for nbas={nb}")

    def get(self, i: int, j: int) -> np.ndarray:
        return self._mat(self.ds[i, j]) if i <= j else self._mat(self.ds[j, i]).T

    def is_zero(self) -> bool:
        return not np.any(self.ds[0, 0])

    def close(self):
        self.h.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def nto(T, S, k: int = 3):
    """Natural transition orbitals of an AO transition density T (Loewdin-orthogonalised SVD).
    Returns (weights normalised to 1, singular values, left AO vectors (rows), right AO vectors (rows)). Which of the
    two is the hole depends on the bra/ket convention of T: decide by the reference-state occupation of each vector
    (for core lines: by the overlap with the core orbital), never by position."""
    w, U = np.linalg.eigh(S)
    Sh = U @ np.diag(np.sqrt(w)) @ U.T
    Shi = U @ np.diag(1 / np.sqrt(w)) @ U.T
    u, s, vt = np.linalg.svd(Sh @ T @ Sh)
    wts = s ** 2 / max((s ** 2).sum(), 1e-300)
    return wts[:k], s[:k], (Shi @ u[:, :k]).T, (Shi @ vt[:k].T).T


def check_trd_contraction(path, pairs=None) -> dict:
    """Contract stored transition densities with the AO dipole integrals and compare with SFS_EDIPMOM: detects the
    sign (electron charge) and transposition convention; max |deviation| in a.u. (C1, needs TRD1 and AO_MLTPL_X/Y/Z)."""
    import h5py
    r = read_rassi(path, so=False)
    with h5py.File(path, "r") as h:
        X = [np.asarray(h[f"AO_MLTPL_{c}"][()]) for c in "XYZ"]
    n = r["nstate"]
    pairs = pairs or [(0, 1), (0, n // 2), (0, n - 1), (1, n - 1)]
    pairs = [(i, j) for i, j in pairs if i != j and max(i, j) < n]
    best = None
    with TransitionDensities(path) as T:
        if T.is_zero():
            return {"available": False}
        for sgn in (-1.0, 1.0):
            for tr in (False, True):
                d = 0.0
                for i, j in pairs:
                    Tij = T.get(i, j).T if tr else T.get(i, j)
                    mu = np.array([sgn * np.sum(Tij * Xc) for Xc in X])
                    d = max(d, float(np.abs(mu - r["sf_dip"][:, i, j]).max()))
                if best is None or d < best[0]:
                    best = (d, sgn, tr)
    return {"available": True, "max_abs_dev_au": best[0], "sign": best[1], "transposed": best[2], "pairs": pairs}


# ============================================================================ logs and validation
def parse_log_strengths(log, kind: str = "sf") -> dict:
    """{(i, j) 0-based: f} from the 'Dipole transition strengths (spin-free states|SO states)' table of a RASSI log
    (only values above RASSI's print threshold are there)."""
    head = {"sf": "Dipole transition strengths (spin-free states):", "so": "Dipole transition strengths (SO states):"}[kind]
    txt = Path(log).read_text(errors="ignore")
    if head not in txt:
        return {}
    blk = txt.split(head, 1)[1]
    out, started = {}, False
    for ln in blk.splitlines()[1:]:
        m = re.match(r"^\s+(\d+)\s+(\d+)\s+([-+0-9.]+[EeDd][-+]?\d+|[-+]?\d+\.\d*)\s", ln + " ")
        if m:
            out[(int(m.group(1)) - 1, int(m.group(2)) - 1)] = float(m.group(3).replace("D", "E").replace("d", "E"))
            started = True
        elif started and (ln.strip().startswith("++") or ln.strip().startswith("--") and len(ln.strip()) > 20 and not
                          re.search(r"\d", ln)):
            break
        elif started and ("transition strengths" in ln or "Velocity" in ln):
            break
    return out


def validate(r: dict, log=None) -> dict:
    """Integrity checks of a read_rassi() dict; with log: printed vs recomputed oscillator strengths (SF and SO)."""
    v: dict = {"n_sf": int(r.get("nstate", 0)), "quirks": list(r.get("quirks", []))}
    if "sf_dip" in r:
        D = r["sf_dip"]
        v["sf_dip_hermiticity_max_abs"] = float(np.abs(D - np.transpose(D, (0, 2, 1)).conj()).max())
        v["sf_dip_nan"] = bool(np.isnan(D).any())
    for k in ("sfs_purity", "sfs_coeff_orientation", "so_coeff_convention", "so_eigen_residual", "so_unitarity",
              "so_energy_check", "hso_diagonal", "sos_edipmom", "trd"):
        if k in r:
            v[k] = r[k]
    if log is not None and Path(log).exists():
        E = r["sf_energies"]
        pr = parse_log_strengths(log, "sf")
        dev = [abs(float(fosc(abs(E[j] - E[i]), r["sf_dip"][:, i, j])) - f) / f for (i, j), f in pr.items() if f > 1e-8]
        v["printed_sf_pairs"] = len(pr)
        v["printed_vs_recomputed_sf_max_rel"] = float(max(dev)) if dev else None
        pso = parse_log_strengths(log, "so")
        if pso and "so_coeff" in r:
            # the log numbers SO states in file order (RASSI already sorts them by energy); re-sorting here would
            # permute Kramers/M_S-degenerate partners and compare different component pairs
            Eso = r["so_energies_abs"]
            pairs = [(i, j, f) for (i, j), f in pso.items() if f > 1e-8]
            mu = so_dipoles(r)
            dso = [abs(float(fosc(Eso[j] - Eso[i], mu[:, i, j])) - f) / f for i, j, f in pairs]
            v["printed_so_pairs"] = len(pso)
            v["printed_vs_recomputed_so_max_rel"] = float(max(dso)) if dso else None
    return v


def state_table(r: dict, character=None) -> list[dict]:
    """One row per SF state: index (1-based), job, root, 2S+1, spin letter, irrep label, E, dE (eV) from the lowest;
    character(k, r) -> str is an optional plug-in (state character by occupations/NTOs is project-specific)."""
    E = r["sf_energies"]
    labs = r.get("irrep_labels", [])
    rows = []
    for k in range(len(E)):
        m = int(r["mult"][k])
        irr = int(r["irreps"][k]) if "irreps" in r else 1
        row = {"sf": k + 1, "job": int(r["job"][k]) + 1 if "job" in r else None,
               "root": int(r["lroot"][k]) if "lroot" in r else None, "mult": m, "spin": SPIN_LETTER.get(m, str(m)),
               "irrep": labs[irr - 1] if 0 < irr <= len(labs) else str(irr), "E_hartree": float(E[k]),
               "dE_eV": float((E[k] - E.min()) * HARTREE_EV)}
        if character is not None:
            row["character"] = character(k, r)
        rows.append(row)
    return rows


# ============================================================================ CLI: info
def cmd_info(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="molcas_h5.py info")
    ap.add_argument("h5")
    ap.add_argument("--log")
    ap.add_argument("--json")
    ap.add_argument("--max-rows", type=int, default=40)
    a = ap.parse_args(argv)
    import h5py
    with h5py.File(a.h5, "r") as h:
        mod = _dec(np.atleast_1d(_attr(h, "MOLCAS_MODULE", [b"?"]))[0])
    if mod == "RASSI":
        r = read_rassi(a.h5)
        rows = state_table(r)
        print(f"{a.h5}: RASSI, {r['nstate']} SF states" + (f", {r['so_coeff'].shape[1]} SO states" if "so_coeff" in r else ""))
        print(f"{'sf':>4} {'job':>3} {'root':>4} {'2S+1':>4} {'irrep':>5} {'dE/eV':>10}")
        for row in rows[:a.max_rows]:
            print(f"{row['sf']:4d} {row['job'] or 0:3d} {row['root'] or 0:4d} {row['mult']:4d} {row['irrep']:>5s} {row['dE_eV']:10.4f}")
        v = validate(r, a.log)
    else:
        s = read_rasscf(a.h5)
        print(f"{a.h5}: {mod}, {s.get('nroots', '?')} roots, nbas {s['nbas']}, active {len(s.get('active', []))}")
        v = {"module": mod, "root_energies": s.get("root_energies", np.array([])).tolist()}
        if s.get("density") is not None:
            v["ras_occupations"] = {k: x.tolist() for k, x in ras_occupations(s).items()}
    print(json.dumps(v, indent=1, default=lambda o: o.tolist() if isinstance(o, np.ndarray) else str(o)))
    if a.json:
        Path(a.json).write_text(json.dumps(v, indent=1, default=lambda o: o.tolist() if isinstance(o, np.ndarray) else str(o)))


# ============================================================================ selftest (synthetic fixtures)
def _write_fixture_rassi(path, *, dip_layout="3nn", sfs_store="cols", so_store="U", hso_diag=True, sos_zero=True,
                         trd=True, seed=3):
    """Synthetic RASSI file with planted quantities; returns the truth dict."""
    import h5py
    rng = np.random.default_rng(seed)
    mult = np.array([1, 1, 3, 3, 1])
    lroot = np.array([1, 2, 1, 2, 1])
    n = len(mult)
    E = np.array([-100.0, -99.8, -99.85, -99.7, -90.0])
    D_in = np.zeros((3, n, n))                                   # input-state dipoles (spin-free: same S only)
    for c in range(3):
        m = rng.normal(size=(n, n))
        m = m + m.T
        D_in[c] = m * (mult[:, None] == mult[None, :])
    # non-orthogonal input states + RASSI eigenvectors (orthonormal in that metric), sign flips on the diagonal
    A = rng.normal(scale=0.05, size=(n, n))
    Sov = np.eye(n) + 0.5 * (A + A.T) * (mult[:, None] == mult[None, :])
    w, V = np.linalg.eigh(Sov)
    Smh = V @ np.diag(w ** -0.5) @ V.T
    signs = np.array([1.0, -1.0, 1.0, -1.0, -1.0])
    C = Smh @ np.diag(signs)                                     # columns = SFS states; C^T S C = 1
    D_sfs = np.einsum("ik,cij,jl->ckl", C, D_in, C)              # dipoles of the SFS states
    comps = spin_components(mult)
    nc = len(comps)
    Hsoc = (rng.normal(size=(nc, nc)) + 1j * rng.normal(size=(nc, nc))) * 2e-3
    Hsoc = Hsoc + Hsoc.conj().T
    np.fill_diagonal(Hsoc, 0.0)
    e_c = np.array([E[c[0]] for c in comps])
    Hfull = Hsoc + np.diag(e_c)
    Eso, U = np.linalg.eigh(Hfull)
    stored_U = {"U": U, "U^T": U.T, "U*": U.conj(), "U^H": U.conj().T}[so_store]
    sf = np.array([c[0] for c in comps])
    S_ = np.array([c[1] for c in comps])
    M_ = np.array([c[2] for c in comps])
    same = (S_[:, None] == S_[None, :]) & (M_[:, None] == M_[None, :])
    mu_so = np.array([U.conj().T @ (D_sfs[x][np.ix_(sf, sf)] * same) @ U for x in range(3)])
    nb = 4
    with h5py.File(path, "w") as h:
        h.attrs["MOLCAS_MODULE"] = np.bytes_("RASSI")
        h.attrs["NSYM"] = 1
        h.attrs["NBAS"] = np.array([nb])
        h.attrs["IRREP_LABELS"] = np.array([b"a  "])
        h.attrs["STATE_SPINMULT"] = mult
        h.attrs["STATE_IRREPS"] = np.ones(n, dtype=int)
        h.attrs["STATE_LROOT"] = lroot
        h["SFS_ENERGIES"] = E
        h["SFS_EDIPMOM"] = D_sfs if dip_layout == "3nn" else np.moveaxis(D_sfs, 0, -1)
        h["SFS_COEFFICIENTS"] = C if sfs_store == "cols" else C.T
        h["ORIGINAL_OVERLAPS"] = Sov
        h["HSO_MATRIX_REAL"] = np.real(Hfull if hso_diag else Hsoc)
        h["HSO_MATRIX_IMAG"] = np.imag(Hfull if hso_diag else Hsoc)
        h["SOS_COEFFICIENTS_REAL"] = np.real(stored_U)
        h["SOS_COEFFICIENTS_IMAG"] = np.imag(stored_U)
        h["SOS_ENERGIES"] = Eso
        h["SOS_EDIPMOM_REAL"] = np.zeros((3, nc, nc)) if sos_zero else np.real(mu_so)
        h["SOS_EDIPMOM_IMAG"] = np.zeros((3, nc, nc)) if sos_zero else np.imag(mu_so)
        h["AO_OVERLAP_MATRIX"] = np.eye(nb).reshape(-1)
        T = np.zeros((n, n, nb * nb))
        if trd:
            for i in range(n):
                for j in range(i, n):
                    T[i, j] = rng.normal(size=nb * nb)
        h["SFS_TRANSITION_DENSITIES"] = T
    return {"E": E, "D_in": D_in, "D_sfs": D_sfs, "signs": signs, "C": C, "Hfull": Hfull, "U": U, "Eso": Eso,
            "mu_so": mu_so, "T": T, "nb": nb, "mult": mult}


def _write_fixture_rasscf(path):
    """Two irreps (nbas 3 + 2), MO blocks stored rows/cols, types i 1 s | 2 s, 2 roots, a non-orthonormal AO metric."""
    import h5py
    rng = np.random.default_rng(5)
    nbas = [3, 2]
    blocks_S, blocks_C, stored = [], [], []
    for k, nb in enumerate(nbas):
        a = rng.normal(scale=0.1, size=(nb, nb))
        S = np.eye(nb) + 0.5 * (a + a.T)
        w, V = np.linalg.eigh(S)
        C = (V @ np.diag(w ** -0.5) @ V.T) @ np.linalg.qr(rng.normal(size=(nb, nb)))[0]   # columns orthonormal
        Crow = C.T                                                                       # rows = MOs: Crow S Crow^T = 1
        blocks_S.append(S)
        blocks_C.append(Crow)
        stored.append(Crow if k == 0 else Crow.T)                 # block 2 stored column-wise
    D = np.zeros((2, 2, 2))
    D[0] = np.diag([1.0, 1.0])                                    # root 1: one RAS1 hole, 1 e in RAS2
    D[1] = np.diag([2.0, 0.0])
    with h5py.File(path, "w") as h:
        h.attrs["MOLCAS_MODULE"] = np.bytes_("RASSCF")
        h.attrs["NSYM"] = 2
        h.attrs["NBAS"] = np.array(nbas)
        h.attrs["IRREP_LABELS"] = np.array([b"a1 ", b"b1 "])
        h.attrs["NROOTS"] = 2
        h["AO_OVERLAP_MATRIX"] = np.concatenate([s.reshape(-1) for s in blocks_S])
        h["MO_VECTORS"] = np.concatenate([c.reshape(-1) for c in stored])
        h["MO_TYPEINDICES"] = np.array([b"i", b"1", b"s", b"2", b"s"])
        h["MO_ENERGIES"] = np.array([-20.0, -11.0, 0.5, -0.3, 0.8])
        h["MO_OCCUPATIONS"] = np.array([2.0, 1.5, 0.0, 0.5, 0.0])
        h["DENSITY_MATRIX"] = D
        h["ROOT_ENERGIES"] = np.array([-50.0, -60.0])
    return {"C": blocks_C}


def selftest() -> int:
    import tempfile
    ok = True

    def check(cond, msg):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + msg)
        ok = ok and bool(cond)

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # 1. dipole layout, SFS orientation, SO conventions, HSO diagonal, SOS zeros, TRD
        for case, kw in enumerate([dict(dip_layout="3nn", sfs_store="cols", so_store="U^T", hso_diag=True, sos_zero=True),
                                   dict(dip_layout="nn3", sfs_store="rows", so_store="U", hso_diag=False, sos_zero=False),
                                   dict(dip_layout="3nn", sfs_store="cols", so_store="U*", hso_diag=True, sos_zero=True),
                                   dict(dip_layout="3nn", sfs_store="rows", so_store="U^H", hso_diag=False, sos_zero=True)]):
            p = td / f"rassi{case}.h5"
            t = _write_fixture_rassi(p, **kw)
            r = read_rassi(p)
            check(np.allclose(r["sf_dip"], t["D_sfs"]), f"[{case}] SFS_EDIPMOM layout {kw['dip_layout']} read as (3,n,n)")
            check(np.allclose(r["sfs_coeff"], t["C"]), f"[{case}] SFS_COEFFICIENTS orientation {kw['sfs_store']} detected")
            check(r["so_coeff_convention"] == kw["so_store"] and r["so_eigen_residual"] < 1e-12,
                  f"[{case}] SOS_COEFFICIENTS stored as {kw['so_store']} detected (residual {r['so_eigen_residual']:.1e})")
            check(np.allclose(np.sort(r["so_energies_abs"]), np.sort(t["Eso"])) and r["so_energy_check"] < 1e-12,
                  f"[{case}] SO energies (HSO diagonal: {r['hso_diagonal']})")
            mu = so_dipoles(r)
            # SO dipoles are defined up to the phase of each SO state: compare |mu|
            check(np.allclose(np.abs(mu), np.abs(t["mu_so"]), atol=1e-10), f"[{case}] SO dipoles rebuilt from SF dipoles")
            check((r["sos_edipmom"] == "zero") == kw["sos_zero"], f"[{case}] SOS_EDIPMOM zeros detected = {kw['sos_zero']}")
            if not kw["sos_zero"]:
                check(np.allclose(np.abs(r["so_dip_stored"]), np.abs(mu), atol=1e-10), f"[{case}] stored SO dipoles = rebuilt")
            check(list(r["job"]) == [0, 0, 1, 1, 2], f"[{case}] JobIph blocks from STATE_LROOT {r['job'].tolist()}")
            # sign undo -> input-state dipoles where the eigenvectors are a pure signed identity
            ru = read_rassi(p, undo_sfs_signs=True)
            check(np.allclose(ru["sfs_signs"], t["signs"]), f"[{case}] eigenstate signs vs input states {ru['sfs_signs']}")
            Dp = t["D_sfs"] * t["signs"][None, :, None] * t["signs"][None, None, :]
            check(np.allclose(ru["sf_dip"], Dp), f"[{case}] undo_sfs_signs applied to SF dipoles")
            mu_u = so_dipoles(ru)
            check(np.allclose(np.abs(mu_u), np.abs(mu), atol=1e-10), f"[{case}] SO observables invariant under the sign undo")
            with TransitionDensities(p) as T:
                check(np.allclose(T.get(3, 1), t["T"][1, 3].reshape(4, 4).T) and not T.is_zero(),
                      f"[{case}] TRD i > j read as the transpose of the stored i <= j")
            v = validate(r)
            check(v["sf_dip_hermiticity_max_abs"] < 1e-12, f"[{case}] hermiticity check")
        p = td / "notrd.h5"
        _write_fixture_rassi(p, trd=False)
        check(read_rassi(p)["trd"] == "zero", "TRD all zero (no TRD1) detected")
        # 2. log parsing + printed-vs-recomputed f
        p = td / "rassi0.h5"
        r = read_rassi(p)
        E, D = r["sf_energies"], r["sf_dip"]
        Eso, muso = r["so_energies_abs"], so_dipoles(r)
        o = np.argsort(Eso)
        lines = ["  Dipole transition strengths (spin-free states):", "  ---------------------------------------",
                 "     From   To        Osc. strength"]
        for j in (1, 4):
            lines.append(f"     1    {j + 1}     {float(fosc(E[j] - E[0], D[:, 0, j])):.8E}    1.0E+05")
        lines += ["  ++ ", "  Dipole transition strengths (SO states):", "  -----", "     From   To   Osc. strength"]
        for j in (1, 2, 8):
            lines.append(f"     1    {j + 1}     {float(fosc(Eso[o[j]] - Eso[o[0]], muso[:, o[0], o[j]])):.8E}    2.0E+05")
        lines += ["  ++ "]
        (td / "rassi.log").write_text("\n".join(lines) + "\n")
        pr = parse_log_strengths(td / "rassi.log", "sf")
        check(sorted(pr) == [(0, 1), (0, 4)], f"log parser: SF pairs {sorted(pr)}")
        v = validate(r, td / "rassi.log")
        check(v["printed_vs_recomputed_sf_max_rel"] < 1e-7 and v["printed_vs_recomputed_so_max_rel"] < 1e-7,
              f"printed vs recomputed f: SF {v['printed_vs_recomputed_sf_max_rel']:.1e}, SO {v['printed_vs_recomputed_so_max_rel']:.1e}")
        rows = state_table(r, character=lambda k, rr: "core" if rr["sf_energies"][k] > -95 else "valence")
        check(rows[2]["spin"] == "T" and rows[4]["character"] == "core", "state table: spin letters and character plug-in")
        # 3. RASSCF with symmetry
        p = td / "x.rasscf.h5"
        t = _write_fixture_rasscf(p)
        s = read_rasscf(p)
        check(s["mo_orientation"] == ["rows", "cols"], f"MO block orientations detected {s['mo_orientation']}")
        check(np.allclose(s["C"][:3, :3], t["C"][0]) and np.allclose(s["C"][3:, 3:], t["C"][1]), "MO blocks as rows")
        check(s["active"] == [1, 3] and s["active_types"] == ["1", "2"], f"active orbitals in DM order {s['active']}")
        occ = ras_occupations(s)
        check(np.allclose(occ["1"], [1.0, 2.0]) and np.allclose(occ["2"], [1.0, 0.0]), "RAS1/RAS2 electrons per root")
        check(components_first(np.zeros((2, 2, 3)), 2).shape == (3, 2, 2), "components_first (n,n,3)")
        # 4. NTOs and the TRD contraction check
        import h5py
        rng = np.random.default_rng(8)
        a_, b_ = rng.normal(size=4), rng.normal(size=4)
        w, s, hole, part = nto(np.outer(a_, b_), np.eye(4), k=2)
        check(abs(w[0] - 1) < 1e-12 and abs(abs(hole[0] @ a_) - np.linalg.norm(a_)) < 1e-10, "NTO of a rank-1 density")
        nb, n = 4, 3
        Xs = [(lambda m: m + m.T)(rng.normal(size=(nb, nb))) for _ in range(3)]
        T = np.zeros((n, n, nb * nb))
        D = np.zeros((3, n, n))
        for i in range(n):
            for j in range(i, n):
                M = rng.normal(size=(nb, nb))
                T[i, j] = M.reshape(-1)
                for c in range(3):
                    D[c, i, j] = D[c, j, i] = -np.sum(M * Xs[c])          # electronic dipole: -e
        with h5py.File(td / "trd.h5", "w") as h:
            h.attrs["NSYM"], h.attrs["NBAS"] = 1, np.array([nb])
            h.attrs["STATE_SPINMULT"] = np.ones(n, dtype=int)
            h["SFS_ENERGIES"], h["SFS_EDIPMOM"], h["SFS_TRANSITION_DENSITIES"] = np.arange(n, dtype=float), D, T
            for c, Xc in zip("XYZ", Xs):
                h[f"AO_MLTPL_{c}"] = Xc
        tc = check_trd_contraction(td / "trd.h5")
        check(tc["max_abs_dev_au"] < 1e-12 and tc["sign"] == -1.0, f"TRD contraction reproduces SFS_EDIPMOM (sign {tc['sign']})")
    print("molcas_h5 selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    if len(sys.argv) > 1 and sys.argv[1] == "info":
        cmd_info(sys.argv[2:])
        sys.exit(0)
    print(__doc__)
    sys.exit(2)
