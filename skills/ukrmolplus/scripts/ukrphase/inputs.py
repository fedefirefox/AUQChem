# SPDX-License-Identifier: Apache-2.0
"""Generate native UKRmol+ inputs for core-hole photoionization in the static-exchange (+virtual L2) model.

Model (closed-shell neutral, frozen neutral HF orbitals, D2h-subgroup symmetry with XOR irrep products):
  ion targets   : one doublet per core hole (Koopmans hole in a canonical HF orbital), one CONGEN set each
  N+1 (singlet) : sum_k [target_k x continuum] + sum_k [target_k x target-virtual] (L2) + neutral ground state
Templates followed: ukrmol-in-3.3.0/tests/suite/C2v_photoionization_PCCHF_A/inputs and
ukrmol-out-3.3.0/tests/suite/C2v_photoionization_PCCHF_A/inputs (keywords documented in doc/congen, doc/scatci,
GBTOLib-4.0.0/doc/scatci_integrals.md, compak/rsolve_compak.f, dipelm/dipelm_procs.f90).

Unit numbers used throughout (the stage driver run_core_se.py relies on them): target CI sets megul 7001+k, N+1 CSFs
megul 70+S, N+1 CI vectors 250+S, CDENPROP properties 620+S, RSOLVE pw dipoles 140+S, integrals fort.16.
Irreps are 0-based in GBTOlib order; the product of irreps is the XOR of their indices (D2h subgroups).

Tested 2026-11-23: selftest (complete input set for a synthetic 2-hole C2v model: balanced namelists, component
irreps, dipole irreps, continuum-basis reader incl. the inconsistent-jco recovery, integrals-log and Molden fixers)
PASS; the same generator produced the inputs of production runs (CH4, N2, a saturated hydrocarbon).
Provenance: generalized from a photoionization-dipole project library (`hole_label` added; default 'core').
"""
from dataclasses import dataclass, field
import pathlib
import re


def ilist(v):
    return ','.join(str(int(x)) for x in v)


@dataclass
class CoreHoleModel:
    name: str
    irreps: list                 # irrep labels in GBTOlib order, e.g. ['A', 'B']
    sym_op: list                 # GBTOlib symmetry operations, e.g. ['XY']
    nocc: list                   # doubly occupied orbitals per irrep (neutral)
    nob0: list                   # target orbitals per irrep read from Molden (occupied + virtual)
    holes: list                  # [(irrep, index-in-irrep 1-based), ...] in CONGEN order
    nelect: int                  # electrons in the neutral
    molden: str
    rmatrix_radius: float
    continuum_exponents: dict    # l -> list of exponents
    del_thrs: float = 1e-7
    nob: list = None             # total orbitals per irrep (target + continuum) from scatci_integrals
    ismax: int = 2
    raf: float = None
    energy_start_ev: float = 0.05
    energy_step_ev: float = 0.10
    n_energies: int = 201
    form_pw_dipoles: str = 'UNFORMATTED'
    mpi_integrals: bool = True
    max_ijrs_size: int = 2000     # MiB per rank, 2-el transformation buffer
    scat_irreps: list = None      # N+1 irreps to build (default: all); must include 0 (initial state)
    first_ip_ha: float = None     # optional fixed IP for photon energies in DIPELM (None: calculated)
    l2_virtuals: bool = True      # include hole x target-virtual L2 configurations in the N+1 space
    energy_ranges: list = None    # optional RSOLVE subranges [[e0_eV, de_eV, n], ...] (max 10)
    dipelm_grid: list = None      # optional DIPELM (n_theta, n_phi) for the MF dipoles
    hole_label: str = 'core'      # text used in state names only, e.g. 'C1s'

    def comp_irrep(self, c):
        """Irrep (bit pattern, GBTOlib convention) of the Cartesian component c in 'xyz'."""
        return sum(1 << i for i, op in enumerate(self.sym_op) if c.upper() in op)

    @property
    def scattering_irreps(self):
        return list(range(self.nirr)) if self.scat_irreps is None else list(self.scat_irreps)

    @property
    def dipole_irreps(self):
        """N+1 irreps reachable from the (irrep 0) neutral ground state by x, y or z."""
        return sorted({self.comp_irrep(c) for c in 'xyz'})

    @property
    def nirr(self):
        return len(self.irreps)

    def ref_quintets(self, open_shells):
        """Reference determinant: closed occupied shells, plus/minus electrons given by open_shells {irrep: (delta, spin)}."""
        q = []
        for i in range(self.nirr):
            d, spin = open_shells.get(i, (0, 0))
            n = 2 * self.nocc[i] + d
            if n > 0:
                q.append((i, 1, n, spin if d else 0, 0))
        return q

    def closed_triplets(self, hole=None):
        """PQN triplets / MSHL for all doubly occupied orbitals except the hole orbital."""
        pqn, mshl, nel = [], [], 0
        for i in range(self.nirr):
            ranges = [(1, self.nocc[i])]
            if hole is not None and hole[0] == i:
                h = hole[1]
                ranges = [(1, h - 1), (h + 1, self.nocc[i])]
            for a, b in ranges:
                if b >= a:
                    pqn.append((0, a, b)); mshl.append(i); nel += 2 * (b - a + 1)
        return pqn, mshl, nel

    # ---------------------------------------------------------------- integrals
    def integrals_inp(self):
        lmax = max(self.continuum_exponents)
        ex = '\n'.join(f'  exponents(:,{l}) = ' + ', '.join(f'{e:.6f}' for e in self.continuum_exponents[l]) + ','
                       for l in range(lmax + 1))
        ops = ', '.join(f"'{s}'" for s in self.sym_op)
        return f"""&target_data
  a = {self.rmatrix_radius},
  no_sym_op = {len(self.sym_op)},
  sym_op = {ops},
  molden_file = '{self.molden}',
  nob = {ilist(self.nob0)},
  select_orbitals_by = 1,
/
&continuum_data
  del_thrs = {', '.join([f'{self.del_thrs:.1e}'] * self.nirr)},
  min_l = 0, max_l = {lmax},
{ex}
/
&process_control
  max_ijrs_size = {self.max_ijrs_size},
  calc_radial_densities = .true.,
  delta_r1 = 0.25,
  molecular_2el_algorithm = 0,
/
"""

    # ---------------------------------------------------------------- target (ion) states
    def target_congen(self, k):
        s, h = self.holes[k]
        ref = self.ref_quintets({s: (-1, 0)})
        pqn, mshl, nel = self.closed_triplets(hole=(s, h))
        refs = ', '.join(ilist(q) for q in ref)
        return f"""&state
  sname = '{self.name}+ {self.hole_label} hole {k + 1} ({self.irreps[s]} #{h})',
  megul = {7001 + k}, iscat = 1, symtyp = 2,
  qntot = 2,{s},0,
  nelect = {self.nelect - 1},
  nob  = {ilist(self.nob)},
  nob0 = {ilist(self.nob0)},
  nrefo = {len(ref)}, reforb = {refs},
  lndo = 10000000, gflag = 1,
/
&wfngrp
  gname = 'core hole {k + 1}',
  qntar = -1,0,0,
  nelecg = {self.nelect - 1},
  nrefog = {len(ref)}, reforg = {refs},
  ndprod = 2,
  nelecp = {nel},1,
  nshlp  = {len(pqn)},1,
  pqn  = {', '.join(ilist(t) for t in pqn)}, 0,{h},{h},
  mshl = {ilist(mshl + [s])},
  npcupf = 1,
/
"""

    def target_scatci(self, k):
        return f"""&input
  megul = {7001 + k}, nfte = 29, ukrmolp_ints = .true.,
/
&cinorn
  name = '{self.name}+ {self.hole_label} hole {k + 1}',
  nstat = 1, nciset = {k + 1}, nftw = 26,
/
"""

    def target_denprop(self):
        n = len(self.holes)
        return f"""&input
  name = '{self.name}+ {self.hole_label} hole states - transition moments',
  ipol = 0, ntgt = {n}, nftint = 16, nftg = 26,
  nftsor = {ilist(7001 + k for k in range(n))},
  ntgtf = {ilist(k + 1 for k in range(n))},
  ntgtl = {ilist([1] * n)},
  npflg(9) = 1, zlast = .true., isw = 1,
/
"""

    # ---------------------------------------------------------------- N+1 states
    def scat_reference(self, S):
        if S == 0:
            return self.ref_quintets({})
        return self.ref_quintets({0: (-1, 1), S: (+1, 0)})

    def scattering_congen(self, S):
        ref = self.scat_reference(S)
        refs = ', '.join(ilist(q) for q in ref)
        groups = []
        for k, (s, h) in enumerate(self.holes):
            c = s ^ S
            pqn, mshl, nel = self.closed_triplets(hole=(s, h))
            groups.append(f"""&wfngrp
  gname = 'hole {k + 1} x continuum',
  qntar = 2,{s},0,
  nelecg = {self.nelect}, nrefog = {len(ref)}, reforg = {refs},
  ndprod = 3, nelecp = {nel},1,1, nshlp = {len(pqn)},1,1,
  pqn  = {', '.join(ilist(t) for t in pqn)}, 0,{h},{h}, 0,{self.nob0[c] + 1},{self.nob0[c] + 2},
  mshl = {ilist(mshl + [s, c])},
  npcupf = 1,
/""")
        has_virtuals = any(self.nob0[i] > self.nocc[i] for i in range(self.nirr))
        for k, (s, h) in enumerate(self.holes if (self.l2_virtuals and has_virtuals) else []):
            pqn, mshl, nel = self.closed_triplets(hole=(s, h))
            vp = [(0, self.nocc[i] + 1, self.nob0[i]) for i in range(self.nirr) if self.nob0[i] > self.nocc[i]]
            vm = [i for i in range(self.nirr) if self.nob0[i] > self.nocc[i]]
            groups.append(f"""&wfngrp
  gname = 'hole {k + 1} x virtual',
  qntar = -1,0,0,
  nelecg = {self.nelect}, nrefog = {len(ref)}, reforg = {refs},
  ndprod = 3, nelecp = {nel},1,1, nshlp = {len(pqn)},1,{len(vp)},
  pqn  = {', '.join(ilist(t) for t in pqn + [(0, h, h)] + vp)},
  mshl = {ilist(mshl + [s] + vm)},
  npcupf = 1,
/""")
        pqn, mshl, nel = self.closed_triplets()
        groups.append(f"""&wfngrp
  gname = 'Ground state',
  qntar = -1,0,0,
  nelecg = {self.nelect}, nrefog = {len(ref)}, reforg = {refs},
  ndprod = 1, nelecp = {nel}, nshlp = {len(pqn)},
  pqn  = {', '.join(ilist(t) for t in pqn)},
  mshl = {ilist(mshl)},
  npcupf = 1,
/""")
        return f"""&state
  sname = 'e + {self.name}+ - singlet {self.irreps[S]}',
  megul = {70 + S}, iscat = 2, symtyp = 2,
  qntot = 1,{S},0,
  nelect = {self.nelect},
  nob  = {ilist(self.nob)},
  nob0 = {ilist(self.nob0)},
  nrefo = {len(ref)}, reforb = {refs},
  lndo = 10000000, gflag = 0,
/
""" + '\n'.join(groups) + '\n'

    def scattering_scatci(self, S):
        n = len(self.holes)
        mcont = [s ^ S for s, _ in self.holes]
        notgt = [self.nob[c] - self.nob0[c] for c in mcont]
        return f"""&input
  megul = {70 + S}, nfte = 29, nfti = 16,
  icidg = 1, iexpc = 1, icitg = 1, idiag = 2, nftg = 26,
  ntgsym = {n},
  mcont  = {ilist(mcont)},
  notgt  = {ilist(notgt)},
  numtgt = {ilist([1] * n)},
  ntgtf  = {ilist(k + 1 for k in range(n))},
  ntgts  = {ilist([1] * n)},
  ukrmolp_ints = .true.,
/
&cinorn
  name = 'e + {self.name}+ CI - singlet {self.irreps[S]}',
  nftw = {250 + S}, npflg(1) = 0, npflg(2) = 0, nciset = 1,
/
"""

    def scattering_cdenprop(self, S):
        n = len(self.holes)
        return f"""&DENINP
  lutdip = 24, luprop = 16, lutargci = 26,
  lupropw = {620 + S},
  lucsf   = 70, {70 + S},
  lucivec = 250, {250 + S},
  nstat   = 1, 0,
  nciset  = 1, 1,
  numtgt  = {ilist([1] * n)},
  ibra_or_ket_bound = 1,
  itarget_spin = {ilist([2] * n)},
  target_phase_correction = .false.,
  gflag = 0,
  isw = 1,
/
&L2CONTRACT
/
"""

    # ---------------------------------------------------------------- outer region
    def swinterf(self, S, idtarg):
        return f"""&swintfin
  name = 'e + {self.name}+ - singlet {self.irreps[S]}',
  luamp = 16, luci = {250 + S},
  mgvn = {S}, stot = 1,
  ntarg = {len(self.holes)},
  idtarg = {ilist(idtarg)},
  rmatr = {self.rmatrix_radius},
  ismax = {self.ismax},
  ukrmolp_ints = .true.,
/
"""

    def rsolve(self, S, n_energies=None, e0=None, de=None, tag=''):
        n = n_energies or self.n_energies
        e0 = self.energy_start_ev if e0 is None else e0
        de = self.energy_step_ev if de is None else de
        raf = self.raf or self.rmatrix_radius
        rng = self.energy_ranges or [[e0, de, n]]
        assert len(rng) <= 10, 'RSOLVE allows at most MAXENR = 10 energy subranges'
        return f"""&rslvin
  name = 'e + {self.name}+ - singlet {self.irreps[S]} {tag}',
  mgvn = {S}, stot = 1, newbut = 0,
  nerang = {len(rng)}, nescat = {ilist(r[2] for r in rng)}, einc = {', '.join(f'{r[0]}, {r[1]}' for r in rng)}, ieunit = 2,
  ikform = 'F',
  calcdip = 1,1,{len(self.holes)},
  lu_inner_dipoles = {620 + S},
  lu_pw_dipoles = {140 + S},
  form_pw_dipoles = '{self.form_pw_dipoles}',
/
&bprop
  raf = {raf}, igail = 2,
/
"""

    def dipelm(self, ngrdproj=None):
        ngrdproj = ngrdproj or self.dipelm_grid or (37, 72)
        n = len(self.holes)
        ip = '' if self.first_ip_ha is None else f"\n  first_IP          = {self.first_ip_ha:.10f},"
        return f"""&dipelminp
  lu_pw_dipoles     = {ilist(140 + S for S in self.dipole_irreps)},
  nset_pw_dipoles   = {ilist([1] * len(self.dipole_irreps))},
  format_pw_dipoles = '{self.form_pw_dipoles}',
  no_neutral_states = 1,
  no_ion_states     = {n},
  smooth            = .false.,
  calc_oriented_observables = .true.,{ip}
/
&orient
  ngrdproj = {ngrdproj[0]}, {ngrdproj[1]},
  no_ion_states_orient = {n},
  select_ion_states_orient = {ilist(range(1, n + 1))},
  no_neutral_states_orient = 1,
  select_neutral_states_orient = 1,
  calc_mol_frame_observables = .true.,
  write_dipoles = .true.,
/
"""


def read_continuum_basis(path):
    """Read a UKRmol-scripts `swmol3.continuum.q*.r*.L*` file -> {l: [exponents]}."""
    txt = pathlib.Path(path).read_text()
    jco = [int(x) for x in re.search(r'jco\s*=\s*([\d,\s]+)', txt).group(1).replace(',', ' ').split()]
    if re.search(r'^\s*!.*BTO', txt, re.M):
        raise ValueError(f'{path} is optimised for a mixed GTO/BTO continuum, not for a pure GTO continuum')
    pairs = []
    if '\n/' not in txt:
        raise ValueError(f'{path}: no namelist terminator "/" found')
    for line in txt.split('\n/', 1)[1].splitlines():   # records: "n 1" then "exponent coefficient"
        tok = line.split()
        if len(tok) == 2:
            pairs.append(float(tok[0]))
    ex = pairs[1::2]
    if sum(jco) != len(ex):
        # inconsistent file (e.g. swmol3.continuum.q0.r13.L6 declares 55 exponents but contains 54): each l block is a
        # strictly decreasing run of exponents, so split on increases when the number of runs matches len(jco)
        runs = [[ex[0]]]
        for a, b in zip(ex, ex[1:]):
            (runs[-1].append(b) if b < a else runs.append([b]))
        if len(runs) != len(jco):
            raise ValueError(f'{path}: jco={jco} declares {sum(jco)} exponents, file has {len(ex)}; cannot recover')
        import warnings
        warnings.warn(f'{path}: jco={jco} inconsistent with the file; using block lengths {[len(r) for r in runs]}')
        return {l: r for l, r in enumerate(runs)}
    out, i = {}, 0
    for l, n in enumerate(jco):
        out[l] = ex[i:i + n]; i += n
    return out


def parse_integrals_orbitals(log):
    """Parse '3.1 Orbitals for symmetry  i, for target, PCO, continuum  nt npco nc' lines -> (nob0, nob)."""
    rows = re.findall(r'Orbitals for symmetry\s+(\d+), for target, PCO, continuum\s+(\d+)\s+(\d+)\s+(\d+)',
                      pathlib.Path(log).read_text())
    rows = sorted((int(a), int(b), int(c), int(d)) for a, b, c, d in rows)
    return [r[1] for r in rows], [r[1] + r[2] + r[3] for r in rows]


def fix_pyscf_molden(src, dst, irreps):
    """Make a PySCF Molden file GBTOlib-readable: upper-case spherical flags, Molpro-style 'Sym= n.k' labels."""
    count = {ir: 0 for ir in irreps}
    out = []
    for line in pathlib.Path(src).read_text().splitlines():
        s = line.strip()
        if s.lower() in ('[5d]', '[5d7f]', '[5d10f]', '[7f]', '[9g]'):
            line = s.upper()
        m = re.match(r'\s*Sym=\s*(\S+)', line)
        if m:
            ir = m.group(1)
            count[ir] += 1
            line = f' Sym= {count[ir]}.{irreps.index(ir) + 1}'
        out.append(line)
    pathlib.Path(dst).write_text('\n'.join(out) + '\n')
    return count
