# SPDX-License-Identifier: Apache-2.0
"""Phase quality control: masking, segment-wise unwrapping, relative phase and phase derivative.

Rules: a phase is only defined where the channel is open and the amplitude is above a relative floor; unwrap only
inside contiguous valid segments; never reference a phase across a gap; tau = hbar dphi/dE is a phase derivative,
not a measured delay.
Tested 2026-11-23: selftest (linear phase with gaps: segments, unwrapping, relative phase, tau = hbar*slope) PASS.
Provenance: generalized from a photoionization-dipole project library.
"""
import numpy as np

from . import HBAR_EV_FS


def valid_mask(amp, ek_ev, floor_rel=1e-6):
    """Valid where the channel is open and |amp| exceeds floor_rel * max|amp| of the series."""
    a = np.abs(amp)
    top = a[ek_ev > 0].max() if np.any(ek_ev > 0) else 0.0
    return (ek_ev > 0) & (a > floor_rel * top) & np.isfinite(a)


def segments(mask):
    """Contiguous True runs as (start, stop) index pairs."""
    m = np.concatenate([[False], mask, [False]]).astype(int)
    d = np.diff(m)
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def unwrap_segments(phi, mask, max_jump=np.pi / 2):
    """Unwrap only inside valid segments; additionally flag steps that stay > max_jump after unwrapping."""
    out = np.full_like(phi, np.nan)
    seg_id = np.full(phi.shape, -1)
    jumps = np.zeros(phi.shape, bool)
    for k, (a, b) in enumerate(segments(mask)):
        u = np.unwrap(phi[a:b])
        out[a:b] = u
        seg_id[a:b] = k
        if b - a > 1:
            jumps[a + 1:b] = np.abs(np.diff(u)) > max_jump
    return out, seg_id, jumps


def relative_phase(phi_unw, seg_id, e_ev, e_ref_ev):
    """phi(E) - phi(E_ref) inside the segment that contains E_ref; NaN elsewhere (no cross-segment reference)."""
    i = int(np.argmin(np.abs(e_ev - e_ref_ev)))
    if seg_id[i] < 0:
        return np.full_like(phi_unw, np.nan), np.nan
    rel = np.where(seg_id == seg_id[i], phi_unw - phi_unw[i], np.nan)
    return rel, float(e_ev[i])


def phase_derivative(phi_unw, seg_id, e_ev):
    """dphi/dE [rad/eV] by second-order finite differences within each segment, and tau = hbar dphi/dE [fs]."""
    d = np.full_like(phi_unw, np.nan)
    for k in np.unique(seg_id[seg_id >= 0]):
        idx = np.where(seg_id == k)[0]
        if idx.size >= 3:
            d[idx] = np.gradient(phi_unw[idx], e_ev[idx], edge_order=2)
    return d, HBAR_EV_FS * d
