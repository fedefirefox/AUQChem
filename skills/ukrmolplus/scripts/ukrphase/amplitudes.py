# SPDX-License-Identifier: Apache-2.0
"""Conventions and coherent amplitudes, mirroring DIPELM (UKRmol-out 3.3.0, source/dipelm).

Coherent molecular-frame amplitude for ion state i, Cartesian photon component q in storage order (y, z, x):

    A_i(E, k_hat, q) = sum_{l,m} X_lm(k_hat) * (-i)^l * exp(i sigma_l(eta)) * conj(D_{i l m q}(E))

with D the RSOLVE ket amplitude, X_lm the real spherical harmonics used by DIPELM (special_functions.f90),
sigma_l = arg Gamma(l+1+i eta), eta = -Z/k, and k from the channel kinetic energy E - (E_ion(i) - E_ion(1))
(dipelm_procs.f90). MFPAD [Mb/sr] = 4 pi^2 alpha omega |A|^2 a0^2.

Tested 2026-11-23: ukrphase selftest (X_lm orthonormality and x/y/z mapping, Coulomb-phase recurrence, sigma from the
angle-integrated MF amplitude) PASS; reproduces DIPELM photo_xsec and photo_MFDip of a CH4 C 1s run.
Provenance: generalized from a photoionization-dipole project library.
"""
import numpy as np
from scipy.special import loggamma

try:                                     # scipy >= 1.15
    from scipy.special import sph_harm_y as _sph_harm_y
except ImportError:                      # older scipy: sph_harm(m, l, azimuth, polar)
    from scipy.special import sph_harm as _sph_harm

    def _sph_harm_y(l, m, theta, phi):
        return _sph_harm(m, l, phi, theta)

from . import ALPHA, BOHR_MB


def coulomb_phase(l, eta):
    """sigma_l = arg Gamma(l + 1 + i eta)."""
    return np.imag(loggamma(np.asarray(l) + 1 + 1j * np.asarray(eta)))


def real_sph_harm(l, m, theta, phi):
    """DIPELM real harmonics: X_l,m>0 = sqrt2 (-1)^m Re Y_lm, X_l,m<0 = sqrt2 (-1)^m Im Y_l|m|, X_l0 = Y_l0.

    theta = polar angle, phi = azimuth; Condon-Shortley Y_lm. X_1,1 ~ x, X_1,-1 ~ y, X_1,0 ~ z.
    """
    if m == 0:
        return np.real(_sph_harm_y(l, 0, theta, phi))
    y = _sph_harm_y(l, abs(m), theta, phi)
    return np.sqrt(2) * (-1) ** m * (np.real(y) if m > 0 else np.imag(y))


class IonChannelSet:
    """Partial-wave dipoles of one ion state gathered from all scattering symmetries.

    amp[(l, m)] -> complex array (3[y,z,x], nE) of RSOLVE ket amplitudes for neutral state `bound`.
    """

    def __init__(self, pw_sets, ion_state, bound=0):
        self.ion_state = ion_state
        ref = pw_sets[0]
        self.escat = ref.escat
        thr_ry = None
        self.amp, self.origin = {}, {}
        for s in pw_sets:
            if not np.allclose(s.escat, ref.escat):
                raise ValueError(f'energy grids differ between {ref.path} and {s.path}')
            for c in np.where(s.ichl == ion_state)[0]:
                key = (int(s.lvchl[c]), int(s.mvchl[c]))
                a = s.D[bound, c].copy()
                a[s.comp_present == 0] = 0
                if key in self.amp:
                    self.amp[key] = self.amp[key] + a
                else:
                    self.amp[key] = a
                self.origin.setdefault(key, []).append((s.mgvn, int(c) + 1))
                thr_ry = s.evchl[c]
        if not self.amp:
            raise ValueError(f'ion state {ion_state} has no channels')
        self.threshold_ha = thr_ry / 2          # evchl is in Ry relative to ion state 1
        self.keys = sorted(self.amp)
        self.lmax = max(l for l, _ in self.keys)

    def kinetic_energy(self):
        """Channel photoelectron kinetic energy [Ha]."""
        return self.escat - self.threshold_ha

    def coulomb_factor(self, l, charge=1.0):
        ek = self.kinetic_energy()
        k = np.sqrt(np.clip(2 * ek, 0, None))
        with np.errstate(divide='ignore'):
            eta = np.where(k > 0, -charge / np.where(k > 0, k, 1.0), 0.0)
        f = (-1j) ** l * np.exp(1j * coulomb_phase(l, eta))
        return np.where(ek > 0, f, 0)

    def bra_with_coulomb(self, charge=1.0):
        """DIPELM-convention partial-wave amplitudes: (-i)^l e^{i sigma_l} conj(D). dict (l,m) -> (3, nE)."""
        return {(l, m): self.coulomb_factor(l, charge)[None, :] * np.conj(self.amp[(l, m)])
                for (l, m) in self.keys}

    def mf_amplitude(self, theta, phi, charge=1.0):
        """Coherent MF amplitude on a grid: returns (len(theta), len(phi), 3[y,z,x], nE) complex."""
        T, P = np.meshgrid(theta, phi, indexing='ij')
        out = 0
        for (l, m), b in self.bra_with_coulomb(charge).items():
            out = out + real_sph_harm(l, m, T, P)[..., None, None] * b[None, None]
        return out

    def sigma_mb(self, ip_ha):
        """Orientation-averaged partial cross section [Mb]: 4 pi^2 alpha omega (1/3) sum |D|^2 a0^2."""
        s2 = sum(np.sum(np.abs(a) ** 2, axis=0) for a in self.amp.values())
        omega = self.escat + ip_ha
        return 4 * np.pi ** 2 * ALPHA * omega * s2 / 3 * BOHR_MB
