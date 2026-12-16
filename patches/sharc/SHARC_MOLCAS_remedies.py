#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""SHARC 4.1's OpenMolcas interface ($SHARC/bin/SHARC_MOLCAS.py, loaded unchanged at run time) with three fixes.

This file subclasses SHARC_MOLCAS (part of SHARC, Copyright (c) University of Vienna, GPL-3.0-or-later) and is
therefore distributed under the same licence (https://www.gnu.org/licenses/gpl-3.0.html). No SHARC code is copied
except the reconstruction of the RASSI overlap block, which follows upstream _get_overlaps.

1. _get_overlaps (used by _get_nacdr to align the NAC phase) finds the RASSI block 'OVERLAP MATRIX FOR THE ORIGINAL
   STATES:' with a regex that requires a following '++' line. OpenMolcas v26.06 ends that block with
   '--- Stop Module: rassi', so the regex never matches and every NACDR request dies with IndexError. Here the
   numeric lines after each header are read until the first non-numeric line (both layouts work).
2. A QM job that fails in one of three known ways is rerun with the remedy OpenMolcas prescribes - only that job and
   only after it failed, so every other job and step is exactly as before; each rerun is logged in QM.log and in
   <traj>/prep/qm_remedies.txt (when the savedir is <traj>/restart). At most the listed levels, then the failure
   stands (the runner then stops the trajectory at the second failure of the same step):
    - CASPT2 "Colossal value detected in SIGMA" (near-linear dependence of the first-order basis): CASPT2
      THRESHOLD (ThrsHN, ThrsHS) x10 from the defaults 1e-10, 1e-8, up to 3 times.
    - MCLR "No convergence for perturbation" (gradient response): an explicit &MCLR before &ALASKA with THREshold
      2e-4, then 1e-3, then EXPDimension 2000 (explicit preconditioner; default 100).
    - RASSCF "No convergence after N iterations" (oscillation between SA solutions): every &RASSCF with LEVShift 1.5,
      then 3.0, NOQUne, ITERations 600,100; then a restart of the failing &RASSCF from its own last iterate with
      default settings.
3. Step 0 run as "samestep" on a single point's MOLCAS.<m>.JobIph.0 (coherent-launch protocol): SHARC does not save
   the JobIph of a samestep call, so step 1 would take its overlaps against the single point's states, whose signs
   can differ from this run's (the prepared superposition is scrambled at the first step; check_step1.py catches
   it). At step 0 this run's JobIph files are saved as MOLCAS.<m>.JobIph.0, as SHARC does at every other step.

Use: point QM/runQM.sh at this file instead of $SHARC/bin/SHARC_MOLCAS.py (run_trajectory.slurm: QM_WRAPPER=...);
keep it executable. Needs $SHARC (the SHARC install with bin/SHARC_MOLCAS.py) at run time.
  python3 SHARC_MOLCAS_remedies.py selftest     remedy edits, failure detection and the overlap parser (no SHARC)

Tested 2026-11-23: selftest. Provenance: merges the interface wrappers of two production SHARC/OpenMolcas projects
(remedy ladder validated near dissociation with XMS-CASPT2 gradients; the overlap regex fix found by a small
interface code test with OpenMolcas v26.06). Project-specific stand-in gradients and freeze markers are left out.
"""
import importlib.util
import os
import re
import shutil
import sys
from datetime import datetime

THRESHOLDS = ((1.0e-9, 1.0e-7), (1.0e-8, 1.0e-6), (1.0e-7, 1.0e-5))   # CASPT2 (ThrsHN, ThrsHS)
MCLR_LEVELS = ({"THRESHOLD": "2.0e-04"}, {"THRESHOLD": "1.0e-03"}, {"EXPDIMENSION": "2000"})
LEVEL_SHIFTS = (1.5, 3.0, "restart")                                   # RASSCF level shift (default 0.5), then restart
MESSAGE = "Colossal value detected in SIGMA"
_NUM = re.compile(r"^\s*(-?\d\.\d{8}\s*)+$")


def _read(out: str) -> str:
    try:
        with open(out, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def failure_kind(text: str):
    """The known failure that ended an OpenMolcas run: 'caspt2', 'mclr', 'rasscf' or None (anything else)."""
    if MESSAGE in text:
        return "caspt2"
    if "No convergence for perturbation" in text and re.search(r"Stop Module: mclr .*_RC_NOT_CONVERGED_", text):
        return "mclr"
    if re.search(r"No convergence after\s*\d+\s*iterations", text) and re.search(r"Stop Module: rasscf .*_RC_NOT_CONVERGED_", text):
        return "rasscf"
    return None


def set_threshold(s: str, thr) -> str:
    """THRESHOLD in every &CASPT2 section (replaces an existing one)."""
    s = re.sub(r"(?im)^THRESHOLD\s*\n[^\n]*\n", "", s)
    return re.sub(r"(?im)^(&CASPT2[^\n]*\n)", lambda m: f"{m.group(1)}THRESHOLD\n{thr[0]:.1e} {thr[1]:.1e}\n", s)


def set_mclr(s: str, kw: dict) -> str:
    """An explicit &MCLR with the keywords kw right before the first &ALASKA (replaces one added before)."""
    s = re.sub(r"(?ims)^&MCLR\n(?:[A-Z]+=[^\n]*\n)*\n(?=&ALASKA)", "", s)
    block = "".join(f"{k}={v}\n" for k, v in kw.items())
    return re.sub(r"(?im)^(&ALASKA)", lambda m: f"&MCLR\n{block}\n{m.group(1)}", s, count=1)


def set_rasscf(s: str, shift: float) -> str:
    """Every &RASSCF: LEVShift, quasi-Newton off, 600 macro-iterations (replaces values added before)."""
    s = re.sub(r"(?im)^(LEVSHFT=[^\n]*|NOQUNE)\n", "", s)
    s = re.sub(r"(?im)^ITERATIONS=[^\n]*$", "ITERATIONS=600,100", s)
    return re.sub(r"(?im)^(&RASSCF[^\n]*\n)", lambda m: f"{m.group(1)}LEVSHFT={shift:.1f}\nNOQUNE\n", s)


def restart_rasscf(s: str, k_failed: int, keep: str) -> str:
    """Point the JOBOLD copy of the k-th &RASSCF (the failing one) at its own last iterate; default settings again."""
    s = re.sub(r"(?im)^(LEVSHFT=[^\n]*|NOQUNE)\n", "", s)
    copies = list(re.finditer(r"(?m)^>> COPY (\S+) JOBOLD$", s))
    return s if k_failed >= len(copies) else s[:copies[k_failed].start(1)] + keep + s[copies[k_failed].end(1):]


def _edit(inp: str, fn) -> bool:
    s = _read(inp)
    new = fn(s)
    if new == s:
        return False
    with open(inp, "w", encoding="utf-8") as f:
        f.write(new)
    return True


def _restart_rasscf_file(inp: str) -> bool:
    wd = os.path.dirname(inp)
    k = len(re.findall(r"Stop Module: rasscf .*_RC_ALL_IS_WELL_", _read(os.path.join(wd, "MOLCAS.out"))))
    last, keep = os.path.join(wd, "MOLCAS.JobIph"), os.path.join(wd, "MOLCAS.JobIph.lastiter")
    if not os.path.isfile(last):
        return False
    shutil.copyfile(last, keep)
    return _edit(inp, lambda s: restart_rasscf(s, k, keep))


REMEDIES = {   # kind -> (levels, apply(input_file, level) -> changed?, log text)
    "caspt2": (THRESHOLDS, lambda inp, v: _edit(inp, lambda s: set_threshold(s, v)),
               lambda v: f"CASPT2 linear dependence ('{MESSAGE}'): rerun with THRESHOLD {v[0]:.0e} {v[1]:.0e}"),
    "mclr": (MCLR_LEVELS, lambda inp, v: _edit(inp, lambda s: set_mclr(s, v)),
             lambda v: "MCLR not converged (gradient response): rerun with &MCLR " + " ".join(f"{k}={x}" for k, x in v.items())),
    "rasscf": (LEVEL_SHIFTS, lambda inp, v: _restart_rasscf_file(inp) if v == "restart" else _edit(inp, lambda s: set_rasscf(s, v)),
               lambda v: "RASSCF not converged: rerun from its own last iterate, default level shift, quasi-Newton"
               if v == "restart" else f"RASSCF not converged (oscillation): rerun with LEVSHIFT {v:.1f}, NOQUNE, 600 iterations"),
}


def parse_rassi_overlaps(text: str, states_per_mult):
    """Overlap blocks <old|new> per multiplicity from RASSI output (both the '++' and the v26.06 layout).
    states_per_mult: list of (multiplicity, nstates) in the order of the SPIN=... job sections. numpy array (n, n)."""
    import numpy as np
    nm = sum(n for _, n in states_per_mult)
    ovlp = np.zeros((nm, nm))
    lines = text.split("\n")
    heads = [i for i, ln in enumerate(lines) if "OVERLAP MATRIX FOR THE ORIGINAL STATES:" in ln]
    if len(heads) < len(states_per_mult):
        raise ValueError(f"{len(heads)} RASSI overlap blocks for {len(states_per_mult)} multiplicities")
    off = 0
    for h, (_, n) in zip(heads, states_per_mult):
        vals, k = [], h + 1
        while k < len(lines) and ((not lines[k].strip() and not vals) or _NUM.match(lines[k])):
            vals += [float(x) for x in re.findall(r"-?\d\.\d{8}", lines[k])]; k += 1
        idx = np.tril_indices(2 * n)
        if len(vals) != len(idx[0]):
            raise ValueError(f"RASSI overlap block has {len(vals)} values, expected {len(idx[0])}")
        tmp = -0.5 * np.eye(2 * n)
        tmp[idx] += np.asarray(vals)
        tmp += tmp.T
        ovlp[off:off + n, off:off + n] = tmp[n:, :n]
        off += n
    return ovlp


def _traj_of(savedir: str):
    d = os.path.dirname(os.path.abspath(savedir))
    return d if os.path.isfile(os.path.join(d, "input")) else None


def make_class():
    spec = importlib.util.spec_from_file_location("SHARC_MOLCAS", os.path.join(os.environ["SHARC"], "bin", "SHARC_MOLCAS.py"))
    orig = importlib.util.module_from_spec(spec)
    sys.modules["SHARC_MOLCAS"] = orig
    spec.loader.exec_module(orig)

    class SHARC_MOLCAS(orig.SHARC_MOLCAS):
        def _get_overlaps(self, output_file):
            if not isinstance(output_file, str):
                return super()._get_overlaps(output_file)
            mults = [int(m) for m in re.findall(r"SPIN=(\d+)", output_file)]
            return parse_rassi_overlaps(output_file, [(m, self.QMin.molecule["states"][m - 1]) for m in mults])

        def _note(self, msg: str) -> None:
            self.log.info(f"  {msg}")
            traj = _traj_of(self.QMin.save["savedir"])
            if traj is not None:
                os.makedirs(os.path.join(traj, "prep"), exist_ok=True)
                with open(os.path.join(traj, "prep", "qm_remedies.txt"), "a", encoding="utf-8") as f:
                    f.write(f"{datetime.now():%F %T} step {self.QMin.save['step']}: {msg}\n")

        def run_program(self, workdir, cmd, out, err):
            code = super().run_program(workdir, cmd, out, err)
            used = dict.fromkeys(REMEDIES, 0)
            while code != 0 and (kind := failure_kind(_read(os.path.join(workdir, out)))) is not None:
                levels, apply, what = REMEDIES[kind]
                if used[kind] >= len(levels) or not apply(os.path.join(workdir, "MOLCAS.input"), levels[used[kind]]):
                    break
                self._note(f"{what(levels[used[kind]])} in {os.path.basename(workdir)}")
                used[kind] += 1
                code = super().run_program(workdir, cmd, out, err)
            return code

        def run(self) -> None:
            super().run()
            save = self.QMin.save
            if save["samestep"] and save["step"] == 0 and not self.QMin.resources["dry_run"]:
                master = os.path.join(self.QMin.resources["scratchdir"], "master")
                for f in sorted(os.listdir(master)):
                    if re.fullmatch(r"MOLCAS\.\d+\.JobIph", f):
                        shutil.copy(os.path.join(master, f), os.path.join(save["savedir"], f"{f}.0"))
                        self.log.info(f"  step 0 (samestep): saved this run's {f} as the overlap reference of step 1")

    return SHARC_MOLCAS


def selftest() -> int:
    import tempfile
    import numpy as np
    ok = True

    def check(name, cond):
        nonlocal ok
        print(("ok   " if cond else "FAIL ") + name)
        ok &= bool(cond)

    inp = "&GATEWAY\n&RASSCF\nITERATIONS=200,100\n>> COPY /a/JobIph.1 JOBOLD\n&CASPT2\nXMULTI=all\n&ALASKA\nROOT=2\n"
    s = set_threshold(inp, THRESHOLDS[0]); s2 = set_threshold(s, THRESHOLDS[1])
    check("CASPT2 THRESHOLD added once and replaced", s2.count("THRESHOLD") == 1 and "1.0e-08 1.0e-06" in s2)
    s = set_mclr(inp, MCLR_LEVELS[0]); s2 = set_mclr(s, MCLR_LEVELS[2])
    check("&MCLR before &ALASKA, replaced by the next level", s2.count("&MCLR") == 1 and "EXPDIMENSION=2000\n\n&ALASKA" in s2
          and "THRESHOLD=2.0e-04" not in s2)
    s = set_rasscf(set_rasscf(inp, 1.5), 3.0)
    check("RASSCF level shift replaced, NOQUNE once, 600 iterations", s.count("LEVSHFT") == 1 and "LEVSHFT=3.0" in s
          and s.count("NOQUNE") == 1 and "ITERATIONS=600,100" in s)
    s = restart_rasscf(s, 0, "/w/MOLCAS.JobIph.lastiter")
    check("RASSCF restart from its last iterate", ">> COPY /w/MOLCAS.JobIph.lastiter JOBOLD" in s and "LEVSHFT" not in s)
    check("failure kinds", failure_kind(f"x {MESSAGE} y") == "caspt2"
          and failure_kind("No convergence for perturbation\n--- Stop Module: mclr at ... /rc=_RC_NOT_CONVERGED_") == "mclr"
          and failure_kind("No convergence after 200 iterations\n--- Stop Module: rasscf at x /rc=_RC_NOT_CONVERGED_") == "rasscf"
          and failure_kind("--- Stop Module: alaska /rc=_RC_INTERNAL_ERROR_") is None)
    with tempfile.TemporaryDirectory() as td:
        f = os.path.join(td, "MOLCAS.input")
        with open(f, "w") as g:
            g.write(inp)
        levels, apply, _ = REMEDIES["caspt2"]
        changed = [apply(f, v) for v in levels]
        check("remedy ladder edits the job input at every level", all(changed) and "1.0e-07 1.0e-05" in _read(f))
    # RASSI overlap block, two multiplicities (2 singlets, 1 triplet), both layouts
    rng = np.random.default_rng(2)

    def block(n, M):
        full = np.eye(2 * n); full[n:, :n] = M; full[:n, n:] = M.T
        vals = full[np.tril_indices(2 * n)]
        body = "\n".join("   " + "  ".join(f"{v:.8f}" for v in vals[i:i + 5]) for i in range(0, len(vals), 5))
        return f" OVERLAP MATRIX FOR THE ORIGINAL STATES:\n\n{body}\n"
    M1, M3 = rng.uniform(-1, 1, (2, 2)).round(8), rng.uniform(-1, 1, (1, 1)).round(8)
    for tail in ("\n ++ blah\n", "\n--- Stop Module: rassi at Mon /rc=_RC_ALL_IS_WELL_\n"):
        txt = "SPIN=1\n" + block(2, M1) + tail + "SPIN=3\n" + block(1, M3) + tail
        ov = parse_rassi_overlaps(txt, [(1, 2), (3, 1)])
        check(f"RASSI overlap parser ({tail.split()[0]} layout)", np.allclose(ov[:2, :2], M1) and np.isclose(ov[2, 2], M3[0, 0]))
    print("SHARC_MOLCAS_remedies selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if sys.argv[1:2] == ["selftest"]:
        sys.exit(selftest())
    make_class()().main()
