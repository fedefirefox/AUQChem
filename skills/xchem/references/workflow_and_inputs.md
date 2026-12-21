# XCHEM 2.0.0: module chain, inputs, outputs and conventions

Sources: the XCHEM manual (`manual/` in the repository, [manual]); `pyxchem.py --info <module>` for the 2.0
modules that the manual does not cover (`&mfpad`, `&beta`); the sources [code fact]; the H₂ tutorial runs of Dec 2026
[validated]. Energies are in hartree throughout (absolute energies, not kinetic energies).

## 1. Files you prepare
- **Input file** of `&module` blocks with `key = value` lines (comments `#`, `*`, `!`). `&exit` stops the flow;
  `&nowait` lets the next module run concurrently in deferred (Slurm) mode.
- **`gatewayFile`:** a Molcas Gateway input with the polycentric basis and the geometry. Use D2h subgroups; keep the
  molecule's centre of mass at the origin, where the monocentric Gaussians and the B-splines are centred.
- **`orbitalFile`:** INPORB orbitals (SA-CASSCF/RASSCF) for both the parent ions and the source states. The tutorials
  ship `h2.RasOrb`.

## 2. Module chain (in input order; each module reads the previous ones' `xchem_data/<module>/`)
| Module | Does | Key parameters |
|---|---|---|
| `&env` | run environment | `omp_num_threads`, `molcas_mem` (MB, sets `MOLCAS_MEM`), `xchem_print` |
| `&basis` | GABS Gaussian part: the polycentric basis + monocentric Gaussians at the origin; Seward integrals (fork) | `lMonocentric` (l_max, or per-l k_max list), `kMonocentric`, `nexp` (22), `alpha0` (0.01), `beta` (1.46): even-tempered α_i = α₀β^(i−1); `multighost` (pyxchem default False; T = optimized sets per l, only with the default `nexp`/`alpha0`/`beta`) [code fact, `pyxchem/xchem_keywords.py`]; `sewardOptions` |
| `&integrals` | two-electron integrals over the augmented basis | `defer` |
| `&orbitals` | active orbitals from `orbitalFile` + orthogonalized diffuse (monocentric) orbitals | `inac`, `ras1/2/3` per irrep, `linDepThr` (1e-8) |
| `&rdm` | parent-ion and source-state CI (Molcas RASSCF without orbital reoptimization, or determinant files); 1- and 2-RDMs of the augmented states | `nact` (electrons; holes/electrons in RAS1/3), `symmParentStates`, `spinParentStates`, `ciroParentStates` (number of states, or a determinant file), `coreHoleParentIon` (HEXS), `spinAugmentingElectron`, `spinAugmentedStates`, `symmSourceStates`, `ciroSourceStates`, `gugaDir` (reuse GUGA tables across geometries), `forceC1` (T), `maxMultipoleOrder` (6) |
| `&qci` | operator matrices of the augmented states in the Gaussian space (H, S, dipole length/velocity, kinetic, multipoles) | — |
| `&bsplines` | the B-spline part and the close-coupling channels | `rmin` (where the polycentric Gaussians have vanished), `rmax` (box), `numberNodes` (≈ 2 per a.u. at low KE), `splineOrder` (7), `nBSplineSkip` (3), `closeCouplingChannels`, `cap` (`n r0 Im(z) [Re(z)]`, comma-separated), overlap/projector thresholds |
| `&ccm` | close-coupling matrices (Gaussian + B-spline augmented states) | `operators` (`S H Dipole CAP`), `axes` (x y z), `gauges` (`l`, `v`), `closeCouplingChannels` (a subset of `&bsplines`) |
| `&boxstates` | diagonalizes H in the box (with the CAP if given: complex eigenvalues → resonance widths) | `loadLocStates` (T: include the source states) |
| `&scatteringstates` | Ψ⁻ at fixed energies with the asymptotic boundary conditions | `emin`, `emax`, `ne`, `mode` (uniform), `cm` (`spec` via box eigenstates, pyxchem's default, needs `&boxstates`; `hsle` LU, the manual's stated default, which pyxchem overrides; `invm`) [code fact, `pyxchem/xchem_keywords.py`], `scattConditionNumber` (1e-10). **One block per window between consecutive thresholds** |
| `&dta` | dipole transition amplitudes | `trans` (`bc` bound→continuum, `cb`, `bb`, `cc` continuum→continuum), `boxi` (which box state is the initial state, 1), `ketemin/ketemax`, `braemin/braemax`, `gauges`, `axes`, `cm` |
| `&mfpad`, `&beta` | molecular-frame amplitudes per ion and β | `closeCouplingChannels`, `axes`, `gauges`, `scatLabel` (1); `propfile` + `time` select a wavefunction propagated over the box states (2.0; [pending]: not run with a propagation here) |
| `&preptdse` | rotates the operators into the box-eigenstate basis for a TDSE code | `closeCouplingChannels`, `gauges`, `axes` |
| `&plot` | quick-look plots (eps/png) of the box spectrum, eigenphases and amplitudes; needs matplotlib | — |

**`closeCouplingChannels`:** `PI (l m, l m, ...); PI (l m, ...)`, where `PI` counts the parent ions in the order of
`ciroParentStates` / `symmParentStates`. For example, `1 (0 0, 1 0); 2 (0 0)` couples ion 1 to s and p₀ waves and
ion 2 to an s wave.

**Every module except `&basis` takes `defer`.** Cheap set-up runs at once; the expensive parts are prepared for Slurm.
Never use pyxchem's `--submit` without `--only_inputs` (SKILL.md rule 4).

## 3. Outputs (`xchem_data/`, next to the input)
- `<module>.json`: the parsed parameters of each module (provenance).
- `ccm/CloseCoupling/<sym>_<sym>/BoxStates/H_Eigenvalues`: a header of two integers, the second = the number of states listed (the reader takes `i, nBoxStates` and ignores `i`; `ComputeScatteringStatesll/src/main_linkedlist.f90`), then `index energy`.
- `ccm/CloseCoupling/<sym>_<sym>/ScatteringStates/<METHOD>/scat<label>.dat`. Per energy, in order: E; the number of
  open channels n; the sum of the eigenphases; the summed fit quality; the n eigenphases; the n×n eigenchannel vectors
  [code fact, `ModuleScatteringStates.f90`]. `.info` lists each open channel (name, l, ion threshold); `.bin` holds the
  full states.
- `ccm/DipoleTransitions/DipoleTrans{AmpLen,AmpVel}_<axis>_FromBoxState_<i>[...]`: `# nE`, then per energy E, the
  number of open channels, and Re/Im of each channel's amplitude. Variants `_<i>_1` and `...mfpad_<ion>` come from
  `&dta`/`&mfpad`.
- `ccm/DipoleTransitions/beta_<gauge>_<i>_<ion>`: E, β.
- `plot/`: eps/png of the above.
- Disk: the 1-core `hydrogen_tiny` run took 128 MB (68 MB `basis/`, 27 MB `integrals/`, 26 MB `rdm/`); `tmp/`
  subfolders can be deleted after each module [manual].

## 4. Conventions and checks
- **Thresholds** are the parent-ion energies in `scat*.info`. Check them against the CASSCF ion energies, and the IPs
  against measurement, before reading any cross section.
- **Kinetic energy** = E − threshold of the channel. **Photon energy** = E − E(initial box state `boxi`).
- **Gauges:** compute both l and v (`&ccm gauges = l v`) and report the spread as model uncertainty.
- **Signs and phases:** amplitude files carry the arbitrary sign of the initial box state. Eigenphases are defined
  modulo π, and eigenchannel vectors up to a sign per column. Cross sections, β and MFPAD shapes are sign-free.
- **Resonances:** complex box eigenvalues with a CAP give E_r − iΓ/2. Check that they are stable against the CAP
  onset (r0 beyond rmin and the bound orbitals) and its strength, and against rmax. `ComputePartialWidths` (srcScat)
  gives partial widths per channel.
- **Symmetry-forbidden amplitudes** are numerical zero (about 1e-15); the tiny tutorial (s-wave channel only) is an
  example. They test bookkeeping, not physics.
