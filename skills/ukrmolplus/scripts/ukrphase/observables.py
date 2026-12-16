# SPDX-License-Identifier: Apache-2.0
"""Orientation-averaged observables (sigma, beta) directly from a dipoles.h5 file (any gauge).

sigma_i(E) = 4 pi^2 alpha omega (1/3) sum_{lm,q} |D|^2 a0^2,   omega = ip_used + escat (photon energy, Ha)
beta_i(E)  from the lab-frame PAD along the polarisation: I(k || eps) = sigma/(4 pi) (1 + beta).
Constants as DIPELM (ukrphase.ALPHA, ukrphase.BOHR_MB); an earlier version used CODATA 2018 alpha (difference ~1e-9).
Tested 2026-11-23: selftest (sigma equals IonChannelSet.sigma_mb; beta = 2 for an atomic-like p wave) PASS.
Provenance: generalized from a photoionization-dipole project library.
"""
import numpy as np

from . import HARTREE_EV, ALPHA, BOHR_MB
from .orientation import lab_correlations


def load(path, neutral=0):
    """Minimal arrays of a dipoles.h5 file (see export.write_h5)."""
    import h5py
    with h5py.File(path, 'r') as h:
        return dict(B=h['dipoles/bra_coulomb'][neutral], lm=h['partial_waves/lm'][()], escat_ha=h['energy/escat_ha'][()],
                    thr=h['ion_states/threshold_ha'][()], ip=float(h['ip_used_ha'][()]))


def sigma_beta(d, ion=0, quad=None):
    """(E_kin [eV], sigma [Mb], beta) for ion channel `ion` (0-based); open-channel energies only."""
    B = d['B'][ion]                                              # (nLM, 3, nE)
    ek = (d['escat_ha'] - d['thr'][ion]) * HARTREE_EV
    ok = ek > 0
    B = B[..., ok]
    omega = d['ip'] + d['escat_ha'][ok]
    s_int = np.sum(np.abs(B) ** 2, axis=(0, 1)) / 3
    s_par, _ = lab_correlations(B, d['lm'], 'par', **(quad or {}))
    sigma = 4 * np.pi ** 2 * ALPHA * omega * s_int * BOHR_MB
    beta = 4 * np.pi * s_par / s_int - 1
    return ek[ok], sigma, beta
