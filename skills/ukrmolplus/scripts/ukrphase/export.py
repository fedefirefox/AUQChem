# SPDX-License-Identifier: Apache-2.0
"""Collect RSOLVE partial-wave dipoles into dipoles.h5, a long-form phase table and a momentum-space grid file.

dipoles.h5 schema (all atomic units unless stated):
  energy/escat_ha, energy/escat_ev        electron energy relative to ion state 1
  ion_states/threshold_ha, energy_ha, irrep, spin_multiplicity, kinetic_energy_ev (nI, nE)
  neutral/energy_ha, ip_calc_ha, ip_used_ha, charge
  partial_waves/lm (nLM, 2), present (nI, nLM), scattering_irrep (nI, nLM)
  dipoles/ket_rsolve  (nNeutral, nI, nLM, 3[y,z,x], nE)  <Phi_0|sum r|Psi^-_f(E)>, energy-normalised, no Coulomb phase
  dipoles/bra_coulomb (same)                              (-i)^l e^{i sigma_l} conj(ket)  (DIPELM convention)
Phase table columns: ion_state, l, m, component, E_kin_eV, E_scat_eV, re, im, abs, phase_raw, phase_unwrapped,
segment, phase_rel, E_ref_eV, valid, jump_flag, dphi_dE_rad_per_eV, tau_fs (see phase.py for the rules).
Conventions: references/conventions_and_outputs.md.
Tested 2026-11-23: selftest (synthetic pw files -> build -> write_h5 -> observables/kspace round trip; phase table)
PASS; pandas is not needed.
Provenance: generalized from a photoionization-dipole project library.
"""
import csv, json, time
import numpy as np

from . import HARTREE_EV
from .parsers import read_pw_dipoles, COMPONENTS
from .amplitudes import IonChannelSet
from .phase import valid_mask, unwrap_segments, relative_phase, phase_derivative


def build(pw_files, charge=1.0, ip_ha=None, sets=None):
    """Gather all symmetries into one dataset dict. `sets` (already-read PWDipoles) overrides pw_files."""
    sets = sets if sets is not None else [s for f in pw_files for s in read_pw_dipoles(f)]
    escat = sets[0].escat
    ntarg = len(sets[0].mtarg)
    lmax = max(int(s.lvchl.max()) for s in sets)
    lm = [(l, m) for l in range(lmax + 1) for m in range(-l, l + 1)]
    nb = sets[0].D.shape[0]
    D = np.zeros((nb, ntarg, len(lm), 3, escat.size), complex)       # RSOLVE ket <Phi_i|d|Psi^-_f>
    B = np.zeros_like(D)                                             # (-i)^l e^{i sigma_l} conj(D)
    present = np.zeros((ntarg, len(lm)), bool)
    sym_of = np.full((ntarg, len(lm)), -1)
    thr = np.zeros(ntarg)
    for ion in range(1, ntarg + 1):
        for b in range(nb):
            ch = IonChannelSet(sets, ion, bound=b)
            bra = ch.bra_with_coulomb(charge)
            for key in ch.keys:
                j = lm.index(key)
                D[b, ion - 1, j] = ch.amp[key]
                B[b, ion - 1, j] = bra[key]
                present[ion - 1, j] = True
                sym_of[ion - 1, j] = ch.origin[key][0][0]
        thr[ion - 1] = ch.threshold_ha
    ion_energy = sets[0].target_energy + thr                          # [Ha]
    bound = sets[0].bound_energies
    ip_calc = sets[0].target_energy - bound[0]
    return dict(escat_ha=escat, lm=np.array(lm), D=D, B=B, present=present, sym_of=sym_of,
                ion_threshold_ha=thr, ion_energy_ha=ion_energy, ion_irrep=sets[0].mtarg, ion_spin=sets[0].starg,
                bound_energy_ha=bound, ip_calc_ha=ip_calc, ip_used_ha=ip_calc if ip_ha is None else ip_ha,
                charge=charge, sources=[s.path for s in sets],
                scattering_irreps=[s.mgvn for s in sets], comp_present=[s.comp_present.tolist() for s in sets])


def write_h5(path, ds, meta):
    import h5py
    with h5py.File(path, 'w') as h:
        h.attrs['created'] = time.strftime('%F %T')
        h.attrs['metadata_json'] = json.dumps(meta)
        g = h.create_group('energy')
        g['escat_ha'] = ds['escat_ha']; g['escat_ev'] = ds['escat_ha'] * HARTREE_EV
        g['escat_ha'].attrs['meaning'] = 'electron energy relative to ion state 1 (lowest included ion state)'
        g = h.create_group('ion_states')
        g['threshold_ha'] = ds['ion_threshold_ha']; g['energy_ha'] = ds['ion_energy_ha']
        g['irrep'] = ds['ion_irrep']; g['spin_multiplicity'] = ds['ion_spin']
        g['kinetic_energy_ev'] = (ds['escat_ha'][None, :] - ds['ion_threshold_ha'][:, None]) * HARTREE_EV
        g = h.create_group('neutral'); g['energy_ha'] = ds['bound_energy_ha']
        h['ip_calc_ha'] = ds['ip_calc_ha']; h['ip_used_ha'] = ds['ip_used_ha']
        g = h.create_group('partial_waves')
        g['lm'] = ds['lm']; g['present'] = ds['present']; g['scattering_irrep'] = ds['sym_of']
        g['lm'].attrs['meaning'] = 'real spherical harmonic X_lm (DIPELM convention); m<0 ~ sin, m>0 ~ cos'
        g = h.create_group('dipoles')
        g.attrs['components'] = ','.join(COMPONENTS)
        g.attrs['axes'] = 'neutral_state, ion_state, lm, component(y,z,x), energy'
        g['ket_rsolve'] = ds['D']
        g['ket_rsolve'].attrs['meaning'] = ('<Phi_0|sum_e r_e|Psi^-_f(E)> from RSOLVE (energy-normalised, electron position '
                                            'operator: UKRmol+ multipoles are +sum r, no charge factor; no Coulomb phase); '
                                            'atomic units')
        g['bra_coulomb'] = ds['B']
        g['bra_coulomb'].attrs['meaning'] = ('(-i)^l exp(i sigma_l) conj(ket): DIPELM convention; '
                                             'A(k,q,E) = sum_lm X_lm(k) * bra_coulomb[lm,q,E]')
        h['charge'] = ds['charge']


TABLE_COLUMNS = ('ion_state', 'l', 'm', 'component', 'E_kin_eV', 'E_scat_eV', 're', 'im', 'abs', 'phase_raw',
                 'phase_unwrapped', 'segment', 'phase_rel', 'E_ref_eV', 'valid', 'jump_flag', 'dphi_dE_rad_per_eV',
                 'tau_fs')


def long_table(ds, floor_rel=1e-6, e_ref_ev=10.0, which='bra_coulomb', bound=0):
    """Long-form phase table as a dict of equal-length numpy columns (TABLE_COLUMNS); only present partial waves.

    `pandas.DataFrame(long_table(ds))` gives a DataFrame if pandas is installed.
    """
    A = ds['B'] if which == 'bra_coulomb' else ds['D']
    cols = {c: [] for c in TABLE_COLUMNS}
    for i in range(A.shape[1]):
        ek = (ds['escat_ha'] - ds['ion_threshold_ha'][i]) * HARTREE_EV
        for j, (l, m) in enumerate(ds['lm']):
            if not ds['present'][i, j]:
                continue
            for q, qn in enumerate(COMPONENTS):
                a = A[bound, i, j, q]
                if not np.any(np.abs(a) > 0):
                    continue
                ok = valid_mask(a, ek, floor_rel)
                phi = np.angle(a)
                unw, seg, jumps = unwrap_segments(phi, ok)
                rel, eref = relative_phase(unw, seg, ek, e_ref_ev)
                dphi, tau = phase_derivative(unw, seg, ek)
                n = a.size
                for c, v in (('ion_state', np.full(n, i + 1)), ('l', np.full(n, int(l))), ('m', np.full(n, int(m))),
                             ('component', np.full(n, qn)), ('E_kin_eV', ek), ('E_scat_eV', ds['escat_ha'] * HARTREE_EV),
                             ('re', a.real), ('im', a.imag), ('abs', np.abs(a)), ('phase_raw', phi),
                             ('phase_unwrapped', unw), ('segment', seg), ('phase_rel', rel), ('E_ref_eV', np.full(n, eref)),
                             ('valid', ok), ('jump_flag', jumps), ('dphi_dE_rad_per_eV', dphi), ('tau_fs', tau)):
                    cols[c].append(np.asarray(v))
    return {c: (np.concatenate(v) if v else np.array([])) for c, v in cols.items()}


def write_table_csv(path, table, float_format='%.10g'):
    with open(path, 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(TABLE_COLUMNS)
        cols = [table[c] for c in TABLE_COLUMNS]
        for row in zip(*cols):
            w.writerow([float_format % x if isinstance(x, (float, np.floating)) else
                        (int(x) if isinstance(x, (np.bool_, bool)) else x) for x in row])


def kspace_dipoles(ds, ntheta=37, nphi=72, bound=0, e_index=None):
    """Bound-continuum dipoles in the photoelectron linear-momentum basis.

    d_q(k) = <Psi^-_k | d_q | Phi_0> with momentum-normalised continuum states <k|k'> = delta^3(k - k'),
    k = sqrt(2 E_kin) k_hat. From the energy-normalised coherent MF amplitude A (DIPELM convention,
    A = sum_lm X_lm(k_hat) (-i)^l e^{i sigma_l} conj(D_lm)):  d_q(k) = A_q(E, k_hat) / sqrt(k)   [atomic units].
    Returns dict with theta, phi grids, k (nI, nE), and d (nI, 3[x,y,z], nE, ntheta, nphi) complex (NaN if closed).
    """
    from .amplitudes import real_sph_harm
    theta = np.linspace(0, np.pi, ntheta)
    phi = np.linspace(0, 2 * np.pi, nphi, endpoint=False)
    T, P = np.meshgrid(theta, phi, indexing='ij')
    X = np.array([real_sph_harm(int(l), int(m), T, P) for l, m in ds['lm']])          # (nLM, nt, np)
    e_index = np.arange(ds['escat_ha'].size) if e_index is None else np.asarray(e_index)
    B = ds['B'][bound][..., e_index]                                                   # (nI, nLM, 3[y,z,x], nE)
    A = np.einsum('ltp,ilqe->iqetp', X, B)                                             # (nI, 3, nE, nt, np)
    A = A[:, [2, 0, 1]]                                                                # -> x, y, z
    ek = ds['escat_ha'][e_index][None, :] - ds['ion_threshold_ha'][:, None]            # (nI, nE) [Ha]
    k = np.sqrt(np.clip(2 * ek, 0, None))
    with np.errstate(divide='ignore', invalid='ignore'):
        d = np.where((k > 0)[:, None, :, None, None], A / np.sqrt(k)[:, None, :, None, None], np.nan)
    return dict(theta=theta, phi=phi, k=k, ek_ha=ek, d=d, e_index=e_index)


def kspace_energy_index(ds, max_n=600):
    """All energies if few; else 0.01 eV steps below 1 eV and 0.1 eV above (grid file only; dipoles.h5 keeps all)."""
    e = ds['escat_ha'] * HARTREE_EV
    if e.size <= max_n:
        return None
    sel, last = [], -1e9
    for i, x in enumerate(e):
        if x - last >= (0.01 if x <= 1.0 else 0.1) - 1e-9:
            sel.append(i); last = x
    return np.array(sel)


def write_kspace_h5(path, ds, ks, meta):
    import h5py
    with h5py.File(path, 'w') as h:
        h.attrs['created'] = time.strftime('%F %T')
        h.attrs['metadata_json'] = json.dumps(meta)
        h.attrs['definition'] = ('d[i, q, E, theta, phi] = <Psi^-_{k} | d_q | Phi_0>, ion channel i, Cartesian dipole '
                                 'component q = x, y, z (molecular frame of the geometry file), photoelectron momentum '
                                 'k = sqrt(2 E_kin) (sin th cos ph, sin th sin ph, cos th); momentum-normalised continuum '
                                 '<k|k\'> = delta^3(k-k\'); length gauge; atomic units; Coulomb phase included. '
                                 'MFPAD: d sigma/d Omega = 4 pi^2 alpha omega k |eps.d|^2 a0^2.')
        h['theta'] = ks['theta']; h['phi'] = ks['phi']
        T, P = np.meshgrid(ks['theta'], ks['phi'], indexing='ij')
        h['khat_xyz'] = np.stack([np.sin(T) * np.cos(P), np.sin(T) * np.sin(P), np.cos(T)], axis=-1)
        h['k_au'] = ks['k']; h['E_kin_ha'] = ks['ek_ha']; h['E_kin_ev'] = ks['ek_ha'] * HARTREE_EV
        h['escat_ha'] = ds['escat_ha'][ks['e_index']]
        h['ion_energy_ha'] = ds['ion_energy_ha']; h['neutral_energy_ha'] = ds['bound_energy_ha']
        h['E_total_ha'] = ds['ion_energy_ha'][:, None] + ks['ek_ha']
        h['photon_energy_ha'] = ds['escat_ha'][ks['e_index']] + ds['ip_used_ha']
        h.create_dataset('d', data=ks['d'], compression='gzip', compression_opts=4)
        h['d'].attrs['axes'] = 'ion_state, component(x,y,z), energy, theta, phi'
