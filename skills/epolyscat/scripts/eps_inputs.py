#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Generate ePolyScat (E3) photoionization inputs, one per ionized orbital, from a Molden file and a JSON spec.

Theory in two lines: single-channel (frozen-core Koopmans-type) photoionization from one occupied orbital group;
the target is the initial occupation minus one electron in that group, and every dipole-allowed pair
(ScatSym, ScatContSym) is computed, then summed coherently by a final GetCro and dumped by DumpIdy.

Usage
  eps_inputs.py make SPEC.json [--out DIR] [--dry-run]
      writes DIR/<orbital label>/<base>.inp (labels HOMO, HOMO-1, ... or the spec's names) and DIR/manifest.json
      (orbital, group, energy, IPot, symmetry pairs, idy files) for the job array and for eps_parse.py.
  eps_inputs.py orbitals MOLDEN [--deg-tol 1e-5]
      prints the occupied orbital groups (file order, consecutive degenerate orbitals grouped). ePolyScat forms its
      own groups by symmetry type after rotating the orbitals (RotOrb), which can differ for symmetric molecules:
      check this table against the orbital groups ePolyScat echoes in the first smoke run before trusting OrbOcc.
  eps_inputs.py selftest
      synthetic C1 and degenerate Molden files: groups, OrbOcc/OrbOccInit differ by exactly one electron in the
      hole group, Koopmans IPot, the command chain, symmetry-pair validation, refusal of inconsistent specs.
Spec (JSON; keys not listed are refused):
  molden            ABSOLUTE path of the orbital file (or one starting with $pe), written into Convert as given: the
                    run wrapper starts ePolyScat in a temporary folder, so relative paths are refused
  convert_format    'molden' (default; 'molden2006', 'molden2012' or 'g03' as ePolyScat names them). E3.2's Molden
                    readers expect Molpro's layout (fixed formats; 'molden' has no Sym= line); Molden files from
                    PySCF/OpenMolcas are not read correctly as written [literature: E3.2 source, MoldenCnv*.f90; see SKILL.md]
  base              input/output base name (default 'eps')
  orbitals          list of 'HOMO', 'HOMO-<k>' or 1-based occupied group numbers (file order)
  ipot              'koopmans' (default: -orbital energy of the group, eV) or {label: eV}
  fege_eng          FegeEng in eV (required: no silent default)
  lmax, lmaxi, emax LMax, LMaxI, EMax (required)
  scat_eng          list of photoelectron kinetic energies in eV (required)
  ecenter           optional [x, y, z] expansion centre (Angstrom)
  init_sym, init_spin_deg, spin_deg, targ_spin_deg   defaults 'A', 1, 1, 2 (closed-shell neutral, singlet total)
  targ_sym          'A' or {label: sym}  (default 'A', i.e. C1)
  pairs             [[ScatSym, ScatContSym], ...] or {label: [[...], ...]}  (default [['A','A']], C1 only)
  point_group_c1    true (default) -> every symmetry must be 'A'; set false for a symmetric molecule and give
                    targ_sym and pairs per orbital (ePolyScat's labels, e.g. SG, PU, A1, T1U)
  dumpidy           true (default): DumpIdy every .idy file at every scat_eng
  deg_tol           Hartree tolerance for grouping degenerate orbitals (default 1e-5)
Inputs/outputs: Molden ([MO] block with Ene=, Occup=); ePolyScat .inp files + manifest.json.
Tested 2026-12-21: selftest PASS. Not yet used for a production run of the rebuilt E3.2.
Provenance: written for AUQChem; follows the photoionization input pattern of the ePolyScat E3.2 test suite and
replaces per-project input-renaming scripts.
"""
import argparse, json, math, os, pathlib, re, sys, tempfile

HARTREE_EV = 27.211386245988
KEYS = {"molden", "convert_format", "base", "orbitals", "ipot", "fege_eng", "lmax", "lmaxi", "emax", "scat_eng",
        "ecenter", "init_sym", "init_spin_deg", "spin_deg", "targ_spin_deg", "targ_sym", "pairs", "point_group_c1",
        "dumpidy", "deg_tol"}


def read_molden_mos(path):
    """[(energy_Ha, occupation, sym_label)] for the alpha/closed-shell MOs, in file order."""
    mos, inmo, cur = [], False, None
    for line in open(path, errors="replace"):
        s = line.strip()
        if s.startswith("["):
            inmo = s.upper().startswith("[MO]")
            continue
        if not inmo:
            continue
        m = re.match(r"(?i)(Sym|Ene|Spin|Occup)\s*=\s*(\S+)", s)
        if m:
            k = m.group(1).lower()
            if k == "sym":
                cur = {"sym": m.group(2)}; mos.append(cur)
            elif cur is None:
                cur = {"sym": "?"}; mos.append(cur)
            if k == "ene":
                cur["ene"] = float(m.group(2).replace("D", "E"))
            elif k == "spin":
                cur["spin"] = m.group(2).lower()
            elif k == "occup":
                cur["occ"] = float(m.group(2).replace("D", "E"))
            continue
        if re.match(r"^\d+\s+[-+0-9.EeDd]+$", s) and cur is not None and "occ" in cur:
            cur = None                                   # coefficient lines: the next Sym/Ene starts a new MO
    out = []
    for mo in mos:
        if mo.get("spin", "alpha") != "alpha" or "ene" not in mo or "occ" not in mo:
            continue
        out.append((mo["ene"], mo["occ"], mo.get("sym", "?")))
    if not out:
        raise ValueError(f"{path}: no MOs with Ene= and Occup= in an [MO] block")
    return out


def molden_header_keys(path):
    """[(key, value)] of the first orbital header in the [MO] block, in file order (layout check)."""
    keys, inmo = [], False
    for line in open(path, errors="replace"):
        s = line.strip()
        if s.startswith("["):
            if inmo:
                break
            inmo = s.upper().startswith("[MO]"); continue
        m = inmo and re.match(r"(?i)(Sym|Ene|Spin|Occup)\s*=\s*(\S+)", s)
        if m:
            keys.append((m.group(1).lower(), m.group(2)))
        elif inmo and keys:
            break
    return keys


def occupied_groups(mos, deg_tol=1e-5):
    """Occupied orbitals in file order, consecutive orbitals with |dE| < deg_tol grouped (degenerate sets).
    Returns [{'n': size, 'occ': electrons, 'ene': Ha}]; refuses fractional or open-shell occupations."""
    occ = [(e, o) for e, o, _ in mos if o > 1e-6]
    for e, o in occ:
        if abs(o - 2.0) > 1e-6:
            raise ValueError(f"occupation {o} at E={e} Ha: only closed-shell (2.0) initial states are generated")
    groups = []
    for e, o in occ:
        if groups and abs(groups[-1]["ene"] - e) < deg_tol:
            groups[-1]["n"] += 1; groups[-1]["occ"] += 2
        else:
            groups.append({"n": 1, "occ": 2, "ene": e})
    return groups


def resolve_orbital(label, groups):
    """'HOMO' / 'HOMO-k' (by energy, highest first) or a 1-based group number -> 0-based group index."""
    if isinstance(label, int) or str(label).isdigit():
        g = int(label) - 1
        if not 0 <= g < len(groups):
            raise ValueError(f"orbital group {label} outside 1..{len(groups)}")
        return g
    m = re.fullmatch(r"HOMO(?:-(\d+))?", str(label).upper())
    if not m:
        raise ValueError(f"orbital label {label!r}: use HOMO, HOMO-<k> or a group number")
    k = int(m.group(1) or 0)
    order = sorted(range(len(groups)), key=lambda i: -groups[i]["ene"])
    if k >= len(order):
        raise ValueError(f"{label}: only {len(order)} occupied groups")
    return order[k]


def _per(spec_val, label, default):
    if isinstance(spec_val, dict):
        if label not in spec_val:
            raise ValueError(f"no entry for {label} in {spec_val}")
        return spec_val[label]
    return default if spec_val is None else spec_val


INP_LINE_MAX = 256   # ePolyScat reads input lines into CHARACTER(LEN=InpLineL), InpLineL = 256; the rest is dropped


def _wrap_data(lines, width=120):
    """Split long data records (ScatEng, OrbOcc...) into continuation lines: in GetRecords a line that does not start
    with a letter continues the record above (commands too: GetCro reads its file list over all its lines)."""
    out = []
    for x in lines:
        s = x.strip()
        if len(x) <= width or not x.startswith("  ") or s.startswith("#"):
            out.append(x); continue
        body, _, comment = x.partition("#")
        words = body.split()
        cur = "  " + words[0]
        for w in words[1:]:
            if len(cur) + 1 + len(w) > width:
                out.append(cur); cur = "    "
            cur += (" " if not cur.endswith("    ") or cur.strip() else "") + w
        out.append(cur + (("   #" + comment) if comment else ""))
    return out


def check_molden_layout(keys, fmt):
    """E3.2's readers use fixed formats: 'molden'/'molden2006' expect Ene=, Spin=, Occup= (no Sym=) and 'molden2012' a
    numeric Sym= first (Molpro's 1.1). Returns an error text or None. [MoldenCnv*.f90]"""
    if not fmt.startswith("molden") or not keys:
        return None
    first, val = keys[0]
    if fmt in ("molden", "molden2006") and first == "sym":
        return (f"the orbital file has 'Sym= {val}' lines (PySCF/OpenMolcas layout); ePolyScat's '{fmt}' reader expects "
                "Ene=, Spin=, Occup= only and would find no orbitals")
    if fmt == "molden2012" and (first != "sym" or not re.fullmatch(r"[0-9]+\.[0-9]+", val)):
        return f"ePolyScat's 'molden2012' reader expects a numeric 'Sym= 1.1' line first; the file starts with {first}= {val}"
    return None


def build_inputs(spec, run_dir=None):
    """run_dir: absolute folder where the inputs go; the .idy files are written as <run_dir>/<label>/<file>.idy
    (absolute), so they outlive the wrapper's temporary working folder. None: bare names (tests only)."""
    bad = set(spec) - KEYS
    if bad:
        raise ValueError(f"unknown spec keys: {sorted(bad)}")
    for k in ("molden", "orbitals", "fege_eng", "lmax", "lmaxi", "emax", "scat_eng"):
        if k not in spec:
            raise ValueError(f"spec needs {k!r}")
    molden = spec["molden"]
    if not isinstance(molden, str) or not (os.path.isabs(molden) or molden.startswith("$pe")):
        raise ValueError(f"molden {molden!r}: give an absolute path (the run starts in a temporary folder)")
    mpath = molden.replace("$pe", os.environ.get("pe", "$pe"))
    groups = occupied_groups(read_molden_mos(mpath), spec.get("deg_tol", 1e-5))
    c1 = spec.get("point_group_c1", True)
    base = spec.get("base", "eps")
    fmt = spec.get("convert_format", "molden")
    if fmt not in ("molden", "molden2006", "molden2012", "g03"):
        raise ValueError(f"convert_format {fmt!r}")
    bad = check_molden_layout(molden_header_keys(mpath), fmt)
    if bad:
        raise ValueError(f"{molden}: {bad}")
    eng = [float(x) for x in spec["scat_eng"]]
    if not eng or min(eng) <= 0:
        raise ValueError("scat_eng: positive kinetic energies (eV)")
    if float(spec["emax"]) < max(eng):
        raise ValueError(f"EMax {spec['emax']} below the highest ScatEng {max(eng)}")
    out = []
    for label in spec["orbitals"]:
        lab = str(label) if not isinstance(label, int) else f"G{label}"
        g = resolve_orbital(label, groups)
        occ_init = [x["occ"] for x in groups]
        occ_targ = list(occ_init); occ_targ[g] -= 1
        ip = spec.get("ipot", "koopmans")
        ipot = -groups[g]["ene"] * HARTREE_EV if ip == "koopmans" else float(_per(ip, lab, None))
        if ipot <= 0:
            raise ValueError(f"{lab}: IPot {ipot:.3f} eV is not positive (virtual or wrong orbital?)")
        targ = _per(spec.get("targ_sym"), lab, "A")
        pairs = _per(spec.get("pairs"), lab, [["A", "A"]])
        init = spec.get("init_sym", "A")
        if c1 and any(s != "A" for s in [targ, init] + [x for p in pairs for x in p]):
            raise ValueError(f"{lab}: point_group_c1 is true but a symmetry is not 'A'")
        if not c1 and (not isinstance(spec.get("pairs"), dict) or not isinstance(spec.get("targ_sym"), dict)):
            raise ValueError("point_group_c1 false: give targ_sym and pairs per orbital label")
        if len({tuple(p) for p in pairs}) != len(pairs):
            raise ValueError(f"{lab}: duplicate symmetry pairs")
        idy = [f"{base}_{lab}_{p[0]}_{p[1]}.idy".replace("-", "m") for p in pairs]
        if run_dir is not None:
            idy = [os.path.join(os.path.abspath(run_dir), lab, f) for f in idy]
        L = [f"# ePolyScat photoionization input from eps_inputs.py: {lab} (occupied group {g + 1} of {len(groups)}, "
             f"{groups[g]['n']}-fold, E = {groups[g]['ene']:.6f} Ha)",
             f"  LMax   {int(spec['lmax'])}     # maximum l for wave functions",
             f"  LMaxI  {int(spec['lmaxi'])}     # maximum l for the angular grids",
             f"  EMax  {float(spec['emax']):.1f}    # maximum asymptotic energy (eV)",
             f"  FegeEng {float(spec['fege_eng']):.3f}   # energy correction in the fege potential (eV)",
             f"  ScatEng {' '.join(f'{e:g}' for e in eng)}   # photoelectron kinetic energies (eV)"]
        if spec.get("ecenter") is not None:
            L.append("  ECenter " + " ".join(f"{float(x):g}" for x in spec["ecenter"]) + "   # expansion centre (Angstrom)")
        L += [f"  InitSym '{init}'", f"  InitSpinDeg {int(spec.get('init_spin_deg', 1))}",
              "  OrbOccInit " + " ".join(map(str, occ_init)),
              "  OrbOcc     " + " ".join(map(str, occ_targ)),
              f"  SpinDeg {int(spec.get('spin_deg', 1))}", f"  TargSym '{targ}'",
              f"  TargSpinDeg {int(spec.get('targ_spin_deg', 2))}", f"  IPot {ipot:.4f}   # ionization potential (eV)",
              "", f"Convert '{molden}' '{fmt}'", "GetBlms", "ExpOrb"]
        for (ss, sc), f in zip(pairs, idy):
            L += ["", f"  ScatSym     '{ss}'", f"  ScatContSym '{sc}'",
                  f"FileName 'MatrixElements' '{f}' 'REWIND'", "GenFormPhIon", "DipoleOp", "GetPot", "PhIon", "GetCro"]
        L += ["", "GetCro"] + [f"  '{f}'" for f in idy]      # one file per continuation line (GetRecords + list-directed READ)
        if spec.get("dumpidy", True):
            L += [f"DumpIdy '{f}' {e:g}" for f in idy for e in eng]
        L = _wrap_data(L)
        long = [x for x in L if len(x) > INP_LINE_MAX - 6]     # the same margin as eps_parse.py status
        if long:
            raise ValueError(f"{lab}: {len(long)} input line(s) longer than {INP_LINE_MAX - 6} characters (ePolyScat "
                             f"cuts lines at {INP_LINE_MAX} silently; first: {long[0][:60]}...): use a shorter --out folder or base name")
        out.append({"label": lab, "group": g + 1, "group_size": groups[g]["n"], "orbital_energy_Ha": groups[g]["ene"],
                    "ipot_eV": round(ipot, 4), "pairs": pairs, "idy": idy, "text": "\n".join(L) + "\n"})
    return out, groups


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("make"); a.add_argument("spec"); a.add_argument("--out", default="."); a.add_argument("--dry-run", action="store_true")
    a = sub.add_parser("orbitals"); a.add_argument("molden"); a.add_argument("--deg-tol", type=float, default=1e-5)
    sub.add_parser("selftest")
    args = ap.parse_args(argv)
    if args.cmd == "selftest":
        return selftest()
    if args.cmd == "orbitals":
        g = occupied_groups(read_molden_mos(args.molden), args.deg_tol)
        order = sorted(range(len(g)), key=lambda i: -g[i]["ene"])
        name = {i: ("HOMO" if k == 0 else f"HOMO-{k}") for k, i in enumerate(order)}
        print(" group  size  occ   E (Ha)        -E (eV)   label")
        for i, x in enumerate(g):
            print(f"{i + 1:6d} {x['n']:5d} {x['occ']:4d} {x['ene']:12.6f} {-x['ene'] * HARTREE_EV:10.3f}   {name[i]}")
        return 0
    spec = json.load(open(args.spec))
    inputs, groups = build_inputs(spec, run_dir=args.out)
    base = spec.get("base", "eps")
    outdir = pathlib.Path(args.out)
    mpath = outdir / "manifest.json"
    man = json.loads(mpath.read_text()) if mpath.exists() else {"runs": []}
    if "runs" not in man:
        raise SystemExit(f"{mpath}: not an eps_inputs manifest; use a new --out")
    clash = [str(outdir / x["label"] / f"{base}.inp") for x in inputs if (outdir / x["label"] / f"{base}.inp").exists()]
    if clash and not args.dry_run:
        raise SystemExit(f"{clash[0]} exists: inputs are never overwritten (new --out); nothing written")
    run = {"spec": spec, "n_occupied_groups": len(groups), "inputs": []}
    for x in inputs:
        p = outdir / x["label"] / f"{base}.inp"
        run["inputs"].append(dict({k: v for k, v in x.items() if k != "text"}, input=str(p)))
        print(f"{x['label']:8s} group {x['group']:3d} ({x['group_size']}-fold)  IPot {x['ipot_eV']:8.3f} eV  "
              f"{len(x['pairs'])} symmetry pair(s) -> {p}")
        if not args.dry_run:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(x["text"])
    if not args.dry_run:
        man["runs"].append(run)                          # appended: earlier records are kept
        mpath.write_text(json.dumps(man, indent=1))
    return 0


# --------------------------------------------------------------------------------------------- selftest
def _molden(path, mos, layout="molpro"):
    """layout 'molpro': Ene/Spin/Occup (E3.2 'molden'); 'molpro2012': Sym= 1.1 first; 'pyscf': Sym= <label> first."""
    L = ["[Molden Format]", "[Atoms] AU", "O 1 8 0.0 0.0 0.0", "[GTO]", "1 0", "s 1 1.00", "1.0 1.0", "", "[MO]"]
    for i, (e, o, s) in enumerate(mos):
        sym = {"molpro": [], "molpro2012": [f" Sym=     {i + 1}.1"], "pyscf": [f" Sym= {s}"]}[layout]
        L += sym + [f" Ene= {e:.6f}", " Spin= Alpha", f" Occup= {o:.6f}", "   1   0.5000"]
    pathlib.Path(path).write_text("\n".join(L) + "\n")


def selftest():
    ok = True
    def chk(name, cond):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)
    with tempfile.TemporaryDirectory() as td:
        m1 = os.path.join(td, "c1.molden")
        _molden(m1, [(-20.5, 2, "A"), (-1.3, 2, "A"), (-0.70, 2, "A"), (-0.58, 2, "A"), (-0.50, 2, "A"), (0.2, 0, "A")])
        spec = {"molden": m1, "orbitals": ["HOMO", "HOMO-1"], "fege_eng": 13.6, "lmax": 30, "lmaxi": 50,
                "emax": 30.0, "scat_eng": [5, 10], "ecenter": [0.001, 0.002, 0.0015]}
        ins, g = build_inputs(spec)
        chk("5 occupied groups, virtual ignored", len(g) == 5)
        t = ins[0]["text"]
        oi = re.search(r"OrbOccInit (.*)", t).group(1).split(); oo = re.search(r"OrbOcc     (.*)", t).group(1).split()
        chk("HOMO: occupations differ by one electron in group 5",
            oi == ["2"] * 5 and oo == ["2", "2", "2", "2", "1"])
        chk("Koopmans IPot HOMO = 0.50 Ha", abs(ins[0]["ipot_eV"] - 0.5 * HARTREE_EV) < 1e-3)
        chk("HOMO-1 is group 4", ins[1]["group"] == 4)
        order = [l.split()[0] for l in t.splitlines() if l and not l.startswith(" ") and not l.startswith("#")]
        chk("command chain", order[:3] == ["Convert", "GetBlms", "ExpOrb"]
            and order[3:9] == ["FileName", "GenFormPhIon", "DipoleOp", "GetPot", "PhIon", "GetCro"]
            and order[9] == "GetCro" and order.count("DumpIdy") == 2)
        chk("ECenter written", "ECenter 0.001 0.002 0.0015" in t)
        # degenerate set grouped (e.g. a pi pair) -> occupancy 4, hole leaves 3
        m2 = os.path.join(td, "deg.molden")
        _molden(m2, [(-15.0, 2, "SG"), (-0.63, 2, "SG"), (-0.61, 2, "PU"), (-0.61, 2, "PU"), (0.1, 0, "PG")])
        spec2 = {"molden": m2, "orbitals": ["HOMO"], "fege_eng": 15.6, "lmax": 22, "lmaxi": 60, "emax": 50,
                 "scat_eng": [10], "point_group_c1": False, "init_sym": "SG", "targ_sym": {"HOMO": "PU"},
                 "pairs": {"HOMO": [["PU", "SG"], ["PU", "DG"], ["SU", "PG"]]}}
        ins2, g2 = build_inputs(spec2)
        t2 = ins2[0]["text"]
        chk("degenerate pair grouped: OrbOccInit 2 2 4 / OrbOcc 2 2 3",
            "OrbOccInit 2 2 4" in t2 and "OrbOcc     2 2 3" in t2 and ins2[0]["group_size"] == 2)
        chk("3 symmetry pairs, combined GetCro over 3 files", t2.splitlines().count("PhIon") == 3
            and re.search(r"^GetCro\n  '[^'\n]+'\n  '[^'\n]+'\n  '[^'\n]+'\n", t2, re.M) is not None)
        def refuses(s, run_dir=None):
            try:
                build_inputs(s, run_dir=run_dir); return False
            except ValueError:
                return True
        chk("refuses non-A symmetry with point_group_c1", refuses(dict(spec, pairs=[["B1", "A1"]])))
        chk("refuses missing fege_eng", refuses({k: v for k, v in spec.items() if k != "fege_eng"}))
        chk("refuses EMax below ScatEng", refuses(dict(spec, emax=8)))
        chk("refuses unknown key", refuses(dict(spec, lmx=3)))
        chk("refuses HOMO-9 (too deep)", refuses(dict(spec, orbitals=["HOMO-9"])))
        chk("refuses a relative Molden path", refuses(dict(spec, molden="c1.molden")))
        mp = os.path.join(td, "pyscf.molden"); _molden(mp, [(-1.0, 2, "A1"), (-0.5, 2, "B1")], layout="pyscf")
        chk("refuses a Sym=-label Molden file for 'molden' (E3.2 reads no orbitals)", refuses(dict(spec, molden=mp)))
        chk("refuses it for 'molden2012' too (needs numeric Sym=)", refuses(dict(spec, molden=mp, convert_format="molden2012")))
        m12 = os.path.join(td, "m12.molden"); _molden(m12, [(-1.0, 2, "A"), (-0.5, 2, "A")], layout="molpro2012")
        chk("accepts Molpro 2012 layout for 'molden2012'", not refuses(dict(spec, molden=m12, convert_format="molden2012")))
        long_eng = [round(1 + 0.25 * i, 2) for i in range(60)]
        ins4, _ = build_inputs(dict(spec, scat_eng=long_eng, emax=30.0))
        tl = ins4[0]["text"].splitlines()
        i0 = next(i for i, x in enumerate(tl) if x.strip().startswith("ScatEng"))
        cont = []
        for x in tl[i0 + 1:]:
            if x.strip() and not x.strip()[0].isalpha() and not x.strip().startswith("#"):
                cont.append(x)
            else:
                break
        got = [float(w) for x in [tl[i0]] + cont for w in x.split("#")[0].split() if w != "ScatEng"]
        chk("60 ScatEng energies split over continuation lines, all kept, every line <= 256",
            got == long_eng and len(cont) >= 1 and max(map(len, tl)) <= INP_LINE_MAX)
        deep = os.path.join(td, "x" * max(1, 140 - len(td)))   # run_dir ~141 chars whatever TMPDIR: one-line GetCro of 3 files would be > 400
        chk("3 long .idy paths: GetCro continued one file per line, every line <= 250",
            not refuses(dict(spec2, molden=m2), run_dir=deep))
        chk("refuses a single path longer than 250 characters", refuses(dict(spec2, molden=m2), run_dir=os.path.join(td, "z" * 240)))
        ins3, _ = build_inputs(spec, run_dir=os.path.join(td, "abs"))
        chk("idy files absolute under <run_dir>/<label>/", all(os.path.isabs(f) and f.startswith(os.path.join(td, "abs", "HOMO"))
            for f in ins3[0]["idy"]) and f"FileName 'MatrixElements' '{ins3[0]['idy'][0]}'" in ins3[0]["text"])
        m3 = os.path.join(td, "open.molden")
        _molden(m3, [(-1.0, 2, "A"), (-0.4, 1, "A")])
        chk("refuses open-shell initial state", refuses(dict(spec, molden=m3)))
        sp = os.path.join(td, "spec.json"); json.dump(spec, open(sp, "w"))
        rc = main(["make", sp, "--out", os.path.join(td, "run")])
        chk("make writes inputs + manifest", rc == 0 and os.path.exists(os.path.join(td, "run", "HOMO-1", "eps.inp"))
            and json.load(open(os.path.join(td, "run", "manifest.json")))["runs"][0]["n_occupied_groups"] == 5)
        try:
            main(["make", sp, "--out", os.path.join(td, "run")]); chk("never overwrites", False)
        except SystemExit:
            chk("never overwrites", True)
        sp2 = os.path.join(td, "spec2.json"); json.dump(dict(spec, orbitals=["HOMO-2"]), open(sp2, "w"))
        main(["make", sp2, "--out", os.path.join(td, "run")])
        runs = json.load(open(os.path.join(td, "run", "manifest.json")))["runs"]
        chk("manifest keeps earlier records", [r["inputs"][0]["label"] for r in runs] == ["HOMO", "HOMO-2"])
    print("selftest", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
