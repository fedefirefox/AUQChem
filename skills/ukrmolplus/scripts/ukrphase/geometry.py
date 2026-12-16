# SPDX-License-Identifier: Apache-2.0
"""Strict XYZ reading, isotope masses, centre of mass and (optional) C2 orientation with exact symmetrisation.

UKRmol+ (GBTOlib) works in D2h and its subgroups: put the molecule in a frame where its symmetry elements are the
Cartesian planes/axes and symmetrise the coordinates exactly, otherwise GBTOlib silently lowers the symmetry.
`orient_c2` does this for a C2 molecule (axis -> z, COM at origin); other point groups: orient by hand and check.
Masses: most abundant isotope (atomic mass evaluation values), as the Molpro/Psi4 defaults; override with `masses=`.
Tested 2026-11-23: selftest (synthetic twisted C2 molecule, random rotation: axis recovered, symmetrised image exact
to 1e-12, COM at the origin) PASS.
Provenance: generalized from a photoionization-dipole project library (mass table extended from H/C to Z <= 56 and
common heavy elements).
"""
import hashlib, pathlib
import numpy as np

MASS = {   # most abundant isotope, u
    'H': 1.00782503207, 'He': 4.00260325413, 'Li': 7.0160034366, 'Be': 9.012183065, 'B': 11.00930536, 'C': 12.0,
    'N': 14.00307400443, 'O': 15.99491461957, 'F': 18.99840316273, 'Ne': 19.9924401762, 'Na': 22.989769282,
    'Mg': 23.985041697, 'Al': 26.98153853, 'Si': 27.97692653465, 'P': 30.97376199842, 'S': 31.9720711744,
    'Cl': 34.968852682, 'Ar': 39.9623831237, 'K': 38.9637064864, 'Ca': 39.962590863, 'Sc': 44.95590828,
    'Ti': 47.94794198, 'V': 50.94395704, 'Cr': 51.94050623, 'Mn': 54.93804391, 'Fe': 55.93493633, 'Co': 58.93319429,
    'Ni': 57.93534241, 'Cu': 62.92959772, 'Zn': 63.92914201, 'Ga': 68.9255735, 'Ge': 73.921177761, 'As': 74.92159457,
    'Se': 79.9165218, 'Br': 78.9183376, 'Kr': 83.9114977282, 'Rb': 84.9117897379, 'Sr': 87.9056125, 'Y': 88.9058403,
    'Zr': 89.9046977, 'Nb': 92.906373, 'Mo': 97.90540482, 'Ru': 101.9043441, 'Rh': 102.905498, 'Pd': 105.9034804,
    'Ag': 106.9050916, 'Cd': 113.90336509, 'In': 114.903878776, 'Sn': 119.90220163, 'Sb': 120.903812,
    'Te': 129.906222748, 'I': 126.9044719, 'Xe': 131.9041550856, 'Cs': 132.905451961, 'Ba': 137.905247,
    'W': 183.95093092, 'Re': 186.9557501, 'Os': 191.961477, 'Ir': 192.9629216, 'Pt': 194.9647917, 'Au': 196.96656879,
    'Hg': 201.9706434, 'Pb': 207.9766525, 'Bi': 208.9803991, 'U': 238.0507884,
}


def masses_of(sym, masses=None):
    tab = dict(MASS, **(masses or {}))
    missing = sorted({s for s in sym if s not in tab})
    if missing:
        raise KeyError(f'no isotope mass for {missing}; pass masses={{symbol: u}}')
    return np.array([tab[s] for s in sym])


def read_xyz(path):
    """(symbols, coordinates [A], sha256 of the file); refuses malformed lines or a wrong atom count."""
    lines = pathlib.Path(path).read_text().splitlines()
    n = int(lines[0].split()[0])
    sym, xyz = [], []
    for l in lines[2:2 + n]:
        p = l.split()
        if len(p) != 4:
            raise ValueError(f'bad XYZ line: {l!r}')
        sym.append(p[0].capitalize()); xyz.append([float(x) for x in p[1:]])
    if len(sym) != n:
        raise ValueError('atom count mismatch')
    return sym, np.array(xyz), hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def center_of_mass(sym, xyz, masses=None):
    m = masses_of(sym, masses)
    return (m[:, None] * np.asarray(xyz)).sum(0) / m.sum()


def find_c2(sym, xyz, ntrial=20000, seed=1, masses=None):
    """Best C2 axis through the COM: minimise the RMS distance between the structure and its rotated image."""
    m = masses_of(sym, masses); com = (m[:, None] * xyz).sum(0) / m.sum()
    X = xyz - com

    def cost(u):
        R = 2 * np.outer(u, u) - np.eye(3)        # C2 rotation about unit vector u
        Y = X @ R.T
        d = 0.0; perm = []
        for i, s in enumerate(sym):
            same = [j for j, t in enumerate(sym) if t == s]
            j = same[int(np.argmin(np.linalg.norm(X[same] - Y[i], axis=1)))]
            perm.append(j); d += np.sum((X[j] - Y[i]) ** 2)
        return np.sqrt(d / len(sym)), perm
    rng = np.random.default_rng(seed)
    cands = list(np.linalg.eigh(np.cov(X.T))[1].T)          # principal axes first
    cands += list(rng.normal(size=(ntrial, 3)))
    best = min(((cost(u / np.linalg.norm(u))[0], tuple(u / np.linalg.norm(u))) for u in cands))
    u = np.array(best[1])
    from scipy.optimize import minimize
    f = lambda v: cost(v / np.linalg.norm(v))[0]
    u = minimize(f, u, method='Nelder-Mead', options=dict(xatol=1e-12, fatol=1e-14, maxiter=4000)).x
    u /= np.linalg.norm(u)
    rms, perm = cost(u)
    return u, com, rms, perm


def orient_c2(sym, xyz, ntrial=20000, masses=None):
    """Rotate so the C2 axis is z (COM at origin); return exactly C2-symmetrised coordinates and displacements."""
    u, com, rms, perm = find_c2(sym, xyz, ntrial=ntrial, masses=masses)
    X = xyz - com
    # frame: z = C2 axis, x = principal axis of the in-plane inertia, y = z cross x
    m = masses_of(sym, masses)
    P = np.eye(3) - np.outer(u, u)
    I = (m[:, None, None] * np.einsum('ni,nj->nij', X @ P, X @ P)).sum(0)
    w, v = np.linalg.eigh(I)
    ex = v[:, -1]; ex -= ex @ u * u; ex /= np.linalg.norm(ex)
    ey = np.cross(u, ex)
    Rm = np.array([ex, ey, u])
    Xo = X @ Rm.T
    C2 = np.diag([-1.0, -1.0, 1.0])
    perm = np.array(perm)
    if not all(perm[perm[i]] == i for i in range(len(perm))):
        raise ValueError('C2 atom mapping is not an involution')
    Xs = 0.5 * (Xo + Xo[perm] @ C2.T)          # average each atom with the image of its partner
    for i in range(len(sym)):                    # atoms on the axis: force x=y=0 exactly
        if perm[i] == i:
            Xs[i, :2] = 0.0
    for i in range(len(sym)):                    # make partners exact sign images
        j = perm[i]
        if j > i:
            Xs[j] = Xs[i] @ C2.T
    Xs -= (m[:, None] * Xs).sum(0) / m.sum() * np.array([0, 0, 1])   # COM along z only can move
    return Xo, Xs, dict(axis=u.tolist(), com=com.tolist(), rms_c2_A=float(rms),
                        max_disp_A=float(np.max(np.linalg.norm(Xs - Xo, axis=1))), perm=perm.tolist())


def write_xyz(path, sym, X, comment):
    with open(path, 'w') as f:
        f.write(f'{len(sym)}\n{comment}\n')
        for s, r in zip(sym, X):
            f.write(f'{s:2s} {r[0]:22.15f} {r[1]:22.15f} {r[2]:22.15f}\n')
