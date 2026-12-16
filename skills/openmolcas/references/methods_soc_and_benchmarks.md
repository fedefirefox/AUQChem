# Methods: basis, relativity, spin–orbit coupling, CASPT2 settings, active spaces, benchmarks

Status tags as in build_and_run.md.

**Acronyms:**
- **ANO-RCC:** atomic natural orbital, relativistic core-correlated basis.
- **DKH2:** 2nd-order Douglas–Kroll–Hess scalar relativity.
- **AMFI:** atomic mean-field spin–orbit integrals.
- **SOC:** spin–orbit coupling.
- **XMS-CASPT2:** extended multistate CASPT2. **RASPT2** is the same on a RAS reference.
- **IPEA:** the CASPT2 zeroth-order shift.
- **RICD:** atomic compact Cholesky decomposition.
- **FC:** Franck–Condon.

## Basis and relativity for heavy atoms [validated 12 Nov 2026]
- **Use all-electron ANO-RCC.** OpenMolcas then switches on DKH2 and AMFI automatically.
  - **ECP + AMFI is useless for heavy-atom SOC.** An ECP is also incompatible with DKH.
  - ANO-RCC-VDZP contractions are tabulated in the OpenMolcas basis library (`basis_library/basis.tbl`; e.g. iodine [6s5p3d1f], bromine [5s4p2d]); check the contraction of each heavy atom there.
- **Always benchmark the atomic SOC first** (the heavy atom's fine-structure splitting vs the tabulated experimental value, e.g. from NIST; validated on iodine, ²P₃/₂–²P₁/₂ = 7603 cm⁻¹ ≈ 0.943 eV):

  | Basis / Hamiltonian | Result vs experiment |
  |---|---|
  | ANO-RCC-VDZP (CASSCF ≈ CASPT2) | within ~10 % |
  | ANO-RCC-VTZP | the same as VDZP (basis converged for SOC) |
  | def2-SVP / ECP + AMFI | **~100× too small** |

  The ECP setup's SOC was ~100× too small, so every dynamics result built on it was unusable.

## XMS-CASPT2 settings that worked [validated]
- **Settings (validated default for valence states; deviate when a benchmark says so, and record it):**
  - IPEA 0 and an imaginary shift of 0.3 Eₕ;
  - RICD 10⁻⁴ for dynamics. Sensitivity runs used RICD 10⁻⁶ or conventional integrals.
- **The imaginary shift is a per-variant choice, not a constant** [validated 18–21 Nov 2026, the published N₂O core-hole case]. 0.3 was clean for the first core-excited grid's setup, but when it was reused for larger-basis variants the intruders came back (CE reference weights far below the typical value); 0.5 fixed them. Re-gate the reference weights (minimum per point, typical − 0.03) for every new basis, active space or state class, and rerun the whole grid at one shift (core_hole_states.md, "intruders").
- **Frozen cores:** CASPT2 freezes the deep cores by default (e.g. C 1s and a heavy atom's inner shells); the outer
  shells stay correlated. Check in the CASPT2 output which shells are frozen.
- **The `FROZen` default is max(RASSCF frozen, deep core)** [validated 15 Nov 2026].
  - If core orbitals are *active* (core-hole RAS), the default freezes valence orbitals instead. In a C/N/O molecule with N 1s and O 1s active, it would freeze two valence σ.
  - Set `FROZen` explicitly, here to the number of C 1s orbitals.
- **Set CASPT2 `THREsholds` from the start on large RAS references.**
  - The next input line holds THRSHN and THRSHS, e.g. `1.0e-8 1.0e-6` (the defaults are 1e-10 and 1e-8; keyword verified in `src/caspt2/inputdata.F90`).
  - Without it, a 10-state XMS-RASPT2 on a ~96k-CSF reference hit the linear-dependence stop after ~9 h (convergence_remedies.md).
- **Spin–orbit states (SO-XMS-CASPT2):** RASSI with `EJOB` puts the CASPT2 energies on the diagonal, and AMFI SOC couples the XMS-rotated wavefunctions (JobMix files). SHARC_MOLCAS does exactly this.
- **Cost:**
  - XMS-RASPT2 with 22 active orbitals and ~96k CSFs: ~1 h per state on 8–24 threads; 12-root core manifolds ~17 h each on 8 threads.
  - SO-XMS-CASPT2 (small valence active space), 5 S + 4 T: one analytic gradient ~100 s, one single point ~90 s.
  - Threads for large XMS-RASPT2: `MKL_NUM_THREADS=1` + OpenMP (build_and_run.md, "Threads").
  - **Exactly planar molecules with conventional integrals can be pathologically slow** [validated 18 Nov 2026, Example B extension runs]: an exactly planar molecule needed 6–9 min per RASSCF iteration against 7 s for a near-identical one with the same CSF count; RICD brought it to ~1 min. Use RICD (or time one iteration) before blaming the active space.
- **The multistate coupling of XMS scales with the number of state pairs; budget it** [validated 22 Nov 2026, a hydrated transition-metal anion project; Nov 2026, Example B extension runs].
  - In the multistate coupling phase (MCCTL) a ~27e/16o RAS spent minutes per state *pair*, so an XMS over N roots costs ∝ N². XMS over 32 roots would have needed ~2 days per geometry and could never fit a 24 h limit; in another project a job with all 12 roots solved died at the 3.5-day limit in this final phase, with no output.
  - Rule: measure the per-pair time on one geometry first (log timestamps of the coupling phase), and write the wall-time budget for every phase, the last one included.
  - If XMS over everything does not fit: XMS over the bright/target subset (e.g. ground manifold + the pumped band, ~14 roots) plus single-state PT2 (`NOMUlt`) energies for the rest. State it as an approximation in the report: no XMS mixing between the subsets, so intensity borrowing by the dark states is neglected; use the XMS subset for the gate quantities (pump band, bright lines).
- **IPEA:** use IPEA 0, and test 0.25 for sensitivity (Zobel, Nogueira, González, Chem. Sci. 8, 1482 (2017)). [pending]
  - **Time one block at 0.25 first:** in a core-hole XMS-RASPT2 test, 2 of 8 blocks ran their multistate coupling ~30× slower than at IPEA 0, cause unknown; one could not finish in 48 h (convergence_remedies.md #18). [25 Nov 2026]

## Active-space selection by Mulliken character [validated 12 Nov 2026]
Automatic selection after SCF (a project tool `check_orbitals.py` → `orbital_report.json`; pattern, not shipped: the rules below are what it implemented):
- **n (lone pair of the bonded heteroatom):** ≥ 0.8 of the orbital's population on that atom.
- **σ:** occupied, with character on both atoms of the bond.
- **σ\*:** valence-p population of the bonded heteroatom > 0.3 and H < 0.5; take the lowest ones needed.
- **A σ\* LUMO can have a *negative* carbon Mulliken population.** Don't require C > 0.
- Record the core-orbital index (e.g. the C 1s MO number) for the later core-hole partition. Index-based keywords must be rebuilt from the orbital file actually read (core_hole_states.md).

## The state average must hold every state class the observable needs [validated 21 Nov 2026, a hydrated transition-metal anion project]
- **What happened:** two successive liquid-phase active spaces converged cleanly but contained no charge-transfer (LMCT) states at all, although the pumped band is LMCT: the first selected the wrong metal-centred virtuals, the second let competing metal orbitals take the roots (≈ 0.5k core-h, three model versions). A third version put those competing virtuals in RAS3 (≤ 1 electron), which left room for the LMCT roots.
- **Rules:**
  - Before production, list the state classes the observable needs (e.g. LMCT, MC/d–d, ππ\*, nπ\*, Rydberg) and check that each is present in the SA at the reference geometry.
  - Restrict orbitals that compete for the roots (RAS3 ≤ 1 electron, or RAS1 ≤ 1 hole) rather than dropping them.
  - Gate on a computed character weight of the target class (e.g. the RAS1 hole population for donor → metal transfer > 0.1), not on convergence.
- **Character gates must be symmetry-aware.** Donor orbitals of the same irrep can mix π and σ ligand character physically; a gate that demanded a pure π per orbital failed valid runs. Gate on sums over the set (e.g. Σ ligand-π over all donors above a threshold, each donor ligand-centred with metal d < 0.1), and test a new gate on runs known to be good before enforcing it.

## Probe and RAS3 virtuals: by character, never by orbital energy [validated 21–22 Nov 2026, a thio-nucleobase project]
- **What happened:** a probe RAS3 made of the "lowest three" virtuals missed the σ\* of the bond to the probed heteroatom (it lay higher, with most of its density on that atom), so a ground-state probe band was absent; results built on it were withdrawn. Later, a cut of RAS3 in the snapshot probe without rerunning the ground-state gate put a ground-state line a few eV off; the user caught it, not a gate.
- **Rules:**
  - Select probe virtuals by computed character (population on the probed atom, σ\*/π\*, the bonds that change in the dynamics).
  - **Rerun the ground-state probe gate after any change of the probe space** (RAS3 size or set, roots, orbitals, Hamiltonian).
  - Reselecting RAS3 per snapshot can change its composition along a trajectory and create spectral jumps: fix the set, or record the selected orbitals per snapshot and check for jumps.
  - Line assignment and the core-root count for excited-state finals: [xray-spectroscopy](../../xray-spectroscopy/SKILL.md).

## State averaging and multiple CASSCF solutions [validated 18 Nov 2026, Example E]
- **A top averaged root that changes character drags the SA orbitals.** One root too many split the Wigner geometries into two solutions, and test trajectories jumped 0.1–0.2 eV in one step. Drop the superfluous root.
- **Check the whole spectrum ensemble, not only FC.** Classify the active natural orbitals per geometry.
  - Two solutions show as a bimodal f or XMS−CAS shift and a low XMS/CAS correlation.
  - Classes whose sorted occupations agree within 0.03 are one solution.
  - Step overlaps do not see it.
- **Guess orbitals with diffuse bases:** canonical aug virtuals are all diffuse, and Mulliken labels are meaningless.
  - Valence virtuals from IAOs (multi-start Pipek–Mezey); the Rydberg space by Fock diagonalisation in the complement.
  - Label s/p/d by centroid probes, and re-orthogonalise the rotation.
  - **Centroid labels can mislabel Rydberg orbitals** [validated 18 Nov 2026, Example E]: one basis's single Rydberg orbital was labelled "p", but its spread and anisotropy matched the s-like orbital of the other bases, so it was the same 3s state. Identify Rydberg orbitals and states by Δ⟨r²⟩, spatial spread and anisotropy compared across bases and active spaces, not by one label; otherwise a genuine method sensitivity of the 3s energy looks like a different state.
- **A FC Rydberg orbital can leave the space after bond fission.** Restart the earlier steps from the later wavefunction: if the lower solution already exists there, the best solution really changed (no convergence failure) → hand-off (sharc rule 13).

## What dynamic correlation does (valence + core RAS, cc-pVDZ) [validated 16 Nov 2026]
- **Valence:** RASSCF valence energies lack dynamic correlation. XMS-RASPT2 lowers them by roughly 0.5–1.3 eV, most for ionic ππ* states (CASSCF overestimates ionic states).
  - States can reorder.
  - An ionic B-band-type state receives the largest corrections (~1.5 eV or more).
- **Core:** relative core energies move by up to ~0.5 eV, so near-degenerate core pairs can close up.
- **Reference weights:** check that they are balanced (all within ~0.02 of each other) to rule out intruders.
- **Quality:** RASSCF energies alone are not publication quality. Use XMS-RASPT2 energies, and state that the dipoles are RASSCF-level.

## Basis lessons [validated 16 Nov 2026]
- **πσ\*(N–H/O–H) states are Rydberg-like** (Sobolewski et al., PCCP 4, 1093 (2002)). Without diffuse functions (cc-pVDZ):
  - they sit far too high (~2 eV);
  - they mix with the ionic ππ* (La) state and become falsely bright.
  - With ANO-RCC-VTZP they are dark and out-of-plane polarised, as expected.
- **Core-hole energies drop by ~2 eV going from cc-pVDZ to ANO-RCC-VTZP** (core-relaxation/correlation functions). Absolute cc-pVDZ core energies therefore sit several eV above calibrated scales.
- **Scalar relativity:** a non-relativistic basis/Hamiltonian slightly underbinds the 1s. Another reason to use ANO-RCC + DKH2 for absolute core energies.
- **Ground→core dipoles are more basis-sensitive (tens of %) than excited→core 1s→π(hole) lines (a few % in |µ|).**
  - **That holds for |µ| only** [validated 17 Nov 2026, Example B basis ladder]: the *position* of the excited-state pre-edge line relative to its own edge moved by ~1 eV between cc-pVDZ and ANO-RCC, and its intensity relative to the ground-state main peak changed by up to ~2×. Basis-insensitive dipoles do not make a basis-insensitive transient spectrum; converge the basis on the plotted quantity (line position vs edge, ratio to the S₀ peak).
  - Valence↔valence and core↔core dipoles were the most basis-sensitive (factors 1.3–3 between bases).
- **State averaging changes the dipoles too:** SA-3 vs SA-10 changed a valence transition dipole and the S₀ permanent dipole by ~10–40 %. Keep the SA set fixed across compared calculations.
- **Order of dipole differences between variants, largest first:** state identity/ordering in the target slots > basis > state averaging > PT2 mixing of near-degenerate pairs > active-space size (< 10 %). Symmetry and extraction were ruled out (selection rules satisfied; printed vs recomputed f agree).
- **Change one thing at a time.** One variant changed basis, DKH2 and RICD together, so its shifts could only be read as a combined effect.
- **No diffuse functions** also means no carbon Rydberg (3s/3p) final states in a K-edge. Expect an unmatched bump a few eV above the main C 1s → σ* line.
- **Rydberg energies at CASPT2 can move several tenths of an eV between basis and active-space variants.**
  - Referee with EOM-CCSD aug vs d-aug: d-aug moving the state ≤ 0.1 eV, plus agreement within 0.3 eV, keeps the level.
  - Carry the spread as a systematic. [validated 17–18 Nov 2026, Example E]

## Dipoles: two levels, judged separately from the energies [validated 16 Nov 2026]
- RASSI between RASSCF states is the method; OpenMolcas has no fully correlated CASPT2 transition moments. Report two levels:
  - **(a)** RASSCF-state RASSI;
  - **(b)** PT2-mixed RASSI over the XMS JobMix states with `EJOB`. It corrects the *mixing* of near-degenerate states, but not the correlation of the wavefunctions themselves.
- **A difference (a) − (b) > 20 %** flags a transition whose dipole needs an independent benchmark (EOM-CCSD / CVS-EOM-CCSD or CVS-ADC(2)) [pending].
- **Better energies do not imply better dipoles.** The dipole-quality measures are the gauge ratio f_velocity/f_length and the basis ladder (rassi_data_and_checks.md).
- **Label it honestly:** "RASSCF dipoles + XMS-RASPT2 energies". Never call the dipoles RASPT2.

## Benchmark chain for a new system (what we ran, in this order) [validated]
| Benchmark | Compared with | Note |
|---|---|---|
| Atomic SOC splitting (heavy atom) | experiment (table above) | several bases |
| S₀ geometry (XMS-CASPT2 analytic gradients) | experimental structure | bond lengths to ~0.02 Å |
| Harmonic frequencies (parallel numerical Hessian) | experimental fundamentals | low modes to a few cm⁻¹, C–H modes high (harmonic) |
| FC excitation energies and oscillator strengths | high-level literature (e.g. MRCI+SO) | |
| UV absorption band from a Wigner ensemble of single points | measured cross section | fit the pump energy shift from the band *shape* (../../sharc/references/initial_conditions_and_coherent_launch.md) |
| Ground-state core spectrum | measured pump-off spectrum | fit shift and width (../../xray-spectroscopy/references/fits_onsets_and_experiment.md) |

Benchmark pass criteria and smoke tests are defined in [qc-workflow](../../qc-workflow/SKILL.md).
