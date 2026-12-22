# XCHEM 2.0.0: module chain, inputs, outputs and conventions

Sources: the XCHEM manual (`manual/` in the repository, [manual]); `pyxchem.py --info <module>` for the 2.0
modules that the manual does not cover (`&mfpad`, `&beta`); the sources [code fact]; the H₂ tutorial runs and the water
runs of Dec 2026 [validated]. Published reference values in §5, cited, not shipped as data:
- the water IPs of Potts and Price, as tabulated in literature I20, Table I;
- the measured partial cross sections of C. M. Truesdale, Ph.D. thesis LBL-15902 (1983), Table I, published in part
  as Truesdale et al., J. Chem. Phys. 76, 860 (1982), doi:10.1063/1.443058.

Energies are in hartree throughout (absolute energies, not kinetic energies).

## 1. Files you prepare
- **Input file** of `&module` blocks with `key = value` lines (comments `#`, `*`, `!`). `&exit` stops the flow;
  `&nowait` lets the next module run concurrently in deferred (Slurm) mode.
- **`gatewayFile`:** a Molcas Gateway input with the polycentric basis and the geometry. Use D2h subgroups; keep the
  molecule's centre of mass at the origin, where the monocentric Gaussians and the B-splines are centred.
- **`orbitalFile`:** INPORB orbitals (CASSCF/RASSCF) for both the parent ions and the source states: state-averaged
  ion orbitals or neutral ones, decided by the IP gate of SKILL.md procedure step 3 (water: neutral, pre-screened at
  the orbital step, SKILL.md pitfalls). The tutorials ship
  `h2.RasOrb`.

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
| `&scatteringstates` | Ψ⁻ at fixed energies with the asymptotic boundary conditions | `emin`, `emax`, `ne`, `mode` (uniform), `cm` (`spec` via box eigenstates, pyxchem's default, needs `&boxstates`; `hsle` LU, the manual's stated default, which pyxchem overrides; `invm`) [code fact, `pyxchem/xchem_keywords.py`], `scattConditionNumber` (1e-10), `scatLabel` (1). **One block per window between consecutive thresholds.** In 2.0.0 use `spec`: `hsle` stops in `&dta` ([XC-002](../../../reported-bugs/xchem/XC-002-hsle-dta-unformatted-read.md)), and `invm` takes the same path (not run) |
| `&dta` | dipole transition amplitudes | `trans` (`cb`, pyxchem's default; `bc`, `bb`, `cc` continuum→continuum) [code fact, `xchem_keywords.py`], `boxi` (which box state is the initial state, 1), `brasym`, `closeCouplingChannels`, `gauges`, `axes`, `cm`, `scatLabel`, `defer`: the only keywords pyxchem 2.0.0 accepts here (`steps/dta.py`); `emin`/`emax` and the manual's `ketemin`/`braemin` are rejected. With `cm = spec` and any `trans` except `cc` it projects **window 1 only**, whatever `scatLabel` says ([XC-001](../../../reported-bugs/xchem/XC-001-dta-scatlabel-ignored.md)): see "Several windows" below |
| `&mfpad`, `&beta` | molecular-frame amplitudes per ion and β | `closeCouplingChannels`, `axes`, `gauges`, `scatLabel` (1); `propfile` + `time` select a wavefunction propagated over the box states (2.0; [pending]: not run with a propagation here). With an explicit `scatLabel`, the generators format pyxchem's list itself (`-scatlabel ['k']`, `xchem_input_generators.py` lines 776 and 795), so windows other than the default may fail [code fact; not run] |
| `&preptdse` | rotates the operators into the box-eigenstate basis for a TDSE code | `closeCouplingChannels`, `gauges`, `axes` |
| `&plot` | quick-look plots (eps/png) of the box spectrum, eigenphases and amplitudes; needs matplotlib | — |

**`closeCouplingChannels`:** `PI (l m, l m, ...); PI (l m, ...)`, where `PI` counts the parent ions in the order of
`ciroParentStates` / `symmParentStates`. For example, `1 (0 0, 1 0); 2 (0 0)` couples ion 1 to s and p₀ waves and
ion 2 to an s wave.

**Every module except `&basis` takes `defer`.** Cheap set-up runs at once; the expensive parts are prepared for Slurm.
Never use pyxchem's `--submit` without `--only_inputs` (SKILL.md rule 4).

**Several windows** [validated 21 Dec 2026, water, three windows]:
1. The main input runs the whole chain with window 1 (`&scatteringstates` between the first two thresholds) and its
   `&dta`.
2. For each further window k, run pyxchem in the same directory on a small input with `&env`,
   `&scatteringstates` (`emin`, `emax`, `ne`, `scatLabel = k`) and `&dta` (`scatLabel = k`). Each took 1–2 s for 80
   energies. The `&dta` step is harmless but writes window 1 again (XC-001).
3. Then, from `xchem_data/ccm/`, once per gauge and axis:
   `$XCHEM/bin/ComputeProjections -pif Xchem -mult <m> -scatlabellist 1:2:…:n -ccfile .ccf -axis <x|y|z> -gau <l|v> -sym <s> -boxi <i> -od ./DipoleTransitions/`,
   with the `-mult`/`-sym` that pyxchem prints for `&scatteringstates` (water: `-mult 1 -sym A` under `forceC1`).
   The six calls (2 gauges × 3 axes) took about 10 s together.
4. Each label's file holds every window loaded up to it, so `..._n` holds them all:
   `xchem_xs.py RUN --merged n` reads it window by window.

The water windows kept 0.35–0.5 mEh between each edge and its threshold in the first production (rule 5: no window
straddles a threshold). The CAS(8,8) inputs keep 0.46–0.57 mEh from their CI thresholds (that run is pending).

## 3. Outputs (`xchem_data/`, next to the input)
- `<module>.json`: the parsed parameters of each module (provenance).
- `ccm/CloseCoupling/<sym>_<sym>/BoxStates/H_Eigenvalues`: a header of two integers, the second = the number of states listed (the reader takes `i, nBoxStates` and ignores `i`; `ComputeScatteringStatesll/src/main_linkedlist.f90`), then `index energy`.
- `ccm/CloseCoupling/<sym>_<sym>/ScatteringStates/<METHOD>/scat<label>.dat`. Per energy, in order: E; the number of
  open channels n; the sum of the eigenphases; the summed fit quality; the n eigenphases; the n×n eigenchannel vectors
  [code fact, `ModuleScatteringStates.f90`]. `.info` lists each open channel (name, l, ion threshold); `.bin` holds the
  full states.
- `ccm/DipoleTransitions/DipoleTrans{AmpLen,AmpVel}_<axis>_FromBoxState_<i>[...]`: `# nE`, then per energy E, the
  number of open channels, and Re/Im of each channel's amplitude. Variants `_<i>_1` and `...mfpad_<ion>` come from
  `&dta`/`&mfpad`. After `ComputeProjections -scatlabellist 1:…:n`, `_<i>_<k>` holds windows 1 to k in order
  (39, 113 and 224 kB per axis for the three water windows at 80 energies each).
- `ccm/DipoleTransitions/beta_<gauge>_<i>_<ion>`: E, β.
- `plot/`: eps/png of the above.
- Disk: the 1-core `hydrogen_tiny` run took 128 MB (68 MB `basis/`, 27 MB `integrals/`, 26 MB `rdm/`); `tmp/`
  subfolders can be deleted after each module [manual].

## 4. Conventions and checks
- **Thresholds** are the parent-ion CI energies in `scat*.info`; check them against the CASSCF ion energies. The IPs
  in photon energy are threshold minus the energy of box state `boxi`. That energy lies below the source state, by
  0.50–0.63 eV for water on neutral orbitals. Check those against measurement before reading any cross section.
- **Kinetic energy** = E − threshold of the channel. **Photon energy** = E − E(initial box state `boxi`).
- **Gauges:** compute both l and v (`&ccm gauges = l v`) and report the spread as model uncertainty.
- **Signs and phases:** amplitude files carry the arbitrary sign of the initial box state. Eigenphases are defined
  modulo π, and eigenchannel vectors up to a sign per column. Cross sections, β and MFPAD shapes are sign-free.
- **Resonances:** complex box eigenvalues with a CAP give E_r − iΓ/2. Check that they are stable against the CAP
  onset (r0 beyond rmin and the bound orbitals) and its strength, and against rmax. `ComputePartialWidths` (srcScat)
  gives partial widths per channel.
- **Symmetry-forbidden amplitudes** are numerical zero (about 1e-15); the tiny tutorial (s-wave channel only) is an
  example. They test bookkeeping, not physics. A whole axis can be zero because the channel set is too small, not
  because of the molecule: water with channel and monocentric `l ≤ 1` had zero y amplitudes, and `l ≤ 2` restores
  them.
- **Cross sections** [validated 21 Dec 2026, hydrogen_small + water]:
  - **Formula:** the `cm = spec` amplitudes D are energy-normalized (atomic units). Per channel and axis,
    σ = 4π²αω|D|² in the length gauge and 4π²α|D|²/ω in the velocity gauge, with ω = E − E(box state `boxi`) and
    a₀² = 28.0029 Mb.
  - **Orientation and channels:** a randomly oriented molecule averages x, y and z (1/3 each). An ion's partial cross
    section sums its open channels, which `scat<label>.info` groups by threshold.
  - **Tool:** [scripts/xchem_xs.py](../scripts/xchem_xs.py) does all of this.
  - **Normalization check** (`xchem_xs.py boxcheck`): the box eigenstates discretize the same continuum.
    - Over a window [E_a, E_b], the mean σ must equal 4π²α Σₙ ωₙ|⟨n|d|0⟩|²/(E_b − E_a) in the length gauge
      (|⟨n|d|0⟩|²/ωₙ in the velocity gauge), summed over the box states in the window. The matrix elements come from
      `BoxStates/Dipole<gauge>_<axis>.box` and the energies from `H_Eigenvalues`.
    - Water (CAS(8,6)/cc-pVDZ, `l ≤ 2`), summed over axes: windows X–A, A–B and above B give 1.008, 0.965 and 1.007
      in the length gauge, and 0.945, 0.964 and 1.009 in the velocity gauge. Per axis, the ratios range 0.63–1.27 in
      the narrow, resonance-dominated windows 1–2 (91 and 122 box states), and agree within 1.6 % in window 3 (258).
    - `hydrogen_small` (one open channel, a 20-energy window): 1.049.
    - **Trap:** box states that the channel set cannot reach still enter the box sum. In the water smoke run
      (`l ≤ 1`) the y axis has 13.4 Mb of box states and zero amplitude. A coarse energy grid on a narrow resonance
      (10 points) puts z at 2.5×. With 20 energies the same `l ≤ 2` model gives 0.46 summed over axes, against 1.008
      with 80. So compare per axis, on a window with many box states and a fine grid; `boxcheck` flags fewer than
      50 energies.
  - **Why it matters:** small values against measurement then point at the model (channels, l, orbitals), not at a
    units error. The tutorial's own amplitudes give fixed-molecule z cross sections below 0.07 Mb for H₂ over
    23–31 eV: a toy basis, not a wrong normalization.

## 5. Water: the first molecular runs [validated 21 Dec 2026]
- **Set-up:**
  - C2v water (generators `x y`, Molcas irrep order a1 b1 b2 a2, molecule in the yz plane, centre of mass at the
    origin);
  - neutral CASSCF orbitals as `orbitalFile`; parent ions X ²B₁, A ²A₁, B ²B₂ (`&rdm symmParentStates 2 1 3`, one root
    each, doublets), source state the neutral ground state;
  - `&basis lMonocentric 2, kMonocentric 0, nexp 8, alpha0 0.02, beta 2.0` (no `multighost`);
  - channels `l ≤ 2`, all m, on each ion; `&bsplines rmin 10, rmax 60, numberNodes 60`;
  - three windows (X–A, A–B, B to ~30 eV photon energy, 80 energies each) and both gauges.
- **Costs** (one auqjob stage, 8 cores of an AMD EPYC 7713 node):

  | Level | Wall time | Core-hours | Largest modules |
  |---|---|---|---|
  | smoke: CAS(8,6)/cc-pVDZ, `lMonocentric 1`, `nexp 6`, channels `l ≤ 1`, length gauge, one window of 10 energies | 27 min | 3.6 | `&boxstates` 11 min, `&ccm` 9 min |
  | CAS(8,6)/cc-pVDZ, the set-up above, length gauge, one window of 20 energies | 78 min | 10.3 | `&boxstates` 36 min, `&ccm` 32 min |
  | CAS(8,6)/cc-pVDZ, the set-up above, both gauges, three windows | 1.96 h | 15.7 | `&boxstates` 57 min, `&ccm` 52 min |
  | CAS(8,8)/cc-pVTZ (58 basis functions instead of 24), the same continuum, both gauges, three windows | 2.01 h | 16.1 | `&boxstates` 57 min, `&ccm` 53 min |

  Wall times and core-hours are auqjob's records of each stage. The larger polycentric basis barely changed the cost:
  `&ccm` and `&boxstates` are dominated by the continuum part.

  Peak memory was 1.4 GB in the smoke run. The windows and projections add seconds; the cost is in `&ccm` and
  `&boxstates`, and it grows with l, the number of channels and the basis.
- **Thresholds**, as IP errors in eV for X, A and B. The measured vertical IPs are 12.61, 14.74 and 18.55 eV, from
  Potts and Price as tabulated in literature I20, Table I.

  | Orbitals | Ion CI − neutral CASSCF | Threshold − lowest box state (the photon-energy origin) |
  |---|---|---|
  | neutral CAS(8,6)/cc-pVDZ | −0.87, +0.55, +0.25 | −0.24, +1.17, +0.88 (`l ≤ 2`; the box state lies 0.63 eV below the CASSCF energy) |
  | neutral CAS(8,8)/cc-pVTZ, MP2 geometry of literature I20 | −0.25, −0.12, +0.36 | −0.09, +0.04, +0.52 (the box state lies only 0.16 eV below the CASSCF energy) |
  | published XCHEM (I20, Table I) | — | −0.40, −0.23, +0.18 |

  The larger active space and basis improve X and A in the orbital step, and the box lowering drops from 0.63 to
  0.16 eV. So it depends on the orbitals and basis, not only on the continuum (SKILL.md pitfalls).
- **What the CAS(8,6)/cc-pVDZ, `l ≤ 2` level showed:**
  - the length and velocity cross sections differ by a factor of about 1.7, so the level is not converged;
  - **Comparison with measurement:** the reference is the measured partial cross sections of C. M. Truesdale's
    thesis (LBL-15902, 1983, Table I), published in part as Truesdale et al., J. Chem. Phys. 76, 860 (1982),
    doi:10.1063/1.443058. A comparison fixed in advance (mean ratio over 21.2–27 eV within 0.7–1.3 per channel) is
    not met in either gauge.
  - **Leading suspect:** the A and B photon-energy thresholds, 1.17 and 0.88 eV too high, of which 0.63 eV is the
    box lowering.
- **What the CAS(8,8)/cc-pVTZ level showed** (the same continuum and comparison):
  - mean ratios over 21.2–27 eV: length X 0.835, A 1.031, B 1.354; velocity X 0.513, A 0.628, B 0.846. The criterion
    is again not met in either gauge;
  - with the A threshold now right (+0.04 eV), A agrees in the length gauge. B stays +0.52 eV high and 1.35× in
    length;
  - the length/velocity spread for X and A is still 1.6–1.8×. The continuum basis (`l ≤ 2`, 8 monocentric exponents,
    `kMonocentric 0`) is the leading remaining suspect; the published calculation reports near gauge invariance
    below 18.5 eV;
  - `boxcheck`: 0.99–1.01 in the A–B window and above B, which holds the compared range. In the X–A window (2.26 eV
    wide, resonances up to 129 Mb on 80 energies) it gives 0.55: the grid misses narrow resonances there.
  - Not a benchmark. The next level is the monocentric basis, then l and the box.
