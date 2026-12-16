# SPDX-License-Identifier: Apache-2.0
"""Target-orbital selection for the R-matrix inner region (needs PySCF).

Diffuse virtual orbitals (e.g. from aug- basis sets) can extend beyond the R-matrix sphere, which violates the
inner-region assumption. `write_contained_molden` keeps only virtuals whose density outside r = a is below a
threshold and writes a Molden file in which, within each irrep, the order is: occupied, kept virtuals, excluded
virtuals. With GBTOlib `select_orbitals_by = 1`, nob(irrep) = n_occ + n_kept then selects exactly the contained set.
The molecule must be centred at the origin (the R-matrix sphere centre). Run the Molden file through
inputs.fix_pyscf_molden before GBTOlib reads it.
Tested 2026-11-23: lindep_check.py selftest (H2 1s leakage outside 10 bohr < 1e-10, diffuse s orbital leaks) PASS.
Provenance: generalized from a photoionization-dipole project library.
"""
import numpy as np


def leakage(mol, mo_coeff, radius, grid=(200, 302)):
    """Fraction of each orbital's density outside a sphere of `radius` bohr about the origin."""
    from pyscf import dft
    g = dft.gen_grid.Grids(mol)
    g.atom_grid = grid
    g.prune = None
    g.build()
    phi = dft.numint.eval_ao(mol, g.coords) @ mo_coeff
    out = np.linalg.norm(g.coords, axis=1) > radius
    return g.weights[out] @ (phi[out] ** 2)


def write_contained_molden(mol, mf, labels, irreps, radius, path, thresh=1e-4):
    """Write the reordered Molden file; return (nob0 per irrep in `irreps` order, report dict)."""
    from pyscf.tools import molden
    leak = leakage(mol, mf.mo_coeff, radius)
    occ = mf.mo_occ > 0
    keep = occ | (leak < thresh)
    if np.any(leak[occ] >= thresh):
        raise ValueError(f'occupied orbitals leak beyond r = {radius} bohr: max {leak[occ].max():.1e}')
    order = []
    nob0, rep = [], {}
    for ir in irreps:
        idx = np.where(labels == ir)[0]                     # energy order within the irrep
        o = [i for i in idx if occ[i]]
        k = [i for i in idx if not occ[i] and keep[i]]
        x = [i for i in idx if not keep[i]]
        order += o + k + x
        nob0.append(len(o) + len(k))
        rep[ir] = dict(occupied=len(o), kept_virtual=len(k), excluded_virtual=len(x),
                       max_leak_kept=float(leak[o + k].max()) if o + k else 0.0)
    order = np.array(order)
    molden.from_mo(mol, path, mf.mo_coeff[:, order], ene=mf.mo_energy[order], occ=mf.mo_occ[order],
                   symm=list(labels[order]))
    return nob0, dict(radius=radius, thresh=thresh, per_irrep=rep)
