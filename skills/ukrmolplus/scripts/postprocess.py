#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Collect a finished UKRmol+ run into a results directory: dipoles.h5, dipoles_kspace.h5, phases.csv, validation,
manifest and a copy of the native inputs/outputs.

Steps: read the RSOLVE pw-dipole files of the dipole irreps (ukrphase.export.build) -> optional velocity-gauge
rescaling (model.json gauge = 'velocity': D_V / omega) -> Dyson sign convention (each channel's Dyson orbital made
+sqrt(2) x its hole orbital; needs CDENPROP Dyson orbitals + an orbital_values evaluator, otherwise the UKRmol+
signs are kept and this is stated in the metadata) -> dipoles.h5 + k-space file + phase table -> gate B against
DIPELM (validate_against_dipelm.validate) -> manifest with sha256 of every output -> for several equivalent holes,
localized per-atom amplitudes (ukrphase.localize, needs PySCF).

Usage
  python postprocess.py RUN_DIR [--out DIR] [--e-ref 10.0] [--floor 1e-6] [--charge 1] [--element C]
                        [--c2-perm perm.json] [--orbital-values EXE] [--no-dyson] [--no-localize]
  python postprocess.py selftest
--out defaults to RUN_DIR/results. --element: the element of the equivalent core holes (needed for localization).
--c2-perm: JSON with {"perm": [...]} (atom permutation of the C2 operation, e.g. from ukrphase.geometry.orient_c2) to
check the C2 partner relation of the localized amplitudes.
Tested 2026-11-23: selftest (synthetic run: outputs written, gate B PASS, manifest hashes, Dyson step skipped and
recorded) PASS; on a CH4 C 1s run gate B PASS (sigma 4.2e-5, MF 1.6e-14).
Provenance: generalized from a photoionization-dipole project post-processing script (figure galleries and project
result tree removed; paths from arguments).
"""
import argparse, hashlib, json, pathlib, shutil, sys, tempfile, time
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ukrphase import HARTREE_EV                                                                # noqa: E402
from ukrphase.export import (build, write_h5, long_table, write_table_csv, kspace_dipoles,        # noqa: E402
                             write_kspace_h5, kspace_energy_index)
from ukrphase.parsers import read_pw_dipoles                                                   # noqa: E402
from ukrphase.inputs import CoreHoleModel                                                      # noqa: E402
from validate_against_dipelm import validate                                                   # noqa: E402


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def apply_dyson_convention(run, ds, cfg, orbital_values=None):
    """Fix the global sign of every channel so that its Dyson orbital is +sqrt(2) x the hole orbital.

    Ion states in ds are in UKRmol energy order, holes in CONGEN order (idtarg maps CONGEN k -> energy rank).
    Returns the dyson_signs dict, or None (no Dyson orbitals / no evaluator: signs stay UKRmol+ conventions).
    """
    from ukrphase.localize import dyson_file, dyson_signs
    if dyson_file(run) is None:
        print('  ! no Dyson orbitals found: global channel signs are UKRmol+ conventions (arbitrary)')
        return None
    try:
        dy = dyson_signs(run, orbital_values)
    except RuntimeError as e:
        print(f'  ! Dyson convention not applied: {e}')
        return None
    order = [i - 1 for i in cfg.get('idtarg') or [1]]
    for k, j in enumerate(order):
        ds['D'][:, j] *= dy['d'][k]; ds['B'][:, j] *= dy['d'][k]
    print('  Dyson sign convention applied: d =', dy['d'].tolist())
    return dy


def localized_outputs(run, res, ds, meta, a, dyson=None):
    """res/localized/: per-atom core-hole amplitudes (Marante et al., PRA 102, 012815 (2020)) + validation."""
    from ukrphase.localize import localization, localized_amplitudes, localized_dataset, c2_partner_check
    if not a.element:
        print('  ! several holes but no --element: localized amplitudes skipped'); return
    loc = localization(run, a.element)
    if dyson is not None:
        # channels already carry d_k: relative signs become s_k d_k d_1 (= 1 if DENPROP and Dyson signs agree)
        d = np.asarray(dyson['d'])
        loc['report']['dyson_signs'] = d.tolist()
        loc['report']['dyson_consistent_with_denprop_signs'] = bool(np.all(d * d[0] == loc['s']))
        loc['s'] = loc['s'] * d * d[0]
    L = localized_amplitudes(ds, loc)
    dl = localized_dataset(ds, L)
    out = res / 'localized'; out.mkdir(exist_ok=True)
    m2 = dict(meta, localized=dict(atoms_geometry_index=loc['atoms'], U=loc['U'].tolist(), channel_signs=loc['s'].tolist(),
              note='ion_state index = localized hole on atom atoms_geometry_index[i]; energies = common kinetic '
                   'energy grid (escat = E_kin); amplitudes combined at equal kinetic energy'))
    write_h5(out / 'dipoles.h5', dl, m2)
    write_kspace_h5(out / 'dipoles_kspace.h5', dl, kspace_dipoles(dl, e_index=kspace_energy_index(dl)), m2)
    write_table_csv(out / 'phases.csv', long_table(dl, floor_rel=a.floor, e_ref_ev=a.e_ref))
    rep = dict(loc['report'])
    if a.c2_perm:
        perm = json.loads(pathlib.Path(a.c2_perm).read_text())['perm']
        pos = {at: k for k, at in enumerate(loc['atoms'])}
        pairs = sorted({tuple(sorted((pos[at], pos[perm[at]]))) for at in loc['atoms'] if perm[at] in pos})
        rep['c2_partner_relation_max_rel_dev'] = c2_partner_check(L['B'], ds['lm'], pairs)
        rep['c2_pairs_localized_index'] = pairs
    (out / 'validation.json').write_text(json.dumps(rep, indent=1))
    print('  localized-hole outputs in', out)


def postprocess(a):
    run = pathlib.Path(a.run_dir).resolve()
    cfg = json.loads((run / 'model.json').read_text())
    res = pathlib.Path(a.out).resolve() if a.out else run / 'results'
    res.mkdir(parents=True, exist_ok=True)
    m = CoreHoleModel(**{k: v for k, v in cfg.items() if k in CoreHoleModel.__dataclass_fields__})
    pw = [run / f'fort.{140 + S}' for S in m.dipole_irreps]
    sets = [s for f in pw for s in read_pw_dipoles(f)]
    ds = build(None, sets=sets, charge=a.charge, ip_ha=cfg.get('ip_used_ha', cfg.get('first_ip_ha')))
    gauge = cfg.get('gauge', 'length')
    if gauge == 'velocity':        # RSOLVE returned <Phi0|sum grad|Psi>: length-equivalent form D_V = that / omega
        omega = ds['ip_used_ha'] + ds['escat_ha']
        ds['D'] = ds['D'] / omega; ds['B'] = ds['B'] / omega
    dyson = None if a.no_dyson else apply_dyson_convention(run, ds, cfg, a.orbital_values)
    geom = cfg.get('geometry')
    gpath = (pathlib.Path(geom) if pathlib.Path(geom).is_absolute() else run / geom) if geom else None
    meta = dict(model=cfg.get('model'), target_basis=cfg.get('target_basis'), scf=cfg.get('scf'),
                continuum_basis=cfg.get('continuum_basis'), rmatrix_radius=cfg['rmatrix_radius'],
                irreps=cfg['irreps'], sym_op=cfg['sym_op'], holes=cfg['holes'], nob=cfg.get('nob'), nob0=cfg['nob0'],
                idtarg=cfg.get('idtarg'), target_energies_ha=cfg.get('target_energies_ha'), geometry=geom,
                geometry_sha256=sha(gpath) if gpath and gpath.exists() else None, gauge=gauge,
                initial_state=cfg.get('initial_state', 'lowest N+1 eigenstate of irrep 0 (UKRmol+ default)'),
                ion_charge=a.charge,
                phase_convention=('global sign of each final state fixed so that its Dyson orbital is +sqrt(2) x the '
                                  'hole orbital' if dyson else
                                  'UKRmol+ CI vector signs (one arbitrary global sign per final state)'),
                energy_reference='lowest included ion state (ion state 1)')
    write_h5(res / 'dipoles.h5', ds, meta)
    write_kspace_h5(res / 'dipoles_kspace.h5', ds, kspace_dipoles(ds, e_index=kspace_energy_index(ds)), meta)
    tab = long_table(ds, floor_rel=a.floor, e_ref_ev=a.e_ref)
    write_table_csv(res / 'phases.csv', tab)
    if gauge == 'length' and 'initial_state' not in cfg:
        val = validate(run, sets, ds['ip_used_ha'])
    else:
        val = {'note': 'DIPELM comparison not applicable (modified operator or initial state)'}
    val['valid_fraction'] = float(np.mean(tab['valid'])) if len(tab['valid']) else 0.0
    val['jump_flags'] = int(np.sum(tab['jump_flag']))
    val['dyson_convention'] = bool(dyson)
    (res / 'validation.json').write_text(json.dumps(val, indent=1))
    native = res / 'native'; native.mkdir(exist_ok=True)
    for pat in ('*.inp', '*.out', 'model.json', 'timings.txt', 'photo_*', 'log_file.0', m.molden):
        for f in run.glob(pat):
            if f.is_file() and f.stat().st_size < 200e6:
                shutil.copy2(f, native / f.name)
    man = dict(created=time.strftime('%F %T'), run_dir=str(run),
               outputs={f.name: sha(f) for f in sorted(res.iterdir()) if f.is_file()},
               pw_dipole_files={p.name: sha(p) for p in pw}, metadata=meta,
               energies_ev=dict(start=float(ds['escat_ha'][0] * HARTREE_EV), stop=float(ds['escat_ha'][-1] * HARTREE_EV),
                                n=int(ds['escat_ha'].size)))
    (res / 'run_manifest.json').write_text(json.dumps(man, indent=1))
    if len(cfg['holes']) > 1 and not a.no_localize:
        try:
            localized_outputs(run, res, ds, meta, a, dyson)
        except Exception as e:                       # localization is an add-on: report, do not lose the main outputs
            print(f'  ! localized-hole export failed: {e}')
    print(json.dumps(val, indent=1)); print('results in', res)
    return val


def selftest():
    from ukrphase.selftest import synthetic_sets
    from ukrphase.parsers import write_pw_dipoles, write_dipelm_mfdip
    from ukrphase.amplitudes import IonChannelSet
    fails = []

    def check(name, ok):
        print(f"  {'PASS' if ok else 'FAIL'}  {name}", flush=True)
        if not ok:
            fails.append(name)
    with tempfile.TemporaryDirectory() as t:
        run = pathlib.Path(t) / 'run'; run.mkdir()
        sets = synthetic_sets()
        for s in sets:
            write_pw_dipoles(run / f'fort.{140 + s.mgvn}', [s])
        ip = 11.0
        cols = [(sets[0].escat + ip) * HARTREE_EV] + [IonChannelSet(sets, i).sigma_mb(ip) for i in (1, 2)]
        np.savetxt(run / 'photo_xsec', np.array(cols).T, fmt='%20.5E')
        th = np.linspace(0, np.pi, 5); ph = np.linspace(0, 2 * np.pi, 8, endpoint=False)
        write_dipelm_mfdip(run / 'photo_MFDip_ion_state_1_neutral_state_1', 1, 1, cols[0] / HARTREE_EV, th, ph,
                           IonChannelSet(sets, 1).mf_amplitude(th, ph))
        cfg = dict(name='TEST', irreps=['A1', 'B1', 'B2', 'A2'], sym_op=['YZ', 'XZ'], nocc=[3, 1, 1, 0],
                   nob0=[4, 2, 2, 1], holes=[[0, 1], [0, 2]], nelect=10, molden='target.molden', rmatrix_radius=10.0,
                   continuum_exponents={'0': [1.0]}, ip_used_ha=ip, idtarg=[1, 2])
        (run / 'model.json').write_text(json.dumps(cfg))
        (run / 'dipelm.inp').write_text('&dipelminp\n/\n')
        a = argparse.Namespace(run_dir=str(run), out=None, e_ref=1.0, floor=1e-6, charge=1.0, element=None,
                               c2_perm=None, orbital_values=None, no_dyson=False, no_localize=True)
        val = postprocess(a)
        res = run / 'results'
        man = json.loads((res / 'run_manifest.json').read_text())
        check('outputs written (dipoles.h5, dipoles_kspace.h5, phases.csv, validation, native copy)',
              all((res / f).exists() for f in ('dipoles.h5', 'dipoles_kspace.h5', 'phases.csv', 'validation.json'))
              and (res / 'native' / 'dipelm.inp').exists())
        check('gate B PASS on the synthetic run', val.get('passed') is True)
        check('manifest hashes match the outputs', man['outputs']['dipoles.h5'] == sha(res / 'dipoles.h5'))
        check('no Dyson orbitals -> UKRmol+ sign convention recorded', val['dyson_convention'] is False and
              'arbitrary' in man['metadata']['phase_convention'])
    print('== postprocess selftest', 'FAILED: ' + ', '.join(fails) if fails else 'PASS')
    return 1 if fails else 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['selftest']:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('run_dir'); ap.add_argument('--out')
    ap.add_argument('--e-ref', type=float, default=10.0); ap.add_argument('--floor', type=float, default=1e-6)
    ap.add_argument('--charge', type=float, default=1.0); ap.add_argument('--element')
    ap.add_argument('--c2-perm'); ap.add_argument('--orbital-values')
    ap.add_argument('--no-dyson', action='store_true'); ap.add_argument('--no-localize', action='store_true')
    a = ap.parse_args(argv)
    val = postprocess(a)
    return 0 if val.get('passed', True) else 1


if __name__ == '__main__':
    sys.exit(main())
