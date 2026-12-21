#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read ePolyScat (E3) standard output: DumpIdy dipole matrix elements, GetCro cross sections and beta, run status.

Theory in two lines: DumpIdy prints D[m,l,mu,ip,it] = phase_l * I_raw * sqrt(E_f * a0^2 4pi^2/c), complex, in
sqrt(Mb), with phase_l = sqrt(2/pi) exp(i(l pi/2 - sigma_l)) (Coulomb phase, Z = 1), mu = +1,-1,0 spherical photon
components, ip = 1 length (E_f = photon energy) / 2 velocity (E_f = 1/photon energy), it = target component. Then
sigma = (1/3) sum |D|^2 and beta = A2/A0 exactly as ePolyScat's EVCRO2 (CrossSection.f90), after a coherent sum of
D over all symmetry blocks at one energy (as GetCro with several .idy files does).

Usage
  eps_parse.py status OUT [OUT ...] [--json]
      completion gate per output: DONE only if "Finalize" is the last stage, no "Iterations did not converge"
      warning, no ABSTOP/MPI abort and no echoed input line near 256 characters (cut off: FAILED-INPUT); otherwise
      the last finished stage and the failure class. Exit 0 if all DONE, else 1.
  eps_parse.py parse OUT [--h5 FILE | --json FILE]
      DumpIdy blocks (energies, symmetry labels, scale factors, complex D) and CrossSection blocks (IPot, symmetry
      list, sigma/beta L/M/V per photon energy) to HDF5 (h5py) or JSON; prints a summary.
  eps_parse.py check OUT [--rtol 1e-4]
      gate B: recompute sigma and beta (L, M, V) from the DumpIdy blocks for every CrossSection block whose
      symmetry list and energies are all dumped; compare with ePolyScat's printed values. Exit 1 on any mismatch,
      2 if nothing could be compared.
  eps_parse.py selftest
      CG coefficients, atom-like beta limits (s->p: 2, p->s: 0), a synthetic output in the exact Fortran formats
      (round trip + gate B), status classes. < 1 s, numpy only.
Inputs/outputs: ePolyScat stdout files (the .out written by the job); HDF5/JSON as above.
Tested 2026-12-21: selftest PASS; check PASS on ePolyScat E3.2 tests 12, 15, 31 with DumpIdy added (105 rows = 210
values: sigma and beta in L, M, V).
Provenance: written for AUQChem from the ePolyScat E3.2 sources (RotateIdy.f90 DumpIdy, CrossSection.f90 EVCRO2/
GetThisCro/CrossSection, ModuleSubs.f90 RawPhse); replaces a csplit-based splitter script.
"""
import argparse, json, math, re, sys
from functools import lru_cache

import numpy as np

INP_LINE_MAX = 256   # ePolyScat input buffer (InpLineL); longer lines are cut off silently
TINY = float(np.finfo(np.float64).tiny)   # Fortran TINY(1.0_XR) for XR = double precision
MUVAL = (1, -1, 0)                 # DumpIdy index mu = 1, 2, 3 -> spherical component
FORMS = ("L", "M", "V")            # length, mixed, velocity (ePolyScat itype 1, 2, 3)

# ----------------------------------------------------------------------------------------------- angular algebra
@lru_cache(maxsize=None)
def _fact(n):
    return math.factorial(n)


@lru_cache(maxsize=None)
def cg(j1, m1, j2, m2, j3, m3):
    """Clebsch-Gordan <j1 m1 j2 m2 | j3 m3> (Condon-Shortley), integer j only."""
    if m1 + m2 != m3 or abs(m1) > j1 or abs(m2) > j2 or abs(m3) > j3 or not abs(j1 - j2) <= j3 <= j1 + j2:
        return 0.0
    pre = math.sqrt((2 * j3 + 1) * _fact(j1 + j2 - j3) * _fact(j1 - j2 + j3) * _fact(-j1 + j2 + j3)
                    / _fact(j1 + j2 + j3 + 1))
    pre *= math.sqrt(_fact(j1 + m1) * _fact(j1 - m1) * _fact(j2 + m2) * _fact(j2 - m2) * _fact(j3 + m3) * _fact(j3 - m3))
    s = 0.0
    for k in range(0, j1 + j2 - j3 + 1):
        d = [k, j1 + j2 - j3 - k, j1 - m1 - k, j2 + m2 - k, j3 - j2 + m1 + k, j3 - j1 - m2 + k]
        if min(d) < 0:
            continue
        s += (-1) ** k / np.prod([_fact(x) for x in d])
    return pre * s


def cleb12(j1, j2, m1, m2, j3):
    """ePolyScat CLEB12(J1, J2, M1, M2, J3) = <j1 m1 j2 m2 | j3 m1+m2>."""
    return cg(j1, m1, j2, m2, j3, m1 + m2)


def sigma_beta(DL, DR, lmax):
    """sigma (Mb) and beta from scaled DumpIdy arrays D[m+lmax, l, mu_idx, it] of one form pair (EVCRO2 per it,
    GetThisCro sum over it: sigma = sum sigma_it, beta = sum sigma_it beta_it / sigma)."""
    sig_t, bet_t = [], []
    C112 = math.sqrt(2.0 / 3.0) / (20.0 * math.pi)
    for it in range(DL.shape[-1]):
        idx = [(l, m, MUVAL[k]) for l in range(lmax + 1) for m in range(-l, l + 1) for k in range(3)]
        dl = np.array([DL[m + lmax, l, MUVAL.index(mu), it] for l, m, mu in idx])
        dr = np.array([DR[m + lmax, l, MUVAL.index(mu), it] for l, m, mu in idx])
        a0 = float(np.sum((dl.conj() * dr).real))
        nz = [i for i in range(len(idx)) if abs(dl[i]) > 0 or abs(dr[i]) > 0]
        a2 = 0.0
        for i in nz:
            li, mi, mui = idx[i]
            for j in nz:
                lj, mj, muj = idx[j]
                if mi + mui != mj + muj:
                    continue
                g = cleb12(1, 1, -muj, mui, 2) * cleb12(lj, li, -mj, mi, 2) * cleb12(lj, li, 0, 0, 2)
                if g == 0.0:
                    continue
                re_ = dl[i].real * dr[j].real + dl[i].imag * dr[j].imag
                a2 += re_ * C112 * (-1) ** abs(mui + mj) * g * math.sqrt((2 * li + 1) * (2 * lj + 1))
        a0n = a0 / (12.0 * math.pi)
        sig_t.append(a0 / 3.0)
        with np.errstate(over="ignore", divide="ignore", invalid="ignore"):   # EVCRO2: B = A2 / MAX(A0, TINY)
            bet_t.append(float(np.float64(a2) / max(a0n, TINY)))
    sig = float(sum(sig_t))
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):       # GetThisCro: / MAX(CLMV, TINY)
        beta = float(np.float64(sum(np.float64(s) * b for s, b in zip(sig_t, bet_t))) / max(sig, TINY))
    return sig, beta

# ----------------------------------------------------------------------------------------------- parsing
_ROW = re.compile(r"^\s*-?\d+\s+\d+\s+-?\d\s+\d\s+\d+\s+[-+0-9.E]+\s*[-+0-9.E]+\s*$")


def _row(line):
    """(2I4, 3I3, 2E16.8) -> m, l, mu, ip, it, complex (fixed columns; falls back to split)."""
    try:
        m, l, mu, ip, it = (int(line[0:4]), int(line[4:8]), int(line[8:11]), int(line[11:14]), int(line[14:17]))
        v = complex(float(line[17:33]), float(line[33:49]))
    except ValueError:
        p = line.split()
        m, l, mu, ip, it = map(int, p[:5]); v = complex(float(p[5]), float(p[6]))
    return m, l, mu, ip, it, v


def parse_text(text):
    lines = text.splitlines()
    out = {"records": {}, "dumps": [], "cross": [], "stages": []}
    i, n = 0, len(lines)
    pending_types = []
    while i < n:
        s = lines[i]
        if s.startswith("+ Data Record "):
            k, _, v = s[len("+ Data Record "):].partition(" - ")
            out["records"][k.strip()] = v.strip()
        elif s.startswith("Charge on the molecule (zz) ="):
            out.setdefault("charges", []).append(float(s.split("=")[1]))
        elif s.startswith("Time Now =") and "Delta time" in s:
            out["stages"].append(s.split()[-1])
        elif s.startswith("DumpIdy - dump out phase corrected"):
            d = {"ke": None, "photon": None, "scale": [1.0, 1.0], "corrected": False, "entries": []}
            i += 1
            while i < n and not lines[i].startswith("Time Now") and not lines[i].startswith("+ Command"):
                t = lines[i]
                if t.startswith("Use photoelectron kinetic energy ="):
                    d["ke"] = float(t.split("=")[1].split()[0])
                elif t.startswith("Corresponding photon energy ="):
                    d["photon"] = float(t.split("=")[1].split()[0]); d["corrected"] = True
                elif t.startswith("Scale Factor to square root of Mbarn ="):
                    d["scale"] = [float(x) for x in t.split("=")[1].split()]
                elif t.startswith("Sym Cont =") and "Targ =" in t and not re.search(r"Cont =\s*\d", t):
                    mm = re.match(r"Sym Cont =(.*?)\s+Targ =(.*?)\s+Total =(.*)$", t)
                    e = {"cont": mm.group(1).strip(), "targ": mm.group(2).strip(), "total": mm.group(3).strip()}
                    i += 1                                   # numeric symmetry line
                    i += 1; e["ngroup"] = int(lines[i].split("=")[1].split()[0])
                    e["energy"] = float(lines[i].split("Energy =")[1])
                    i += 1; mm = re.findall(r"=\s*(-?\d+)", lines[i])
                    e["lmax"], e["nrdimtarg"], e["ndiptypes"] = map(int, mm[:3])
                    i += 1                                   # header "   m   l mu ip it Value"
                    rows = []
                    while i + 1 < n and _ROW.match(lines[i + 1]):
                        i += 1; rows.append(_row(lines[i]))
                    L = e["lmax"]
                    D = np.zeros((2 * L + 1, L + 1, 3, 2, e["nrdimtarg"]), complex)
                    for m, l, mu, ip, it, v in rows:
                        D[m + L, l, MUVAL.index(mu), ip - 1, it - 1] = v
                    e["D"] = D
                    d["entries"].append(e)
                i += 1
            out["dumps"].append(d)
            continue
        elif s.startswith("List of matrix element types found"):
            pending_types = []
            j = i + 1
            while j < n and re.match(r"^\s+\d+\s+Cont Sym", lines[j]):
                p = re.match(r"^\s+\d+\s+Cont Sym\s+(\S+)\s+Targ Sym\s+(\S+)\s+Total Sym\s+(\S+)", lines[j])
                pending_types.append((p.group(1), p.group(2), p.group(3))); j += 1
        elif s.startswith("CrossSection - compute photoionization cross section"):
            c = {"types": list(pending_types), "ipot": None, "sigma": {}, "beta": {}}
            i += 1
            while i < n and not lines[i].startswith("Time Now"):
                t = lines[i]
                if t.startswith("Ionization potential (IPot) ="):
                    c["ipot"] = float(t.split("=")[1].split()[0])
                mm = re.match(r"^\s+(Sigma|Beta) (LENGTH|MIXED|VELOCITY)\s+at all energies", t)
                if mm:
                    key = "sigma" if mm.group(1) == "Sigma" else "beta"
                    form = mm.group(2)[0]
                    i += 2; vals = []
                    while i < n and re.match(r"^\s+[-0-9.]+\s+(?:[-+0-9.E]+|[-+]?Infinity|NaN)\s*$", lines[i]):
                        e, v = lines[i].split(); vals.append((float(e), float(v))); i += 1
                    c[key][form] = vals
                    continue
                i += 1
            out["cross"].append(c)
            continue
        i += 1
    out["text_status"] = status_text(text, out["stages"])
    return out


def status_text(text, stages=None):
    if stages is None:
        stages = [l.split()[-1] for l in text.splitlines() if l.startswith("Time Now =")]
    if stages:                                       # DONE only if Finalize is the LAST stage (not an earlier run)
        fin = stages[-1] == "Finalize"
    else:
        fin = bool(re.search(r"Delta time =[^\n]*Finalize\s*$", text.rstrip()))
    st = {"finalized": fin,
          "not_converged": text.count("Iterations did not converge"),
          "abstop": "ABSTOP message is" in text,
          "mpi_abort": bool(re.search(r"MPI_ABORT|mpirun noticed|processes killed|Primary job\s+terminated", text)),
          "last_stage": stages[-1] if stages else None}
    echo = re.search(r"^\+ Start of Input Records\n(.*?)^\+ End of input reached", text, re.S | re.M)
    st["long_input_lines"] = [l[:40] for l in (echo.group(1).splitlines() if echo else []) if len(l) >= INP_LINE_MAX - 6]
    if st["long_input_lines"]:
        st["state"] = "FAILED-INPUT"                 # a line may have been cut at 256 characters
    elif st["finalized"] and not st["not_converged"] and not st["abstop"] and not st["mpi_abort"]:
        st["state"] = "DONE"
    elif st["abstop"]:
        st["state"] = "FAILED-ABSTOP"
    elif st["mpi_abort"]:
        st["state"] = "FAILED-MPI"
    elif st["finalized"] and st["not_converged"]:
        st["state"] = "DONE-UNCONVERGED"
    elif not stages:
        st["state"] = "NO-OUTPUT"
    else:
        st["state"] = "INCOMPLETE"           # wall time, memory kill, or still running: check the scheduler
    return st

# ----------------------------------------------------------------------------------------------- gate B
def recompute(dump_entries, types, ke, tol=1e-6):
    """Coherent sum of the D arrays of the given (cont, targ, total) types at kinetic energy ke; sigma/beta L, M, V."""
    sel = [e for e in dump_entries if (e["cont"], e["targ"], e["total"]) in set(types) and abs(e["energy"] - ke) < tol]
    if {(e["cont"], e["targ"], e["total"]) for e in sel} != set(types):
        return None
    L = max(e["lmax"] for e in sel); nt = sel[0]["nrdimtarg"]
    D = np.zeros((2 * L + 1, L + 1, 3, 2, nt), complex)
    for e in sel:
        l0 = e["lmax"]
        D[L - l0:L + l0 + 1, :l0 + 1] += e["D"]
    res = {}
    for f, (a, b) in zip(FORMS, ((0, 0), (0, 1), (1, 1))):
        res[f] = sigma_beta(D[..., a, :], D[..., b, :], L)
    return res


def check(parsed, rtol=1e-4, atol_beta=2e-4):
    entries = [e for d in parsed["dumps"] if d["corrected"] for e in d["entries"]]
    rows, bad, skipped = [], 0, []
    for ci, c in enumerate(parsed["cross"]):
        if not c["types"] or c["ipot"] is None or "L" not in c["sigma"]:
            continue
        for k, (eph, sL) in enumerate(c["sigma"]["L"]):
            ke = eph - c["ipot"]
            r = recompute(entries, c["types"], ke, tol=2e-4)
            if r is None:
                skipped.append((ci, eph))                # a GetCro value that cannot be rebuilt: never silent
                continue
            for f in FORMS:
                s_ref = c["sigma"][f][k][1]; b_ref = c["beta"][f][k][1]
                s, b = r[f]
                okS = abs(s - s_ref) <= rtol * max(abs(s_ref), 1e-12) + 5e-8
                if not (math.isfinite(b) and math.isfinite(b_ref)):
                    okB = (math.isinf(b) and math.isinf(b_ref) and (b > 0) == (b_ref > 0))   # ill-defined (A0 <= 0)
                else:
                    okB = abs(b - b_ref) <= atol_beta
                bad += (not okS) + (not okB)
                rows.append((ci, eph, f, s_ref, s, b_ref, b, okS and okB))
    return rows, bad, skipped

# ----------------------------------------------------------------------------------------------- output
def to_jsonable(parsed):
    o = {"records": parsed["records"], "status": parsed["text_status"], "cross": parsed["cross"], "dumps": []}
    for d in parsed["dumps"]:
        dd = {k: v for k, v in d.items() if k != "entries"}; dd["entries"] = []
        for e in d["entries"]:
            ee = {k: v for k, v in e.items() if k != "D"}
            nz = np.argwhere(np.abs(e["D"]) > 0)
            L = e["lmax"]
            ee["rows"] = [[int(m) - L, int(l), MUVAL[int(mu)], int(ip) + 1, int(it) + 1,
                           e["D"][m, l, mu, ip, it].real, e["D"][m, l, mu, ip, it].imag] for m, l, mu, ip, it in nz]
            dd["entries"].append(ee)
        o["dumps"].append(dd)
    return o


def write_h5(parsed, path):
    import h5py
    with h5py.File(path, "w") as h:
        h.attrs["source"] = "ePolyScat stdout via eps_parse.py"
        h.attrs["status"] = parsed["text_status"]["state"]
        g = h.create_group("records")
        for k, v in parsed["records"].items():
            g.attrs[k] = v
        for i, d in enumerate(parsed["dumps"]):
            gd = h.create_group(f"dump{i:03d}")
            gd.attrs.update({"ke_eV": d["ke"], "photon_eV": d["photon"] or np.nan, "scale": d["scale"],
                             "corrected": d["corrected"]})
            for j, e in enumerate(d["entries"]):
                ge = gd.create_group(f"{j:03d}_{e['cont']}_{e['targ']}_{e['total']}")
                for k in ("cont", "targ", "total", "ngroup", "energy", "lmax", "nrdimtarg"):
                    ge.attrs[k] = e[k]
                ge.create_dataset("D", data=e["D"])
                ge.attrs["D_axes"] = "m+lmax, l, mu(+1,-1,0), form(length,velocity), target component"
        for i, c in enumerate(parsed["cross"]):
            gc = h.create_group(f"cross{i:03d}")
            gc.attrs["ipot_eV"] = c["ipot"]; gc.attrs["types"] = json.dumps(c["types"])
            for key in ("sigma", "beta"):
                for f, v in c[key].items():
                    gc.create_dataset(f"{key}_{f}", data=np.array(v))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("status"); a.add_argument("out", nargs="+"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("parse"); a.add_argument("out"); a.add_argument("--h5"); a.add_argument("--json")
    a = sub.add_parser("check"); a.add_argument("out"); a.add_argument("--rtol", type=float, default=1e-4)
    a.add_argument("--allow-skip", action="store_true", help="pass although some GetCro values could not be rebuilt")
    sub.add_parser("selftest")
    args = ap.parse_args(argv)
    if args.cmd == "selftest":
        return selftest()
    if args.cmd == "status":
        allok, res = True, {}
        for f in args.out:
            try:
                st = status_text(open(f, errors="replace").read())
            except OSError as ex:
                st = {"state": "NO-OUTPUT", "error": str(ex)}
            res[f] = st; allok &= st["state"] == "DONE"
            if not args.json:
                print(f"{st['state']:18s} last={st.get('last_stage')}  {f}")
        if args.json:
            print(json.dumps(res, indent=1))
        return 0 if allok else 1
    parsed = parse_text(open(args.out, errors="replace").read())
    if args.cmd == "parse":
        st = parsed["text_status"]
        print(f"status {st['state']}; {len(parsed['dumps'])} DumpIdy blocks "
              f"({sum(len(d['entries']) for d in parsed['dumps'])} entries); {len(parsed['cross'])} CrossSection blocks")
        for ci, c in enumerate(parsed["cross"]):
            print(f"  cross{ci:03d}: " + " + ".join("/".join(t) for t in c["types"]))
        if args.h5:
            write_h5(parsed, args.h5); print("wrote", args.h5)
        if args.json:
            json.dump(to_jsonable(parsed), open(args.json, "w"), indent=1, default=float); print("wrote", args.json)
        return 0
    zz = sorted(set(parsed.get("charges", [])))
    if any(abs(z - 1.0) > 1e-9 for z in zz):
        print(f"WARNING: target charge zz = {zz}: DumpIdy applies the Coulomb phase for Z = 1 (RawPhse), GetCro uses the "
              "target charge, so beta can mismatch and the dumped phases are not those of this charge")
    rows, bad, skipped = check(parsed, args.rtol)
    for ci, eph, f, sr, s, br, b, ok in rows:
        print(f"cross{ci:03d} E_ph={eph:10.4f} {f}  sigma {sr:.6e} vs {s:.6e}  beta {br:+.6f} vs {b:+.6f}  "
              f"{'ok' if ok else 'MISMATCH'}")
    if not rows:
        print("gate B: nothing to compare (need DumpIdy of every symmetry block of a GetCro, at its energies)")
        return 2
    for ci, eph in skipped:
        print(f"cross{ci:03d} E_ph={eph:10.4f} NOT CHECKED (no DumpIdy elements for every symmetry block at this energy)")
    ok = bad == 0 and (not skipped or args.allow_skip)
    print(f"gate B: {'PASS' if ok else 'FAIL'} ({len(rows)} comparisons, {bad} mismatches, {len(skipped)} GetCro "
          f"values not checked{' (allowed)' if skipped and args.allow_skip else ''})")
    return 0 if ok else 1

# ----------------------------------------------------------------------------------------------- selftest
def _fmt_row(m, l, mu, ip, it, v):
    return f"{m:4d}{l:4d}{mu:3d}{ip:3d}{it:3d}{v.real:16.8E}{v.imag:16.8E}"


def _synthetic(D_by_sym, ke, ipot, sig_beta):
    """Fake ePolyScat stdout with DumpIdy blocks and one composite CrossSection block, in the exact formats."""
    L = []
    L.append("+ Data Record IPot - %.3f" % ipot)
    L += ["-" * 70, "DumpIdy - dump out phase corrected and properly normalized dynamical coefs", "-" * 70]
    L.append("Use photoelectron kinetic energy =%15.6f eV" % ke)
    L.append("Corresponding photon energy =%15.6f eV" % (ke + ipot))
    L.append("Scale Factor to square root of Mbarn =%16.8E%16.8E" % (1.2, 0.8))
    for (cont, targ, tot), D in D_by_sym.items():
        lm = D.shape[1] - 1
        L += ["", f"Sym Cont ={cont:4s}  Targ ={targ:4s}  Total ={tot:4s}", "Sym Cont =    1  Targ =    1  Total =    1",
              f"NGroup =    1  Energy ={ke:16.8E}", f"LMax ={lm:5d}  nrdimTarg ={D.shape[-1]:5d}  NDipoleMatrixTypes =    1",
              "   m   l mu ip it Value"]
        for it in range(D.shape[-1]):
            for ip in range(2):
                for k in range(3):
                    for l in range(lm + 1):
                        for m in range(-lm, lm + 1):
                            v = D[m + lm, l, k, ip, it]
                            if abs(v) > 1e-8:
                                L.append(_fmt_row(m, l, MUVAL[k], ip + 1, it + 1, v))
    L.append("Time Now =         1.0000  Delta time =         0.1000 End DumpIdy")
    L.append("List of matrix element types found   Number =    %d" % len(D_by_sym))
    for i, (c, t, s) in enumerate(D_by_sym, 1):
        L.append(f"    {i}  Cont Sym {c:6s} Targ Sym {t:6s} Total Sym {s:6s}")
    L += ["-" * 70, "CrossSection - compute photoionization cross section", "-" * 70, "",
          "Ionization potential (IPot) = %11.4f eV" % ipot, "Label -", "Cross section by partial wave      F",
          "Cross Sections for "]
    for key in ("Sigma", "Beta"):                       # FORMAT (/, 5x, a, 1x, a, ' at all energies')
        for f, name in zip(FORMS, ("LENGTH  ", "MIXED   ", "VELOCITY")):
            v = sig_beta[f][0 if key == "Sigma" else 1]
            vs = f"{v:16.8E}" if math.isfinite(v) else f"{'Infinity' if v > 0 else '-Infinity':>16s}"   # gfortran style
            L += ["", f"     {key} {name} at all energies", "      Eng  ", f"{ke + ipot:11.4f}{vs}"]
    L.append("Time Now =         2.0000  Delta time =         0.0029 End CrossSection")
    L.append("Time Now =         2.0001  Delta time =         0.0001 Finalize")
    return "\n".join(L) + "\n"


def selftest():
    ok = True
    def chk(name, cond):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)
    chk("cg <1 0 1 0|2 0> = sqrt(2/3)", abs(cg(1, 0, 1, 0, 2, 0) - math.sqrt(2 / 3)) < 1e-14)
    chk("cg <1 1 1 -1|0 0> = 1/sqrt(3)", abs(cg(1, 1, 1, -1, 0, 0) - 1 / math.sqrt(3)) < 1e-14)
    chk("cg orthonormality j1=2,j2=1", all(abs(sum(cg(2, m1, 1, M - m1, J, M) * cg(2, m1, 1, M - m1, Jp, M)
        for m1 in range(-2, 3)) - (J == Jp)) < 1e-12 for J in (1, 2, 3) for Jp in (1, 2, 3) for M in (-1, 0, 1)))
    # Convention-free atom limit: an s initial state is rotationally invariant, so the l = 1 wave and the rank-1
    # photon index must couple to J = 0: D[l=1, m, mu] ~ <1 m 1 mu|0 0> (m = -mu, sign (-1)^(1-m)). Then beta = 2.
    L = 1
    D = np.zeros((2 * L + 1, L + 1, 3, 2, 1), complex)
    for k, mu in enumerate(MUVAL):
        for m in (-1, 0, 1):
            D[m + L, 1, k, :, 0] = 0.7 * np.exp(0.3j) * math.sqrt(3) * cg(1, m, 1, mu, 0, 0)
    s, b = sigma_beta(D[..., 0, :], D[..., 0, :], L)
    chk(f"s->p (scalar coupling) beta = 2 (got {b:.12f}), sigma = 0.49", abs(b - 2) < 1e-12 and abs(s - 0.49) < 1e-12)
    D2 = np.zeros_like(D); D2[L, 0, 2, :, 0] = 1.0
    chk("p->s beta = 0", abs(sigma_beta(D2[..., 0, :], D2[..., 0, :], L)[1]) < 1e-14)
    # a non-scalar pairing (m = mu, equal weights) is not an s initial state and must not give 2 (sign/pairing guard)
    D3 = np.zeros_like(D)
    for k, mu in enumerate(MUVAL):
        D3[mu + L, 1, k, :, 0] = 1.0
    chk("non-scalar p-wave pairing gives beta != 2", abs(sigma_beta(D3[..., 0, :], D3[..., 0, :], L)[1] - 2) > 1e-3)
    # round trip + gate B on a random two-symmetry synthetic output (coherent sum across blocks)
    rng = np.random.default_rng(7); L = 3
    blocks = {}
    for key in (("A1", "A1", "A1"), ("B1", "A1", "B1")):
        Dr = (rng.normal(size=(2 * L + 1, L + 1, 3, 2, 1)) + 1j * rng.normal(size=(2 * L + 1, L + 1, 3, 2, 1))) * 0.3
        for l in range(L + 1):
            Dr[: L - l, l] = 0; Dr[L + l + 1:, l] = 0
        Dr = np.round(Dr.real, 8) + 1j * np.round(Dr.imag, 8)
        blocks[key] = Dr
    Dsum = sum(blocks.values())
    ref = {f: sigma_beta(Dsum[..., a, :], Dsum[..., b, :], L) for f, (a, b) in zip(FORMS, ((0, 0), (0, 1), (1, 1)))}
    txt = _synthetic(blocks, 10.0, 12.5, ref)
    p = parse_text(txt)
    e0 = p["dumps"][0]["entries"][0]
    chk("round trip: 2 entries, D identical", len(p["dumps"][0]["entries"]) == 2
        and np.allclose(e0["D"], blocks[("A1", "A1", "A1")], atol=1e-8))
    chk("CrossSection parsed (IPot, 2 types, sigma L)", p["cross"][0]["ipot"] == 12.5 and len(p["cross"][0]["types"]) == 2
        and abs(p["cross"][0]["sigma"]["L"][0][1] - ref["L"][0]) < 1e-6 * ref["L"][0])
    rows, bad, skipped = check(p)
    chk(f"gate B on synthetic output ({len(rows)} rows, {bad} bad)", len(rows) == 3 and bad == 0 and not skipped)
    import copy
    p_drop = copy.deepcopy(p); p_drop["dumps"][0]["entries"] = p_drop["dumps"][0]["entries"][:1]
    chk("a GetCro whose blocks are not all dumped is reported as not checked", check(p_drop)[2] != [])
    incoh = sum(sigma_beta(Dx[..., 0, :], Dx[..., 0, :], L)[0] * sigma_beta(Dx[..., 0, :], Dx[..., 0, :], L)[1]
                for Dx in blocks.values()) / sum(sigma_beta(Dx[..., 0, :], Dx[..., 0, :], L)[0] for Dx in blocks.values())
    chk("coherent beta differs from sigma-weighted beta (interference kept)", abs(incoh - ref["L"][1]) > 1e-3)
    chk("status DONE", p["text_status"]["state"] == "DONE")
    app = txt + "Time Now =        30.0000  Delta time =         5.0000 End SolveHomo\n"
    chk("Finalize followed by a later stage is not DONE", status_text(app)["state"] != "DONE")
    cut = txt.replace("+ Start of Input Records\n", "+ Start of Input Records\nGetCro " + "'x' " * 64 + "\n+ End of input reached\n", 1) \
        if "+ Start of Input Records" in txt else "+ Start of Input Records\nGetCro " + "'x' " * 64 + "\n+ End of input reached\n" + txt
    chk("an echoed input line of ~256 characters is FAILED-INPUT", status_text(cut)["state"] == "FAILED-INPUT")
    # mixed form with A0 < 0: EVCRO2 divides by MAX(A0, TINY) -> non-finite beta; parser and gate B must agree
    Dm = np.zeros((2 * L + 1, L + 1, 3, 1), complex); Dm[L, 1, 2, 0] = 1.0; Dm[L, 2, 2, 0] = 0.5
    sm, bm = sigma_beta(Dm, -Dm, L)
    chk("A0 < 0 gives sigma < 0 and non-finite beta as in EVCRO2", sm < 0 and not math.isfinite(bm))
    txt2 = _synthetic(blocks, 10.0, 12.5, dict(ref, M=(ref["M"][0], -math.inf)))
    chk("parser reads -Infinity in a Beta block", any(math.isinf(v) for _, v in parse_text(txt2)["cross"][0]["beta"]["M"]))
    chk("status INCOMPLETE", status_text("Time Now = 1.0 Delta time = 1.0 End SolveHomo\n")["state"] == "INCOMPLETE")
    chk("status FAILED-MPI", status_text("Time Now = 1 Delta time = 1 End GetPot\nmpirun noticed that process\n")["state"] == "FAILED-MPI")
    chk("status DONE-UNCONVERGED", status_text("######## Warning ############ Iterations did not converge ###############\n"
                                               "Time Now = 2 Delta time = 1 Finalize\n")["state"] == "DONE-UNCONVERGED")
    print("selftest", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
