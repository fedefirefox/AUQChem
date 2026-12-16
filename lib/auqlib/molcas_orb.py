# SPDX-License-Identifier: Apache-2.0
"""OpenMolcas orbital files (INPORB 2.x: RasOrb, ScfOrb, GssOrb ...): read, write, relabel #INDEX, build partitions.

Theory in two lines: an INPORB file stores, per irrep, the MO coefficients (one '* ORBITAL isym iorb' record each),
occupations, one-electron energies and the TypeIndex string (f/i/1/2/3/s/d per MO) that LUMORB + TYPEINDEX reads.
RASSCF only accepts a well-formed #INDEX: exactly ONE '* 1234567890' ruler per irrep, then rows 'k xxxxxxxxxx'.

Usage
    from auqlib import molcas_orb as mo
    orb = mo.read_inporb("x.RasOrb")            # dict: nsym, nbas[], norb[], mos[irrep] (norb x nbas), occ[], one[], index[]
    orb = mo.relabel(orb, {0: "iiiii1222233sss"}) # new TypeIndex string per irrep (checked)
    mo.write_inporb("y.RasOrb", orb)
    order, types = mo.partition(nb, inactive, ras1, ras2, ras3)   # C1 reordering + TypeIndex for a core partition
    python molcas_orb.py counts x.RasOrb        # TypeIndex counts per irrep and the ruler check
    python molcas_orb.py selftest
Inputs/outputs: INPORB files (version 2.0-2.2 read; 2.2 written). Sections other than #ORB/#OCC/#ONE/#INDEX
(#EXTRAS, #OCHR, #UORB, ...) are read and dropped on write, except #UORB/#UOCC (UHF) which are refused.
Pitfall (validated): one ruler per ROW instead of per irrep aborts RASSCF with "Type=4 is UNKNOWN"; an earlier project
relabelling tool wrote exactly that (fixed here).
Tested 23 Nov 2026: selftest (C1 and 3-irrep round trips, ruler count, relabel checks); read/write round trip of a
production RasOrb with 8 irreps reproduced coefficients, occupations and labels exactly.
Provenance: generalised from the RasOrb readers/writers of two projects (C1 only) and a #INDEX relabelling tool.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

TYPES = set("fi123sd")


def _floats(line: str) -> list[float]:
    return [float(x) for x in line.replace("D", "E").split()]


def read_inporb(path) -> dict:
    lines = Path(path).read_text(errors="ignore").splitlines()
    if not lines or not lines[0].startswith("#INPORB"):
        raise ValueError(f"{path}: not an INPORB file")
    version = lines[0].split()[1] if len(lines[0].split()) > 1 else "?"
    sec = {}
    for k, ln in enumerate(lines):
        if ln.startswith("#"):
            sec.setdefault(ln.split()[0], k)
    if "#UORB" in sec:
        raise NotImplementedError(f"{path}: UHF orbital file (#UORB) not supported")
    i = sec["#INFO"]
    body = [ln for ln in lines[i + 1:i + 6] if not ln.startswith("*")]
    info = [int(x) for x in body[0].split()]
    nsym = info[1]
    nbas = [int(x) for x in body[1].split()][:nsym]
    norb = [int(x) for x in body[2].split()][:nsym]
    title = [ln for ln in lines[i + 1:i + 3] if ln.startswith("*")]
    # MO coefficients
    mos = [np.zeros((norb[s], nbas[s])) for s in range(nsym)]
    k = sec["#ORB"] + 1
    for s in range(nsym):
        for o in range(norb[s]):
            while not lines[k].startswith("* ORBITAL"):
                k += 1
            vals = []
            k += 1
            while len(vals) < nbas[s]:
                vals += _floats(lines[k])
                k += 1
            mos[s][o] = vals[:nbas[s]]

    def per_irrep(tag):
        out = [np.zeros(n) for n in norb]
        if tag not in sec:
            return out
        k = sec[tag] + 1
        carry: list[float] = []
        for s in range(nsym):
            vals = carry
            while len(vals) < norb[s]:
                ln = lines[k]
                k += 1
                if ln.startswith("*") or not ln.strip():
                    continue
                if ln.startswith("#"):
                    raise ValueError(f"{path}: section {tag} ended early")
                vals = vals + _floats(ln)
            out[s] = np.array(vals[:norb[s]])
            carry = vals[norb[s]:]
        return out

    occ, one = per_irrep("#OCC"), per_irrep("#ONE")
    index = ["" for _ in range(nsym)]
    nrul = [0] * nsym
    if "#INDEX" in sec:
        k = sec["#INDEX"] + 1
        s = -1
        while k < len(lines) and not (lines[k].startswith("#") and not lines[k].startswith("#INDEX")):
            ln = lines[k]
            k += 1
            if ln.startswith("* 1234567890"):
                if s < 0 or len(index[s]) >= norb[s]:
                    s += 1
                if s < nsym:
                    nrul[s] += 1
                continue
            if ln.startswith("*") or not ln.strip() or s < 0:
                continue
            index[s] += ln[2:].strip() if len(ln) > 2 else ""
            while s < nsym - 1 and len(index[s]) > norb[s]:
                index[s + 1] = index[s][norb[s]:] + index[s + 1]
                index[s] = index[s][:norb[s]]
                s += 1
    return {"version": version, "info": info, "nsym": nsym, "nbas": nbas, "norb": norb, "title": title, "mos": mos,
            "occ": occ, "one": one, "index": index, "rulers": nrul}


def check_index(orb: dict) -> list[str]:
    """Problems of the TypeIndex strings (lengths, characters)."""
    errs = []
    for s, t in enumerate(orb["index"]):
        if t and len(t) != orb["norb"][s]:
            errs.append(f"irrep {s + 1}: {len(t)} type labels for {orb['norb'][s]} orbitals")
        bad = set(t) - TYPES
        if bad:
            errs.append(f"irrep {s + 1}: unknown type labels {sorted(bad)}")
    return errs


def write_inporb(path, orb: dict, title: str = "written by auqlib.molcas_orb") -> None:
    nsym, nbas, norb = orb["nsym"], orb["nbas"], orb["norb"]
    errs = check_index(orb)
    if errs:
        raise ValueError("; ".join(errs))

    def block(vals, fmt, per):
        return ["".join(fmt % v for v in vals[i:i + per]) for i in range(0, len(vals), per)]

    info = list(orb.get("info", [0, nsym, 0]))
    info[1] = nsym
    L = ["#INPORB 2.2", "#INFO", f"* {title}", "".join(f"{v:8d}" for v in info[:3]),
         "".join(f"{v:8d}" for v in nbas), "".join(f"{v:8d}" for v in norb), "#ORB"]
    for s in range(nsym):
        for o in range(norb[s]):
            L.append(f"* ORBITAL{s + 1:5d}{o + 1:5d}")
            L += block(orb["mos"][s][o], "%22.14E", 5)
    L += ["#OCC", "* OCCUPATION NUMBERS"]
    for s in range(nsym):
        L += block(orb["occ"][s], "%22.14E", 5)
    L += ["#ONE", "* ONE ELECTRON ENERGIES"]
    for s in range(nsym):
        L += block(orb["one"][s], "%12.4E", 10)
    if any(orb["index"]):
        L.append("#INDEX")
        for s in range(nsym):
            L.append("* 1234567890")                 # exactly one ruler per irrep
            t = orb["index"][s]
            for b in range(0, len(t), 10):
                L.append(f"{(b // 10) % 10} {t[b:b + 10]}")
    Path(path).write_text("\n".join(L) + "\n")


def relabel(orb: dict, index: dict) -> dict:
    """New TypeIndex strings {irrep (0-based): 'ii1222s...'}; lengths and characters are checked."""
    new = dict(orb)
    new["index"] = list(orb["index"]) if orb["index"] else ["" for _ in range(orb["nsym"])]
    for s, t in index.items():
        new["index"][s] = t
    errs = check_index(new)
    if errs:
        raise ValueError("; ".join(errs))
    return new


def counts(orb: dict) -> list[dict]:
    return [{t: orb["index"][s].count(t) for t in "fi123sd"} for s in range(orb["nsym"])]


def partition(nb: int, inactive, ras1, ras2, ras3, frozen=()) -> tuple[list[int], str]:
    """C1 orbital order frozen|inactive|RAS1|RAS2|RAS3|rest (0-based MO indices of the source) and its TypeIndex."""
    used = list(frozen) + list(inactive) + list(ras1) + list(ras2) + list(ras3)
    if len(set(used)) != len(used):
        raise ValueError("orbital lists overlap")
    if used and (min(used) < 0 or max(used) >= nb):
        raise ValueError("orbital index outside the basis")
    rest = [i for i in range(nb) if i not in set(used)]
    types = ("f" * len(frozen) + "i" * len(inactive) + "1" * len(ras1) + "2" * len(ras2) + "3" * len(ras3)
             + "s" * len(rest))
    return used + rest, types


def from_arrays(C, occ, eps, order, types, title="reordered orbitals") -> dict:
    """C1 orbital dict from MO rows C (nmo x nbas) reordered by `order`, with TypeIndex `types`."""
    C = np.asarray(C)
    order = list(order)
    if sorted(order) != list(range(C.shape[0])):
        raise ValueError("order must be a permutation of all MOs")
    if len(types) != C.shape[0]:
        raise ValueError("one type label per MO")
    return {"info": [0, 1, 0], "nsym": 1, "nbas": [C.shape[1]], "norb": [C.shape[0]], "title": [f"* {title}"],
            "mos": [C[order]], "occ": [np.asarray(occ)[order]], "one": [np.asarray(eps)[order]], "index": [types]}


def selftest() -> int:
    import tempfile
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    rng = np.random.default_rng(1)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # C1 round trip through partition()
        nb = 23
        C = rng.normal(size=(nb, nb))
        order, types = partition(nb, inactive=range(5), ras1=[7], ras2=[5, 6, 8, 9, 10, 11, 12, 13], ras3=[20, 22])
        orb = from_arrays(C, np.r_[np.full(8, 2.0), np.zeros(15)], np.linspace(-20, 3, nb), order, types)
        write_inporb(td / "a.RasOrb", orb)
        txt = (td / "a.RasOrb").read_text()
        check(txt.count("* 1234567890") == 1, "C1: exactly one ruler")
        check(txt.split("#INDEX\n")[1].splitlines()[1:4] == ["0 iiiii12222", "1 222233ssss", "2 sss"], "C1: #INDEX rows")
        back = read_inporb(td / "a.RasOrb")
        check(np.allclose(back["mos"][0], C[order]) and back["index"] == [types] and back["rulers"] == [1],
              "C1: round trip of coefficients and labels")
        # 3 irreps, one empty-ish, OCC continuing on a line (carry) and a #EXTRAS section
        nbas, norb = [4, 12, 1], [4, 12, 1]
        mos = [rng.normal(size=(n, n)) for n in nbas]
        o3 = {"info": [0, 3, 0], "nsym": 3, "nbas": nbas, "norb": norb, "mos": mos,
              "occ": [rng.uniform(0, 2, n) for n in norb], "one": [rng.normal(size=n) for n in norb],
              "index": ["ii2s", "i1222222233s", "s"]}
        write_inporb(td / "b.RasOrb", o3)
        raw = (td / "b.RasOrb").read_text().replace("#ORB", "#EXTRAS\n* junk\n 1.0\n#ORB", 1)
        (td / "b.RasOrb").write_text(raw)
        b = read_inporb(td / "b.RasOrb")
        check(b["rulers"] == [1, 1, 1] and b["index"] == o3["index"], "3 irreps: one ruler each, labels per irrep")
        check(all(np.allclose(x, y) for x, y in zip(b["mos"], mos)) and
              all(np.allclose(x, y, atol=1e-14) for x, y in zip(b["occ"], o3["occ"])), "3 irreps: coefficients, occupations")
        check(counts(b)[1]["2"] == 7 and counts(b)[1]["1"] == 1, "TypeIndex counts")
        try:
            relabel(b, {0: "ii2"})
            check(False, "relabel refuses a wrong length")
        except ValueError:
            check(True, "relabel refuses a wrong length")
        # a file with one ruler per row (the old bug) is still READ correctly, and rewritten with one per irrep
        bad = (td / "a.RasOrb").read_text().replace("1 222233ssss", "* 1234567890\n1 222233ssss")
        (td / "bad.RasOrb").write_text(bad)
        rb = read_inporb(td / "bad.RasOrb")
        check(rb["index"] == [types] and rb["rulers"] == [2], "reads a file with extra rulers (and reports them)")
    print("molcas_orb selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    if len(sys.argv) > 2 and sys.argv[1] == "counts":
        o = read_inporb(sys.argv[2])
        for s, c in enumerate(counts(o)):
            print(f"irrep {s + 1}: norb {o['norb'][s]}  rulers {o['rulers'][s]}  " + " ".join(f"{k}={v}" for k, v in c.items() if v))
        e = check_index(o) + [f"irrep {s + 1}: {n} rulers (want 1)" for s, n in enumerate(o["rulers"]) if o["index"][s] and n != 1]
        print("OK" if not e else "PROBLEMS: " + "; ".join(e))
        sys.exit(0 if not e else 1)
    print(__doc__)
    sys.exit(2)
