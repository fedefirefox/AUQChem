# Choosing methods: decision trees

Tags:
- [validated] = used and checked in our projects;
- [literature] = recommended in the literature (see literature.md);
- [guidance] = our judgement, untested here.

## 1. Valence excited states that the pump reaches
- **Is the excitation multiconfigurational, or does the dynamics break bonds or reach conical intersections?** (Bond fission, n→σ*, near-degenerate states.) → **CASSCF orbitals + (X)MS-CASPT2 energies** (OpenMolcas).
  - XMS-CASPT2 gives smooth surfaces near crossings [literature]. In production: SO-XMS-CASPT2 with a small valence active space and ANO-RCC-VDZP [validated].
- **Heavy atoms (e.g. I, Br, metals) or spin-forbidden channels?** → spin–orbit coupling is mandatory.
  - Use AMFI with all-electron relativistic basis sets (ANO-RCC + DKH2), in RASSI.
  - **Benchmark the atomic SOC splitting first.** def2/ECP + AMFI gave a 100× too small splitting for iodine [validated].
- **Light-atom triplets:** compute the SOC along a bond-breaking cut and make a Landau–Zener estimate per passage. If the ISC yield is below the ensemble's statistical error, run singlets and report ISC as a limitation. [validated 18 Nov 2026, Example C]
- **Single-reference excitations, large molecule, short times?** → TDDFT or ADC(2) [literature].
  - Check: charge-transfer errors, the S₁/S₀ intersection topology (wrong in linear-response TDDFT), and doubly excited states [literature].
  - **Charge-transfer bands:** the functional dependence exceeded 0.5 eV, and a functional that agreed did so partly by error cancellation; multireference results decide which states exist, TDDFT/TDA is the screen and the simplest theory shown next to them [validated Nov 2026, a solvated transition-metal complex].
- **Ballistic extrapolation from FC gradients** (a quick first-motion estimate) (constant force or a short-time harmonic model on the S₀ modes) holds only for the first few fs (< ~7 fs estimated); for a planar molecule it gives no out-of-plane motion by symmetry, which only zero-point motion in the trajectories provides [general guidance, 20 Nov 2026, a thio-nucleobase project].
- **Validate against the measured UV absorption band when one exists (otherwise against a high-level reference)**, fitting a pump-energy shift with a pre-set R² threshold [validated].

## 2. Core-excited states (X-ray probe)
- **Multiconfigurational valence states** (the probe acts on the dynamics' own wavefunctions) → **RASSCF with the core orbital in RAS1 (one hole) + HEXS projection**, orbitals relaxed for the core hole, then RASSI for valence → core transition dipoles, with SOC [validated].
  - The core-excited *and* valence states must share the same active space, so that RASSI couples them consistently.
  - Phases and ordering of the RASSI states must be mapped to SHARC's states at every step (see openmolcas, xray-spectroscopy) [validated].
- **Single-reference alternatives:** CVS-ADC(2)/(3), CVS-EOM-CCSD, or ΔSCF / restricted-window TDDFT for static spectra and benchmarks [literature].
- **Pass criteria:** the ground-state spectrum vs the measured pump-off spectrum (feature spacing, relative intensities). Fit a single energy shift and an instrument broadening on a Wigner ensemble, not on one geometry [validated].
- **L-edges (2p, 2s) and RIXS/PFY:** the same RAS/RASSI route with the 2p (or 2s) shell in RAS1 and SOC in RASSI; per-edge lifetimes; RIXS from Kramers–Heisenberg on the same RASSI data → [openmolcas core_hole_states.md](../../openmolcas/references/core_hole_states.md), [xray-spectroscopy ledge_rixs_pfy.md](../../xray-spectroscopy/references/ledge_rixs_pfy.md) [validated Nov 2026, static L-edge XAS/RIXS of a hydrated transition-metal anion; S L-edges of a thio-nucleobase].

## 3. Nuclear dynamics
```
Few strongly coupled modes (≲ 10–20), coherence or interference matters, core-hole lifetime or Auger loss, vibronic spectra
   → MCTDH / ML-MCTDH in a vibronic-coupling (LVC/QVC) model                  [literature; see mctdh]
     which engine by size, what to install, how to chain it: mctdh/references/choosing_an_engine.md
     (≤ 4 modes exact grid; 2 to ~6 our multi-set MCTDH; from ~7 to tens of modes a tree network or our ML-MCTDH)
Full dimensionality, bond breaking, many states, ~100 fs – ps
   → trajectory surface hopping (SHARC), with ab initio electronic structure on the fly   [validated]
Need nuclear quantum effects on the fly, moderate size
   → DD-vMCG, AIMS / MCE                                                      [literature]
Long times or large ensembles with an affordable model
   → TSH or MCTDH on an LVC / machine-learned potential (SHARC LVC; ML)       [literature]
```
- **SHARC representation.** Integrate in the spin–orbit (diagonal) basis for heavy-atom systems, where the spin–orbit fine-structure channels are physical.
  - The MCH representation is wrong physics for those channels.
  - **Weak SOC (≲ 50 meV, 3d metals) with symmetry-uncoupled or degenerate state manifolds:** the diagonal representation
    hopped into uncoupled, empty states and EDC turned that into a spurious ISC population (0.14 vs 0.01 in the MCH
    representation) [validated 4 Dec 2026, an LVC ensemble of a 3d-metal complex]. Use `surf mch` there, and run the
    hop-consistency gate (`sharc/scripts/hop_consistency.py`) on every ensemble whatever the representation.
  - Use local diabatization via wavefunction overlaps (no NAC vectors needed) [validated].
- **Gradient correction trade-off:**
  - `nogradcorrect` is cheaper and avoids force spikes, but omits the NAC and d(SOC)/dR force terms, giving a smooth energy drift (its rate is predictable from those terms).
  - `gradcorrect` costs about 2.8× and did not remove the stops.
  - `tdm`-based correction gave singular rescaling spikes [validated].
- **Decoherence:** SHARC's energy-based decoherence (EDC, 0.1 Hartree) is the common default in published SHARC work on heavy-atom systems [literature]. See literature for alternatives and the population-consistency check.

## 4. Continuum (photoionization, scattering, attosecond streaking/RABBITT)
- **Molecular photoionization dipoles over a range of energies, with correlated target states** → **UKRmol+ R-matrix** (see ukrmolplus).
- **Time-dependent strong-field / attosecond dynamics with R-matrix** → RMT (R-matrix with time dependence) [literature].
- **Quick estimates** → Dyson orbitals × Coulomb/plane waves [literature/guidance].
- **Small molecules with correlated parent-ion channels, autoionizing resonances, Fano profiles, delays near
  resonances** → **XCHEM** (Gaussian–B-spline close coupling; see xchem; installed and gated on H₂ tutorials, not yet
  benchmarked on a molecule here) [guidance]; cross-check with UKRmol+ on the same molecule.
- **Orbital-resolved single-channel σ, β and dipoles, a cross-check of UKRmol+** → **epolyscat** (ePolyScat: single-centre
  expansion, static exchange/SECP; optional skill for licence holders, status draft; Molden files from PySCF or
  OpenMolcas not yet read, epolyscat rule 4); without a licence, its published results serve as reference data
  (examples/photoionization_dipoles_ukrmol) [guidance].

## 5. Environment: solution, embedding, anions
```
Gas-phase experiment, neutral or cation                 → isolated molecule
Solution, neutral solute, no specific H-bond chemistry  → PCM check, then point-charge snapshots if bands move
Solution, specific solute–solvent bonds or CT to solvent → explicit QM first shell + bulk point charges (MD snapshots)
Any anion, above all multiply charged                    → ELECTRON-BINDING GATE first: VDE(model) > E(pump) + margin
Expensive level in the environment                       → Δ(embedded − bare) at a cheap level, added to the high-level bare result;
                                                            one full-level snapshot if any feature moves > 0.2 eV
Dynamics in solution                                     → SHARC_QMMM (subtractive; zero MM charges on QM atoms; FD-test PC gradients)
```
Details, the model ladder and pitfalls: [environment_embedding_and_anions.md](environment_embedding_and_anions.md). [validated 20–23 Nov 2026, a hydrated transition-metal anion project; QM/MM dynamics untested]

## 6. Prototyping and cross-checks
- **PySCF** for quick SCF/CASSCF, integrals, orbitals and custom analyses.
  - Test compiled packages on the target CPU first, with a real integral call: a conda PySCF build for microarch level 4 (AVX-512 code in PySCF's own `libcgto.so`) dies with SIGILL at the first `mol.intor(...)` on AMD EPYC 7713; level-3 builds or the PyPI wheel work [validated]. → [pyscf](../../pyscf/SKILL.md)

## 7. Analysis methods for interpretation
| Question | Method |
|---|---|
| Where are electron pairs (bonds, lone pairs)? | ELF / time-dependent ELF on the wavepacket's 1-RDM [validated] |
| How many electrons per chemical unit? | ELF basin populations (steepest-ascent basins, named by the cores they touch) [validated] |
| Radical character | Odd-electron (unpaired-electron) population from natural orbitals, Head-Gordon index n²(2−n)², Becke-partitioned [validated] |
| Charge transfer | Becke charges vs S₀ at the same geometry; compare channels [validated] |
| What a spectral line probes | Label by transition-dipole direction; check that the decomposition reproduces the total [validated] |
