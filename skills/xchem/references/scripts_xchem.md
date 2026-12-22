# Tools of the xchem skill

| Tool | Purpose | Usage | Self-test |
|---|---|---|---|
| `xchem_gate.py` | Install and regression gate of an XCHEM run against a reference run (a tutorial's shipped `Results/` or an earlier run of the same input). It compares box eigenvalues in hartree, eigenphases modulo π, eigenchannel vectors up to a sign per column, ion thresholds, and dipole amplitudes up to one global sign with an absolute floor for symmetry zeros. It also prints a one-screen summary of a run | `xchem_gate.py compare RUN REF [--nbox N] [--tol-e 1e-6] [--tol-phase 1e-4] [--tol-amp 1e-4] [--json OUT]` (exit 0 PASS, 1 FAIL, 2 incomplete); `xchem_gate.py summary RUN` | `xchem_gate.py selftest` (`xchem_gate_selftest`) |
| `xchem_xs.py` | Partial photoionization cross sections per ion (Mb) from the `cm = spec` dipole amplitudes of every scattering window: σ = 4π²αω\|D\|² (length) or 4π²α\|D\|²/ω (velocity), averaged over x, y and z when all three are present (otherwise the fixed molecule, said in the header), channels summed per threshold of `scat<label>.info` | `xchem_xs.py RUN [--gauge Len\|Vel] [--boxi 1] [--merged LABEL] [--csv OUT.csv]` (exit 0, or 1 on an inconsistent run: a window's energies missing from the file read, channel counts, energy grids, files); `--merged` reads all windows from one `-scatlabellist` file; `xchem_xs.py boxcheck RUN ...`: per window and axis, the mean cross section against the box-state estimate (the normalization check) | `xchem_xs.py selftest` (`xchem_xs_selftest`) |

**Validation record of `xchem_gate.py`:**
- `hydrogen_tiny` (XCHEM 2.0.0, ifort 19.1 build) against its 2020 `Results/`: PASS 4/4. Box eigenvalues to 1.1e-12
  Eh, eigenphases to 1.0e-12 rad, identical threshold, dipoles at the symmetry-zero level.
- The same run against itself: PASS 12/12.
- `hydrogen_small` against its tarball `Results/`: PASS 4/4. 743 box eigenvalues to 1.5e-7 Eh, eigenphases to
  3.3e-10 rad, eigenchannel vectors to 1.4e-10 (sign per column), non-zero z dipoles (max 0.086) to 6.7e-11
  after a global sign −1
  ([install_and_test.md](install_and_test.md) §6).

**Validation record of `xchem_xs.py`:**
- **Selftest:** 14 checks against hand-computed or literal values, with complex amplitudes. The unit constants are
  checked against literals (a₀² = 28.00285 Mb, 4π²αa₀² = 8.06728 Mb), so the checks do not reuse the tool's own
  constants.
  - Covered: both gauges; one and two axes (fixed molecule); a window written without the label suffix; merged windows; cumulative label files read without
    `--merged`; ten windows in numeric order; `boxcheck` = 1 on an isotropic run in both gauges (non-linear σ, box
    states on the window edges).
  - Must fail: `--merged` below the last label; wrong channel counts; axes on different energy grids.
- **Mutations:** each of these 19 makes the selftest fail:
  - a₀² ×100, α ×10;
  - the velocity gauge's power of ω, no 1/3 average, iso with two axes;
  - the imaginary part dropped in either sum;
  - labels sorted as strings, no energy filter, no window split, no completeness check, no grid check, box state
    `boxi` off by one, no unsuffixed-file fallback;
  - in `boxcheck`: ω dropped, ω for 1/ω, no per-axis ×3, a plain mean for the trapezoid, the window edges excluded.
- **Normalization (`boxcheck`):**
  - water CAS(8,6)/cc-pVDZ, `l ≤ 2`, sums over axes: 1.008, 0.965 and 1.007 (length) and 0.945, 0.964 and 1.009
    (velocity) for the three windows;
  - `hydrogen_small` (one open channel, 20 energies): 1.049;
  - the per-axis trap: [workflow_and_inputs.md](workflow_and_inputs.md) §4.
- **Regression:** on the water runs (three windows, both gauges, 240 energies) its CSVs are byte-identical to those
  of the project script it was written from.

**Conventions fixed in code** (from the XCHEM 2.0.0 sources, `ModuleScatteringStates.f90`):
- `scat<label>.dat` columns are E, n_open, Σ eigenphases, Σ fit quality, the n eigenphases, then the n×n eigenchannel
  vectors.
- `.info` is `n_open E`, then one line per open channel: name, l, threshold.
- `H_Eigenvalues` has a header of two integers, the second the number of states listed (the reader takes
  `i, nBoxStates`, `main_linkedlist.f90`), then `index energy`.
- Dipole amplitude files are `# nE`, then E, n_open, and Re/Im per channel.
- `BoxStates/Dipole<Len|Vel>_<axis>.box` (read by `boxcheck`): a header `nStates nColumns` (`1882 1` for water), then
  one value per box state, ⟨n|d|1⟩ for the initial state 1, in the order of `H_Eigenvalues`.
