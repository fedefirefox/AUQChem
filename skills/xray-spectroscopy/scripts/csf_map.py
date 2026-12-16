#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""CSF index map between the dynamics CAS' space and the probe VAL (RAS) space, for exact <VAL|CAS'> CI overlaps in the
snapshot bridge (xas_bridge.py).

Theory in two lines: VAL (RAS1 = core shell, RAS2 = the dynamics active orbitals, RAS3 = extra virtuals, max 1 hole /
1 electron) contains CAS' as the CSFs with RAS1 doubly occupied and RAS3 empty, in the same orbitals and with the same
RAS2 GUGA step vector, so <VAL_k|CAS'_j> = sum over matched CSFs of c_VAL c_CAS. The CSF ordering depends only on
the space (electrons, RAS sizes, spin), not on the geometry: build the map ONCE per probe set-up from one pair of
single-root RASSCF runs with `PRWF 0.0` (all CSFs printed) and reuse it at every snapshot.

Usage
  csf_map.py --cas-log cas.log --val-log val.log --nras2 10 --out csfmap_<probe>_r1<n1>_n3<n3>_<S|T>.npz
  csf_map.py selftest
  python: iv, ic, info = csf_map.build(cas_log, val_log, nras2);  O = csf_map.overlap(Cv, Cc, iv, ic)
Inputs: two RASSCF logs with the full CI printout of root 1 (PRWF 0.0). Outputs: npz with iv, ic, n_cas, n_val, n1, n3.
Tested 23 Nov 2026: selftest (synthetic logs: placement offset n1, all CAS' CSFs matched, overlap = permutation).
Production use (22 Nov 2026, a production case): 4950/4950 CAS' CSFs matched, printed coefficients = h5 to 5e-6,
singular values of <VAL|CAS'> 0.97-0.999; maps built that way reproduce the production bridge (xas_bridge.py).
Provenance: a bridge project's csf_map.py (unchanged algorithm; nras2 argument and selftest added).
"""
from __future__ import annotations

import argparse
import re
import sys

import numpy as np


def printed_csfs(log) -> dict:
    """{csf index (0-based): occupation/spin string} from the first `PRWF 0.0` CI printout (root 1) of a RASSCF log."""
    txt = open(log, errors="ignore").read()
    i = txt.find("printout of CI-coefficients larger than  0.00 for root  1")
    if i < 0:
        raise SystemExit(f'{log}: no "PRWF 0.0" printout for root 1')
    j = txt.find("printout of CI-coefficients", i + 10)
    rows = re.findall(r"^\s+(\d+)\s+\([^)]*\)\s+([0-9ud]+)\s+-?[\d.]+\s+[\d.]+", txt[i:j if j > 0 else None], re.M)
    return {int(a) - 1: b for a, b in rows}


def build(cas_log, val_log, nras2: int = 10):
    cas, val = printed_csfs(cas_log), printed_csfs(val_log)
    L = len(next(iter(val.values())))
    key = {s: k for k, s in cas.items()}
    s0 = val[0]
    for n1 in range(0, L - nras2 + 1):
        if s0[:n1] == "2" * n1 and set(s0[n1 + nras2:]) <= {"0"} and s0[n1:n1 + nras2] in key:
            break
    else:
        raise SystemExit("cannot place the CAS' strings inside the VAL strings")
    iv, ic = [], []
    for kv, s in val.items():
        if s[:n1] == "2" * n1 and set(s[n1 + nras2:]) <= {"0"} and s[n1:n1 + nras2] in key:
            iv.append(kv)
            ic.append(key[s[n1:n1 + nras2]])
    if len(ic) != len(cas):
        raise SystemExit(f"matched {len(ic)} of {len(cas)} CAS' CSFs")
    return np.array(iv), np.array(ic), dict(n_cas=len(cas), n_val=len(val), n1=n1, n3=L - n1 - nras2)


def overlap(Cv, Cc, iv, ic):
    """O[k, j] = <VAL_k | CAS'_j> from CI vectors (roots x CSF) and the index map."""
    return Cv[:, iv] @ Cc[:, ic].T


def _fake_log(path, strings):
    lines = ["  printout of CI-coefficients larger than  0.00 for root  1",
             "     conf/sym  111111   Coeff  Weight"]
    for k, s in enumerate(strings):
        lines.append(f"     {k + 1:6d}  (  1)  {s}   0.10000 0.01000")
    lines.append("  printout of CI-coefficients larger than  0.00 for root  2")
    open(path, "w").write("\n".join(lines) + "\n")


def selftest() -> int:
    import itertools
    import tempfile
    from pathlib import Path
    ok = True
    cas = ["".join(p) for p in itertools.product("2ud0", repeat=3) if p.count("2") * 2 + p.count("u") + p.count("d") == 4][:9]
    val = []
    for s in cas[::-1]:                              # CAS' strings inside VAL: RAS1 '2', RAS3 '0', reversed order
        val.append("2" + s + "0")
    val += ["u" + cas[0] + "u", "d" + cas[1] + "u"]  # hole/particle CSFs (no CAS' partner)
    rng = np.random.default_rng(0)
    rng.shuffle(val)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        _fake_log(td / "cas.log", cas)
        _fake_log(td / "val.log", val)
        iv, ic, info = build(td / "cas.log", td / "val.log", nras2=3)
        good = info["n1"] == 1 and info["n3"] == 1 and len(ic) == len(cas) == info["n_cas"]
        print(("PASS" if good else "FAIL") + f" map: n1 {info['n1']}, n3 {info['n3']}, {len(ic)}/{info['n_cas']} CAS' CSFs matched")
        ok = ok and good
        Cc = np.eye(len(cas))                        # CAS' roots = single CSFs
        Cv = np.zeros((len(cas), len(val)))
        for j, s in enumerate(cas):                  # VAL root j = the VAL CSF of CAS' CSF j
            Cv[j, val.index("2" + s + "0")] = 1.0
        O = overlap(Cv, Cc, iv, ic)
        good = np.allclose(O, np.eye(len(cas)))
        print(("PASS" if good else "FAIL") + " <VAL|CAS'> = identity for matched single-CSF roots")
        ok = ok and good
    print("csf_map selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cas-log", required=True)
    ap.add_argument("--val-log", required=True)
    ap.add_argument("--nras2", type=int, required=True, help="number of RAS2 (dynamics active) orbitals")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    iv, ic, info = build(a.cas_log, a.val_log, a.nras2)
    np.savez(a.out, iv=iv, ic=ic, **info)
    print(a.out, info)
