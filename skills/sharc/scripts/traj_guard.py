#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Energy guard (and optional ground-state hand-off) for one SHARC trajectory: stop at the first broken force.

A broken force (a one-step gradient spike, a wrong root, a QM job that converged to another solution) shows up in
the energies of output.lis before it shows up anywhere else. The guard applies SHARC diagnostics.py's criteria
(its defaults, manual section 'diagnostics.py') to every step since step 0 and stops the trajectory at the first
violation; the data up to T_use (the last step before it) stay and enter the ensemble like any other trajectory.

  traj_guard.py --traj DIR [limits]           exit 0: fine (or nothing yet)
                                              exit 1: STOPPED.json written now or earlier (stop SHARC)
                                              exit 2: HANDOFF.json written (stop SHARC, continue on the ground state)
  traj_guard.py --traj DIR --stop REASON      stop for another reason (the same step failed twice: deterministic QM
                                              failure). T_use = last completed step. exit 0
  traj_guard.py --traj DIR --recheck [limits] do the existing data of a stopped trajectory pass these limits (e.g.
                                              after the window was relaxed for the whole ensemble)? exit 0 yes, 1 no;
                                              writes nothing
  traj_guard.py selftest                      synthetic output.lis/output.dat cases, < 1 s

Criteria (eV; step i compared with i-1; a "hop" = change of the active diagonal state, output.lis column 3):
  etot_step   0.1   |Etot(i) - Etot(i-1)|                     (per-step jump rule)
  etot_window 0.2   max(Etot) - min(Etot) since step 0        (drift from t0; implies |Etot(i) - Etot(0)| <= 0.2)
  etot_drift  off   |Etot(i) - Etot(0)|                       (optional, the older single rule)
  ekin_step   0.7   |Ekin(i) - Ekin(i-1)|, steps without a hop (kinetic-energy jump at conserved Etot: a force spike
  epot_step   0.7   |Epot(i) - Epot(i-1)|, steps without a hop  that the total energy alone hides)
  hop_energy  1.0   |Epot(i) - Epot(i-1)|, steps with a hop
  non-finite        nan / Fortran overflow ('*****') in Ekin, Epot or Etot
Limits: defaults < --limits (JSON file or inline JSON object) < explicit --etot-step ... options. --time-cap FS also
stops (continuable) once t >= FS, unless a lifted time-cap record exists (prep/STOPPED_*.json mentioning "time cap").

Hand-off (off unless --handoff GAP_EV,NSTEPS): on MCH state --handoff-state (default 1 = S0) with
E_MCH[1] - E_MCH[0] > GAP_EV (output.dat diagonal, components 0 and 1 in SHARC order: S0 and S1 when singlets come
first) for NSTEPS consecutive steps before any guard violation -> HANDOFF.json (step, t, energies, elements, masses,
geometry and velocities in a.u.) and exit 2. If the guard trips, or --stop is called, while the trajectory is on that
state at T_use, the hand-off is made at T_use as well (STOPPED.json + HANDOFF.json). The ground-state continuation is
the caller's choice (e.g. BOMD); later SHARC steps are not used.

STOPPED.json: reason, kind (energy | stop | time_cap), step, time_fs (first violating step), T_use_fs (=
usable_until_fs), t_last_fs, max_dEtot_eV, step_jump_max_eV, limits_eV, detected.

Tested 2026-11-23: selftest (smooth run, 0.15 eV step -> T_use one step earlier, slow drift through the window,
kinetic jump without hop, large hop, overflow field, recheck with relaxed limits, --stop, time cap, hand-off rule and
guard-on-S0 hand-off); read-only run on a finished production SOC trajectory (no false stop).
Provenance: merges the energy guards of three production SHARC projects (diagnostics.py criteria and recheck from
one, the per-step jump rule from a second, the ground-state hand-off from a third).
"""
from __future__ import annotations

import argparse
import datetime
import io
import json
import math
import os
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
from auqlib.sharc_io import HARTREE_EV, read_lis, read_outdat  # noqa: E402

DEFAULTS = {"etot_step": 0.1, "etot_window": 0.2, "etot_drift": None, "ekin_step": 0.7, "epot_step": 0.7,
            "hop_energy": 1.0}


def now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def violations(r: list[tuple], lim: dict) -> dict | None:
    """First violating step of rows r (read_lis) under limits lim, or None."""
    if not r:
        return None
    e0 = r[0][6]
    lo = hi = e0
    if not all(map(math.isfinite, r[0][4:7])):
        return {"index": 0, "reason": "non-finite energy at step 0"}
    for k in range(1, len(r)):
        (_, _, d0, _, k0, p0, t0e), (_, _, d1, _, k1, p1, e1) = r[k - 1], r[k]
        bad = []
        if not all(map(math.isfinite, (k1, p1, e1))):
            bad.append("non-finite energy in output.lis")
        else:
            lo, hi = min(lo, e1), max(hi, e1)
            hop = d1 != d0
            if lim.get("etot_step") is not None and abs(e1 - t0e) > lim["etot_step"]:
                bad.append(f"Etot step {e1 - t0e:+.3f} eV (limit {lim['etot_step']})")
            if lim.get("etot_window") is not None and hi - lo > lim["etot_window"]:
                bad.append(f"Etot window {hi - lo:.3f} eV since step 0 (limit {lim['etot_window']})")
            if lim.get("etot_drift") is not None and abs(e1 - e0) > lim["etot_drift"]:
                bad.append(f"Etot drift {e1 - e0:+.3f} eV from step 0 (limit {lim['etot_drift']})")
            if not hop and lim.get("ekin_step") is not None and abs(k1 - k0) > lim["ekin_step"]:
                bad.append(f"Ekin step {k1 - k0:+.3f} eV without a hop (limit {lim['ekin_step']})")
            if not hop and lim.get("epot_step") is not None and abs(p1 - p0) > lim["epot_step"]:
                bad.append(f"Epot step {p1 - p0:+.3f} eV without a hop (limit {lim['epot_step']})")
            if hop and lim.get("hop_energy") is not None and abs(p1 - p0) > lim["hop_energy"]:
                bad.append(f"Epot change {p1 - p0:+.3f} eV in a hop (limit {lim['hop_energy']})")
        if bad:
            return {"index": k, "reason": "; ".join(bad)}
    return None


def summary(r: list[tuple]) -> dict:
    e = [x[6] for x in r if math.isfinite(x[6])]
    if not e:
        return {"max_dEtot_eV": None, "step_jump_max_eV": None}
    jumps = [abs(b - a) for a, b in zip(e, e[1:])]
    return {"max_dEtot_eV": round(max(abs(x - e[0]) for x in e), 6), "step_jump_max_eV": round(max(jumps, default=0.0), 6)}


# ----------------------------------------------------------------------------- hand-off
def handoff_index(r, H, state: int, gap: float, nsteps: int, upto: int):
    run = 0
    for k in range(upto):
        h = H.get(r[k][0])
        ok = r[k][3] == state and h is not None and len(h) > 1 and (h[1] - h[0]) * HARTREE_EV > gap
        run = run + 1 if ok else 0
        if run >= nsteps:
            return k
    return None


def write_handoff(d: Path, r, k: int, reason: str, od: dict) -> str:
    st = {s["step"]: s for s in od["steps"]}.get(r[k][0], {})
    hdr = od["header"]
    h = [float(x) for x in st["H"].diagonal().real] if "H" in st else None
    info = {"reason": reason, "step": r[k][0], "t_fs": r[k][1], "mch_state": r[k][3], "Etot_eV": r[k][6],
            "E_mch_au": h, "ezero_au": hdr.get("ezero"),
            "gap_1_0_eV": (h[1] - h[0]) * HARTREE_EV if h and len(h) > 1 else None,
            "elements": hdr.get("elements"), "masses_me": hdr.get("masses"),
            "geometry_bohr": st["geom_bohr"].tolist() if "geom_bohr" in st else None,
            "velocities_au": st["veloc_au"].tolist() if "veloc_au" in st else None, "written": now()}
    if not (d / "HANDOFF.json").exists():
        (d / "HANDOFF.json").write_text(json.dumps(info, indent=1) + "\n")
    g = info["gap_1_0_eV"]
    return f"hand-off ({reason}) at t = {r[k][1]:.1f} fs, step {r[k][0]}" + (f", gap {g:.2f} eV" if g is not None else "")


def mch_diagonals(d: Path) -> tuple[dict, dict]:
    if not (d / "output.dat").exists():
        return {"header": {}, "steps": []}, {}
    od = read_outdat(d / "output.dat")
    return od, {s["step"]: s["H"].diagonal().real for s in od["steps"]}


# ----------------------------------------------------------------------------- main
def parse(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--traj", type=Path, required=True)
    ap.add_argument("--stop", metavar="REASON")
    ap.add_argument("--recheck", action="store_true")
    ap.add_argument("--limits", help="JSON file or inline JSON object with any of " + ", ".join(DEFAULTS))
    for k in DEFAULTS:
        ap.add_argument("--" + k.replace("_", "-"), type=float, dest=k)
    ap.add_argument("--time-cap", type=float, metavar="FS")
    ap.add_argument("--handoff", metavar="GAP_EV,NSTEPS")
    ap.add_argument("--handoff-state", type=int, default=1, help="MCH state of the hand-off (default 1 = S0)")
    return ap.parse_args(argv)


def limits_from(a) -> dict:
    lim = dict(DEFAULTS)
    if a.limits:
        src = a.limits.strip()
        lim.update(json.loads(src if src.startswith("{") else Path(src).read_text()))
    for k in DEFAULTS:
        if getattr(a, k) is not None:
            lim[k] = getattr(a, k)
    return lim


def main(argv=None) -> int:
    a = parse(argv)
    d = a.traj
    lim = limits_from(a)
    r = read_lis(d / "output.lis")
    if a.recheck:
        bad = violations(r, lim)
        print(f"{d.resolve().name}: " + ("passes the limits " + json.dumps(lim) if bad is None else
                                         f"still flagged: {bad['reason']} at t = {r[bad['index']][1]:.1f} fs"))
        return 0 if bad is None else 1
    if (d / "HANDOFF.json").exists() and not a.stop:
        return 2
    if (d / "STOPPED.json").exists():
        return 0 if a.stop else 1
    ho = None
    if a.handoff:
        g, n = a.handoff.split(",")
        ho = (float(g), int(n))
    if a.stop:
        k = len(r) - 1
        info = {"reason": a.stop, "kind": "stop", "step": r[k][0] if r else 0, "time_fs": r[k][1] if r else 0.0,
                "T_use_fs": r[k][1] if r else 0.0}
    else:
        if not r:
            return 0
        bad = violations(r, lim)
        upto = bad["index"] if bad else len(r)
        if ho:
            od, H = mch_diagonals(d)
            kh = handoff_index(r, H, a.handoff_state, ho[0], ho[1], upto)
            if kh is not None:
                print(write_handoff(d, r, kh, f"on MCH state {a.handoff_state} with gap > {ho[0]} eV for {ho[1]} steps",
                                    od))
                return 2
        if bad:
            k = bad["index"]
            info = {"reason": bad["reason"], "kind": "energy", "step": r[k][0], "time_fs": r[k][1],
                    "T_use_fs": r[max(k - 1, 0)][1]}
            k = max(k - 1, 0)
        elif a.time_cap and r[-1][1] >= a.time_cap - 1e-6 and not any(
                "time cap" in p.read_text() for p in (d / "prep").glob("STOPPED_*.json")):
            k = len(r) - 1
            info = {"reason": f"time cap {a.time_cap:g} fs (continuable: lift the cap, keep this file as "
                              "prep/STOPPED_<date>.json)", "kind": "time_cap", "step": r[k][0], "time_fs": r[k][1],
                    "T_use_fs": r[k][1]}
        else:
            return 0
    info["usable_until_fs"] = info["T_use_fs"]
    info["t_last_fs"] = r[-1][1] if r else 0.0
    info.update(summary(r))
    info["limits_eV"] = lim
    info["detected"] = now()
    (d / "STOPPED.json").write_text(json.dumps(info, indent=1) + "\n")
    print(f"{d.resolve().name}: STOPPED - {info['reason']} at t = {info['time_fs']:.1f} fs (step {info['step']}); "
          f"data up to {info['T_use_fs']:.1f} fs are kept")
    if ho and r and r[k][3] == a.handoff_state and info["kind"] != "time_cap":
        od, _ = mch_diagonals(d)
        why = "QM failure" if a.stop else "energy guard"
        print(write_handoff(d, r, k, f"{why} on MCH state {a.handoff_state}, hand-off at T_use", od))
    return 0 if a.stop else 1


# ----------------------------------------------------------------------------- self-test
def _lis(d: Path, rows) -> None:
    from auqlib.sharc_io import write_lis_row
    with open(d / "output.lis", "w") as f:
        f.write("#  Step  Time  diag MCH  kin pot tot\n")
        for i, (sd, sm, ek, ep) in enumerate(rows):
            write_lis_row(f, i, 0.5 * i, sd, sm, ek, ep)


def _run(args) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main([str(x) for x in args])
    return rc, buf.getvalue()


def selftest() -> int:
    import numpy as np
    from auqlib.sharc_io import write_outdat_header, write_outdat_step
    fails = []

    def check(name, cond):
        print(("ok   " if cond else "FAIL ") + name)
        if not cond:
            fails.append(name)

    with tempfile.TemporaryDirectory() as td:
        def fresh(name, rows):
            d = Path(td) / name; d.mkdir(); _lis(d, rows); return d

        smooth = [(2, 2, 0.5 + 0.01 * i, 4.0 - 0.01 * i) for i in range(20)]
        d = fresh("smooth", smooth); rc, _ = _run(["--traj", d])
        check("smooth trajectory passes", rc == 0 and not (d / "STOPPED.json").exists())
        rows = list(smooth); rows[6] = (2, 2, rows[6][2], rows[6][3] + 0.15)
        d = fresh("jump", rows); rc, _ = _run(["--traj", d]); s = json.loads((d / "STOPPED.json").read_text())
        check("0.15 eV step -> STOPPED, T_use one step earlier", rc == 1 and s["step"] == 6 and s["T_use_fs"] == 2.5
              and s["kind"] == "energy")
        rc, _ = _run(["--traj", d]); check("already stopped -> exit 1", rc == 1)
        rc, _ = _run(["--traj", d, "--recheck", "--limits", '{"etot_step": 0.2, "etot_window": 0.5}'])
        check("recheck with relaxed limits passes", rc == 0)
        rc, _ = _run(["--traj", d, "--recheck"]); check("recheck with defaults still flagged", rc == 1)
        d = fresh("drift", [(2, 2, 0.5, 4.0 + 0.03 * i) for i in range(12)]); rc, _ = _run(["--traj", d])
        s = json.loads((d / "STOPPED.json").read_text())
        check("slow drift through the 0.2 eV window", rc == 1 and s["step"] == 7 and "window" in s["reason"])
        d = fresh("drift_old", [(2, 2, 0.5, 4.0 + 0.03 * i) for i in range(12)])
        rc, _ = _run(["--traj", d, "--etot-window", "10", "--etot-drift", "0.2"])
        check("optional drift-from-t0 rule", rc == 1 and "drift" in json.loads((d / "STOPPED.json").read_text())["reason"])
        rows = list(smooth); rows[8] = (2, 2, rows[8][2] + 0.8, rows[8][3] - 0.8)
        d = fresh("ekin", rows); rc, _ = _run(["--traj", d])
        check("kinetic jump at conserved Etot without hop", rc == 1 and "Ekin" in json.loads((d / "STOPPED.json").read_text())["reason"])
        rows = list(smooth); rows[8:] = [(1, 1, x[2] + 0.8, x[3] - 0.8) for x in rows[8:]]
        d = fresh("hop", rows); rc, _ = _run(["--traj", d]); check("0.8 eV hop allowed", rc == 0)
        rows = list(smooth); rows[8:] = [(1, 1, x[2] + 1.2, x[3] - 1.2) for x in rows[8:]]
        d = fresh("bighop", rows); rc, _ = _run(["--traj", d]); check("1.2 eV hop flagged", rc == 1)
        d = fresh("overflow", smooth)
        txt = (d / "output.lis").read_text().splitlines(); f = txt[5].split(); f[4] = "**************"
        txt[5] = " ".join(f); (d / "output.lis").write_text("\n".join(txt) + "\n")
        rc, _ = _run(["--traj", d]); s = json.loads((d / "STOPPED.json").read_text())
        check("overflow field -> non-finite stop", rc == 1 and "non-finite" in s["reason"] and s["step"] == 4)
        d = fresh("stop", smooth); rc, _ = _run(["--traj", d, "--stop", "SHARC exit 1; second failure after step 19"])
        s = json.loads((d / "STOPPED.json").read_text())
        check("--stop: T_use = last step, exit 0", rc == 0 and s["T_use_fs"] == 9.5 and s["kind"] == "stop")
        d = fresh("cap", smooth); rc, _ = _run(["--traj", d, "--time-cap", "9"])
        check("time cap", rc == 1 and json.loads((d / "STOPPED.json").read_text())["kind"] == "time_cap")
        d = fresh("caplifted", smooth); (d / "prep").mkdir()
        (d / "prep" / "STOPPED_x.json").write_text('{"reason": "time cap 9 fs"}')
        rc, _ = _run(["--traj", d, "--time-cap", "9"]); check("lifted time cap not re-applied", rc == 0)

        # hand-off: singlets only (3 MCH states), on S0 (MCH 1), gap 1.5 eV from step 4 on
        def outdat(d, nst, gap_ev):
            n = 3
            with open(d / "output.dat", "w") as f:
                write_outdat_header(f, [n], ["H", "H"], [1837.15, 1837.15], nsteps=nst)
                for k in range(nst):
                    g = gap_ev(k) / HARTREE_EV
                    H = np.diag([0.0, g, g + 0.05]).astype(complex)
                    write_outdat_step(f, k, H, np.eye(n), np.zeros((3, n, n)), np.eye(n), np.eye(n)[0], 1, 1,
                                      np.full((2, 3), 0.1 * k), np.full((2, 3), 1e-4))
        rows = [(1, 1, 0.5 + 0.01 * i, 4.0 - 0.01 * i) for i in range(20)]
        d = fresh("handoff", rows); outdat(d, 20, lambda k: 0.5 if k < 4 else 1.5)
        rc, out = _run(["--traj", d, "--handoff", "1.0,10"]); h = json.loads((d / "HANDOFF.json").read_text()) if (d / "HANDOFF.json").exists() else {}
        check("hand-off rule fires after 10 steps on S0 with gap > 1 eV", rc == 2 and h.get("step") == 13
              and abs(h["gap_1_0_eV"] - 1.5) < 1e-9 and h["geometry_bohr"][0][0] == 1.3 and not (d / "STOPPED.json").exists())
        rc, _ = _run(["--traj", d, "--handoff", "1.0,10"]); check("handed-off trajectory -> exit 2 again", rc == 2)
        rows2 = list(rows); rows2[6] = (1, 1, rows2[6][2], rows2[6][3] + 0.3)
        d = fresh("guard_on_s0", rows2); outdat(d, 20, lambda k: 0.5)
        rc, _ = _run(["--traj", d, "--handoff", "1.0,10"])
        check("guard on S0 -> STOPPED + HANDOFF at T_use", rc == 1 and (d / "HANDOFF.json").exists()
              and json.loads((d / "HANDOFF.json").read_text())["step"] == 5)
        d = fresh("nohandoff", rows); outdat(d, 20, lambda k: 1.5)
        rc, _ = _run(["--traj", d]); check("hand-off off by default", rc == 0)
    print("traj_guard selftest:", "PASS" if not fails else f"FAIL ({len(fails)}: {', '.join(fails)})")
    return 1 if fails else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["selftest"]:
        sys.exit(selftest())
    sys.exit(main())
