# Prompts: 4-aminophenol states, dipole tensor and X-ray Raman

Paste one part into an assistant with AUQChem installed. P3 and P4 use the files of P2.

Every part writes into `<run-dir>/results/`:
- `key_numbers.csv`, with the columns `name,value,unit`, one row per name given in the part;
- the curve CSVs it names.

The K-edge curves are written as follows:
- `xas_N.csv` has the column `photon_ev` (398.00–411.00 eV, 0.02 eV steps); `xas_O.csv` the same over
  531.00–544.00 eV.
- Every spectrum column is the S0 → 1s lines broadened by 0.70 eV FWHM Gaussians, on the aligned axis.
- Each column is normalised to its maximum in the window.

## P1. Parent benchmark: aniline N 1s and phenol O 1s (~1k core-h, about one day)
```text
Use AUQChem (openmolcas, pyscf, xray-spectroscopy, hpc-s3df skills). Project: <project-root>; jobs on
<account>@<partition> through auqjob, held and guarded. Benchmark a core-excited-state protocol on aniline (N K edge)
and phenol (O K edge).

1. Geometry: optimise S0 with PySCF + geomeTRIC, using B3LYP (b3lypg)/aug-cc-pVTZ with density fitting and tight
   criteria. Check for 0 imaginary frequencies.
2. Electronic structure: OpenMolcas, cc-pVDZ, one common RAS partition per molecule.
   - Partition: the edge's 1s in RAS1 (at most 1 hole); the full pi space in RAS2; 12 sigma* chosen by character
     in RAS3 (at most 1 electron). Lock the 1s with SUPSYM. Core states with HEXS 1/1.
   - SA-RASSCF: 16 valence roots and 12 core roots, THRS 1e-6 1e-2 5e-4.
3. XMS-RASPT2 on both manifolds: IPEA 0, imaginary shift 0.3, FROZen = the number of C 1s orbitals, THREsholds
   1e-8 1e-6, MKL_NUM_THREADS=1, and no requeue.
4. XAS: a RASSI (EJOB) of the RASSCF S0 with the PT2 core JobMix. Core energies are relative to XMS root 1 of the
   valence run.
5. Comparison: I supply the measured ISEELS spectra in <measured-data>: aniline N 1s (Turci et al. 1996) and phenol
   O 1s (data of Francis & Hitchcock 1992, from the open gas-phase core-excitation database).
   - Read the oscillator-strength column of each file from its header.
   - Shift each calculated edge rigidly so that its first bright line (f >= 10 % of the strongest within 8 eV) sits
     on the parent's first band. For aniline, use band A at 401.1 eV, as stated in Duflot et al., Phys. Rev. A 75,
     052719 (2007). For phenol, use the first-band peak of the measured spectrum, 534.65 eV, read from the data
     file. Report each shift as the absolute error.
   - Plot the measured and calculated spectra together.

Write into results/:
- key_numbers.csv rows: aniline_Lb_e_xms_raspt2 (eV); aniline_N_shift_xms_raspt2 and phenol_O_shift_xms_raspt2
  (eV, the shift applied);
- the column aniline_xms_raspt2 of xas_N.csv and the column phenol_xms_raspt2 of xas_O.csv.
```
**Done when:**
- `core_hole_gate.py` passes on every core block, at the RASSCF and the PT2 level;
- the XMS reference weights are balanced;
- every benchmark figure shows the measured curve and one labelled shift per edge.

**You should see:**
- aniline Lb computed at 4.48 eV (XMS-RASPT2);
- shifts of −4.23 eV (N) and −4.46 eV (O);
- the dotted curves of `fig7ab_kedge_theory.png`.

## P2. 4-aminophenol state basis and the 40-state dipole tensor (~0.4k core-h, about one day)
```text
Use AUQChem (openmolcas, pyscf, xray-spectroscopy, hpc-s3df). Neutral 4-aminophenol, one Franck-Condon geometry.

1. Geometry: PySCF + geomeTRIC, B3LYP (b3lypg)/aug-cc-pVTZ, density fitting, tight criteria, 0 imaginary modes.
   Molecular frame: origin at the centre of mass, z along the ring normal with the NH2 hydrogens on +z,
   x from C(OH) to C(NH2). Keep the file read-only and record its SHA256.
2. One RAS partition for all three manifolds, in OpenMolcas with ANO-RCC-VTZP (DKH2), NoSym, and RICD
   (CDThreshold 1e-6) in &GATEWAY. NACTEL 14 1 1.
   - Inactive: the 6 C 1s and 16 sigma.
   - RAS1: N 1s + O 1s, at most 1 hole.
   - RAS2: the full pi space, CAS(10,8).
   - RAS3: the 12 lowest sigma* chosen by character, at most 1 electron.
   Lock both 1s orbitals with SUPSYM in every run; take the indices from the orbital file read.
3. SA-RASSCF, THRS 1e-6 1e-2 5e-4:
   - 16 valence roots, no projection;
   - 12 N-core roots with HEXS 1/1;
   - 12 O-core roots with HEXS 1/1 + CRPR 2 33.0. CRPR needs the patched build in patches/openmolcas.
   Label the states by NTO character, never by root rank: Lb, La, pi-sigma*(N-H), and 1s->sigma* or 1s->pi* for the
   core roots.
4. One RASSI over the three JobIphs: NROFJOBIPHS 3 16 12 12, MEIN, MEES, DIPRint 1e-14, TRD1. That gives 40 states.
5. Export the signed tensor mu[i,j,xyz] with rassi_h5_table.py, together with states.csv and dipoles.h5.
6. Validate:
   - hermiticity;
   - printed vs recomputed f;
   - the TRD contraction;
   - an origin test, with the molecule translated by (3, -2, 5) Angstrom;
   - n(1s) of every root.
7. Core shift of each edge: put the first bright S0 line (f >= 10 % of the strongest within 8 eV) on 401.1 eV (N) or
   534.65 eV (O).
8. Plot log10|mu| for all 780 pairs. Each state's overall sign is an arbitrary RASSI phase: say so on every signed
   plot.

Write into results/:
- key_numbers.csv rows: tensor_n_pairs; tensor_hermiticity_max_au (max |mu_ij - mu_ji|, a.u.); pap_Lb_e_rasscf (eV);
  pap_N_shift_rasscf (eV);
- the column pap_rasscf of xas_N.csv and xas_O.csv (RASSCF lines shifted by the core shift).
```
**Done when:**
- `core_hole_gate.py` passes on both core blocks;
- the RASSI validation table of openmolcas `rassi_data_and_checks.md` passes: hermiticity ≤ 1e-12 a.u., f recompute
  ≤ 1e-7, origin test ≤ 1e-8 a.u.

**You should see:**
- 780 pairs, Hermitian to about 3e-15 a.u.;
- Lb at RASSCF at 4.57 eV;
- an N core shift of −2.08 eV;
- `fig7d_dipole_magnitudes.png`.

## P3. XMS-RASPT2 energies and the N and O K edges (~5.6k core-h, about three days)
```text
Use AUQChem (openmolcas, hpc-s3df, xray-spectroscopy). On the unchanged JobIphs of P2:

1. XMS-RASPT2 for each manifold over all its roots (16 / 12 / 12):
   - FROZen 6, set explicitly (the C 1s only);
   - IPEA 0, IMAGinary 0.3, MAXIter 300, THREsholds 1e-8 1e-6;
   - MKL_NUM_THREADS=1 with OpenMP threads;
   - a non-preemptable partition, no requeue and no stall timeout. Give me the wall-time budget first, including
     the final multistate coupling (xms_progress.py).
2. A single-state RASPT2 of S0 with identical settings, as the reference for the core energies.
3. Map the XMS states to the RASSCF roots by their weights, and take each character from the mapped root.
4. For each edge, an XAS RASSI (EJOB) of the RASSCF S0 with the core JobMix.
5. Align the XMS-RASPT2 spectra with the P2 rule (first bright line onto 401.1 eV for N, 534.65 eV for O). Report
   "RASSCF dipoles + XMS-RASPT2 energies".
6. Run a light hostility review before you report the result as done.

Write into results/:
- key_numbers.csv rows (all in eV): pap_Lb_e_xms_raspt2; pap_N_first_bright_xms_raspt2 and
  pap_O_first_bright_xms_raspt2 (unshifted, above the single-state RASPT2 S0);
- the column pap_xms_raspt2 of xas_N.csv and xas_O.csv.
```
**Done when:**
- `core_hole_gate.py --pt2` passes on both core blocks;
- the reference weights are balanced;
- the hostility review is CLEAN.

**You should see:**
- Lb at 4.19 eV;
- the first bright lines at 402.04 eV (N) and 535.88 eV (O);
- the solid curves of `fig7ab_kedge_theory.png`.

## P4. Stimulated X-ray Raman and two-colour CARS from the tensor (seconds, local)
```text
Use AUQChem (xray-spectroscopy). Build a few-state model from the 40-state tensor of P2. No new quantum chemistry;
fixed nuclei.

Model:
- Energies: the RASSCF valence energies, unshifted; the N and O core manifolds shifted by the P2 core shifts.
- Widths: core Gamma_N 0.12 eV and Gamma_O 0.16 eV (FWHM); valence dephasing 0.05 eV (HWHM).
- Orientation: parallel polarisations, averaged over 48 Fibonacci directions.

1. 1D-SXRS after Biggs et al., J. Chem. Phys. 136, 174117 (2012), to second order in each pulse:
   - Gaussian pulses of 500 as (intensity FWHM) at 399.0 eV (N) or 532.5 eV (O);
   - 1e16 W/cm^2 pump and 1e14 W/cm^2 probe, both at the same edge (NN, OO);
   - the spectrum is the one-sided Fourier transform of the probe-integrated signal S(T);
   - evaluate on Omega = 3.000-10.000 eV in 0.005 eV steps and normalise each spectrum to its maximum.
   Also convolve NN and OO with a 0.20 eV FWHM Gaussian and normalise them again.
2. Two-colour CARS, the Raman-resonant chi3(Omega; w1, w3) = sum_v <alpha3(v) : alpha1(v)> / (Omega - E_v + i 0.05):
   - w1 on the first bright line of one edge (401.1 or 534.65 eV);
   - the probe w3 scanned over the other edge;
   - Omega from 3 to 10 eV;
   - the amplitude-level isotropic average;
   - render with a 0.20 eV FWHM Gaussian and a square-root colour scale, normalised across both maps.
3. Check that random sign flips of the states leave every closed-loop product unchanged.

Write into results/:
- sxrs_spectra.csv with the columns raman_shift_ev, NN, OO, NN_res0.2, OO_res0.2 (the last two convolved);
- key_numbers.csv rows (eV, Omega of the maximum of the unconvolved spectrum): sxrs_NN_peak_raman_shift and
  sxrs_OO_peak_raman_shift.
```
**Done when:**
- the loop products are invariant to state-sign flips;
- the orientation average is converged to better than 1 %.

**You should see:**
- the N/N SXRS maximum at 4.735 eV, the πσ*(N–H) state;
- the O/O SXRS maximum at 5.245 eV;
- `fig7e_sxrs.png` and `extfig5_cars_maps.png`.
