#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Signed transition dipoles, energies and oscillator strengths from an OpenMolcas RASSI h5 (the log prints only f).

Theory in two lines: the spin-free matrix SFS_EDIPMOM (3 x n x n, RASSI SF eigenstates, one consistent set of phases)
carries the signs every interference term needs; take all quantities multiplying two interfering paths from ONE set
of vectors. SO dipoles are complex and rebuilt from the SF ones (this build writes SOS_EDIPMOM as zeros).

Usage
  rassi_h5_table.py rassi.h5 [--from 1] [--to 2,3] [--so] [--input-phases] [--log rassi.log] [--json out.json]
                    [--csv out.csv]
    --from/--to     1-based SF (or with --so SO) state indices (default: all others)
    --input-phases  SF dipoles in the phases of the JobIph roots (RASSI eigenstate signs vs inputs undone)
    --log           also print the validation: printed vs recomputed f, hermiticity, detected quirks
  rassi_h5_table.py selftest
Prints E_j - E_i (eV), mu_x, mu_y, mu_z (a.u.; signed real for SF, |mu| and complex parts for SO) and
f = 2/3 dE |mu|^2.
Tested 23 Nov 2026: selftest on a synthetic RASSI file (signed SF values, sign undo, SO table, JSON/CSV). Earlier
version tested 18 Nov 2026 on RASSI(GS x CE) files of a published case; now reads through auqlib.molcas_h5
(validated on a 344-SF/976-SO production file, see that module).
Provenance: the plugin's earlier SF-only table, rebuilt on the merged reader.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
from auqlib import molcas_h5 as mh  # noqa: E402

EH = mh.HARTREE_EV


def table(r, i, js, so=False):
    rows = []
    if so:
        E = r["so_energies_abs"]
        D = mh.so_dipoles(r)
    else:
        E, D = r["sf_energies"], r["sf_dip"]
    for j in js:
        mu = D[:, i, j]
        dE = E[j] - E[i]
        row = dict(i=i + 1, j=j + 1, dE_eV=float(dE * EH), f=float(mh.fosc(abs(dE), mu)))
        if so:
            row["mu_re"] = [float(x) for x in mu.real]
            row["mu_im"] = [float(x) for x in mu.imag]
            row["abs_mu"] = float(np.linalg.norm(mu))
        else:
            row["mu_au"] = [float(x) for x in np.real(mu)]
            row["mult"] = [int(r["mult"][i]), int(r["mult"][j])]
        rows.append(row)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("h5")
    ap.add_argument("--from", dest="i", type=int, default=1)
    ap.add_argument("--to", default=None)
    ap.add_argument("--so", action="store_true")
    ap.add_argument("--input-phases", action="store_true")
    ap.add_argument("--log")
    ap.add_argument("--json")
    ap.add_argument("--csv")
    a = ap.parse_args(argv)
    r = mh.read_rassi(a.h5, undo_sfs_signs=a.input_phases, so=a.so)
    n = len(r["so_energies_abs"]) if a.so else r["nstate"]
    i = a.i - 1
    js = [int(x) - 1 for x in a.to.split(",")] if a.to else [j for j in range(n) if j != i]
    rows = table(r, i, js, a.so)
    if a.so:
        print(f"{'i->j':>8} {'dE (eV)':>10} {'|mu|':>10} {'Re mu_x':>10} {'Re mu_y':>10} {'Re mu_z':>10} {'f':>10}")
        for t in rows:
            print(f"{t['i']:>3}->{t['j']:<4} {t['dE_eV']:10.4f} {t['abs_mu']:10.5f} {t['mu_re'][0]:10.5f} {t['mu_re'][1]:10.5f} "
                  f"{t['mu_re'][2]:10.5f} {t['f']:10.3e}")
    else:
        print(f"{'i->j':>8} {'dE (eV)':>10} {'mu_x':>10} {'mu_y':>10} {'mu_z':>10} {'f':>10}")
        for t in rows:
            print(f"{t['i']:>3}->{t['j']:<4} {t['dE_eV']:10.4f} {t['mu_au'][0]:10.5f} {t['mu_au'][1]:10.5f} {t['mu_au'][2]:10.5f} {t['f']:10.3e}")
    if a.log:
        v = mh.validate(r, a.log)
        print("validation:", json.dumps({k: v[k] for k in v if k != "quirks"}, default=str))
    for q in r["quirks"]:
        print("quirk:", q)
    if a.json:
        json.dump(rows, open(a.json, "w"), indent=1)
    if a.csv:
        with open(a.csv, "w") as fh:
            if a.so:
                fh.write("i,j,dE_eV,abs_mu_au,re_mu_x,re_mu_y,re_mu_z,im_mu_x,im_mu_y,im_mu_z,f\n")
                for t in rows:
                    fh.write(f"{t['i']},{t['j']},{t['dE_eV']:.8f},{t['abs_mu']:.8e},"
                             + ",".join(f"{x:.8e}" for x in t["mu_re"] + t["mu_im"]) + f",{t['f']:.8e}\n")
            else:
                fh.write("i,j,dE_eV,mu_x_au,mu_y_au,mu_z_au,f\n")
                for t in rows:
                    fh.write(f"{t['i']},{t['j']},{t['dE_eV']:.8f}," + ",".join(f"{x:.8e}" for x in t["mu_au"]) + f",{t['f']:.8e}\n")
    return 0


def selftest() -> int:
    import tempfile
    from pathlib import Path
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        t = mh._write_fixture_rassi(td / "x.rassi.h5", so_store="U^H", sos_zero=True)
        main([str(td / "x.rassi.h5"), "--to", "2,5", "--json", str(td / "a.json"), "--csv", str(td / "a.csv")])
        rows = json.load(open(td / "a.json"))
        check(np.allclose(rows[0]["mu_au"], t["D_sfs"][:, 0, 1]) and np.allclose(rows[1]["mu_au"], t["D_sfs"][:, 0, 4]),
              "signed SF dipoles = SFS_EDIPMOM")
        check(abs(rows[1]["f"] - 2 / 3 * (t["E"][4] - t["E"][0]) * np.sum(t["D_sfs"][:, 0, 4] ** 2)) < 1e-12, "f = 2/3 dE |mu|^2")
        main([str(td / "x.rassi.h5"), "--to", "2", "--input-phases", "--json", str(td / "b.json")])
        rb = json.load(open(td / "b.json"))
        check(np.allclose(rb[0]["mu_au"], t["signs"][0] * t["signs"][1] * t["D_sfs"][:, 0, 1]), "--input-phases undoes eigenstate signs")
        main([str(td / "x.rassi.h5"), "--so", "--to", "5", "--json", str(td / "c.json"), "--csv", str(td / "c.csv")])
        rc = json.load(open(td / "c.json"))
        check(abs(rc[0]["abs_mu"] - np.linalg.norm(t["mu_so"][:, 0, 4])) < 1e-10, "SO |mu| from rebuilt SO dipoles")
        check(len(open(td / "a.csv").read().splitlines()) == 3, "CSV written")
    print("rassi_h5_table selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    sys.exit(main())
