# AUQChem 1.0.0 — release notes

What changed is in `CHANGELOG.md`; how to maintain the tree is in `skills/auqchem/references/maintainer_guide.md`.
This file records how 1.0 was verified and what is still open.

## How 1.0 was built
Four read-only audits of the pre-release tree (0.3.28) — lessons missing or stale (108 entries), reusable project
scripts (≈ 1,100 files surveyed), the job-submission architecture (21 production failure modes), and wording that
constrained the assistant or depended on non-free software — followed by five workstreams: the job layer; OpenMolcas
and X-ray tools; SHARC, MCTDH, UKRmol+ and workflow tools; lessons in the skill text; integration.

## Test results (23 Nov 2026)
- `tests/run_all.sh` with a Python 3.11 + numpy/scipy/h5py environment: **48 passed, 0 failed, 3 skipped** (need an
  OpenMolcas source checkout, a SHARC 4.1 checkout, or Renormalizer), **2 ENV** (PySCF-dependent tests: the installed
  PySCF build cannot run on the test node's CPU; rerun on a node with a matching build).
- `auqjob selftest`: 86 regression tests against the mock Slurm, at least one per production failure mode F1–F21.
- Integration: the OpenMolcas run wrapper under the real job wrapper (18 checks; found and fixed four interface bugs
  that the separate unit tests could not see), documentation consistency (links, every script named in a SKILL.md
  exists or is marked "pattern, not shipped", SKILL.md sizes), privacy grep over the whole tree.
- All changed Python files parse as Python 3.8 (syntax only; no 3.8 interpreter run).

## Regressions against the production tools on real data (read-only)
| Tool | Result |
|---|---|
| `lib/auqlib/molcas_h5.py` | printed oscillator strengths reproduced to 5e-9 over ≈ 8.6k spin-free and ≈ 115k spin–orbit pairs of a production `rassi.h5` |
| `openmolcas/scripts/core_hole_gate.py` | same verdicts, failure reasons and numbers as the production gate on a pass/fail pair of core runs |
| `openmolcas/scripts/optical_spectrum.py` | spin-free identical; spin–orbit \|ΔE\| ≤ 3.5e-10 eV, \|Δf\| ≤ 7e-13 |
| `openmolcas/scripts/core_xps_inputs.py` | 8/8 validated inputs identical line by line |
| `xray-spectroscopy/scripts/xas_bridge.py analyze` | gate verdicts identical on 132/132 and 300/300 snapshots of two production bridges; oscillator strengths to 5e-17 / 6e-13 |
| `xray-spectroscopy/scripts/wavefunction_grid.py` | Becke charges of a trajectory to 9e-9 e |
| `sharc/scripts/traj_guard.py` | same stop decisions as production on 50/50 spin–orbit trajectories; 21/21 hand-off steps |
| `sharc/scripts/check_step0.py`, `check_step1.py`, `dm_check.py` | same output as the project tools |
| `mctdh/scripts/trxps_detection.py` | the validated published-case result to 7e-16 (relative); previous outputs bit-identical |
| `ukrmolplus/scripts/run_core_se.py` / `ukrphase` | 22/22 generated inputs identical; `dipoles.h5` identical; DIPELM check within 4e-5 |
| `patches/sharc/` | the series applied to a clean upstream export reproduces the production source tree (comments aside) |

## Findings made while building 1.0 (now in the skill text)
- This OpenMolcas build stores the spin–orbit eigenvectors (`SOS_COEFFICIENTS`) as U^H; reading them as Uᵀ keeps |µ| and f
  but conjugates phases (eigen-residual 8e-5 instead of 4e-14). Readers detect the convention.
- Compare printed spin–orbit oscillator strengths in RASSI's file order; re-sorting by energy swaps degenerate partners.
- Grid evaluators must renormalise contracted GTOs as Molcas does (overlap self-check 1e-6 → 1e-15).
- A core block that lost its hole after an orbital change can still show the expected RAS1 occupation; gate on orbital
  identity/energy and the core–valence gap.
- A `>>> COPY` of a missing file is silent and the run still prints "Happy landing"; the run wrapper returns 4.
- Earlier ad-hoc AI-cost accounting used a stale price table (≈ 38 % too high); the shipped cost tool reads a dated
  price file.

## Known limits and what the user decides
- **Job layer:** mock-tested only. Settle the site facts with the canary commandNOW in
  `skills/hpc-s3df/references/auqjob.md` §8 (preempt mode per QoS, `scontrol` behaviour, MaxArraySize, USR1 delivery,
  ssh mode). Switching a running legacy core guard to `auqjob guard` follows §9 (shadow day, then one user-run
  commandNOW with rollback); it is not done by the release.
- **SHARC:** the patch series was dry-run only; build it with `patches/sharc/build_sharc_patched.sh` and run a smoke
  trajectory through the readiness gate before production use of the runner template.
- **Licence:** Apache-2.0 is set; confirm it (and the notice) with the institution's software-release process before a
  public remote, and register in DOE CODE (`NOTICE`).
- **Backlog (1.1):** maintainer guide §6.
