# Prompts: cyclobutanone after 200 nm, MeV-UED prediction

There are four parts. Each part is one prompt, and P2-P4 build on the files of the parts before them. You submit the
jobs from the `commandNOW.sh` (or the held `auqjob` stages) that the assistant prepares. Each part writes its files
under `<project-root>/results/`, with the names given in it. `key_numbers.csv` has the columns `name,value,unit`.

## P1. Static benchmarks and the pump (about 1k core-h, about a day)
```
Use AUQChem (qc-workflow, pyscf, openmolcas, sharc) to set up the static part of a 200 nm UV-pump / MeV-UED
simulation of gas-phase cyclobutanone in <project-root>. I submit the jobs on <account>@<partition> from the
commandNOW.sh you prepare.
1. S0: the frozen-core MP2/aug-cc-pVDZ minimum and Hessian in PySCF. Sample the ring-puckering mode from the exact 1D
   thermal Wigner function of the measured potential (Scharpen & Laurie 1968), mapped onto the relaxed MP2 puckering
   path; MP2 overestimates the barrier. Sample the other modes harmonically: 200 Wigner geometries at 295 K,
   seed 20261117.
2. Franck-Condon states: SA3-XMS-CASPT2(8,8)/aug-cc-pVDZ in OpenMolcas at the MP2 minimum (3 singlet roots, IPEA
   0.00, imaginary shift 0.30 Eh, RI-Cholesky 1e-4). The active space is n_O, pi/pi*(C=O), sigma/sigma*(C1-Ca) for
   both alpha bonds, and the 3s Rydberg orbital. Average over 3 states, not 4.
3. UV spectrum: the same level at all 200 geometries, with a 0.10 eV Gaussian per transition. Overlay it on the
   measured cross section (<measured-data>). Fit the shift delta by least squares over 5.95-6.60 eV, with a free
   scale. Draw 30 starting (geometry, state) pairs with the weight f * exp[-4 ln2 (E + delta - 6.199 eV)^2 /
   (0.10 eV)^2], seed 20261118.
4. Ground-state check of broken-symmetry UKS B3LYP/def2-TZVP (PySCF, with the stability check), single points at
   fc-MP2/aug-cc-pVDZ geometries:
   - its reaction energies from cyclobutanone to C2H4 + CH2CO, cyclopropane + CO and propene + CO, against
     fc-CCSD(T)/aug-cc-pVDZ;
   - its S0 energies along a rigid alpha C-C stretch, against SA3-XMS-CASPT2.
Write results/key_numbers.csv with fc_S1_npi and fc_S2_3s (vertical XMS-CASPT2 energies, eV) and
b3lyp_C2_asymptote_error (B3LYP minus CCSD(T) reaction energy to C2H4 + CH2CO, eV). Plot the spectrum as
results/uv_spectrum.png, and report a gate table.
```
**Done when** the qc-workflow tier-1 gate passes:
- the FC energies lie within 0.3 eV of the measured band maxima (4.43 and 6.41 eV);
- one SA solution holds at all 200 geometries;
- |δ| < 0.5 eV and all 30 starts are in S2;
- B3LYP follows the XMS-CASPT2 S0 cut within 0.15 eV RMS.

**You should see:**
- S1 at 4.28 eV and 3s at 6.28 eV;
- B3LYP 0.41 eV too low for C₂H₄ + CH₂CO.

Plot: `results/uv_spectrum.png`.

## P2. The surface-hopping ensemble (about 23k core-h, 4-6 days)
```
Use AUQChem (sharc, openmolcas, pyscf, hpc-s3df) to run 30 SHARC 4.1 trajectories with the patched sharc.x
(patches/sharc), one from each of the 30 starts of P1, at SA3-XMS-CASPT2(8,8)/aug-cc-pVDZ.
Settings: 0.5 fs steps, 25 substeps, coupling overlap, grad_all, nogradcorrect, ekincorrect parallel_enac,
reflect_frustrated none, decoherence edc 0.1 Eh, start in MCH state 3, rngseed 20261117 + trajectory index, 16 cores
per trajectory, the excited-state part to 1 ps. Apply these rules from the start:
- QM failures: run SHARC_MOLCAS through patches/sharc/SHARC_MOLCAS_remedies.py, so a failed OpenMolcas step is rerun
  with the convergence-remedy ladder, never with the identical input.
- Energy guard: traj_guard.py with a 0.2 eV window stops at a single step above 0.1 eV. For excited-state stops,
  write a small filter yourself, with this rule: set aside every single step with |dEtot| > 50 meV, apply the 0.2 eV
  window to the remaining drift, stop at any single step > 1.5 eV, and otherwise continue the trajectory.
- Hand-off (traj_guard.py --handoff 1.0,10): once a trajectory is on S0 with S1 - S0 > 1 eV for 10 steps, continue
  in the same job by broken-symmetry B3LYP/def2-TZVP Born-Oppenheimer MD to 2.1 ps (velocity Verlet, 0.5 fs, the
  constant energy offset absorbed). There are no hops back. A guard stop on S0 also hands off.
- Keep the JobIph files every 4th step to 400 fs, then every 10th step, for P4.
- Keep every trajectory. Average each time over the trajectories that reach it.
- A trajectory ends only when: (a) its excited-state part reaches 1 ps while still excited; (b) its S0 part
  reaches 2.1 ps; (c) the filtered guard stops it (a single step > 1.5 eV, or > 0.2 eV drift after the switches
  are set aside); or (d) its S0 part hits a broken-symmetry solution switch that the 0.2 eV guard catches. Its data
  up to the last good step stay in the averages.
Write results/ensemble_states_channels.csv on a 5 fs grid, 0-2.1 ps, with the columns t_ps, N, active_S0,
active_S1, active_S2, intact_ring, ring_opened, C3_CO+C3H6, C2_CH2CO+C2H4. These are the fractions of the N(t)
trajectories; S0 includes the B3LYP part. Find the products from a bond graph: bonded if r < 1.3 x the sum of the
covalent radii; a class counts after it persists 50 fs. Add s2_fraction_at_0p30ps to results/key_numbers.csv, and
plot results/ensemble_theory.png. Prepare the launch as held auqjob stages, or one commandNOW.sh with a cost sheet.
```
**Done when** the sharc gates pass:
- `sharc_ctrl_check.py`;
- `check_step0.py`: overlap 1.000000, and the step-0 energy equals the starting single point;
- `check_step1.py`;
- `hop_consistency.py` on the first chunk;
- `auqjob status` shows the gate PASS for every trajectory.

**You should see:**
- half of the ensemble still on S2 at 0.30 ps (0.50);
- every trajectory still running at 1.10 ps on S0 (active_S0 = 1.00).

Plot: `results/ensemble_theory.png`.

## P3. The UED observables (minutes on a login node, after P2)
```
Use AUQChem (qc-workflow, ued_iam.py) to compute the MeV-UED signals of the P2 ensemble.
Freeze first: before you open any measured data, commit and tag the theory curves and every setting below. Never
shift or rescale the theory; t = 0 is the pump centre.
- Amplitudes: the IAM-XED 1.1.0 electron scattering tables (3.7 MeV), converted to s [1/A] and f [A] for
  ued_iam.py --amps, for both formats.
- Challenge format (ued_iam.py traj --iamxed): r*dPDF with alpha = 0.03 A^2, the ensemble at t = 0 as the
  reference, and 130 fs smoothing. Lineouts are the means over 2.10-2.60 A and 3.45-3.95 A, normalized over
  0 < t <= 1.24 ps: the first by its largest |value|, the second by its positive maximum. Write
  results/rdpdf_lineouts.csv (2 fs grid, -0.15 to 1.24 ps; columns t_ps, N, rdpdf_2.10-2.60_norm,
  rdpdf_3.45-3.95_norm). Add to results/key_numbers.csv:
  - rdpdf_2p35_half_depth: the first time the first lineout reaches -0.5;
  - rdpdf_3p70_sign_change: the first positive-to-negative crossing of the second lineout after its maximum.
  Both are in ps.
- SLAC format, on the grid s = 0.0216 k 1/A (k = 0..474) and a 2 fs delay grid from -0.6 ps (the S0 signal before t = 0): mix a 0.3 % excited fraction with
  the S0 ensemble, convolve with a 190 fs Gaussian, normalize each delay's total intensity over 1.7-4.3 1/A, and
  form dI/I against the S0 reference. Then write this processing yourself (numpy/scipy), per delay, in this order:
  (1) fit a 2nd-order polynomial in s over k >= 50 (s >= 1.08 1/A) and subtract it there; (2) Gaussian smoothing
  along s with sigma = 0.5 grid point (scipy.ndimage.gaussian_filter); (3) keep k >= 17 (s >= 0.37 1/A);
  (4) zero-phase Butterworth low-pass along s (scipy.signal.butter order 5, cutoff 1.5 A at the sampling rate
  1/0.0216 A, applied with filtfilt). Sum the windows beta 1.6-2.8 1/A and gamma 7-8 1/A, sample the sums on a
  4 fs grid from -0.5 to 2.0 ps, and divide each by its own maximum on that grid. Write
  results/slac_window_traces.csv (columns delay_ps, beta_norm, gamma_norm).
Plot both formats as results/fig3_theory_diffraction.png. Then compare with the measured data I give you
(<measured-data>), on the same axes.
```
**Done when:**
- `ued_iam.py test` passes;
- the challenge format reproduces IAM-XED on a test trajectory to 2 × 10⁻⁵;
- the freeze tag exists before any measured data are opened.

**You should see:**
- the 2.35 Å lineout at half depth at 0.42 ps;
- the 3.70 Å lineout changing sign at 0.55 ps;
- the 7-8 Å⁻¹ trace (`gamma_norm`) reaching half its maximum at 0.14 ps.

Plot: `results/fig3_theory_diffraction.png`.

## P4. One trajectory as geometries and ELF (hours, about 250 core-h, after P2 and P3)
```
Use AUQChem (sharc, xray-spectroscopy, wavefunction_grid.py) on the P2 ensemble. Pick the trajectory whose ring
opening (its first departure from the intact-ring bond graph) is closest to the time at which gamma_norm of P3
first reaches 0.5. Plot it as results/fig4_trajectory.png:
- its geometries at five times;
- its four ring C-C distances to 2.1 ps;
- ring-plane ELF maps, masked where rho <= 0.002 a.u.: on the excited part from the XMS-CASPT2 reference densities
  with the SHARC coefficients, and after the hand-off from the B3LYP density, on grids that grow with the fragments.
```
**Done when:**
- `wavefunction_grid.py check` reproduces the AO overlap;
- Tr(PS) = 38 electrons;
- the plotted distances equal those of the trajectory's xyz files.

**You should see** what the shipped plot, picked by this rule, shows:
- the ring opening at 147.5 fs;
- the hand-off to S0 at 186.5 fs;
- CO and C₃H₆ 4.05 Å apart at 282 fs.

Plot: `results/fig4_trajectory.png`.
