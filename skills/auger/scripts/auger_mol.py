#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""auger_mol.py - normal (non-resonant) Auger spectra of molecules after 1s ionization, OpenMolcas + AugerOca.

Theory in two lines: KE_i = E(core hole, N-1) - E(final state i, N-2) at the (X)MS-RASPT2 level, with a relaxed core
hole localized on one atom; partial widths from AugerOca's one-centre approximation (OCA; Tenorio et al., JCTC 18,
4387 (2022)) on RASSI two-electron Auger densities (TDYS + DYSON).

Chain (one molecule spec, JSON; example in ../references/examples/n2_kll.json):
  orbitals  SCF + localisation of the core 1s orbitals                                  -> <name>_orb.input
  prepare   1s localized on the decaying atom -> partitioned orbital file (other 1s inactive | decaying 1s = RAS1 |
            valence RAS2, virtuals chosen by computed parity and l, never by energy), and the state input:
            neutral GS, core hole (HEXS, state-specific), dication manifolds per irrep and spin (SA-RASSCF),
            (X)MS-RASPT2 per JobIph (FROZen 0), one RASSI per final spin (EJOB, TDYS, DYSON), AugerOca per spin
            (augeroca_step.sh)                                                         -> <name>_states.input
  collect   KE, OCA widths, state characters (hole vector from the RASSCF active densities mixed with the squared
            MS eigenvectors; orbital labels from inversion parity and dominant l), Gamma_total and the core-hole
            lifetime check                                                              -> results[_<oca>].json, lines.csv
Usage:
  auger_mol.py orbitals SPEC OUTDIR [--set key=value ...]
  auger_mol.py prepare  SPEC ORBDIR OUTDIR [--set ...]
  auger_mol.py collect  SPEC STATEDIR [--oca NAME] [--set ...]   (NAME: widths from STATEDIR/oca_NAME, augeroca_rerun.sh)
  auger_mol.py selftest
Run each input with openmolcas/scripts/run_molcas.sh, with a Python that has numpy + h5py (AugerOca) and pyparsing
(pymolcas) first on PATH.
Spec keys: name, geometry_angstrom [[label,x,y,z]...], symmetry, basis, charge_neutral, n_electrons, core_atom,
core_label ("N1 1s"), core_irrep, n_core_per_irrep, ras2_per_irrep, ras2_virtual_select {irrep: [{parity,l}...]},
dication_spins [1,3], roots_per_irrep, pt2 {mode MS|XMS, ipea, imag, maxiter}, localisation, optional linear (z axis),
inversion_map {label: partner}, tau_min_fs.
Tested 2026-12-11: selftest (parity of g/u test orbitals, --set, MS and XMS eigenvector parsing, virtual selection by
character, labels, generated input keywords). Regression: the generalized driver reproduces the KEs, widths and
characters of the project tool it was built from on its N2 run (OpenMolcas v26.06), published case Example F.
Provenance: generalized from a project driver (Dec 2026).
"""
import argparse
import copy
import csv
import glob
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(HERE, *[".."] * 3, "lib"))
from auqlib import molcas_orb  # noqa: E402

AU2EV = 27.211386245988
HBAR_EV_FS = 0.6582119569


# ----------------------------------------------------------------------------- spec and input text
def load_spec(path_or_dict, sets=()):
    spec = copy.deepcopy(path_or_dict) if isinstance(path_or_dict, dict) else json.load(open(path_or_dict))
    for s in sets or ():
        key, val = s.split('=', 1)
        try:
            val = json.loads(val)
        except ValueError:
            pass
        d = spec
        parts = key.split('.')
        for p in parts[:-1]:
            d = d.setdefault(p, {})
        d[parts[-1]] = val
    return spec


def gateway(spec):
    lines = ['&GATEWAY', f" Title = {spec['name']}", f" Symmetry = {spec['symmetry']}"]
    for lab, x, y, z in spec['geometry_angstrom']:
        el = re.match(r'[A-Za-z]+', lab).group(0)
        lines += [' Basis set', f" {el}.{spec['basis']}", f' {lab} {x:.6f} {y:.6f} {z:.6f} / Angstrom',
                  ' End of basis set']
    return '\n'.join(lines + ['&SEWARD']) + '\n'


def cmd_orbitals(spec, outdir):
    os.makedirs(outdir, exist_ok=True)
    nloc = ' '.join(str(n) for n in spec['n_core_per_irrep'])
    txt = (gateway(spec) + f"&SCF\n Charge = {spec['charge_neutral']}\n"
           f"&LOCALISATION\n NORBitals = {nloc}\n {spec.get('localisation', 'Pipek')}\n"
           ">> COPY $Project.LocOrb $CurrDir/$Project.LocOrb\n")
    path = os.path.join(outdir, f"{spec['name']}_orb.input")
    open(path, 'w').write(txt)
    print(path)
    return path


# ----------------------------------------------------------------------------- orbital analysis
def h5_basis(h5path):
    import h5py
    with h5py.File(h5path, 'r') as h:
        ids = h['BASIS_FUNCTION_IDS'][()]                  # (nbas_tot, 4): centre, shell, l, m per symmetry block
        labels = [x.decode().strip() for x in h['CENTER_LABELS'][()]]
        nbas = list(h.attrs['NBAS'])
        ov = h['AO_OVERLAP_MATRIX'][()]
        irl = [x.decode().strip() for x in h.attrs['IRREP_LABELS']] if 'IRREP_LABELS' in h.attrs else None
    blocks, S, off, o2 = [], [], 0, 0
    for nb in nbas:
        blocks.append(ids[off:off + nb])
        S.append(ov[o2:o2 + nb * nb].reshape(nb, nb))
        off += nb
        o2 += nb * nb
    return dict(ids=blocks, labels=labels, nbas=nbas, S=S, irreps=irl)


def inversion_map(spec, labels):
    """centre index (1-based) -> partner index under inversion, or None if the molecule has no inversion centre."""
    m = spec.get('inversion_map')
    if m is None and len(labels) == 2 and re.match(r'[A-Za-z]+', labels[0]).group(0) == \
            re.match(r'[A-Za-z]+', labels[1]).group(0):
        m = {labels[0]: labels[1], labels[1]: labels[0]}
    if not m:
        return None
    return {labels.index(a) + 1: labels.index(b) + 1 for a, b in m.items()}


def orbital_character(c, ids, S, labels, inv=None):
    """Mulliken weight per centre, l composition and inversion parity <phi|i|phi> (inv: centre -> partner)."""
    Sc = S @ c
    gross = c * Sc
    w_centre = {labels[k - 1]: float(gross[ids[:, 0] == k].sum()) for k in sorted(set(ids[:, 0]))}
    w_l = {int(l): float(gross[ids[:, 2] == l].sum()) for l in sorted(set(ids[:, 2]))}
    par = None
    if inv:
        key = {(int(r[0]), int(r[1]), int(r[2]), int(r[3])): i for i, r in enumerate(ids)}
        P = np.zeros((len(c), len(c)))
        for i, r in enumerate(ids):
            j = key.get((inv.get(int(r[0]), -1), int(r[1]), int(r[2]), int(r[3])))
            if j is not None:
                P[j, i] = (-1) ** int(r[2])               # real solid harmonics of degree l: parity (-1)^l
        par = float(c @ S @ (P @ c) / (c @ Sc))
    return dict(w_centre=w_centre, w_l=w_l, parity=par)


def select_virtuals(chars, virt, selectors):
    """lowest-index virtuals matching each selector {parity: +-1, l: L} (character, never energy alone)."""
    chosen = []
    for q in selectors:
        for i in virt:
            ch = chars[i]
            ldom = max(ch['w_l'], key=ch['w_l'].get)
            okp = q.get('parity') is None or (ch['parity'] is not None and np.sign(ch['parity']) == q['parity'])
            if i not in chosen and okp and ldom == q.get('l', ldom):
                chosen.append(i)
                break
        else:
            raise ValueError(f'no virtual matches {q}')
    return chosen


def cmd_prepare(spec, orbdir, outdir):
    os.makedirs(outdir, exist_ok=True)
    name = spec['name']
    orb = molcas_orb.read_inporb(os.path.join(orbdir, f'{name}_orb.LocOrb'))
    bas = h5_basis(os.path.join(orbdir, f'{name}_orb.scf.h5'))
    labels = bas['labels']
    inv = inversion_map(spec, labels)
    ci = spec['core_irrep'] - 1
    ncore, ras2 = spec['n_core_per_irrep'], spec['ras2_per_irrep']
    report = dict(core_atom=spec['core_atom'], irreps=[])
    new = dict(mos=[], occ=[], one=[], index=[])
    for s in range(orb['nsym']):
        C, occ = np.array(orb['mos'][s]), np.array(orb['occ'][s])
        one = np.array(orb['one'][s]) if orb.get('one') else np.zeros(len(occ))
        nb = C.shape[0]
        chars = [orbital_character(C[i], bas['ids'][s], bas['S'][s], labels, inv) for i in range(nb)]
        order, nin, nr1 = list(range(nb)), 0, 0
        if ncore[s]:
            cores = list(range(ncore[s]))
            if s == ci:
                w = [chars[i]['w_centre'].get(spec['core_atom'], 0.0) for i in cores]
                if max(w) < 0.95:
                    sys.exit(f'core orbital not localized on {spec["core_atom"]}: weights {w}')
                hole = cores[int(np.argmax(w))]
                inact = [i for i in cores if i != hole]
                order = inact + [hole] + [i for i in range(nb) if i not in cores]
                nin, nr1 = len(inact), 1
            else:
                nin = ncore[s]
        nocc = int((occ > 1.5).sum())
        nvirt = ras2[s] - (nocc - ncore[s])
        if nvirt < 0:
            sys.exit(f'irrep {s + 1}: RAS2 {ras2[s]} smaller than the occupied valence count {nocc - ncore[s]}')
        sel = spec.get('ras2_virtual_select', {}).get(str(s + 1), [])
        if nvirt and len(sel) != nvirt:
            sys.exit(f'irrep {s + 1}: {nvirt} RAS2 virtuals need {nvirt} selectors in ras2_virtual_select')
        virt = [i for i in order if occ[i] < 0.5]
        if sel:
            chosen = select_virtuals(chars, virt, sel)
            order = [i for i in order if occ[i] >= 0.5] + chosen + [i for i in virt if i not in chosen]
        types = 'i' * nin + '1' * nr1 + '2' * ras2[s] + 's' * (nb - nin - nr1 - ras2[s])
        for k_, v in (('mos', C[order]), ('occ', occ[order]), ('one', one[order])):
            new[k_].append(v.tolist())
        new['index'].append(types)
        rows = []
        for k, i in enumerate(order[:nin + nr1 + ras2[s] + 2]):
            ch = chars[i]
            rows.append(dict(pos=k + 1, scf_index=i + 1, type=types[k], occ=float(occ[i]), eps=float(one[i]),
                             w_core_atom=round(ch['w_centre'].get(spec['core_atom'], 0.0), 4),
                             w_l={str(l): round(v, 3) for l, v in ch['w_l'].items()},
                             parity=None if ch['parity'] is None else round(ch['parity'], 3)))
        report['irreps'].append(dict(irrep=s + 1, label=(bas['irreps'] or [''] * 8)[s], nbas=nb, nocc=nocc,
                                     inactive=nin, ras1=nr1, ras2=ras2[s], ras2_virtual=nvirt, orbitals=rows))
    out = copy.deepcopy(orb)
    out.update(new)
    part = os.path.abspath(os.path.join(outdir, f'{name}.PartOrb'))
    molcas_orb.write_inporb(part, out, title=f'{name}: partitioned (inactive | RAS1 = {spec["core_label"]} | RAS2)')
    json.dump(report, open(os.path.join(outdir, 'orbital_partition.json'), 'w'), indent=1)
    write_states_input(spec, outdir, part, report)
    return report


def write_states_input(spec, outdir, part, report):
    name = spec['name']
    nsym = len(report['irreps'])
    inact = [r['inactive'] for r in report['irreps']]
    ras1 = [r['ras1'] for r in report['irreps']]
    ras2 = [r['ras2'] for r in report['irreps']]
    j = lambda v: ' '.join(str(x) for x in v)                  # noqa: E731
    zeros = j([0] * nsym)
    nact = spec['n_electrons'] - 2 * sum(inact)
    # SUPSym: every core orbital (inactive and RAS1) in its own group, indices of the file read (PartOrb)
    sup = [(f' {n}' + ''.join(f'\n 1 {k + 1}' for k in range(n))) if n else ' 0'
           for n in (inact[s] + ras1[s] for s in range(nsym))]
    supsym = ' SUPSym\n' + '\n'.join(sup)
    pt = spec['pt2']

    def rasscf(sym, spin, nel, nroots, tag, hexs=False):
        t = ['&RASSCF', f' FileOrb = {part}', f' Symmetry = {sym}', f' Spin = {spin}', f' nActEl = {nel} 1 0',
             f' Inactive = {j(inact)}', f' Ras1 = {j(ras1)}', f' Ras2 = {j(ras2)}', f' Ras3 = {zeros}', supsym]
        if hexs:
            t += [' HEXS', ' 1', ' 1', ' LevShft = 0.8']
        t += [f' CIRoot = {nroots} {nroots} 1', ' Iter = 200 100', f'>> COPY $Project.JobIph $Project.JobIph_{tag}',
              f'>> COPY $Project.rasscf.h5 $CurrDir/{name}_{tag}.rasscf.h5']
        return '\n'.join(t) + '\n'

    def caspt2(tag, nroots):
        kw = 'XMULtistate' if pt.get('mode', 'MS').upper() == 'XMS' and nroots > 1 else 'MULTistate'
        return (f'>> COPY $Project.JobIph_{tag} JOBIPH\n&CASPT2\n {kw} = {"1 1" if nroots == 1 else "all"}\n'
                f' IPEA = {pt["ipea"]}\n IMAG = {pt["imag"]}\n MAXITER = {pt.get("maxiter", 160)}\n'
                f' FROZen = {zeros}\n>> COPY $Project.JobMix $Project.JobMix_{tag}\n')

    R = spec['roots_per_irrep']
    txt = [gateway(spec), rasscf(1, 1, nact, 1, 'GS'), rasscf(spec['core_irrep'], 2, nact - 1, 1, 'CORE', True)]
    dtags = [(sp, sy, f'D{sp}_{sy}') for sp in spec['dication_spins'] for sy in range(1, nsym + 1)]
    txt += [rasscf(sy, sp, nact - 2, R, t) for sp, sy, t in dtags]
    txt += [caspt2('GS', 1), caspt2('CORE', 1)] + [caspt2(t, R) for sp, sy, t in dtags]
    for spin in spec['dication_spins']:
        sname, flag = {1: ('singlet', '--s'), 3: ('triplet', '--t')}[spin]
        jobs = ['CORE'] + [t for sp, sy, t in dtags if sp == spin]
        cp = '\n'.join(f'>> COPY $Project.JobMix_{t} JOB{k + 1:03d}' for k, t in enumerate(jobs))
        txt.append(f'{cp}\n&RASSI\n Nrof JobIphs = {len(jobs)} all\n EJob\n TDYS\n 1\n {spec["core_label"]}\n Dyson\n'
                   f'>> COPY $Project.rassi.h5 $CurrDir/{name}_{sname}.rassi.h5\n'
                   f'>> SHELL bash {HERE}/augeroca_step.sh {sname} {flag} $CurrDir\n')
    path = os.path.join(outdir, f'{name}_states.input')
    open(path, 'w').write('\n'.join(txt))
    meta = dict(jobs={sp: ['CORE'] + [t for s2, sy, t in dtags if s2 == sp] for sp in spec['dication_spins']},
                roots=R, spec=spec, partorb=part)
    json.dump(meta, open(os.path.join(outdir, 'states_meta.json'), 'w'), indent=1)
    print(path)
    return path


# ----------------------------------------------------------------------------- collect
def parse_pt2(text):
    """Per CASPT2 module in order: energies and the MS eigenvector matrix U (rows = RASSCF roots, cols = PT2 states)."""
    runs = []
    for blk in text.split('--- Start Module: caspt2')[1:]:
        blk = blk.split('--- Stop Module: caspt2')[0]
        e = [float(x) for x in re.findall(r'::\s+CASPT2 Root\s+\d+\s+Total energy:\s+(-?\d+\.\d+)', blk)]
        ms = [float(x) for x in re.findall(r'::\s+X?MS-CASPT2 Root\s+\d+\s+Total energy:\s+(-?\d+\.\d+)', blk)]
        U = None
        if ms:
            # XMS prints the eigenvectors twice: in the rotated model-state basis ("Eigenvectors:") and then
            # "In terms of the input states:"; the SA-root (input-state) basis is the one the characters need
            n, nums = len(ms), []
            k0 = blk.find('In terms of the input states:')
            k0 = k0 if k0 >= 0 else blk.find('Eigenvectors:')
            for line in blk[k0:].splitlines()[1:]:
                if not line.strip():
                    continue
                vals = re.findall(r'-?\d+\.\d+', line)
                if not vals or len(vals) > 5 or re.search(r'[A-Za-z]', line):
                    break
                nums.append([float(v) for v in vals])
            cols = [np.array(nums[b:b + n]) for b in range(0, len(nums), n)]   # blocks of n rows, <= 5 columns
            if cols and all(c.shape[0] == n for c in cols):
                U = np.hstack(cols)
                U = U if U.shape == (n, n) else None
            e = ms
        runs.append(dict(energies=e, U=U))
    return runs


def orbital_label(ch, irrep_label, linear, kind):
    """generic label: linear molecules sigma/pi/delta + g/u + dominant l; otherwise irrep + running index."""
    p = ch['parity']
    gu = '' if p is None else ('g' if p > 0 else 'u')
    if linear:
        lam = {'a1': 's', 'b1': 'p', 'b2': 'p', 'a2': 'd'}.get(irrep_label, irrep_label)
        if lam == 's':
            ldom = 's' if ch['w_l'].get(0, 0) > ch['w_l'].get(1, 0) else 'p'
            return f's{gu}_{ldom}'
        return f'{lam}{gu}'
    return f'{irrep_label}{kind}{gu}'


def dication_characters(h5path, spec):
    """labels of the active orbitals and the per-root occupations (RASSCF active densities)."""
    import h5py
    with h5py.File(h5path, 'r') as h:
        D = h['DENSITY_MATRIX'][()]
        nbas = list(h.attrs['NBAS'])
        types = [t.decode() for t in h['MO_TYPEINDICES'][()]]
        C = h['MO_VECTORS'][()]
    bas = h5_basis(h5path)
    inv = inversion_map(spec, bas['labels'])
    act, off_t, off_c = [], 0, 0
    for s, nb in enumerate(nbas):
        Cs = C[off_c:off_c + nb * nb].reshape(nb, nb)
        k = 0
        for i in range(nb):
            t = types[off_t + i]
            if t in '123':
                ch = orbital_character(Cs[i], bas['ids'][s], bas['S'][s], bas['labels'], inv)
                k += 1
                lab = 'core' if t == '1' else orbital_label(ch, (bas['irreps'] or spec['irreps'])[s],
                                                             spec.get('linear', False), k)
                act.append(dict(label=lab, irrep=s + 1, parity=ch['parity'], w_l=ch['w_l']))
        off_t += nb
        off_c += nb * nb
    occ = np.array([np.diag(D[r]) for r in range(D.shape[0])])
    return act, occ


def hole_vector(act, occ_all, n):
    """holes per label: reference 2 for orbitals with SA-average occupation > 1 (occupied), else 0 (particles < 0)."""
    avg = occ_all.mean(axis=0)
    out = {}
    for a, v, m in zip(act, n, avg):
        out[a['label']] = out.get(a['label'], 0.0) + (2.0 if m > 1.0 else 0.0) - float(v)
    return {k: round(v, 3) for k, v in out.items()}


def cmd_collect(spec, sdir, oca=''):
    name = spec['name']
    meta = json.load(open(os.path.join(sdir, 'states_meta.json')))
    pt2 = parse_pt2(open(os.path.join(sdir, f'{name}_states.log'), errors='replace').read())
    spins = spec['dication_spins']
    tags = ['GS', 'CORE'] + [t for sp in spins for t in meta['jobs'][str(sp)][1:]]
    if len(pt2) != len(tags):
        sys.exit(f'{len(pt2)} CASPT2 runs in the log, expected {len(tags)}')
    E = dict(zip(tags, pt2))
    e_gs, e_core = E['GS']['energies'][0], E['CORE']['energies'][0]
    lines = []
    for sp in spins:
        sname = {1: 'singlet', 3: 'triplet'}[sp]
        jobs = meta['jobs'][str(sp)]
        index, k = {}, 2                      # RASSI numbering: JOB001 = core (state 1), then R roots per JOB
        for t in jobs[1:]:
            for r in range(meta['roots']):
                index[k] = (t, r + 1)
                k += 1
        widths = {}
        pat = os.path.join(sdir, f'oca_{oca}' if oca else '', f'auger_{sname}', 'auger_outputs', 'Auger_OCA.r2TM_*.out')
        for f in glob.glob(pat):
            m = re.search(r'r2TM_\w+?_(\d+)_(\d+)\.out$', f)
            a, b = int(m.group(1)), int(m.group(2))
            sm = re.search(r'Spectrum: BE\(eV\) and Intensity from OCA:\s+(\S+)\s+(\S+)', open(f).read())
            widths[a if b == 1 else b] = (float(sm.group(1)), float(sm.group(2)))
        chars = {t: dication_characters(os.path.join(sdir, f'{name}_{t}.rasscf.h5'), spec) for t in jobs[1:]}
        for st, (t, r) in sorted(index.items()):
            e = E[t]['energies'][r - 1]
            ke_oca, gam = widths.get(st, (np.nan, np.nan))
            act, occ = chars[t]
            U = E[t]['U']
            wts = (U[:, r - 1] ** 2) if U is not None else np.eye(occ.shape[0])[r - 1]
            irrep = int(t.split('_')[1])
            lines.append(dict(spin=sp, mult=sname, irrep=irrep, irrep_label=spec['irreps'][irrep - 1], root=r,
                              rassi_state=st, E_pt2=e, KE_eV=(e_core - e) * AU2EV, KE_augeroca_eV=ke_oca,
                              gamma_au=gam, gamma_meV=gam * AU2EV * 1e3 if gam == gam else np.nan,
                              dominant_root_weight=float(wts.max()), holes=hole_vector(act, occ, wts @ occ)))
    g_tot = float(np.nansum([ln['gamma_au'] for ln in lines])) * AU2EV
    tau = HBAR_EV_FS / g_tot if g_tot > 0 else np.inf
    res = dict(name=name, oca_table=oca or 'in-run', E_gs=e_gs, E_core=e_core, IE_1s_eV=(e_core - e_gs) * AU2EV,
               n_lines=len(lines), gamma_total_eV=g_tot, core_hole_lifetime_fs=tau,
               lifetime_check='OK' if tau >= spec.get('tau_min_fs', 1.0) else
               'SUSPECT: lifetime below tau_min_fs, check the OCA table (oca_table_check.py)', spec=spec)
    tag = f'_{oca}' if oca else ''
    json.dump(dict(summary=res, lines=lines), open(os.path.join(sdir, f'results{tag}.json'), 'w'), indent=1,
              default=float)
    with open(os.path.join(sdir, f'lines{tag}.csv'), 'w', newline='') as fh:
        keys = ['mult', 'irrep_label', 'root', 'rassi_state', 'KE_eV', 'KE_augeroca_eV', 'gamma_meV',
                'dominant_root_weight', 'holes']
        w = csv.writer(fh)
        w.writerow(keys)
        for ln in sorted(lines, key=lambda x: -x['KE_eV']):
            w.writerow([json.dumps(ln[k]) if k == 'holes' else ln[k] for k in keys])
    print(json.dumps({k: v for k, v in res.items() if k != 'spec'}, indent=1, default=float))
    return res


# ----------------------------------------------------------------------------- selftest
def selftest():
    ok = True

    def check(name, cond):
        nonlocal ok
        ok &= bool(cond)
        print(f'{"OK  " if cond else "FAIL"} {name}')
    ids = np.array([[1, 1, 0, 0], [2, 1, 0, 0], [1, 2, 1, 0], [2, 2, 1, 0]])
    S, inv = np.eye(4), {1: 2, 2: 1}
    oc = lambda c: orbital_character(np.array(c, float) / np.sqrt(2), ids, S, ['N1', 'N2'], inv)  # noqa: E731
    check('parity s+s = +1 (g)', abs(oc([1, 1, 0, 0])['parity'] - 1) < 1e-12)
    check('parity s-s = -1 (u)', abs(oc([1, -1, 0, 0])['parity'] + 1) < 1e-12)
    check('parity pz1-pz2 = +1 (sigma_g p)', abs(oc([0, 0, 1, -1])['parity'] - 1) < 1e-12)
    check('inversion map auto for a homonuclear diatomic', inversion_map({}, ['N1', 'N2']) == {1: 2, 2: 1})
    check('no inversion map for CO', inversion_map({}, ['C1', 'O1']) is None)
    sp = load_spec({'pt2': {'ipea': 0.0}, 'basis': 'X'}, ['pt2.ipea=0.25', 'basis=ANO-RCC-VTZP'])
    check('--set overrides', sp['pt2']['ipea'] == 0.25 and sp['basis'] == 'ANO-RCC-VTZP')
    # MS eigenvectors: 7 states in two column blocks (5 + 2)
    U0 = np.linalg.qr(np.random.default_rng(1).normal(size=(7, 7)))[0]
    blk = '\n'.join(' '.join(f'{v:14.8f}' for v in U0[r, :5]) for r in range(7)) + '\n\n' + \
          '\n'.join(' '.join(f'{v:14.8f}' for v in U0[r, 5:]) for r in range(7))
    fake = ('--- Start Module: caspt2\n' + ''.join(f'::    MS-CASPT2 Root  {i + 1}     Total energy:   -{100 + i}.0\n'
                                                  for i in range(7)) + '\n       Eigenvectors:\n' + blk +
            '\n  Something else\n--- Stop Module: caspt2\n')
    r = parse_pt2(fake)
    check('MS eigenvectors parsed (5 + 2 column blocks)', r[0]['U'] is not None and np.allclose(r[0]['U'], U0, atol=1e-7))
    U1 = np.linalg.qr(np.random.default_rng(2).normal(size=(7, 7)))[0]
    blk1 = '\n'.join(' '.join(f'{v:14.8f}' for v in U1[r_, :5]) for r_ in range(7)) + '\n\n' + \
        '\n'.join(' '.join(f'{v:14.8f}' for v in U1[r_, 5:]) for r_ in range(7))
    fake_x = fake.replace('MS-CASPT2', 'XMS-CASPT2').replace('\n  Something else', '\n\n       In terms of the input states:\n'
                                                              + blk1 + '\n  Something else')
    r = parse_pt2(fake_x)
    check('XMS: eigenvectors taken "in terms of the input states"', r[0]['U'] is not None and np.allclose(r[0]['U'], U1, atol=1e-7))
    # virtual selection by character: the energy-lowest virtual is a diffuse s-type g, the selector wants u, p
    chars = [dict(parity=1.0, w_l={0: 1.0, 1: 0.0}), dict(parity=-1.0, w_l={0: -3.2, 1: 4.6}),
             dict(parity=1.0, w_l={0: 0.0, 1: 1.0})]
    check('virtual chosen by parity and l, not energy', select_virtuals(chars, [0, 1, 2], [{'parity': -1, 'l': 1}]) == [1])
    check('linear label 3sigma_g', orbital_label(dict(parity=1.0, w_l={0: 0.3, 1: 0.7}), 'a1', True, 1) == 'sg_p')
    check('linear label pi_u', orbital_label(dict(parity=-1.0, w_l={1: 1.0}), 'b2', True, 1) == 'pu')
    check('hole vector (reference from SA occupations)',
          hole_vector([{'label': 'a'}, {'label': 'b'}], np.array([[2.0, 0.0], [1.0, 1.0]]), np.array([1.0, 1.0]))
          == {'a': 1.0, 'b': -1.0})
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        spec = dict(name='t', geometry_angstrom=[['N1', 0, 0, 0.55], ['N2', 0, 0, -0.55]], symmetry='xy y',
                    basis='B', n_electrons=14, core_irrep=1, core_label='N1 1s', dication_spins=[1, 3],
                    roots_per_irrep=5, pt2={'mode': 'MS', 'ipea': 0.0, 'imag': 0.25})
        rep = dict(irreps=[dict(inactive=1, ras1=1, ras2=4), dict(inactive=0, ras1=0, ras2=2),
                           dict(inactive=0, ras1=0, ras2=0), dict(inactive=0, ras1=0, ras2=2)])
        txt = open(write_states_input(spec, td, '/x/t.PartOrb', rep)).read()
        for kw in ('HEXS', 'SUPSym\n 2\n 1 1\n 1 2', 'nActEl = 12 1 0', 'nActEl = 11 1 0', 'nActEl = 10 1 0',
                   'FROZen = 0 0 0 0', 'TDYS\n 1\n N1 1s', 'EJob', 'Dyson', 'augeroca_step.sh singlet --s',
                   'augeroca_step.sh triplet --t'):
            check(f'state input has {kw.splitlines()[0]!r}', kw in txt)
        check('10 RASSCF and 10 CASPT2 blocks', txt.count('&RASSCF') == 10 and txt.count('&CASPT2') == 10)
    print('SELFTEST', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['orbitals', 'prepare', 'collect', 'selftest'])
    ap.add_argument('args', nargs='*')
    ap.add_argument('--set', action='append', default=[])
    ap.add_argument('--oca', default='', help='collect: widths from STATEDIR/oca_NAME (augeroca_rerun.sh)')
    a = ap.parse_args()
    if a.cmd == 'selftest':
        return selftest()
    spec = load_spec(a.args[0], a.set)
    if a.cmd == 'orbitals':
        cmd_orbitals(spec, a.args[1])
    elif a.cmd == 'prepare':
        cmd_prepare(spec, a.args[1], a.args[2])
    else:
        cmd_collect(spec, a.args[1], a.oca)
    return 0


if __name__ == '__main__':
    sys.exit(main())
