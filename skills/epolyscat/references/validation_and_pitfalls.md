# Validation gates and failure classes for ePolyScat runs

Tags as in [SKILL.md](../SKILL.md).

## 1. The gates
| Gate | Evidence | Tool |
|---|---|---|
| A: build | the 32-test suite reproduces the reference outputs (setup_and_build.md §6) | `make testall` + own numeric comparison |
| completion | every output DONE (Finalize; no non-converged iteration; no ABSTOP; no MPI abort) | `eps_parse.py status` |
| orbitals | ePolyScat's echoed point group, orbital groups and energies equal the SCF program's; `OrbOcc` hole in the intended group | `eps_inputs.py orbitals` vs the output |
| B: dipoles | σ and β (L, M, V) rebuilt from DumpIdy equal GetCro (rtol 1e-4, β 2e-4) for every combined GetCro | `eps_parse.py check` |
| C: convergence | σ and β stable under LMax, LMaxI, EMax (and ECenter for C1); features do not move | parameter scan |
| cross-check | where the physics needs it: UKRmol+ on the same orbital, or the published reference | ukrmolplus skill |
A gate is a requirement for evidence, not a cage: skipping one needs a stated reason in the project's DECISIONS file.

## 2. Completion classes (`eps_parse.py status`)
| State | Meaning | Action |
|---|---|---|
| DONE | Finalize reached, no warnings | parse, gate B |
| DONE-UNCONVERGED | finished, but an iteration did not converge | rerun with more LMax/LMaxI or a shifted energy; never use silently |
| INCOMPLETE | stopped after some stage | check the scheduler (wall time, memory); split energies or raise resources |
| FAILED-MPI | an MPI rank aborted | read the backtrace; a deterministic crash is a code/build problem, not a resubmit |
| FAILED-INPUT | an echoed input line is ~256 characters long: probably cut off (ePolyScat drops the rest silently) | shorten paths or split the data record onto continuation lines; rerun |
| FAILED-ABSTOP | an internal consistency check stopped the run | input problem (occupations, symmetry); fix, do not resubmit |
| NO-OUTPUT | nothing written | the job never started or the wrapper failed |
[general guidance] Budget the wall time and memory per rank from a smoke run at the production LMax/LMaxI: cost
grows steeply with LMax, most for low-symmetry (C1) systems.

## 3. Things that silently give wrong numbers
- A missing symmetry pair (σ too small, β wrong) → the generator writes all given pairs; check that every pair gave
  matrix elements in the first run.
- β of the combined observable computed as a σ-weighted mean of per-symmetry β (interference lost) → use the combined
  GetCro or `eps_parse.py` (coherent sum).
- Mixed-form β where A0 ≤ 0 (plane-wave runs) → use L and V.
- Raw (unscaled) DumpIdy elements mistaken for scaled ones (no IPot record) → `check` skips them; the parser records
  `corrected`.
- Old binaries or wrappers: an old binary that no longer loads is obvious; a wrapper that `eval`s the input is not.

## 4. Benchmarks and cross-checks
- The shipped E3.2 test suite (gate A) covers photoionization (e.g. N₂ 3σg⁻¹ in test12, CH₄ 1t₂⁻¹ with a degenerate
  target in test15, an atom in test31), elastic scattering (e.g. CH₄, SiH₄, SF₆), resonance search and orbital output.
- ukrmolplus benchmarks against ePolyScat references (CH₄ C 1s test34 of a later E3 release; N₂ 3σg) and its phase
  mapping: ukrmolplus `validation_and_pitfalls.md` §4 and `conventions_and_outputs.md` §3.
- Published matrix-element sets for further checks are listed there as well. [literature]
