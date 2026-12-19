# N2 KLL Auger example: prompts

Each part is self-contained. Ask for one part ("replicate part P1 of the N2 Auger example") or both in order. P2
reuses P1's run at the equilibrium geometry and its assignment.

## P1. The line energies and their assignment (~25 min, 1 core)
```
Use the AUQChem auger skill (with openmolcas) to compute the N2 KLL normal Auger lines after N 1s ionization, and
assign them to the 9 measured lines of Cryan et al., J. Phys. B 45, 055601 (2012), Table 1.
- Spec: copy <plugin-root>/skills/auger/references/examples/n2_kll.json unchanged: N2 at r_e = 1.0977 A, C2v,
  ANO-RCC-VQZP with DKH2; the N1 1s orbital Pipek-Mezey localized and alone in RAS1 (the other 1s inactive);
  full-valence RAS2 with the virtuals picked by parity and l, never by energy; 30 roots per irrep for the singlet
  and the triplet dications; MS-RASPT2 with IPEA 0 and an imaginary shift of 0.25.
- Integral table: the OCA.dat shipped with OpenMolcas v26.06 has nitrogen entries 10x too large (reported-bugs
  OM-001). Download the McGuire table (python3 -m pip download auger-oca==2.0.0 --no-deps; auger_oca/OCA.dat in the
  wheel), check it with oca_table_check.py, and use it: AUQ_AUGEROCA_TABLE=<file> in the run, or afterwards
  augeroca_rerun.sh --table <file> --name mcguire.
- Run in <project-root>/runs/P1/ on one core: auger_mol.py orbitals, run_molcas.sh, auger_mol.py prepare,
  run_molcas.sh on the state input (about 20 min), then auger_mol.py collect --oca mcguire, which writes
  runs/P1/states/results_mcguire.json.
- Gates before any comparison: G1 partition and G3/G4 (auger_gates.py --window-lo 334); G2 the core hole
  (openmolcas core_hole_gate.py --ref-orb <orb>.local.h5 --ref-mo 1,2); G5 the 1s IE within 0.5 eV of the measured
  409.98 eV; Gamma_total and the lifetime check of collect.
- Assign by spin, irrep and hole vector: auger_assign.py runs/P1/states/results_mcguire.json
  <plugin-root>/skills/auger/references/examples/n2_kll_cryan2012_reference.csv runs/P1/assign --tag n2_kll
  --measured <measured-data> (Cryan Fig. 5; or --no-reference "<reason>" without it). Score on the 4 lines on which
  both experiments agree; apply no shift.
- Then: python3 <plugin-root>/examples/n2_kll_auger/make_results.py <project-root> --parts P1
```
**Done when:**
- G1–G5 pass;
- all 9 measured lines are assigned;
- `make_results.py` prints PASS for its run checks.

**You should see:**
- 1s IE 409.57 eV;
- X ¹Σg⁺ at 367.09 eV and ¹Πu at 364.52 eV;
- all 9 lines within −0.23 to +0.30 eV of Cryan with no shift (median 0.24 eV on the 4 robust lines);
- Γ_total 94.7 meV (7.0 fs);
- `results/fig_n2_kll_lines.png`.

## P2. The spectrum (~45 min, 1 core)
```
Use the AUQChem auger skill to compute the N2 KLL spectrum from the P1 run, with nothing fitted.
- Run the P1 chain twice more, at R = r_e - 0.02 A and r_e + 0.02 A (auger_mol.py ... --set
  'geometry_angstrom=[["N1",0,0,0.53885],["N2",0,0,-0.53885]]' and 0.55885), in runs/P2/rm and runs/P2/rp, with the
  same McGuire table and collect --oca mcguire.
- Spectrum: auger_spectrum.py runs/P1/states/results_mcguire.json runs/P2/rm/states/results_mcguire.json
  runs/P2/rp/states/results_mcguire.json runs/P2/spectrum --delta 0.02 --omega-cm 2358.57 --mu-amu 7.0015
  --instr-fwhm 0.13 --assignment runs/P1/assign/n2_kll_assignment.csv --measured <measured-data> (or --no-reference
  "<reason>"). Lines are followed to the displaced geometries by hole vector and KE, never by root number.
- Line shape: a Lorentzian FWHM equal to Gamma_total; a Gaussian FWHM sqrt(FWHM_vib^2 + 0.13^2) eV, with FWHM_vib
  from the reflection approximation. Fit nothing. Show the unshifted curve; at most one labelled shift (minus the
  mean error of the 4 robust lines).
- Then: python3 <plugin-root>/examples/n2_kll_auger/make_results.py <project-root> --parts P2
```
**Done when:**
- every assigned line is tracked to both displaced geometries;
- the spectrum is written;
- `make_results.py` prints PASS.

**You should see:**
- FWHM_vib of X ¹Σg⁺ 0.49 eV and of ¹Πu 1.36 eV;
- the one shift −0.12 eV;
- against Cryan's Fig. 5, if you supplied it: r = 0.87 unshifted and 0.93 shifted;
- `results/fig_n2_kll_spectrum.png`.
