# Tools of the xchem skill

| Tool | Purpose | Usage | Self-test |
|---|---|---|---|
| `xchem_gate.py` | Install and regression gate of an XCHEM run against a reference run (a tutorial's shipped `Results/` or an earlier run of the same input). It compares box eigenvalues in hartree, eigenphases modulo π, eigenchannel vectors up to a sign per column, ion thresholds, and dipole amplitudes up to one global sign with an absolute floor for symmetry zeros. It also prints a one-screen summary of a run | `xchem_gate.py compare RUN REF [--nbox N] [--tol-e 1e-6] [--tol-phase 1e-4] [--tol-amp 1e-4] [--json OUT]` (exit 0 PASS, 1 FAIL, 2 incomplete); `xchem_gate.py summary RUN` | `xchem_gate.py selftest` (`xchem_gate_selftest`) |

**Validation record:**
- `hydrogen_tiny` (XCHEM 2.0.0, ifort 19.1 build) against its 2020 `Results/`: PASS 4/4. Box eigenvalues to 1.1e-12
  Eh, eigenphases to 1.0e-12 rad, identical threshold, dipoles at the symmetry-zero level.
- The same run against itself: PASS 12/12.
- `hydrogen_small` against its tarball `Results/`: PASS 4/4. 743 box eigenvalues to 1.5e-7 Eh, eigenphases to
  3.3e-10 rad, eigenchannel vectors to 1.4e-10 (sign per column), non-zero z dipoles (max 0.086) to 6.7e-11
  after a global sign −1
  ([install_and_test.md](install_and_test.md) §6).

**Conventions fixed in code** (from the XCHEM 2.0.0 sources, `ModuleScatteringStates.f90`):
- `scat<label>.dat` columns are E, n_open, Σ eigenphases, Σ fit quality, the n eigenphases, then the n×n eigenchannel
  vectors.
- `.info` is `n_open E`, then one line per open channel: name, l, threshold.
- `H_Eigenvalues` has a header of two integers, the second the number of states listed (the reader takes
  `i, nBoxStates`, `main_linkedlist.f90`), then `index energy`.
- Dipole amplitude files are `# nE`, then E, n_open, and Re/Im per channel.
