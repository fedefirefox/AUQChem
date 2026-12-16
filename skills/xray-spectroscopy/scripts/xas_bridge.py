#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Snapshot bridge: core-level (K/L-edge) lines of SHARC/OpenMolcas dynamics states at one geometry, with a signed,
gated state mapping (stage A + stage B + analysis).

Theory in two lines: RASSI only combines JobIph files with the same orbital partition, but the dynamics states are
(XMS-CASPT2) JobMix states with the core orbitals inactive, while core-hole states need them in RAS1. So per snapshot:
  stage A (dynamics partition): CAS' = CI-only roots in the JobMix orbitals; W = <CAS'|MIX> (RASSI STOVerlaps);
          props = CAS' dipoles + SOC (RASSI SPINORBIT EJOB)
  stage B (core partition built from the CAS' orbitals: inactive | RAS1 = core shell(s) of the probe atom, max 1 hole |
          RAS2 = the dynamics active orbitals | RAS3 = n3 selected virtuals, max 1 e):
          VAL = CI-only valence roots; CORE = HEXS core-hole roots; one RASSI (EJOB; spin-free, or SPINORBIT with --so)
  analysis (compute_bridge, pure function): SHARC phases p from SHARC's DM/SOC vs W^T props W; VAL <-> CAS' by exact
          CI overlaps (CSF maps; Loewdin-orthonormalised, handles rotations) or a signed permutation (energies + permanent
          dipoles + sign edges); intruder roots among extra VAL roots dropped by projection; RASSI eigenstate signs
          undone; t_fk = <f|mu|k> for every SHARC MCH and diagonal (SO) state; omega_fk = [E_f - E_0](RAS) -
          [E_k - E_0](SHARC); gate `mapping_ok` (see GATES); S0 reference straight from stage B.

Subcommands
  from-qm   --qmdir DIR --out SNAP [--restart DIR] [--step N] [--dt FS] [--config bridge.json]
  from-traj --traj DIR [--out DIR] [--every N] [--tmax FS] [--only-step N] [--restart-dir DIR] [--config bridge.json]
  input-a   --snap SNAP --config bridge.json
  input-b   --snap SNAP --config bridge.json --probe NAME [--n3 N] [--ncore N] [--so] [--ras3 METHOD] [--valextra N]
            [--variant V]
  analyze   --snap SNAP --variant V --config bridge.json [--soc-signs] [--out DIR]     exit 2 if not mapping_ok
  spectrum  --snap SNAP --variant V [--grid lo hi n] [--gamma 0.05] [--probe-pol iso|x,y,z] [--gauss 0.3]
            impulsive-probe absorption of the snapshot's wavepacket: full, population, coherence -> spectrum.npz
  slim      --h5 FILE            keep only the datasets the analysis reads
  example-config                 print a bridge.json template
  selftest                       synthetic tests (xas_bridge_tests.py), no cluster
Files: SNAP/state.npz (states, H, DM, c_mch, time_fs, step, geometry, dm_stale), SNAP/JOBMIX_<S|D|T|Q>, SNAP/A/...,
SNAP/<variant>/{variant.json, B/, result.npz, diagnostics.json}.
Pitfalls (validated): stage A must use exactly the SHARC_MOLCAS Hamiltonian (basis, RICD/CDThreshold, AMFI, no DKH
if SHARC had none); "8 lowest virtuals" as RAS3 reproduced a static spectrum but changed near-degenerate valence states
at CI level, so the dipole permutation failed its gate (residual 0.27) -> use CI-overlap mapping (csf maps) and
character-selected RAS3; a SHARC step without dipoles (restart bug) needs --soc-signs (set automatically from
state.npz dm_stale); along a trajectory RAS3 is re-selected per snapshot: check variant.json for jumps.
Tested 23 Nov 2026: selftest = the 10 synthetic tests of the source project parametrised over two state counts
(ordering, sign recovery, SF and SO mapping vs planted truth to 1e-8, hidden SHARC phases, wrong-JobMix gate,
SO model, RASSI sign undo, intruder removal, overlap mapping = permutation and noisy overlap) + W orthonormality
< 1e-6 + input generation on a synthetic CASP h5 (core shell by (n,l), RAS3 selectors) + from-traj with a stale-DM
step + coherent absorption algebra. Regression read-only: `analyze` on production snapshots of two production
bridges (a spin-free L1 bridge with CI-overlap mapping and 2 intruder roots; a spin-orbit carbon K-edge bridge with
dipole permutation) reproduces their result.npz (numbers in references/scripts_xray.md).
Provenance: the algorithm of one bridge project (CI-overlap mapping, intruder roots, SF sign undo, EJOB stage B) with
the config, from-traj and coherent-absorption layers of a second, earlier bridge; element, edge, multiplicities, roots,
RAS3 selector and gates moved to bridge.json.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
from auqlib import molcas_h5 as mh  # noqa: E402
from auqlib import molcas_orb as morb  # noqa: E402
from auqlib import sharc_io as sio  # noqa: E402
from auqlib import xas_math as xm  # noqa: E402
from auqlib.sharc_io import (component_expansion, molcas_components, ms_list, offdiag, recover_signs,  # noqa: E402,F401
                             relative_residual, sf_blocks, sf_from_components, sf_index, sharc_components, sharc_perm,
                             sign_edges, spin_character, to_molcas, to_sharc)

HARTREE_EV = 27.211386245988
BOHR_ANG = 0.529177210903
GATES = dict(tol_map=2e-2,      # SHARC-vs-recomputed relative residuals, W orthonormality
             tol_val=0.15,      # VAL-vs-CAS' dipole residual (permutation mapping)
             tol_ovl=0.90,      # smallest singular value of <VAL|CAS'> per multiplicity (overlap mapping)
             tol_e_val=0.3,     # eV, |relative energy VAL - CAS'| of a matched pair (permutation mapping)
             tol_purity=0.99,   # RASSI eigenstate weight on its input state (SFS_COEFFICIENTS)
             tol_norm=0.05)     # norm of the mapped states
TAG = {0: "S", 1: "D", 2: "T", 3: "Q", 4: "P"}

EXAMPLE_CONFIG = {        # placeholders: copy with `example-config`, then set every value for your system
    "dynamics": {"states": [4, 0, 3], "inactive": 12, "ras2": 8, "nactel": 10,
                 "gateway": {"basis": "cc-pVDZ", "group": "Nosym", "extra": ["AMFI", "RICD", "CDThreshold = 1.0e-04"],
                             "seward": []},
                 "jobmix_pattern": "MOLCAS.{mult}.JobIph.{step}"},
    "probes": {"K": {"element": "C", "atom": 1, "shells": ["1s"], "n3": 4,
                     "ras3": {"method": "elements", "elements": ["C", "N", "O", "H"], "pool": 24},
                     "core_roots": [20, 0, 20], "core_orbitals": "relaxed", "so": False, "ejob": True,
                     "valextra": 0, "so_model": None},
               "L1": {"element": "S", "atom": None, "shells": ["2s"], "n3": 5,
                      "ras3": {"method": "hrich", "pool": 25, "exclude_pi": True},
                      "core_roots": [16, 0, 16], "core_orbitals": "cionly", "so": False, "ejob": True,
                      "valextra": 2, "so_model": None},
               "L23": {"element": "S", "atom": None, "shells": ["2p"], "n3": 5,
                       "ras3": {"method": "element", "pool": 25, "exclude_pi": True},
                       "core_roots": [16, 0, 16], "core_orbitals": "cionly", "so": False, "ejob": True,
                       "valextra": 0, "so_model": [[-0.4, 0.6666666667], [0.8, 0.3333333333]]}},
    "stage_a": {"trd1": False},
    "gates": GATES,
    "csf_maps": None,
}


def load_config(path) -> dict:
    cfg = json.loads(Path(path).read_text()) if path else json.loads(json.dumps(EXAMPLE_CONFIG))
    cfg.setdefault("gates", {})
    cfg["gates"] = {**GATES, **cfg["gates"]}
    cfg.setdefault("stage_a", {"trd1": False})
    return cfg


def full_core_roots(core_roots, states):
    """core roots per multiplicity index (same length as states); a short list fills the multiplicities with states."""
    core_roots = list(core_roots)
    if len(core_roots) == len(states):
        return core_roots
    mults = [mi for mi, n in enumerate(states) if n]
    if len(core_roots) != len(mults):
        raise SystemExit(f"core_roots {core_roots} do not fit states {states}")
    out = [0] * len(states)
    for mi, n in zip(mults, core_roots):
        out[mi] = int(n)
    return out


# ============================================================================ files
def read_rassi(path) -> dict:
    """auqlib reader with the RASSI eigenstate signs undone (input-state phases): the bridge's convention."""
    return mh.read_rassi(path, undo_sfs_signs=True, so_dipoles_stored=False)


def write_xyz(path, symbols, xyz, comment=""):
    with open(path, "w") as f:
        f.write(f"{len(symbols)}\n{comment}\n")
        for s, r in zip(symbols, xyz):
            f.write(f"{s:2s} {r[0]: .10f} {r[1]: .10f} {r[2]: .10f}\n")


def save_json(path, data):
    def dflt(o):
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.floating):
            return float(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
        if isinstance(o, complex):
            return [o.real, o.imag]
        if isinstance(o, Path):
            return str(o)
        raise TypeError(type(o))
    Path(path).write_text(json.dumps(data, indent=2, default=dflt))


def save_state(snap: Path, *, states, H, DM, c_mch, symbols, xyz_ang, time_fs, step, source, jobmix: dict,
               dm_stale=False):
    snap.mkdir(parents=True, exist_ok=True)
    np.savez(snap / "state.npz", states=np.array(states), H=H, DM=DM, c_mch=np.asarray(c_mch, complex),
             time_fs=float(time_fs), step=int(step), symbols=np.array(symbols), xyz_ang=xyz_ang, source=str(source),
             dm_stale=bool(dm_stale))
    write_xyz(snap / "geom.xyz", symbols, xyz_ang, f"t = {time_fs:.3f} fs, step {step}")
    for tag, src in jobmix.items():
        shutil.copy2(src, snap / f"JOBMIX_{tag}")


def _jobmix_files(states, rst: Path, step: int, pattern: str) -> dict:
    out = {}
    for mi, n in enumerate(states):
        if n:
            f = rst / pattern.format(mult=mi + 1, step=step)
            if not f.exists():
                raise FileNotFoundError(f"{f} missing")
            out[TAG[mi]] = f
    return out


# ============================================================================ snapshot creation
def cmd_from_qm(a, cfg):
    qi = sio.read_qmin(a.qmdir / "QM.in")
    kv = qi["keys"]
    step = a.step if a.step is not None else int(kv.get("step", ["0"])[0])
    rst = a.restart or Path(kv["savedir"][0])
    q = sio.read_qmout(a.qmdir / "QM.out")
    states = q.get("states") or cfg["dynamics"]["states"]
    if list(states) != list(cfg["dynamics"]["states"]):
        print(f"warning: QM.out states {states} differ from the config {cfg['dynamics']['states']}")
    E, V = np.linalg.eigh(q["H"])
    jm = _jobmix_files(states, rst, step, cfg["dynamics"].get("jobmix_pattern", "MOLCAS.{mult}.JobIph.{step}"))
    save_state(a.out, states=states, H=q["H"], DM=q["DM"], c_mch=V[:, 0].astype(complex), symbols=qi["symbols"],
               xyz_ang=qi["xyz_ang"], time_fs=step * (a.dt or 0.0), step=step, source=a.qmdir.resolve(), jobmix=jm)
    print(f"snapshot written to {a.out} (states {states}, JobMix step {step} from {rst})")


def cmd_from_traj(a, cfg):
    od = sio.read_outdat(a.traj / "output.dat")
    hdr = od["header"]
    stale = set(sio.stale_dm_steps(od))
    out = a.out or (a.traj / "xas")
    rst = a.restart_dir or (a.traj / "restart")
    pattern = cfg["dynamics"].get("jobmix_pattern", "MOLCAS.{mult}.JobIph.{step}")
    made = []
    for st in od["steps"]:
        if a.only_step is not None and st["step"] != a.only_step:
            continue
        if a.only_step is None and (st["step"] % a.every or (a.tmax is not None and st["time_fs"] > a.tmax + 1e-6)):
            continue
        try:
            jm = _jobmix_files(hdr["states"], rst, st["step"], pattern)
        except FileNotFoundError as e:
            print(f"step {st['step']}: {e} (retain the JobIph files of every probed step) -> skipped")
            continue
        d = out / f"step_{st['step']:06d}"
        save_state(d, states=hdr["states"], H=st["H"], DM=st["DM"], c_mch=st["c_mch"], symbols=hdr["elements"],
                   xyz_ang=st["geom_bohr"] * BOHR_ANG, time_fs=st["time_fs"], step=st["step"], source=a.traj.resolve(),
                   jobmix=jm, dm_stale=st["step"] in stale)
        made.append(d.name)
    if a.only_step is not None and not made:
        raise SystemExit(f"step {a.only_step} not (yet) available in {a.traj}/output.dat")
    if a.only_step is None:
        out.mkdir(parents=True, exist_ok=True)
        (out / "manifest.txt").write_text("\n".join(made) + "\n")
    print(f"{len(made)} snapshot(s) in {out}" + (f"; steps without SHARC dipoles: {sorted(stale)[:10]}" if stale else ""))


# ============================================================================ OpenMolcas inputs
def gateway(cfg) -> str:
    g = cfg["dynamics"]["gateway"]
    extra = "".join(f" {x}\n" for x in g.get("extra", []))
    seward = "".join(f" {x}\n" for x in g.get("seward", []))
    return f"&GATEWAY\n Coord = geom.xyz\n Basis = {g['basis']}\n Group = {g.get('group', 'Nosym')}\n{extra}\n&SEWARD\n{seward}\n"


def _roots(n):
    return " ".join(str(i + 1) for i in range(n))


def cmd_input_a(a, cfg):
    dyn = cfg["dynamics"]
    states = dyn["states"]
    d = a.snap / "A"
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy2(a.snap / "geom.xyz", d / "geom.xyz")
    txt = gateway(cfg)
    mults = [(mi, n) for mi, n in enumerate(states) if n]
    for mi, n in mults:
        tag = TAG[mi]
        txt += (f">>> COPY $CurrDir/../JOBMIX_{tag} JOBOLD\n&RASSCF\n JOBIPH\n CIONLY\n SPIN = {mi + 1}\n"
                f" NACTEL = {dyn['nactel']} 0 0\n INACTIVE = {dyn['inactive']}\n RAS2 = {dyn['ras2']}\n"
                f" CIROOT = {n} {n} 1\n ORBLISTING = NOTHING\n"
                f">>> COPY $Project.JobIph $CurrDir/CASP_{tag}.JobIph\n"
                f">>> COPY $Project.rasscf.h5 $CurrDir/CASP_{tag}.rasscf.h5\n\n")
    txt += "".join(f">>> COPY $CurrDir/CASP_{TAG[mi]}.JobIph JOB{k + 1:03d}\n" for k, (mi, _) in enumerate(mults))
    txt += (f"&RASSI\n NROFJOBIPHS\n {len(mults)} {' '.join(str(n) for _, n in mults)}\n"
            + "".join(f" {_roots(n)}\n" for _, n in mults) + " SPINORBIT\n EJOB\n"
            + (" TRD1\n" if cfg.get("stage_a", {}).get("trd1") else "")
            + ">>> COPY $Project.rassi.h5 $CurrDir/A_props.rassi.h5\n\n")
    k = 0
    for mi, _ in mults:
        txt += f">>> COPY $CurrDir/CASP_{TAG[mi]}.JobIph JOB{k + 1:03d}\n>>> COPY $CurrDir/../JOBMIX_{TAG[mi]} JOB{k + 2:03d}\n"
        k += 2
    txt += (f"&RASSI\n NROFJOBIPHS\n {2 * len(mults)} {' '.join(f'{n} {n}' for _, n in mults)}\n"
            + "".join(f" {_roots(n)}\n {_roots(n)}\n" for _, n in mults)
            + " STOVerlaps\n>>> COPY $Project.rassi.h5 $CurrDir/A_ovl.rassi.h5\n")
    (d / "xas_A.input").write_text(txt)
    print(f"wrote {d / 'xas_A.input'}")


def _elem(label: str) -> str:
    return "".join(ch for ch in label if ch.isalpha()).capitalize()


def mulliken_by_atom(rs):
    C, S, ids = rs["C"], rs["S"], rs["ids"]
    P = C * (C @ S)
    cen = ids[:, 0] - 1
    nat = int(cen.max()) + 1
    return P, np.array([P[:, cen == k].sum(axis=1) for k in range(nat)]).T, cen


def probe_atom(rs, element, atom=None) -> int:
    labs = rs["centers"]
    if atom is not None:
        if isinstance(atom, int):
            return atom - 1
        return labs.index(atom)
    hits = [k for k, lab in enumerate(labs) if _elem(lab) == element.capitalize()]
    if len(hits) != 1:
        raise SystemExit(f"{len(hits)} centres of element {element} ({[labs[k] for k in hits]}): set probe.atom")
    return hits[0]


def core_orbitals(rs, iat, shells, n_inactive, min_pop=0.9):
    """{(n, l): [MO indices]} of the requested core shells on atom iat among the first n_inactive MOs. n from the
    contraction index of the largest coefficient (+ l) and, independently, from the MO order within each l: both must
    agree (else refuse with the table)."""
    P, atom, cen = mulliken_by_atom(rs)
    ids = rs["ids"]
    l_of, shell_of = ids[:, 2], ids[:, 1]
    on = cen == iat
    found = {}
    rows = []
    for i in range(n_inactive):
        if atom[i, iat] < min_pop:
            continue
        lf = np.array([P[i, on & (l_of == l)].sum() for l in range(5)])
        l = int(np.argmax(lf))
        if lf[l] < min_pop * atom[i, iat]:
            continue
        sel = np.where(on & (l_of == l))[0]
        sh = int(shell_of[sel[np.argmax(np.abs(rs["C"][i, sel]))]])
        found.setdefault(l, []).append((i, sh + l))
        rows.append((i + 1, l, sh + l, round(float(atom[i, iat]), 3)))
    out = {}
    for l, lst in found.items():
        lst = sorted(lst)
        by_order = {}
        for k, (i, _) in enumerate(lst):
            by_order[i] = l + 1 + k // (2 * l + 1)
        for i, n_sh in lst:
            if by_order[i] != n_sh:
                raise SystemExit(f"core orbital {i + 1} (l={l}): shell index says n={n_sh}, MO order says n={by_order[i]}; "
                                 f"table (MO, l, n, pop): {rows}")
            out.setdefault((n_sh, l), []).append(i)
    want = {}
    for s in shells:
        n, l = int(s[:-1]), "spdfg".index(s[-1])
        got = out.get((n, l), [])
        if len(got) != 2 * l + 1:
            raise SystemExit(f"shell {s}: found {len(got)} MOs (want {2 * l + 1}); core MOs (MO, l, n, pop): {rows}")
        want[s] = got
    return want


def z_odd(ids):
    """AO odd under z (pi-type for a molecule in the xy plane; Molcas real spherical harmonics)."""
    l, m = ids[:, 2], ids[:, 3]
    return ((l == 1) & (m == 0)) | ((l == 2) & (np.abs(m) == 1)) | ((l == 3) & ((m == 0) | (np.abs(m) == 2))) | \
           ((l == 4) & ((np.abs(m) == 1) | (np.abs(m) == 3)))


def select_ras3(rs, virt, n3, spec, iat):
    """RAS3 MO indices (0-based) among the virtuals `virt` (source order). spec: {method: lowest|element|hrich|elements|
    list, pool, exclude_pi, elements, list, sort}."""
    method = spec.get("method", "lowest")
    if n3 == 0:
        return [], []
    if method == "list":
        r3 = sorted(i - 1 for i in spec["list"])
        if not all(i in virt for i in r3) or len(r3) != n3:
            raise SystemExit(f"ras3 list {spec['list']} must be {n3} virtual MOs")
        return r3, []
    if method == "lowest":
        return virt[:n3], []
    P, atom, cen = mulliken_by_atom(rs)
    pool = virt[:int(spec.get("pool", 25))]
    if spec.get("sort") == "energy" and rs.get("orbital_energies_present"):
        pool = sorted(virt, key=lambda i: rs["mo_energies"][i])[:int(spec.get("pool", 25))]
    if spec.get("exclude_pi"):
        pi = P[:, z_odd(rs["ids"])].sum(axis=1)
        pool = [i for i in pool if pi[i] < 0.5]
    labs = [_elem(x) for x in rs["centers"]]
    if method == "element":
        r3 = sorted(sorted(pool, key=lambda i: -atom[i, iat])[:n3])
        return r3, [float(atom[i, iat]) for i in r3]
    if method == "hrich":                      # n3-1 most H-rich (sigma*(X-H), Rydberg-like) + the most probe-atom-rich
        iH = [k for k, e in enumerate(labs) if e == "H"]
        hpop = {i: float(atom[i, iH].sum()) for i in pool}
        cs = max(pool, key=lambda i: atom[i, iat])
        h = sorted((i for i in pool if i != cs), key=lambda i: -hpop[i])[:max(n3 - 1, 0)]
        r3 = sorted(h + [cs])
        return r3, [float(atom[i, iat]) for i in r3]
    if method == "elements":                   # the n3 virtuals richest in the listed elements (e.g. C + H)
        idx = [k for k, e in enumerate(labs) if e in set(spec["elements"])]
        score = {i: float(atom[i, idx].sum()) for i in pool}
        r3 = sorted(sorted(pool, key=lambda i: -score[i])[:n3])
        return r3, [score[i] for i in r3]
    raise SystemExit(f"unknown RAS3 method {method}")


def core_partition(rs, dyn, probe, n3):
    ninact = dyn["inactive"]
    nb = rs["C"].shape[0]
    cas = list(range(ninact, ninact + dyn["ras2"]))
    iat = probe_atom(rs, probe["element"], probe.get("atom"))
    cores = core_orbitals(rs, iat, probe["shells"], ninact)
    ras1 = [i for s in probe["shells"] for i in cores[s]]
    occd = [i for i in range(ninact) if i not in ras1]
    virt = [i for i in range(ninact + dyn["ras2"], nb)]
    ras3, pop3 = select_ras3(rs, virt, n3, probe.get("ras3", {}), iat)
    order, types = morb.partition(nb, occd, ras1, cas, ras3)
    occ = np.zeros(nb)
    occ[occd + ras1] = 2.0
    return dict(order=order, types=types, occ=occ, C=rs["C"], eps=rs.get("mo_energies", np.zeros(nb)), occd=occd,
                ras1=ras1, ras3=ras3, cas=cas, ras3_pop=pop3, probe_atom=rs["centers"][iat])


def rasscf_block(title, spin, nel, ninact, n1, n2, n3, roots, hexs=False, cionly=True, supsym=None, orb="INPORB",
                 ras3el=1):
    s = (f"&RASSCF\n Title = {title}\n FILEORB = {orb}\n Spin = {spin}\n Nactel = {nel} 1 {ras3el if n3 else 0}\n"
         f" Inactive = {ninact}\n Ras1 = {n1}\n Ras2 = {n2}\n Ras3 = {n3}\n CIroot = {roots} {roots} 1\n")
    if hexs:
        s += " HEXS\n 1\n 1\n"
    if cionly:
        s += " CIONLY\n"
    if supsym:
        s += f" SUPSym\n 1\n {len(supsym)} {' '.join(str(i) for i in supsym)}\n THRS = 1.0e-6 1.0e-2 5.0e-4\n ITERations = 200 100\n"
    return s


def probe_settings(a, cfg):
    p = dict(cfg["probes"][a.probe])
    for k in ("n3", "ncore", "valextra"):
        v = getattr(a, k, None)
        if v is not None:
            p["n3" if k == "n3" else k] = v
    if getattr(a, "ncore", None) is not None:
        p["core_roots"] = [a.ncore if n else 0 for n in cfg["dynamics"]["states"]]
    if getattr(a, "so", False):
        p["so"] = True
    if getattr(a, "ras3", None):
        p["ras3"] = {**p.get("ras3", {}), "method": a.ras3}
    return p


def variant_name(probe_name, p, states):
    cr = [c for c in full_core_roots(p["core_roots"], states) if c]
    m = p.get("ras3", {}).get("method", "lowest")
    sel = {"lowest": "lo", "element": "", "hrich": "hcs", "elements": "el", "list": "ls"}.get(m, m)
    return (f"{probe_name}_{'so' if p.get('so') else 'sf'}_n3{p['n3']}{sel}"
            f"{'_x%d' % p['valextra'] if p.get('valextra') else ''}_c{cr[0] if cr else 0}")


def cmd_input_b(a, cfg):
    dyn = cfg["dynamics"]
    states = dyn["states"]
    p = probe_settings(a, cfg)
    var = a.variant or variant_name(a.probe, p, states)
    core = full_core_roots(p["core_roots"], states)
    xv = int(p.get("valextra", 0) or 0)
    d = a.snap / var / "B"
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy2(a.snap / "geom.xyz", d / "geom.xyz")
    sel, txt = {}, gateway(cfg)
    mults = [mi for mi, n in enumerate(states) if n]
    for mi in mults:
        tag = TAG[mi]
        rs = mh.read_rasscf(a.snap / "A" / f"CASP_{tag}.rasscf.h5")
        if rs["nsym"] != 1:
            raise SystemExit("the bridge works in C1 (Group = Nosym)")
        q = core_partition(rs, dyn, p, p["n3"])
        orb = morb.from_arrays(q["C"], q["occ"], q["eps"], q["order"], q["types"],
                               f"CASP_{tag} orbitals, {a.probe} partition (xas_bridge.py)")
        morb.write_inporb(d / f"VAL_{tag}.RasOrb", orb, title=f"CASP_{tag} orbitals, {a.probe} partition (xas_bridge.py)")
        sel[tag] = dict(probe_atom=q["probe_atom"], ras1=[i + 1 for i in q["ras1"]], ras3=[i + 1 for i in q["ras3"]],
                        ras3_pop=q["ras3_pop"])
        n1, ni = len(q["ras1"]), len(q["occd"])
        nel = dyn["nactel"] + 2 * n1
        orbf = str((d / f"VAL_{tag}.RasOrb").resolve())       # absolute: FileOrb is opened relative to the WorkDir
        txt += (rasscf_block(f"VAL {tag}", mi + 1, nel, ni, n1, dyn["ras2"], p["n3"], states[mi] + xv, orb=orbf,
                             ras3el=0 if p.get("valcas") else 1)
                + f">>> COPY $Project.JobIph VAL_{tag}\n>>> COPY $Project.rasscf.h5 $CurrDir/VAL_{tag}.rasscf.h5\n")
        if core[mi]:
            relaxed = p.get("core_orbitals", "cionly") == "relaxed"
            txt += (rasscf_block(f"CORE {tag}", mi + 1, nel, ni, n1, dyn["ras2"], p["n3"], core[mi], hexs=True,
                                 cionly=not relaxed, supsym=list(range(ni + 1, ni + n1 + 1)) if relaxed else None, orb=orbf)
                    + f">>> COPY $Project.JobIph CORE_{tag}\n")
    jobs = [(f"VAL_{TAG[mi]}", states[mi] + xv) for mi in mults] + [(f"CORE_{TAG[mi]}", core[mi]) for mi in mults if core[mi]]
    nval = sum(states) + xv * len(mults)
    txt += "".join(f">>> COPY {name} JOB{k + 1:03d}\n" for k, (name, _) in enumerate(jobs))
    txt += (f"&RASSI\n NROFJOBIPHS\n {len(jobs)} {' '.join(str(n) for _, n in jobs)}\n" + "".join(f" {_roots(n)}\n" for _, n in jobs)
            + ("" if not p.get("ejob", True) else " EJOB\n") + f" SUBSets = {nval}\n" + (" SPINORBIT\n" if p.get("so") else "")
            + ">>> COPY $Project.rassi.h5 $CurrDir/B_xas.rassi.h5\n")
    (d / "xas_B.input").write_text(txt)
    save_json(d.parent / "variant.json", dict(probe=a.probe, settings=p, core_roots=core, so=bool(p.get("so")),
                                              ejob=bool(p.get("ejob", True)), valextra=xv, n3=p["n3"], orbitals=sel))
    print(f"wrote {d}/xas_B.input  (RAS1 = MO {sel[TAG[mults[0]]]['ras1']}, RAS3 = {sel[TAG[mults[0]]]['ras3']})")
    return var


# ============================================================================ analysis
def match_val_to_cas(states, A, B):
    """Signed permutation (sigma, s): |CAS'_j> = s_j |VAL_sigma(j)> per multiplicity (Hungarian on relative energies +
    permanent dipoles, then signs from transition-dipole (+ SOC if both have it) edges)."""
    from scipy.optimize import linear_sum_assignment
    nsf = sum(states)
    Ea, Eb = A["sf_energies"], B["sf_energies"][:nsf]
    Da, Db = A["sf_dip"], B["sf_dip"][:, :nsf, :nsf]
    sigma = np.arange(nsf)
    for mi, rg in sf_blocks(states).items():
        r = list(rg)
        ea, eb = (Ea[r] - Ea[r].min()) * HARTREE_EV, (Eb[r] - Eb[r].min()) * HARTREE_EV
        pa, pb = np.real(Da[:, r, r]).T, np.real(Db[:, r, r]).T
        cost = np.abs(ea[:, None] - eb[None, :]) + np.sum(np.abs(pa[:, None, :] - pb[None, :, :]), axis=2)
        row, col = linear_sum_assignment(cost)
        for rr, cc in zip(row, col):
            sigma[r[rr]] = r[cc]
    comps = molcas_components(states)
    idx = {c: k for k, c in enumerate(comps)}
    sfi = sf_index(states)
    inv = {v: k for k, v in sfi.items()}
    Db_s = Db[:, sigma][:, :, sigma]
    Sa = Sb_s = None
    if "hso" in B and "hso" in A:
        pc = np.array([idx[(c[0], inv[sigma[sfi[c[:2]]]][1], c[2])] for c in comps])
        Sb_s = offdiag(B["hso"][:len(comps), :len(comps)][np.ix_(pc, pc)])
        Sa = offdiag(A["hso"])
    s, worst, missing, cc = recover_signs(nsf, sign_edges(states, Da, Db_s, Sa, Sb_s),
                                          roots=[rg[0] for rg in sf_blocks(states).values()])
    blocks_ok = all(any(set(rg) <= set(c) for c in cc) for rg in sf_blocks(states).values())
    res_d = relative_residual(np.real(Db_s), np.real(Da * s[None, :, None] * s[None, None, :]))
    dE = []
    for mi, rg in sf_blocks(states).items():
        r = list(rg)
        dE += list(((Eb[sigma[r]] - Eb[r].min()) - (Ea[r] - Ea[r].min())) * HARTREE_EV)
    return sigma, s, {"worst_edge": worst, "dipole_residual": res_d, "blocks_connected": bool(blocks_ok),
                      "soc_edges": Sa is not None, "rel_energy_shift_eV": dE,
                      "abs_energy_shift_eV": [float((Eb[sigma[k]] - Ea[k]) * HARTREE_EV) for k in range(nsf)]}


def core_basis(B, nval_comp, nsf, core_states, so: bool):
    """Final core states. Returns (Uc (ncomp_core, Nf), Ef_abs (Nf), E0_abs, labels, core_comps, n_mixed)."""
    core_comps = molcas_components(core_states)
    csf = sf_index(core_states)
    if so:
        U, Eso = B["so_coeff"], B["so_energies_abs"]
        rows = np.arange(nval_comp, U.shape[0])
        if len(rows) != len(core_comps):
            raise SystemExit(f"core component count mismatch: {len(core_comps)} vs {len(rows)}")
        w = np.sum(np.abs(U[rows, :]) ** 2, axis=0)
        f, v = np.where(w > 0.99)[0], np.where(w < 0.01)[0]
        lab = np.array([[-1, int(k), 0.0] for k in f])
        return U[np.ix_(rows, f)], Eso[f], float(Eso[v].min()), lab, core_comps, int(np.sum((w >= 0.01) & (w <= 0.99)))
    E = B["sf_energies"]
    Ef = np.array([E[nsf + csf[c[:2]]] for c in core_comps])
    lab = np.array([[c[0] + 1, c[1], c[2]] for c in core_comps])
    return np.eye(len(core_comps), dtype=complex), Ef, float(E[0]), lab, core_comps, 0


def reduce_val(B, A, states, extra, keep_local=None):
    """VAL computed with `extra` additional roots per multiplicity (RAS3 intruders): keep, per multiplicity, the VAL roots
    that match the CAS' states (by <VAL|CAS'> projection when keep_local is given, else a rectangular Hungarian on
    relative energy + permanent dipoles), in VAL order, and drop the rest from B. Spin-free B only."""
    from scipy.optimize import linear_sum_assignment
    if not extra:
        return B, {}
    if "hso" in B:
        raise SystemExit("valextra is implemented for spin-free stage B only")
    mults = [mi for mi, n in enumerate(states) if n]
    E, D = B["sf_energies"], B["sf_dip"]
    keep, info, off, offa = [], {}, 0, 0
    for mi in mults:
        nv, nc = states[mi] + extra, states[mi]
        rb, ra = list(range(off, off + nv)), list(range(offa, offa + nc))
        ea = (A["sf_energies"][ra] - A["sf_energies"][ra].min()) * HARTREE_EV
        eb = (E[rb] - E[rb].min()) * HARTREE_EV
        if keep_local is not None:
            chosen = sorted(rb[0] + k for k in keep_local[mi])
        else:
            pa, pb = np.real(A["sf_dip"][:, ra, ra]).T, np.real(D[:, rb, rb]).T
            cost = np.abs(ea[:, None] - eb[None, :]) + np.sum(np.abs(pa[:, None, :] - pb[None, :, :]), axis=2)
            row, col = linear_sum_assignment(cost)
            chosen = sorted(rb[c] for c in col)
        keep += chosen
        info[TAG[mi]] = dict(kept=[k - off for k in chosen], dropped=[k - off for k in rb if k not in chosen],
                             dropped_rel_eV=[float(eb[k - off]) for k in rb if k not in chosen])
        off += nv
        offa += nc
    keep += list(range(off, len(E)))
    B2 = dict(B)
    B2["sf_energies"] = E[keep]
    B2["sf_dip"] = D[:, keep][:, :, keep]
    for k in ("mult", "sfs_signs"):
        if B.get(k) is not None and len(B[k]) == len(E):
            B2[k] = np.asarray(B[k])[keep]
    return B2, info


def compute_bridge(st, A, O, B, core_roots, so=False, use_dm=True, val_ovl=None, gates=None):
    """Pure core logic. st: state.npz contents; A/O/B: read_rassi() dicts (A props, A overlaps, B xas); core_roots per
    multiplicity (full or short list). Returns (res arrays, diagnostics). MCH/diag columns in SHARC order."""
    g = {**GATES, **(gates or {})}
    states = [int(x) for x in st["states"]]
    core_states = full_core_roots(core_roots, states)
    nsf = sum(states)
    comps = molcas_components(states)
    nval = len(comps)
    sfi = sf_index(states)
    perm = sharc_perm(states)
    blocks = sf_blocks(states)
    diag: dict = {}

    # XMS rotation W[m][j, i] = <CAS'_j | MIX_i>  (overlap order CAS'_m1, MIX_m1, CAS'_m2, MIX_m2, ...)
    S = np.real(O["overlaps"])
    off, W = 0, {}
    for mi, rg in blocks.items():
        n = len(rg)
        W[mi] = S[off:off + n, off + n:off + 2 * n]
        off += 2 * n
    diag["W_orthonormality"] = {mi: float(np.abs(W[mi].T @ W[mi] - np.eye(len(W[mi]))).max()) for mi in W}

    # SHARC MCH matrices predicted from CAS' properties -> SHARC phases p
    Wsf = np.zeros((nsf, nsf))
    for mi, rg in blocks.items():
        Wsf[np.ix_(list(rg), list(rg))] = W[mi]
    D_mix = np.einsum("ji,cjk,kl->cil", Wsf, A["sf_dip"], Wsf)
    Wc = component_expansion(states, W)
    S_mix = offdiag(Wc.conj().T @ offdiag(A["hso"]) @ Wc)
    H_sh = to_molcas(st["H"], states)
    D_sh = sf_from_components(to_molcas(st["DM"], states), states)
    S_sh = offdiag(H_sh)
    p, worst, missing, _ = recover_signs(nsf, sign_edges(states, D_mix, D_sh, S_mix, S_sh, use_dm=use_dm))
    pc = np.array([p[sfi[c[:2]]] for c in comps])
    diag["sharc_phases"] = p.astype(int).tolist()
    diag["sign_source"] = "SHARC dipoles + SOC" if use_dm else "SHARC SOC only"
    diag["sharc_vs_recomputed"] = {
        "dipole_residual": relative_residual(np.real(D_sh), np.real(D_mix * p[None, :, None] * p[None, None, :])),
        "soc_residual": relative_residual(S_sh, S_mix * pc[:, None] * pc[None, :]), "worst_edge": worst, "unconnected": missing}

    # VAL (core partition) <-> CAS'
    sigma, s, info = match_val_to_cas(states, A, B)
    T_sf = {}
    if val_ovl is not None:
        info["method"] = "overlap"
        info["overlap_min_sv"], info["overlap_U"] = {}, {}
        for mi, rg in blocks.items():
            Ov = np.asarray(val_ovl[mi], dtype=float)
            u, sv_, vt = np.linalg.svd(Ov)
            U = u @ vt
            T_sf[mi] = U @ W[mi]                                  # |MIX_i> = sum_k (U W)[k,i] |VAL_k>
            info["overlap_min_sv"][mi] = float(sv_.min())
            info["overlap_U"][mi] = U.tolist()
            for jj, j in enumerate(rg):
                k = int(np.argmax(np.abs(U[:, jj])))
                sigma[j] = rg[0] + k
                s[j] = np.sign(U[k, jj])
    else:
        info["method"] = "dipole permutation"
        for mi, rg in blocks.items():
            r = list(rg)
            T = np.zeros((len(r), len(r)))
            for jj, j in enumerate(r):
                T[sigma[j] - r[0], :] = s[j] * W[mi][jj, :]       # |MIX_i> = sum_j W[j,i] s_j |VAL_sigma(j)>
            T_sf[mi] = T
    diag["val_vs_cas"], diag["val_sigma"], diag["val_signs"] = info, sigma.tolist(), s.astype(int).tolist()
    Tc = component_expansion(states, T_sf)

    # SHARC states in VAL components: MCH (columns = SHARC MCH components) and diag (eigenstates of H)
    X_mch = (Tc * pc[None, :])[:, perm]
    E, V = np.linalg.eigh(st["H"])
    V_mol = np.zeros_like(V)
    V_mol[perm, :] = V
    X_diag = Tc @ (pc[:, None] * V_mol)
    d = V.conj().T @ st["c_mch"]
    diag["norm_wavepacket"] = float(np.vdot(d, d).real)
    diag["norm_mapped_states"] = float(max(np.abs(np.linalg.norm(X, axis=0) - 1).max() for X in (X_mch, X_diag)))

    # final core states and valence->core dipole blocks (spin-free operator: same multiplicity and M_S)
    Uc, Ef_abs, E0_abs, lab, core_comps, nmixed = core_basis(B, nval, nsf, core_states, so)
    csf = sf_index(core_states)
    core_sf = [nsf + csf[c[:2]] for c in core_comps]
    M = np.zeros((3, len(core_comps), nval), dtype=complex)
    for n_, cc in enumerate(core_comps):
        for m_, vc in enumerate(comps):
            if cc[0] == vc[0] and cc[2] == vc[2]:
                M[:, n_, m_] = B["sf_dip"][:, core_sf[n_], sfi[vc[:2]]]
    Ef = (Ef_abs - E0_abs) * HARTREE_EV
    hd = np.real(np.diag(st["H"]))
    E_mch = (hd - hd.min()) * HARTREE_EV
    E_diag = (E - E[0]) * HARTREE_EV
    res = {"E_core_eV": Ef, "core_label": lab, "E_mch_eV": E_mch, "E_diag_eV": E_diag, "sharc_phases": p, "d": d,
           "singlet_char_diag": spin_character(V, states),
           "mch_label": np.array([[c[0] + 1, c[1], c[2]] for c in sharc_components(states)])}
    for mi, w in W.items():
        res[f"W_{TAG[mi]}"] = w
    for tag, X, Ek in (("mch", X_mch, E_mch), ("diag", X_diag, E_diag)):
        t = np.einsum("nf,cnm,mk->cfk", Uc.conj(), M, X)
        om = Ef[:, None] - Ek[None, :]
        res[f"t_{tag}"], res[f"omega_{tag}"], res[f"f_{tag}"] = t, om, xm.fosc_ev(om, t)

    # S0 reference straight from stage B (lowest valence state, no mapping)
    x0 = np.zeros((nval, 1), dtype=complex)
    if so:
        Ub = B["so_coeff"]
        wv = np.sum(np.abs(Ub[:nval, :]) ** 2, axis=0)
        k0 = np.argmin(np.where(wv > 0.99, B["so_energies_abs"], np.inf))
        x0[:, 0] = Ub[:nval, k0]
    else:
        x0[0, 0] = 1.0
    t0 = np.einsum("nf,cnm,mk->cfk", Uc.conj(), M, x0)[:, :, 0]
    res["ref_t"], res["ref_omega"] = t0, Ef.copy()
    res["ref_f"] = xm.fosc_ev(Ef[:, None], t0[:, :, None])[:, 0]
    f0 = res["f_mch"][:, 0]
    diag["S0_mapped_vs_direct_f_rel"] = float(np.abs(f0 - res["ref_f"]).max() / max(res["ref_f"].max(), 1e-30))
    diag["n_core_final"], diag["n_mixed_so"] = int(len(Ef)), nmixed
    diag["sfs_purity"] = {k: float(X.get("sfs_purity", 1.0)) for k, X in (("A_props", A), ("B", B))}
    diag["so_eigen_residual_B"] = B.get("so_eigen_residual")
    sv = diag["sharc_vs_recomputed"]
    checks = {
        "sharc_dipoles": bool(sv["dipole_residual"] < g["tol_map"] or not use_dm),
        "sharc_connected": bool(use_dm or not missing),
        "sharc_soc": bool(sv["soc_residual"] < g["tol_map"]),
        "W_orthonormal": bool(max(diag["W_orthonormality"].values()) < g["tol_map"]),
        "val_mapping": bool(min(info["overlap_min_sv"].values()) > g["tol_ovl"] if val_ovl is not None else
                            (info["dipole_residual"] < g["tol_val"] and info["blocks_connected"]
                             and max(np.abs(info["rel_energy_shift_eV"])) < g["tol_e_val"])),
        "norm_mapped": bool(diag["norm_mapped_states"] < g["tol_norm"]),
        "no_mixed_so": nmixed == 0,
        "rassi_purity": bool(min(diag["sfs_purity"].values()) > g["tol_purity"]),
    }
    diag["gate_checks"] = checks
    diag["mapping_ok"] = bool(all(checks.values()))
    return res, diag


def strongest(omega, f, n=4):
    k = np.argsort(-f)[:n]
    return [[round(float(omega[i]), 3), float(f"{f[i]:.4g}")] for i in k]


def per_sf_lines(res, col, tag="mch"):
    """Lines of SHARC state `col` summed over the M_S components of each SF core state (spin-free variants)."""
    lab, om, f = res["core_label"], res[f"omega_{tag}"][:, col], res[f"f_{tag}"][:, col]
    keys = sorted({(int(m), int(r)) for m, r, _ in lab})
    out = []
    for m, r in keys:
        sel = (lab[:, 0] == m) & (lab[:, 1] == r)
        out.append((m, r, float(om[sel][0]), float(f[sel].sum())))
    return out


def val_overlaps(snap, vd, vj, states, csf_dir):
    """{mi: O[k, j] = <VAL_k|CAS'_j>} if stage B kept VAL_<tag>.rasscf.h5 and csf_dir has the CSF maps of this probe
    set-up (csf_map.py: csfmap_<probe>_r1<n1>_n3<n3>_<tag>.npz); else None (dipole-permutation mapping)."""
    if not csf_dir:
        return None
    import h5py
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import csf_map
    out = {}
    for mi, n in enumerate(states):
        if not n:
            continue
        tag = TAG[mi]
        n1 = len(vj["orbitals"][tag]["ras1"])
        mp = Path(csf_dir) / f"csfmap_{vj['probe']}_r1{n1}_n3{vj['n3']}_{tag}.npz"
        hv, hc = vd / "B" / f"VAL_{tag}.rasscf.h5", snap / "A" / f"CASP_{tag}.rasscf.h5"
        if not (mp.exists() and hv.exists() and hc.exists()):
            return None
        m = np.load(mp)
        with h5py.File(hv, "r") as f1, h5py.File(hc, "r") as f2:
            Cv, Cc = f1["CI_VECTORS"][()], f2["CI_VECTORS"][()]
        if Cv.shape[1] != int(m["n_val"]) or Cc.shape[1] != int(m["n_cas"]):
            raise SystemExit(f"CSF map {mp.name} does not fit ({Cv.shape}, {Cc.shape})")
        out[mi] = csf_map.overlap(Cv, Cc, m["iv"], m["ic"])
    return out


def analyze(snap: Path, variant: str, cfg, soc_signs=None, out: Path | None = None) -> tuple[dict, dict]:
    vd = snap / variant
    vj = json.loads((vd / "variant.json").read_text())
    vj.setdefault("probe", vj.get("edge"))
    if "orbitals" in vj and vj.get("n3") is None:
        vj["n3"] = vj.get("settings", {}).get("n3")
    st = dict(np.load(snap / "state.npz", allow_pickle=True))
    A = read_rassi(snap / "A" / "A_props.rassi.h5")
    O = read_rassi(snap / "A" / "A_ovl.rassi.h5")
    B = read_rassi(vd / "B" / "B_xas.rassi.h5")
    states = [int(x) for x in st["states"]]
    xv = int(vj.get("valextra", 0))
    use_dm = not (soc_signs if soc_signs is not None else bool(st.get("dm_stale", False)))
    val_ovl = val_overlaps(snap, vd, vj, states, cfg.get("csf_maps"))
    if val_ovl is not None and xv:
        keep, proj = {}, {}
        for mi, n in enumerate(states):
            if n:
                pr = np.sum(val_ovl[mi] ** 2, axis=1)
                keep[mi] = sorted(np.argsort(-pr)[:n].tolist())
                proj[mi] = pr.round(3).tolist()
                val_ovl[mi] = val_ovl[mi][keep[mi], :]
        B, vinfo = reduce_val(B, A, states, xv, keep_local=keep)
        vinfo["projection_on_CAS"] = proj
    else:
        B, vinfo = reduce_val(B, A, states, xv)
    res, diag = compute_bridge(st, A, O, B, vj["core_roots"], so=vj["so"], use_dm=use_dm, val_ovl=val_ovl,
                               gates=cfg.get("gates"))
    som = (vj.get("settings") or {}).get("so_model")
    if som and not vj["so"]:
        for tag in ("mch", "diag"):
            res[f"omega_{tag}_somodel"], res[f"f_{tag}_somodel"] = xm.so_model_lines(res[f"omega_{tag}"], res[f"f_{tag}"], som)
    sl = sharc_components(states)
    diag["strongest_lines_mch"] = {f"{TAG[c[0]]}{c[1] + (0 if c[0] == 0 else 1)}": strongest(res["omega_mch"][:, k], res["f_mch"][:, k])
                                   for k, c in enumerate(sl) if c[2] == ms_list(c[0])[-1] or c[0] == 0}
    diag["S0_reference_strongest"] = strongest(res["ref_omega"], res["ref_f"])
    diag.update(snapshot=str(snap), variant=variant, settings=vj, time_fs=float(st["time_fs"]), val_extra=vinfo)
    od = out or vd
    od.mkdir(parents=True, exist_ok=True)
    np.savez(od / "result.npz", time_fs=float(st["time_fs"]), step=int(st["step"]), states=st["states"],
             probe=str(vj.get("probe")), so=vj["so"], mapping_ok=diag["mapping_ok"],
             res_sharc_dipole=diag["sharc_vs_recomputed"]["dipole_residual"],
             res_sharc_soc=diag["sharc_vs_recomputed"]["soc_residual"],
             res_val_dipole=diag["val_vs_cas"]["dipole_residual"], W_orth=max(diag["W_orthonormality"].values()),
             val_sigma=np.array(diag["val_sigma"]), val_signs=np.array(diag["val_signs"]), **res)
    save_json(od / "diagnostics.json", diag)
    return res, diag


def cmd_analyze(a, cfg):
    res, diag = analyze(a.snap, a.variant, cfg, soc_signs=True if a.soc_signs else None, out=a.out)
    sv = diag["sharc_vs_recomputed"]
    failed = [k for k, v in diag["gate_checks"].items() if not v]
    print(f"{a.snap.name}/{a.variant}: mapping_ok={diag['mapping_ok']}  p={diag['sharc_phases']}  "
          f"W-orth={max(diag['W_orthonormality'].values()):.1e}  SHARC-res dip/soc={sv['dipole_residual']:.1e}/"
          f"{sv['soc_residual']:.1e}  VAL ({diag['val_vs_cas']['method']})  finals={diag['n_core_final']}"
          + (f"  failed: {failed}" if failed else ""))
    if not diag["mapping_ok"]:
        sys.exit(2)


def snapshot_spectrum(res, grid, gamma=0.05, probe="iso", eps=None, gauss=0.0, d=None):
    """Impulsive-probe absorption of the snapshot's wavepacket (SHARC diagonal states, coefficients d):
    returns dict(full, population, coherence) on the calculation energy axis `grid` (eV)."""
    d = res["d"] if d is None else d
    full, pop = xm.absorption_probe(grid, res["omega_diag"], res["t_diag"], d, gamma, probe, eps)
    full, pop = xm.gaussian_broaden(grid, full, gauss), xm.gaussian_broaden(grid, pop, gauss)
    return {"full": full, "population": pop, "coherence": full - pop}


def cmd_spectrum(a, cfg):
    vd = a.snap / a.variant
    r = dict(np.load(vd / "result.npz", allow_pickle=True))
    lo, hi, n = a.grid if a.grid else (float(r["omega_diag"].min()) - 5, float(r["omega_diag"].max()) + 5, 2001)
    grid = np.linspace(lo, hi, int(n))
    probe, eps = ("iso", None) if a.probe_pol == "iso" else ("par", [float(x) for x in a.probe_pol.split(",")])
    sp = snapshot_spectrum(r, grid, a.gamma, probe, eps, a.gauss)
    np.savez(vd / "spectrum.npz", energy_calc_eV=grid, probe=a.probe_pol, gamma_eV=a.gamma, gauss_fwhm_eV=a.gauss, **sp)
    print(f"{vd / 'spectrum.npz'}: full/population/coherence on {len(grid)} points ({lo:.1f}-{hi:.1f} eV, calculation axis)")


KEEP = ("SFS_ENERGIES", "SFS_EDIPMOM", "SFS_COEFFICIENTS", "ORIGINAL_OVERLAPS", "HSO_MATRIX_REAL", "HSO_MATRIX_IMAG",
        "SOS_COEFFICIENTS_REAL", "SOS_COEFFICIENTS_IMAG", "SOS_ENERGIES", "CENTER_COORDINATES", "CENTER_LABELS",
        "CENTER_ATNUMS", "BASIS_FUNCTION_IDS", "AO_OVERLAP_MATRIX")


def cmd_slim(a, cfg=None):
    """Rewrite a rassi.h5 with only what read_rassi needs (drops the transition-density datasets)."""
    import h5py
    tmp = a.h5.with_name(a.h5.name + ".slim.tmp")
    with h5py.File(a.h5, "r") as src, h5py.File(tmp, "w") as dst:
        for k, v in src.attrs.items():
            dst.attrs[k] = v
        for k in KEEP:
            if k in src:
                src.copy(k, dst)
        dst.attrs["SLIMMED_BY"] = "xas_bridge.py slim"
    before = a.h5.stat().st_size
    os.replace(tmp, a.h5)
    print(f"{a.h5}: {before / 1e6:.1f} -> {a.h5.stat().st_size / 1e6:.1f} MB")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("from-qm")
    p.add_argument("--qmdir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--restart", type=Path, help="SHARC savedir (default: 'savedir' of QM.in)")
    p.add_argument("--step", type=int)
    p.add_argument("--dt", type=float, default=0.0, help="time step in fs (time_fs = step * dt)")
    p = sub.add_parser("from-traj")
    p.add_argument("--traj", type=Path, required=True)
    p.add_argument("--out", type=Path)
    p.add_argument("--every", type=int, default=1)
    p.add_argument("--tmax", type=float)
    p.add_argument("--only-step", type=int)
    p.add_argument("--restart-dir", type=Path, help="directory with the per-step JobIph files (default TRAJ/restart)")
    p = sub.add_parser("input-a")
    p.add_argument("--snap", type=Path, required=True)
    p = sub.add_parser("input-b")
    p.add_argument("--snap", type=Path, required=True)
    p.add_argument("--probe", required=True, help="probe name in bridge.json 'probes'")
    p.add_argument("--n3", type=int)
    p.add_argument("--ncore", type=int, help="core roots per multiplicity (overrides probe core_roots)")
    p.add_argument("--so", action="store_true")
    p.add_argument("--ras3", choices=["lowest", "element", "hrich", "elements", "list"])
    p.add_argument("--valextra", type=int)
    p.add_argument("--variant")
    p = sub.add_parser("analyze")
    p.add_argument("--snap", type=Path, required=True)
    p.add_argument("--variant", required=True)
    p.add_argument("--soc-signs", action="store_true", help="SHARC phases from SOC only (no SHARC dipoles at this step)")
    p.add_argument("--out", type=Path, help="write result.npz/diagnostics.json here (default: the variant dir)")
    p = sub.add_parser("spectrum")
    p.add_argument("--snap", type=Path, required=True)
    p.add_argument("--variant", required=True)
    p.add_argument("--grid", type=float, nargs=3)
    p.add_argument("--gamma", type=float, default=0.05, help="Lorentzian HWHM (eV)")
    p.add_argument("--gauss", type=float, default=0.0, help="Gaussian FWHM (eV)")
    p.add_argument("--probe-pol", default="iso", help="'iso' or the lab polarization 'x,y,z'")
    p = sub.add_parser("slim")
    p.add_argument("--h5", type=Path, required=True)
    sub.add_parser("example-config")
    for q in sub.choices.values():
        q.add_argument("--config", type=Path, help="bridge.json (default: the built-in example)")
    a = ap.parse_args(argv)
    if a.cmd == "example-config":
        print(json.dumps(EXAMPLE_CONFIG, indent=1))
        return 0
    cfg = load_config(a.config)
    {"from-qm": cmd_from_qm, "from-traj": cmd_from_traj, "input-a": cmd_input_a, "input-b": cmd_input_b,
     "analyze": cmd_analyze, "spectrum": cmd_spectrum, "slim": cmd_slim}[a.cmd](a, cfg)
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import xas_bridge_tests
        sys.exit(xas_bridge_tests.run())
    sys.exit(main())
