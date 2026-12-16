# SPDX-License-Identifier: Apache-2.0
"""Readers (and test writers) for native UKRmol+ outputs.

RSOLVE partial-wave dipole files are written by `write_pw_dipoles` (UKRmol-out 3.3.0, compak/photo_outerio.f90).
One file holds one scattering symmetry. Stored amplitude: <Phi_i | d | Psi^-_f(E)> (ket, energy normalised, no
Coulomb phase, not conjugated). Components are ordered by real-harmonic index of the dipole operator: 0=Y, 1=Z, 2=X.
UNFORMATTED files of a `-fdefault-integer-8` build use 8-byte integers (default intkind '<i8').
FORMATTED files keep only 8 significant digits: use UNFORMATTED for phases.

`write_pw_dipoles` / `write_dipelm_mfdip` reproduce the Fortran layouts; they exist for the self-test and for building
small synthetic fixtures, not for production.

Tested 2026-11-23: selftest round trip (UNFORMATTED + FORMATTED + photo_MFDip, corrupt-marker detection) PASS; read
real UNFORMATTED (CH4 C 1s, three symmetries) and FORMATTED (UKRmol-out PCCHF_A test) files, DIPELM reproduced.
Provenance: generalized from a photoionization-dipole project library.
"""
from dataclasses import dataclass, field
import pathlib
import numpy as np

COMPONENTS = ('y', 'z', 'x')


@dataclass
class PWDipoles:
    path: str
    title: str
    mgvn: int                 # scattering (N+1) irrep, 0-based
    stot: int                 # 2S+1 of the N+1 system
    gutot: int
    target_energy: float      # energy of ion state 1 [Ha]
    bound_energies: np.ndarray   # (nbound,) [Ha]
    starg: np.ndarray         # per ion state: 2S+1
    mtarg: np.ndarray         # per ion state: irrep (0-based)
    gtarg: np.ndarray
    ichl: np.ndarray          # per channel: ion state index (1-based)
    lvchl: np.ndarray         # per channel: l
    mvchl: np.ndarray         # per channel: real-harmonic m
    evchl: np.ndarray         # per channel: threshold [Ry] relative to ion state 1
    escat: np.ndarray         # (nesc,) electron energy [Ha] relative to ion state 1
    comp_present: np.ndarray  # (3,) flags for y, z, x
    D: np.ndarray             # (nbound, nchan, 3, nesc) complex
    meta: dict = field(default_factory=dict)

    @property
    def nchan(self):
        return self.D.shape[1]


def _fortran_records(buf):
    """Split a gfortran sequential unformatted file into records (4-byte markers)."""
    recs, pos = [], 0
    while pos < len(buf):
        if pos + 4 > len(buf):
            raise ValueError(f'truncated record marker at byte {pos}')
        n = int(np.frombuffer(buf, '<i4', 1, pos)[0])
        if n < 0:
            raise ValueError('subrecords (>2 GiB records) are not supported')
        if pos + 8 + n > len(buf):
            raise ValueError(f'truncated record at byte {pos}')
        recs.append(buf[pos + 4:pos + 4 + n])
        tail = int(np.frombuffer(buf, '<i4', 1, pos + 4 + n)[0])
        if tail != n:
            raise ValueError(f'corrupt record marker at byte {pos}')
        pos += 8 + n
    return recs


def _read_unformatted(path, intkind='<i8'):
    recs = _fortran_records(pathlib.Path(path).read_bytes())
    sets, r = [], 0
    while r < len(recs):
        keydip, nset, lmax_prop = np.frombuffer(recs[r], intkind)[:3]
        if keydip != 24:
            raise ValueError(f'{path}: keydip={keydip}, expected 24 (check integer kind)')
        ncomp = int(lmax_prop * (lmax_prop + 2))
        title = recs[r + 1].decode(errors='replace').strip()
        h = np.frombuffer(recs[r + 2], intkind)
        mgvn, stot, gutot, nchan, nbound, ntarg, nesc = (int(x) for x in h[:7])
        comp = h[7:7 + ncomp].astype(int)
        en = np.frombuffer(recs[r + 3], '<f8')
        tg = np.frombuffer(recs[r + 4], intkind).reshape(3, ntarg)
        b = recs[r + 5]
        isz = np.dtype(intkind).itemsize
        o = 0
        ichl = np.frombuffer(b, intkind, nchan, o); o += nchan * isz
        lv = np.frombuffer(b, intkind, nchan, o); o += nchan * isz
        mv = np.frombuffer(b, intkind, nchan, o); o += nchan * isz
        ev = np.frombuffer(b, '<f8', nchan, o); o += nchan * 8
        es = np.frombuffer(b, '<f8', nesc, o)
        shape = (nbound, nchan, ncomp, nesc)
        re = np.frombuffer(recs[r + 6], '<f8').reshape(shape, order='F')
        im = np.frombuffer(recs[r + 7], '<f8').reshape(shape, order='F')
        sets.append(PWDipoles(str(path), title, mgvn, stot, gutot, en[0], en[1:1 + nbound].copy(),
                              tg[0].copy(), tg[1].copy(), tg[2].copy(), ichl.astype(int), lv.astype(int),
                              mv.astype(int), ev.copy(), es.copy(), comp[:3],
                              (re + 1j * im)[:, :, :3, :].copy(), {'nset': int(nset), 'format': 'UNFORMATTED'}))
        r += 8
    return sets


def _read_formatted(path):
    lines = pathlib.Path(path).read_text().splitlines()
    f = lambda s: float(s.replace('D', 'E'))
    keydip, nset, lmax_prop = (int(x) for x in lines[0].split())
    if keydip != 24:
        raise ValueError(f'{path}: keydip={keydip}, expected 24')
    ncomp = lmax_prop * (lmax_prop + 2)
    title = lines[1].replace('TITLE=', '').strip()
    mgvn, stot, gutot, nchan, nbound, ntarg, nesc = (int(x) for x in lines[2].split())
    comp = np.array([int(x) for x in lines[3].split()])
    target_energy = f(lines[4].split()[-1])
    bound = np.array([f(lines[6 + i].split()[1]) for i in range(nbound)])
    i0 = 6 + nbound + 3                     # blank, header, dashes
    tab = np.array([lines[i0 + i].split() for i in range(nchan)])
    ichl, starg_c, mtarg_c, gtarg_c, lv, mv = (tab[:, k].astype(int) for k in range(1, 7))
    ev = np.array([f(x) for x in tab[:, 7]])
    starg = np.zeros(ntarg, int); mtarg = np.zeros(ntarg, int); gtarg = np.zeros(ntarg, int)
    starg[ichl - 1], mtarg[ichl - 1], gtarg[ichl - 1] = starg_c, mtarg_c, gtarg_c
    body = [l for l in lines[i0 + nchan + 3:] if l.strip()]
    vals = np.array([[f(x) for x in l.split()] for l in body])
    vals = vals.reshape(nbound, nchan, nesc, 2 + 2 * ncomp)
    escat = vals[0, 0, :, 1]
    D = vals[..., 2::2] + 1j * vals[..., 3::2]           # (nbound, nchan, nesc, ncomp)
    D = np.moveaxis(D, 3, 2)[:, :, :3, :]
    return [PWDipoles(str(path), title, mgvn, stot, gutot, target_energy, bound, starg, mtarg, gtarg,
                      ichl, lv, mv, ev, escat, comp[:3], D, {'nset': nset, 'format': 'FORMATTED'})]


def read_pw_dipoles(path, form='auto', intkind='<i8'):
    """Return a list of PWDipoles sets found in an RSOLVE/MPI_RSOLVE pw-dipole file."""
    if form == 'auto':
        with pathlib.Path(path).open('rb') as fh:
            head = fh.read(16)
        form = 'FORMATTED' if head[:4].strip(b' ').isdigit() else 'UNFORMATTED'
    return _read_formatted(path) if form.upper() == 'FORMATTED' else _read_unformatted(path, intkind)


def read_dipelm_mfdip(path):
    """Read DIPELM `photo_MFDip_ion_state_i_neutral_state_j` (stream file, dipelm_io.f90).

    Returns photon energy [Ha], theta, phi [rad], MFDip (ntheta, nphi, 3[y,z,x], nE) complex.
    """
    b = pathlib.Path(path).read_bytes()
    o = 0

    def ints(n):
        nonlocal o
        v = np.frombuffer(b, '<i8', n, o); o += 8 * n; return v

    def reals(n):
        nonlocal o
        v = np.frombuffer(b, '<f8', n, o); o += 8 * n; return v
    ion, neut, ne = ints(3); ephot = reals(ne)
    nt, = ints(1); theta = reals(nt)
    nph, = ints(1); phi = reals(nph)
    nang, ncomp, ne2 = ints(3)
    z = np.frombuffer(b, '<c16', nang * ncomp * ne2, o).reshape((nang, ncomp, ne2), order='F')
    return dict(ion_state=int(ion), neutral_state=int(neut), photon_energy=ephot.copy(),
                theta=theta.copy(), phi=phi.copy(),
                MFDip=z.reshape((nt, nph, ncomp, ne2), order='F').copy())


# ------------------------------------------------------------------ writers (self-test / synthetic fixtures)
def _rec(fh, *arrays):
    payload = b''.join(a if isinstance(a, bytes) else np.ascontiguousarray(a).tobytes() for a in arrays)
    m = np.array([len(payload)], '<i4').tobytes()
    fh.write(m + payload + m)


def write_pw_dipoles(path, sets, form='UNFORMATTED', intkind='<i8'):
    """Write PWDipoles sets in the RSOLVE layout (lmax_property = 1, components y, z, x)."""
    if form.upper() == 'UNFORMATTED':
        with open(path, 'wb') as fh:
            for s in sets:
                nb, nc, _, ne = s.D.shape
                I = lambda v: np.asarray(v, intkind)
                _rec(fh, I([24, s.meta.get('nset', 1), 1]))
                _rec(fh, s.title.ljust(80)[:80].encode())
                _rec(fh, I([s.mgvn, s.stot, s.gutot, nc, nb, len(s.mtarg), ne]), I(s.comp_present))
                _rec(fh, np.asarray([s.target_energy, *s.bound_energies], '<f8'))
                _rec(fh, I(s.starg), I(s.mtarg), I(s.gtarg))
                _rec(fh, I(s.ichl), I(s.lvchl), I(s.mvchl), np.asarray(s.evchl, '<f8'), np.asarray(s.escat, '<f8'))
                _rec(fh, np.asfortranarray(s.D.real.astype('<f8')).tobytes(order='F'))
                _rec(fh, np.asfortranarray(s.D.imag.astype('<f8')).tobytes(order='F'))
        return
    if len(sets) != 1:
        raise ValueError('FORMATTED writer supports one set per file')
    s = sets[0]
    nb, nc, _, ne = s.D.shape
    d = lambda x: f'{x:20.8E}'.replace('E', 'D')
    L = [f'{24:4d}{s.meta.get("nset", 1):4d}{1:4d}', f' TITLE= {s.title:80s}',
         f'{s.mgvn:4d}{s.stot:4d}{s.gutot:4d}{nc:8d}{nb:8d}{len(s.mtarg):8d}{ne:8d}',
         ''.join(f'{int(c):4d}' for c in s.comp_present) + ' ', f'  Target GS:{d(s.target_energy)[2:]}',
         '  Bound state     Energy']
    L += [f'{i + 1:8d}  {d(e)}' for i, e in enumerate(s.bound_energies)]
    L += [' ', '  Channel    Targ. 2S+1  I.Rep. g/u    l     m     Channel Thresholds', '  ' + '-' * 67]
    for c in range(nc):
        t = s.ichl[c] - 1
        L.append(f'{c + 1:8d}{s.ichl[c]:8d}{s.starg[t]:6d}{s.mtarg[t]:6d}{s.gtarg[t]:6d}{s.lvchl[c]:6d}'
                 f'{s.mvchl[c]:6d}{d(s.evchl[c])}')
    L += [' ', '  Channel     Electron Energy   (real/imag y, z, x)', '  ' + '-' * 26]
    for b in range(nb):
        for c in range(nc):
            for e in range(ne):
                L.append(f'{c + 1:8d}{d(s.escat[e])}' + ''.join(d(s.D[b, c, q, e].real) + d(s.D[b, c, q, e].imag)
                                                                for q in range(3)))
            L.append(' ')
    pathlib.Path(path).write_text('\n'.join(L) + '\n')


def write_dipelm_mfdip(path, ion, neutral, ephot, theta, phi, mfdip):
    """Write a DIPELM photo_MFDip stream file; mfdip (ntheta, nphi, 3, nE) complex."""
    nt, nph, nc, ne = mfdip.shape
    with open(path, 'wb') as fh:
        fh.write(np.asarray([ion, neutral, ne], '<i8').tobytes()); fh.write(np.asarray(ephot, '<f8').tobytes())
        fh.write(np.asarray([nt], '<i8').tobytes()); fh.write(np.asarray(theta, '<f8').tobytes())
        fh.write(np.asarray([nph], '<i8').tobytes()); fh.write(np.asarray(phi, '<f8').tobytes())
        fh.write(np.asarray([nt * nph, nc, ne], '<i8').tobytes())
        fh.write(np.asarray(mfdip.reshape((nt * nph, nc, ne), order='F'), '<c16').tobytes(order='F'))
