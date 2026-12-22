# XC-002: `&dta` with `cm=hsle` stops with "insufficient virtual memory": a formatted spectrum file is read unformatted
- **Program / version:** XCHEM 2.0.0 (`bb0846c1`);
  `srcScat/ComputeDipoleTransitionAmplitudes/src/ComputeDipoleTransitionAmplitudes.f90` and
  `srcScat/share/src/ModuleMatrix.f90`.
- **Found:** 2026-12-21, a normalization check that compared `cm=hsle` with `cm=spec` on the bundled `hydrogen_small`
  tutorial and on water.
- **Status:** confirmed (both inputs, also with 64 GB). Upstream: not reported.
- **Symptom:** `&scatteringstates cm=hsle` ends, then `&dta` dies in `ComputeDipoleTransitionAmplitudes` with
  `forrtl: severe (41): insufficient virtual memory`, traceback `ModuleMatrix.f90:2707` ← `2960` ← `2930` ←
  `ComputeDipoleTransitionAmplitudes.f90:585`.
- **Cause:** pyxchem's `cm ≠ spec` path (`pyxchem/steps/dta.py:48`) runs `ComputeDipoleTransitionAmplitudes`.
  - At line 585 it reads the box-state spectrum `BoxStates/H_Spectrum` with `SpecRes%Read`. pyxchem never passes
    `-cond`, so no condition label is appended and this is exactly the file `&boxstates` wrote.
  - The file exists and is **formatted**: text, header `784 743` for `hydrogen_small`, 14.6 MB.
  - `ReadSpectralResolutionFromFile` (`ModuleMatrix.f90:2904`) opens it **unformatted** when no `form` is given
    (line 2914).
  - The dimensions read are therefore garbage, and the allocation at line 2707 fails. A real request this size would
    not exceed 64 GB for `hydrogen_small`.
- **Effect:** `cm=hsle` cannot produce dipole amplitudes in 2.0.0 + pyxchem. `invm` goes to the same program and the
  same read, but was not run here. `&dta` has no `emin`/`emax` keywords: pyxchem rejects them.
- **Workaround:** use `cm=spec`. Its amplitudes are energy-normalized, and `xchem_xs.py boxcheck` compares the cross
  section with the box states of the same run (xchem skill, `workflow_and_inputs.md` §4).
- **Upstream fix:** read the file with `form='formatted'` in `ComputeDipoleTransitionAmplitudes`, or have
  `&boxstates` write it unformatted.
- **Check:** on a finished `hydrogen_small` run (and on a water run), a second input with only `&env`,
  `&scatteringstates cm = hsle` and `&dta cm = hsle` gives the error above. The same input with `cm = spec` ends, as
  the extra-window inputs of the water runs do.
