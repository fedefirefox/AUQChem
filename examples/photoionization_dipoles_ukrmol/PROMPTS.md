# Prompts: UKRmol+ photoionization of N₂ and cyclohexane C 1s

Each part is self-contained. Ask for one ("replicate P3 of the photoionization example") or run them in order; P2-P4
reuse the UKRmol+ build of P1. Work in an empty `<project-root>`. `<plugin-root>` is the AUQChem installation, and
`<scripts>` is `<plugin-root>/skills/ukrmolplus/scripts`.

Each part ends by writing its files into `<project-root>/replication/results/`, with the names and columns of
`results/` here, and checking them with:
`python3 <plugin-root>/examples/compare_results.py <plugin-root>/examples/photoionization_dipoles_ukrmol <project-root>/replication --upto Pn`

## P1. UKRmol+ build and the N₂ (3σg)⁻¹ benchmark (about 1.5 h on one node; the N₂ run itself takes minutes)

```text
Use AUQChem: the auqchem router, then the ukrmolplus, pyscf and hpc-s3df skills. Work in <project-root>; the Slurm
association is <account>@<partition>. Submit jobs held through the hpc-s3df job layer, and put anything I must run
into one commandNOW script.
1. Build UKRmol-in 3.3.0 and UKRmol-out 3.3.0.1 (GBTOlib 4.0.0 is bundled) from the Zenodo archives, with SHA256
   checks, exactly as in ukrmolplus references/setup_and_build_s3df.md: conda-forge gfortran with -fdefault-integer-8,
   MKL ILP64, OpenMPI, sysroot_linux-64=2.28. Set GFORTRAN_UNBUFFERED_PRECONNECTED=y. Pass Gate A on a compute node:
   the bundled photoionization ctests, parallel and serial in separate runs, never with -j.
2. Download the public ePolyScat reference data/photoionization/n2_3sg_0.1-50.1eV_A2.inp.out from the ePSproc
   repository (github.com/phockett/ePSproc; GPL-3.0, so keep it out of any shipped folder). Its header gives the
   model: R(N-N) = 1.06561 A, IPot 15.58 eV, static exchange plus a correlation-polarization potential.
3. Set up UKRmol+ static exchange for the 3sigma_g hole in a run directory <run> with a model.json
   (ukrmolplus references/scripts_ukrmolplus.md section 3):
   - PySCF RHF/cc-pVDZ (spherical, D2h) at R(N-N) = 1.06561 A, all virtuals, Molden file fixed for GBTOlib. Keep this
     compact basis: diffuse quadruple-zeta targets collapse variationally against the continuum.
   - Hole: the frozen-orbital 3sigma_g orbital, which is the third Ag orbital in HF/cc-pVDZ (below 1pi_u).
   - N+1 space = ion x continuum + ion x every virtual + the neutral configuration.
   - rmatrix_radius 10; continuum exponents of swmol3.continuum.q1.r10.L7 for l <= 6; del_thrs 1e-7.
   - energy_start_ev 0.1, energy_step_ev 0.1, n_energies 501; length gauge; first_ip_ha = 15.58 eV in hartree, so the
     photon energies match the reference.
4. Run:
   python3 <scripts>/lindep_check.py <run>
   python3 <scripts>/run_core_se.py <run> all --dry-run
   python3 <scripts>/run_core_se.py <run> all --np 2 --bin <ukrmol-bin>
   python3 <scripts>/postprocess.py <run>
   python3 <scripts>/validate_against_dipelm.py <run>
5. Compare with the reference on its 51 energies, pairing each with the nearest UKRmol+ point: RMS differences of the
   total cross section and of beta (length gauge). Find the cross-section maximum on the native grid. Plot sigma and
   beta.
6. Write results/n2_3sg_ukrmol.csv and the P1 rows of results/key_numbers.csv, then run compare_results.py with
   --upto P1.
```

**Done when:** Gate A passes; the Koopmans check and the collapse guard pass (no N+1 eigenvalue below E_HF); Gate B
passes (σ vs DIPELM < 1e-3, MF amplitude < 1e-8); `compare_results.py --upto P1` passes.

**You should see:** σ peaks at 14.80 eV; the RMS differences from ePolyScat are 0.58 Mb (σ) and 0.077 (β). Plot:
`results/fig6abc_n2_ukrmol.png`, panels a and b.

## P2. N₂ molecular-frame delays (seconds; no new run)

```text
Use AUQChem (ukrmolplus). Take the N2 run of P1 (run P1 first if it is missing) and the same ePolyScat file.
1. For polarization along the N-N axis, build the molecular-frame amplitude A(E, theta) for emission at theta = 0
   and 45 deg in both codes. UKRmol+: the DIPELM bra (-i)^l e^{i sigma_l} conj(ket) from dipoles.h5, in real
   harmonics (ukrphase.amplitudes). ePolyScat: sum over l of Y_l0 conj(I_l00), from the length-gauge DumpIdy
   amplitudes. Confirm the link between the codes from the data first: the mapping I = ket i^l e^{-i sigma_l} gives
   the best l = 3 versus l = 1 phase match.
2. On the 1 eV grid, compute tau(E) = hbar arg[A(E+1 eV) A*(E-1 eV)] / (2 eV) for both angles (no unwrapping) and
   dtau = tau(0) - tau(45); positive means delayed emission. Report dtau for 5.1-20.1 eV, and both codes' values at
   13.1 eV. Plot the UKRmol+ dtau.
3. Write results/n2_delay_contrast.csv and the P2 rows of results/key_numbers.csv, then run compare_results.py with
   --upto P2.
```

**Done when:** both molecular-frame distributions integrate to 3σ(Σu) to about 1e-3; `compare_results.py --upto P2`
passes.

**You should see:** at 13.1 eV, Δτ = +16.5 as (UKRmol+) and +27.7 as (ePolyScat). Plot:
`results/fig6abc_n2_ukrmol.png`, panel c.

## P3. Cyclohexane C 1s cross section and β (about 1 h on one 32-core node, 30 core-h)

This part and P4 use the length gauge and the UKRmol+ default initial state, which the shipped tools cover.

```text
Use AUQChem: the auqchem router, then the pyscf, ukrmolplus and hpc-s3df skills, with the UKRmol+ build of P1.
1. Geometry: build twist-boat cyclohexane, optimise it with PySCF RHF/cc-pVDZ and geomeTRIC, and symmetrize it to
   D2 exactly (test the PySCF build on the node type first). Orient it yourself, because a D2 molecule has three C2
   axes: centre of mass at the origin; z = the C2 axis through no atom and no C-C bond midpoint; x = the C2 axis
   through two carbons. Carbon 1 = one of the four other carbons, the one with z < 0 and x > 0.
2. Target: RHF/cc-pVDZ (spherical), all 120 virtuals, in the C2(z) subgroup only (GBTOlib sym_op ['XY'], irreps A
   and B). Make sure PySCF keeps your frame, and fix the Molden file for GBTOlib.
3. model.json for a run directory <run>, following the validated ukrmolplus recipe:
   - six frozen-orbital C 1s^-1 doublets (holes), all channels coupled;
   - N+1 space = each hole x continuum + each hole x every virtual (l2_virtuals true; these terms are essential for
     core holes) + the neutral HF configuration;
   - rmatrix_radius 13; swmol3.continuum.q1.r13.L6; del_thrs 1e-7; ismax 2; raf 13;
   - energy_ranges [[0.002, 0.002, 500], [1.01, 0.01, 1905]] (eV, relative to the lowest ion state);
   - UKRmol+ default initial state; length gauge.
4. Check containment and continuum deletions: python3 <scripts>/lindep_check.py <run> (occupied orbitals well below
   1e-6 outside r = a, virtuals below 1e-5).
5. Give me the cost, then run one held job on one node with 2 MPI ranks x 16 OpenMP threads and 128 GB (more ranks
   run out of memory in the integrals):
   python3 <scripts>/run_core_se.py <run> all --dry-run
   python3 <scripts>/run_core_se.py <run> all --np 2 --bin <ukrmol-bin>
   Then:
   python3 <scripts>/postprocess.py <run> --no-localize
   python3 <scripts>/validate_against_dipelm.py <run>
6. Report the total cross section and beta of all six holes for 0.05-15 eV (above 15 eV this basis has
   pseudo-resonances), and plot them. Write the sigma and beta columns of results/cyclohexane_c1s.csv and the P3
   rows of results/key_numbers.csv, then run compare_results.py with --upto P3.
```

**Done when:** the Koopmans ion energies equal E_HF − ε(1s) to about 1e-8 Ha; the collapse guard passes; Gate B
passes; `compare_results.py --upto P3` passes.

**You should see:**
- a Koopmans C 1s ionization energy of 305.35 eV (above the measured value, as expected without core-hole
  relaxation);
- the total σ at its grid maximum, 6.49 Mb at 4.36 eV;
- β = 0.75 at 5 eV.

Plot: `results/cyclohexane_c1s.png`, panels a and b.

## P4. Emission from one carbon: the molecular-frame C 1s amplitude (minutes; no new UKRmol+ run)

```text
Use AUQChem (ukrmolplus), with the cyclohexane run <run> of P3.
1. Write perm.json = {"perm": [...]}: the atom permutation of the C2(z) rotation of your geometry.
2. Build holes localized on each carbon:
   python3 <scripts>/postprocess.py <run> --element C --c2-perm perm.json --no-dyson
   This takes a Loewdin projection of the six hole orbitals on the C 1s functions, combines the channels at equal
   kinetic energy, and takes the relative channel signs from the signed DENPROP ion-ion dipoles. Check that each hole
   sits on its own carbon and that C2 partner holes are exact images.
3. For the hole on carbon 1 and polarization along z, evaluate the molecular-frame amplitude
   A_z(k) = sum_lm X_lm(k) (-i)^l e^{i sigma_l} conj(D_lm,z) from the localized dipoles.h5, on a 3-degree
   (theta, phi) grid, at the computed energies nearest 2, 5 and 10 eV. Plot |A_z| as 3-D surfaces with one radius
   scale, next to the molecule with carbon 1 and the z axis marked. Only |A_z|^2 is used, so the arbitrary sign of
   each final state does not matter.
4. Report the ratio I(+z)/I(-z) = |A_z(+z)|^2 / |A_z(-z)|^2 for 2-15 eV and plot it. Write the I_pz_over_I_mz_C1
   column of results/cyclohexane_c1s.csv and the P4 rows of results/key_numbers.csv, then run compare_results.py.
```

**Done when:** the carbon 1 hole has at least 0.999 of its population on its own atom; C2 partner holes are images to
about 1e-15; the six localized holes add up to the six channels; `compare_results.py` passes.

**You should see:** a population of 0.9991 on carbon 1, and I(+z)/I(−z) = 0.23 at 5 eV. Plots:
`results/fig6efg_cyclohexane_C1_mf.png` and `results/cyclohexane_c1s.png`, panel c.
