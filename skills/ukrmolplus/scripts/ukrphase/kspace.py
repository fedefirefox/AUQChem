# SPDX-License-Identifier: Apache-2.0
"""Momentum-space photoemission dipoles at arbitrary photoelectron momentum.

    d_eps(k) = < Psi^-_k | eps . r | Phi_0 >        (length gauge, atomic units, one final ion state)

with momentum-normalised incoming-wave scattering states <k|k'> = delta^3(k - k') (molecular and Coulomb phase
included). The dipole phase is arg d_eps(k); only its dependence on k is physical (each final state has an arbitrary
overall sign unless a Dyson convention was applied).

The partial-wave expansion d_eps(k) = k^-1/2 sum_lm X_lm(k_hat) (-i)^l e^{i sigma_l(k)} conj(D_lm,eps(E)) is evaluated
at arbitrary k: the Coulomb-free RSOLVE amplitudes D_lm(E) (smooth in E) are interpolated linearly in energy and the
Coulomb factor is applied analytically at the exact k, so no angular grid interpolation is involved.
Tested 2026-11-23: selftest (equals export.kspace_dipoles on the energy and angle grid to 1e-12) PASS.
Provenance: generalized from a photoionization-dipole project library.
"""
import numpy as np

from . import HARTREE_EV
from .amplitudes import coulomb_phase, real_sph_harm

_XYZ_FROM_STORAGE = [2, 0, 1]   # storage order (y, z, x) -> Cartesian (x, y, z)


class MomentumDipole:
    def __init__(self, h5_path, neutral=0, charge=None):
        import h5py
        with h5py.File(h5_path, 'r') as h:
            self.escat = h['energy/escat_ha'][()]
            self.thr = h['ion_states/threshold_ha'][()]
            self.lm = h['partial_waves/lm'][()].astype(int)
            self.ket = h['dipoles/ket_rsolve'][neutral]           # (nI, nLM, 3[y,z,x], nE)
            self.charge = float(h['charge'][()]) if charge is None else charge
            self.ion_energy = h['ion_states/energy_ha'][()]
        self.n_ion = self.ket.shape[0]

    def kinetic_energy_range_ev(self, ion):
        ek = (self.escat - self.thr[ion - 1]) * HARTREE_EV
        return float(ek[ek > 0].min()), float(ek.max())

    def __call__(self, kvec, ion, eps):
        """d_eps(k) for momenta kvec (..., 3) [a.u., molecular frame], 1-based ion channel, polarisation eps (x,y,z).

        Returns complex array of shape kvec.shape[:-1]; NaN outside the computed energy range.
        """
        kvec = np.asarray(kvec, float)
        eps = np.asarray(eps, complex)
        eps = eps / np.linalg.norm(eps)
        k = np.linalg.norm(kvec, axis=-1)
        ek = 0.5 * k ** 2                                           # channel kinetic energy [Ha]
        e_grid = self.escat - self.thr[ion - 1]
        ok = (ek >= e_grid[e_grid > 0].min()) & (ek <= e_grid.max())
        with np.errstate(invalid='ignore', divide='ignore'):
            th = np.arccos(np.clip(kvec[..., 2] / np.where(k > 0, k, 1), -1, 1))
            ph = np.arctan2(kvec[..., 1], kvec[..., 0])
        Dq = self.ket[ion - 1][:, _XYZ_FROM_STORAGE, :]            # (nLM, 3[x,y,z], nE)
        D_eps = np.einsum('q,lqe->le', np.conj(eps), Dq)           # ket convention: conj(eps) . <Phi|d|Psi>
        flat = ek.ravel()
        Dk = np.array([np.interp(flat, e_grid, d.real) + 1j * np.interp(flat, e_grid, d.imag) for d in D_eps])
        Dk = Dk.reshape((len(self.lm),) + ek.shape)
        with np.errstate(divide='ignore'):
            eta = -self.charge / np.where(k > 0, k, np.inf)
        out = 0
        for j, (l, m) in enumerate((int(a), int(b)) for a, b in self.lm):
            if not np.any(Dk[j]):
                continue
            f = (-1j) ** l * np.exp(1j * coulomb_phase(l, eta))
            out = out + real_sph_harm(l, m, th, ph) * f * np.conj(Dk[j])
        with np.errstate(divide='ignore', invalid='ignore'):
            out = out / np.sqrt(k)
        return np.where(ok, out, np.nan)
