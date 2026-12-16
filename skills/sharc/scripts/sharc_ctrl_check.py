#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check the settings SHARC really used (restart.ctrl) for the uninitialised-memory bugs of SHARC 4.1 + gfortran.

  sharc_ctrl_check.py --traj <dir>      exit 0: ok;  1: bad (message);  2: no restart.ctrl yet
  sharc_ctrl_check.py selftest          synthetic restart.ctrl files (good, army_ants garbage, Zhou, layout error)

SHARC 4.1 reads control fields it never (or only by chance) assigns; with a gfortran build they inherit stack
garbage, different in every run (seen in the first 20 trajectories of a production ensemble):
  army_ants              never assigned; any value but 0/1 skips surface hopping entirely (13/20 trajectories: 0 hops)
  phase_correction_algo  default set under a test on calc_overlap before calc_overlap is assigned:
                         0 Akimov (intended), 1 Zhou (its loop can cycle forever: the hang), other = no phase correction
  ktdc_method            harmless with coupling overlap (only used with coupling ktdc), reported only
The patched build (patches/sharc of this plugin: explicit defaults + -finit-local-zero -finit-derived) writes 0.
Positions are found from the labelled lines of restart.ctrl ('! calc_phases', '! hopping_procedure', '! eeom').

Tested 2026-11-23: selftest; production restart.ctrl of a patched-binary SOC trajectory -> ok.
Provenance: identical copies in three production SHARC projects; generalised (no paths) and given a selftest.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path


def read(traj: Path) -> dict | None:
    p = Path(traj) / "restart.ctrl"
    if not p.exists():
        return None
    L = p.read_text().splitlines()
    idx = {tag: next((i for i, ln in enumerate(L) if ln.rstrip().endswith(tag)), None)
           for tag in ("! calc_phases", "! hopping_procedure", "! eeom")}
    if None in idx.values():
        return {"error": "unknown restart.ctrl layout (SHARC version?)"}
    val = lambda i: int(float(L[i].split()[0]))  # noqa: E731
    # calc_phases, killafter, ionization, theodore, track_phase, track_phase_at_zero, phase_correction_algo
    # hopping_procedure, boltzmann_hop, _temperature, _damping, switching_procedure, army_ants
    # coupling, ktdc_method, kmatrix_method, eeom
    try:
        return {"phase_correction_algo": val(idx["! calc_phases"] + 6), "army_ants": val(idx["! hopping_procedure"] + 5),
                "ktdc_method": val(idx["! eeom"] - 2)}
    except (IndexError, ValueError):
        return {"error": "unknown restart.ctrl layout (SHARC version?)"}


def problems(traj: Path) -> list[str] | None:
    c = read(traj)
    if c is None:
        return None
    if "error" in c:
        return [c["error"]]
    out = []
    if c["army_ants"] != 0:
        out.append(f"army_ants={c['army_ants']} (SHARC skipped surface hopping)")
    if c["phase_correction_algo"] != 0:
        out.append(f"phase_correction_algo={c['phase_correction_algo']} "
                   + ("(Zhou: can hang)" if c["phase_correction_algo"] == 1 else "(no phase correction)"))
    return out


def _synthetic(d: Path, pca: int, aa: int, layout_ok: bool = True) -> Path:
    """The labelled neighbourhood of a SHARC 4.1 restart.ctrl (other lines omitted)."""
    lines = ["2", "<trajectory dir>", "0", "0", "2 ! eeom" if layout_ok else "2", "1 ! neom",
             "0 ! calc_phases", "-1", "-1", "-1", "1", "0", f"{pca}",
             "1 ! hopping_procedure", "F", "300.0", "1.0", "1", f"{aa}", "0 ! thermostat"]
    lines.insert(2, "0")             # ktdc_method two lines above '! eeom'
    d.mkdir(parents=True, exist_ok=True)
    (d / "restart.ctrl").write_text("\n".join(f"{x:>12}" if not x.startswith("<") else x for x in lines) + "\n")
    return d


def selftest() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cases = [("good", 0, 0, True, []), ("army", 0, 21845, True, ["army_ants"]), ("zhou", 1, 0, True, ["Zhou"]),
                 ("garbage", 5013, 7, True, ["army_ants", "no phase correction"]), ("layout", 0, 0, False, ["layout"])]
        for name, pca, aa, lay, expect in cases:
            pb = problems(_synthetic(td / name, pca, aa, lay))
            good = pb is not None and len(pb) == len(expect) and all(any(e in p for p in pb) for e in expect)
            print(("ok   " if good else "FAIL ") + f"{name}: {pb}")
            ok &= good
        empty = problems(td / "missing")
        print(("ok   " if empty is None else "FAIL ") + "no restart.ctrl -> None (exit 2)")
        ok &= empty is None
    print("sharc_ctrl_check selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main() -> None:
    if sys.argv[1:2] == ["selftest"]:
        sys.exit(selftest())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--traj", type=Path, required=True)
    a = ap.parse_args()
    pb = problems(a.traj)
    if pb is None:
        raise SystemExit(2)
    if pb:
        print(f"{a.traj.resolve().name}: SHARC control settings uninitialised - {'; '.join(pb)}. "
              "Run with the patched SHARC build ($SHARC_X; patches/sharc).")
        raise SystemExit(1)
    print(f"{a.traj.resolve().name}: SHARC control settings ok (army_ants 0, phase_correction_algo 0 = Akimov)")


if __name__ == "__main__":
    main()
