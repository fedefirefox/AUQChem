#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OpenMolcas inputs for core XPS of core-excited states (two-site double core holes, Dyson orbitals, signed pump
dipoles) in ONE common RAS partition, so that RASSI accepts every pair of JobMix files, plus the ground-state XPS
background (single core holes from the ground state). AUQChem openmolcas skill; recipe and pitfalls:
references/core_hole_states.md ("Two-site double core holes and Dyson orbitals").

Theory in two lines: RASSI combines only JobIphs with identical partitions INCLUDING the RAS1 hole limit, so the CE,
DCH and ground states of the TR-XPS signal share one partition with up to 2 RAS1 holes; the ground-state XPS
background (GS -> single-core-hole cation) uses the production partition with 1 hole, i.e. its own GS run.

Writes (run them in this order in one directory; each copies its JobMix back to $CurrDir):
  gs_xps.input   ground state in the final-ion partition (RAS1 up to --holes holes, no projection), 1 root, CASPT2
  ce_xps.input   core-excited states: same partition + HEXS 1/1 (removes the no-hole RAS1 occupation; the two-hole neutral
                 states lie ~1 core energy higher, so the low roots keep one hole), SA over --nroots-ce, XMS-CASPT2
  dch.input      final ions: one electron fewer, DEXS 1/1 (removes RAS1 occupations 4 and 3 -> exactly two 1s holes for two
                 1s orbitals in RAS1), spin --spin-dch, SA over --nroots-dch (keep both spin couplings), XMS-CASPT2
  dys.input      RASSI(CE x DCH): EJOB, DYSO, DYSExport <nCE> 0 -> $Project.dys.molden.SF.<i> (Ene = binding energy in Eh,
                 Occup = Dyson intensity) for dyson_coulomb_dipoles.py (ukrmolplus skill)
  mu.input       RASSI(GS x CE): signed ground -> CE transition dipoles in the SAME CE vectors as the Dyson orbitals
                 (rassi.h5 -> SFS_EDIPMOM; read with rassi_h5_table.py). Interference terms need both from one CE JobMix.
  gs1.input      ground state in the production partition (RAS1 up to --holes-ip holes, default 1), 1 root, CASPT2
  ip1.input      single-core-hole cation (GS-XPS final states): one electron fewer, HEXS 1/1, spin --spin-ip,
                 SA over --nroots-ip (one root per core site), XMS-CASPT2
  gsdys.input    RASSI(gs1 x ip1): EJOB, DYSO, DYSExport 1 0 -> Dyson orbitals of the ground-state XPS background
Energies: use the production partition (e.g. RAS1 with 1 hole) for the CE energies if it differs; the 2-hole partition
only supplies the Dyson orbitals and the signed dipoles of the TR-XPS signal.

  python core_xps_inputs.py --gateway gateway.txt --inporb core_start.RasOrb --inactive "3 0 0 0" --ras1 "2 0 0 0" \
      --ras2 "4 3 3 0" --ras3 "0 0 0 0" --nactel 16 --holes 2 --sym-gs 1 --sym-ce 2 --sym-dch 2 --nroots-ce 2 \
      --nroots-dch 3 --supsym "2|1 2|1 3|0|0|0" --frozen "1 0 0 0" --ipea 0.25 --imag 0.5 --out xps \
      [--sym-ip 1 --spin-ip 2 --nroots-ip 2 --holes-ip 1] [--steps gs_xps,ce_xps,dch,dys,mu,gs1,ip1,gsdys]
  python core_xps_inputs.py selftest
  gateway.txt: the molecule-specific &GATEWAY ... &SEWARD block (coordinates, basis, symmetry), used verbatim.
  --supsym: the SUPSYM block, lines separated by '|' (here: 2 groups, active a1 orbitals 2 and 3 locked = both 1s).
Tested 18 Nov 2026: with the published-N2O parameters it reproduced the inputs of the validated runs line by line
(case-studies, Example B); DCH energy within 0.05 eV of the published XMS-CASPT2 value.
Tested 23 Nov 2026: the new gs1/ip1/gsdys steps reproduce the validated ground-state-XPS inputs of the same case line by
line (only the file stems differ: gs1 <-> the production GS run); selftest (structure of all eight inputs).
Provenance: the plugin's earlier five-input generator plus the ip1/gsdys steps of the open-codes TR-XPS project.
"""
import argparse
import os
import sys

STEPS = ("gs_xps", "ce_xps", "dch", "dys", "mu", "gs1", "ip1", "gsdys")


def rasscf(a, sym, spin, nactel, nroots, proj, holes=None):
    ci = f"  CIROot = {nroots} {nroots} 1\n" if nroots > 1 else ""
    sup = "  SUPSYM\n" + "".join(f"  {x}\n" for x in a.supsym.split("|")) if a.supsym else ""
    px = {"HEXS": "  HEXS\n  1\n  1\n", "DEXS": "  DEXS\n  1\n  1\n", None: ""}[proj]
    holes = a.holes if holes is None else holes
    return (f"&RASSCF\n  LUMORB\n  TYPEINDEX\n  Symmetry = {sym}\n  Spin = {spin}\n  NACTel = {nactel} {holes} 0\n"
            f"  Inactive = {a.inactive}\n  RAS1 = {a.ras1}\n  RAS2 = {a.ras2}\n  RAS3 = {a.ras3}\n"
            f"{ci}{sup}{px}  ITERations = 200 100\n  ORBListing = NOTHING\n")


def caspt2(a, nroots):
    ms = f"  XMULtistate = {nroots} {' '.join(str(i + 1) for i in range(nroots))}\n" if nroots > 1 else ""
    return f"&CASPT2\n{ms}  FROZen = {a.frozen}\n  IPEA = {a.ipea}\n  IMAGinary = {a.imag}\n  MAXIter = {a.maxiter}\n"


def build(a) -> dict:
    gw = open(a.gateway).read().rstrip("\n") + "\n"
    inp = f">>> COPY $CurrDir/{a.inporb} INPORB\n"
    cp = lambda what, name: f">>> COPY $Project.{what} $CurrDir/{name}\n"
    roots = lambda n: " ".join(str(i + 1) for i in range(n))
    files = {
        "gs_xps": gw + inp + rasscf(a, a.sym_gs, 1, a.nactel, 1, None) + caspt2(a, 1) + cp("JobMix", "gs_xps.JobMix"),
        "ce_xps": (gw + inp + rasscf(a, a.sym_ce, 1, a.nactel, a.nroots_ce, "HEXS") + cp("rasscf.h5", "ce_xps.rasscf.h5")
                   + caspt2(a, a.nroots_ce) + cp("JobMix", "ce_xps.JobMix")),
        "dch": (gw + inp + rasscf(a, a.sym_dch, a.spin_dch, a.nactel - 1, a.nroots_dch, "DEXS") + cp("rasscf.h5", "dch.rasscf.h5")
                + caspt2(a, a.nroots_dch) + cp("JobMix", "dch.JobMix")),
        "dys": (gw + ">>> COPY $CurrDir/ce_xps.JobMix JOB001\n>>> COPY $CurrDir/dch.JobMix JOB002\n"
                f"&RASSI\n  NrOfJobIphs = 2 {a.nroots_ce} {a.nroots_dch}\n  {roots(a.nroots_ce)}\n"
                f"  {roots(a.nroots_dch)}\n  EJOB\n  DYSO\n  DYSExport\n  {a.nroots_ce} 0\n"
                + cp("rassi.h5", "dys.rassi.h5")),
        "mu": (gw + ">>> COPY $CurrDir/gs_xps.JobMix JOB001\n>>> COPY $CurrDir/ce_xps.JobMix JOB002\n"
               f"&RASSI\n  NrOfJobIphs = 2 1 {a.nroots_ce}\n  1\n  {roots(a.nroots_ce)}\n  EJOB\n"
               + cp("rassi.h5", "mu.rassi.h5")),
        "gs1": (gw + inp + rasscf(a, a.sym_gs, 1, a.nactel, 1, None, holes=a.holes_ip)
                + cp("JobIph", "gs1.JobIph") + cp("rasscf.h5", "gs1.rasscf.h5") + cp("RasOrb", "gs1.RasOrb")
                + caspt2(a, 1) + cp("JobMix", "gs1.JobMix")),
        "ip1": (gw + inp + rasscf(a, a.sym_ip, a.spin_ip, a.nactel - 1, a.nroots_ip, "HEXS", holes=a.holes_ip)
                + cp("rasscf.h5", "ip1.rasscf.h5") + caspt2(a, a.nroots_ip) + cp("JobMix", "ip1.JobMix")),
        "gsdys": (gw + ">>> COPY $CurrDir/gs1.JobMix JOB001\n>>> COPY $CurrDir/ip1.JobMix JOB002\n"
                  f"&RASSI\n  NrOfJobIphs = 2 1 {a.nroots_ip}\n  1\n  {roots(a.nroots_ip)}\n  EJOB\n  DYSO\n  DYSExport\n  1 0\n"
                  + cp("rassi.h5", "gsdys.rassi.h5")),
    }
    return {k: files[k] for k in a.steps.split(",")}


def parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gateway", required=True, help="file with the &GATEWAY ... &SEWARD block")
    ap.add_argument("--inporb", default="core_start.RasOrb", help="starting orbitals in $CurrDir (1s orbitals identified)")
    ap.add_argument("--inactive", required=True)
    ap.add_argument("--ras1", required=True)
    ap.add_argument("--ras2", required=True)
    ap.add_argument("--ras3", default="0 0 0 0")
    ap.add_argument("--nactel", type=int, required=True, help="active electrons of the neutral")
    ap.add_argument("--holes", type=int, default=2, help="max RAS1 holes in the common partition (2 for a DCH)")
    ap.add_argument("--sym-gs", type=int, default=1)
    ap.add_argument("--sym-ce", type=int, required=True)
    ap.add_argument("--sym-dch", type=int, required=True)
    ap.add_argument("--spin-dch", type=int, default=2)
    ap.add_argument("--nroots-ce", type=int, default=2)
    ap.add_argument("--nroots-dch", type=int, default=3)
    ap.add_argument("--sym-ip", type=int, default=1, help="irrep of the single-core-hole cation (GS-XPS background)")
    ap.add_argument("--spin-ip", type=int, default=2)
    ap.add_argument("--nroots-ip", type=int, default=2, help="one root per core site")
    ap.add_argument("--holes-ip", type=int, default=1, help="RAS1 hole limit of the production partition (gs1, ip1)")
    ap.add_argument("--supsym", default=None)
    ap.add_argument("--frozen", default="1 0 0 0")
    ap.add_argument("--ipea", default="0.25")
    ap.add_argument("--imag", default="0.5")
    ap.add_argument("--maxiter", default="300")
    ap.add_argument("--steps", default=",".join(STEPS))
    ap.add_argument("--out", default="xps")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    bad = [s for s in a.steps.split(",") if s not in STEPS]
    if bad:
        raise SystemExit(f"unknown steps {bad}; choose from {STEPS}")
    files = build(a)
    os.makedirs(a.out, exist_ok=True)
    for name, txt in files.items():
        open(os.path.join(a.out, f"{name}.input"), "w").write(txt)
    print("wrote", ", ".join(f"{n}.input" for n in files), "in", a.out, "| run order:", ", ".join(files))
    return 0


def selftest() -> int:
    import tempfile
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    with tempfile.TemporaryDirectory() as td:
        gw = os.path.join(td, "gw.txt")
        open(gw, "w").write("&GATEWAY\n  Coord = geom.xyz\n  Basis = ANO-L-VQZP\n  Group = X Y\n&SEWARD\n")
        out = os.path.join(td, "x")
        main(["--gateway", gw, "--inactive", "3 0 0 0", "--ras1", "2 0 0 0", "--ras2", "4 3 3 0", "--nactel", "16",
              "--sym-ce", "2", "--sym-dch", "2", "--nroots-dch", "3", "--supsym", "2|1 2|1 3|0|0|0", "--out", out])
        r = {s: open(os.path.join(out, f"{s}.input")).read() for s in STEPS}
        check(len(r) == 8, "eight inputs written")
        check("NACTel = 16 2 0" in r["gs_xps"] and "NACTel = 16 2 0" in r["ce_xps"] and "NACTel = 15 2 0" in r["dch"],
              "common 2-hole partition for gs_xps / ce_xps / dch")
        check("NACTel = 16 1 0" in r["gs1"] and "NACTel = 15 1 0" in r["ip1"] and "HEXS" in r["ip1"] and "DEXS" not in r["ip1"],
              "GS-XPS background: 1-hole partition, cation with HEXS")
        check("NrOfJobIphs = 2 1 2" in r["gsdys"] and "DYSExport\n  1 0" in r["gsdys"] and "gs1.JobMix JOB001" in r["gsdys"],
              "gsdys = RASSI(gs1 x ip1) with Dyson export")
        check("XMULtistate = 2 1 2" in r["ip1"] and "Spin = 2" in r["ip1"], "ip1: XMS over 2 doublet roots")
        check(r["ip1"].count("SUPSYM") == 1 and "  1 2\n  1 3\n" in r["ip1"], "SUPSYM lock in every core run")
    print("core_xps_inputs selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    sys.exit(main())
