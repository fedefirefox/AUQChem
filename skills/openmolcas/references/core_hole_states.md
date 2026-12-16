# Core-hole states with RASSCF: one edge, two edges in one partition, relaxation, convergence

Status tags as in build_and_run.md.

**Keywords:**
- **RAS1 / RAS2 / RAS3:** the restricted active subspaces (holes / full CI / particles).
- **`HEXS`:** highly-excited-state projection. It removes configurations in which a RAS space is full.
- **`CRPR`:** core projector, a level shift on configurations with a chosen orbital doubly occupied.
- **`SUPSYM`:** supersymmetry. It locks orbitals in their own rotation group.
- **`CIONLY`:** CI in fixed orbitals.

## One edge (carbon K-edge along trajectories) [validated 12 Nov 2026]
- **Partition:** move the probed 1s orbital(s) into RAS1 with at most 1 hole. The valence CAS goes in RAS2, with an optional RAS3. The production variant had an empty RAS3.
- **Core-excited roots:** `HEXS` (1 1). Production used 20 singlets + 20 triplets per snapshot, i.e. 80 core spin–orbit states after SOC.
- **Valence states in the core partition** (for RASSI): CI-only, with the core orbital in RAS1 and no projection. Precedent: Nam et al., J. Chem. Theory Comput. (2022), doi 10.1021/acs.jctc.2c00064.
- **Relaxed vs CI-only core orbitals: test both, choose by the ground-state gate** (no universal winner):
  - Relax with `SUPSYM` locking the core orbital, or run CIONLY.
  - At this carbon K-edge the relaxed variants matched the measured ground-state spectrum with a much smaller energy shift; CIONLY needed a several-eV shift. [validated 12 Nov 2026]
  - At a metal L₃ edge and at a sulfur L₁ edge the opposite held: CI-only (frozen) core orbitals gave the better line splittings and intensity ratios, despite a larger absolute shift, and are much cheaper per snapshot. [validated 21 Nov 2026, a hydrated transition-metal anion project; 21 Nov 2026, a thio-nucleobase project]
  - **Judge by the shift-independent quantities** (splittings, intensity ratios, band shapes after one global shift), not by the size of the shift.
  - Test several variants at the FC point (RAS3 size; relaxed vs CI-only). At that carbon K-edge all passed the state mapping, and all underestimated the main-line splitting. So the absolute shift and width must come from a fit to the measured spectrum (../../xray-spectroscopy/references/fits_onsets_and_experiment.md).
- **RasOrb `#INDEX` format** [validated with an H₂O test, 12 Nov 2026]: exactly one `* 1234567890` ruler per symmetry. Repeating it before each row aborts RASSCF with "Type=4 is UNKNOWN". An older in-house relabelling tool had this bug; the bundled [scripts/rasorb_index.py](../scripts/rasorb_index.py) (C1 relabelling) and `lib/auqlib/molcas_orb.py` (any number of irreps) write one ruler per irrep.
- **Stalls** [validated 12 Nov 2026]: 1 of 30 Wigner geometries never converged its relaxed HEXS RASSCF. It was still iterating after 1 h, twice, while the others took ~5 min.
  - Keep `MOLCAS_TIMEOUT` + one retry, and make reports tolerate a few missing geometries.
  - Along trajectories, 2 of 31 delays hung (twice each). A 15 min limit is safe.
- **Literature (HEXS core states in RASSCF/RASSI):** Delcey, Sørensen, Vacher, Couto, Lundberg, J. Comput. Chem. 40, 1789 (2019).

## Index-based keywords and the core-stage gate (every edge) [validated 22 Nov 2026, a hydrated transition-metal anion project]
- **What happened:** an L-edge XMS-RASPT2 stage restarted its core RASSCF from a different orbital file (the earlier `rasscf.h5`, in which the 2p sat at another position) but kept the `SUPSYM` lock of the old orbital order. The 2p was not locked, and 7 of 8 core blocks silently converged to *valence* states (RAS1 orbital energies ≈ 0, lowest root a few eV above the ground state instead of hundreds of eV). The status report counted them as done; ≈ 1.5k core-h were lost, and only a methods audit found it.
- **Rule 1: index-based keywords refer to the orbital file actually read.** `SUPSYM`, `ALTER`, `CIROOT` positions, RAS1 positions in `CRPR`, and `TYPEINDEX` must be rebuilt from *that* file on every restart (identify the core orbitals by overlap/character, as above, then write the indices). Never copy them from another stage's input.
- **Rule 2: gate every core stage, at the RASSCF *and* the PT2 level, before RASSI** ([scripts/core_hole_gate.py](../scripts/core_hole_gate.py) on the `.h5`/log, exit 1 = FAIL; a stage that fails exits non-zero):
  - every RAS1 orbital has core character and an orbital energy below a threshold (e.g. < −20 Eₕ for a 3d-metal 2p; the 1s of C/N/O lie lower still);
  - exactly one hole per selected root (n(RAS1) = N − 1);
  - the lowest core root lies far above the valence window (hundreds of eV for K and metal L edges; set the threshold per edge);
  - for PT2: the reference weights pass the intruder gate.
- **The occupation test alone does not catch it** [validated 23 Nov 2026, `core_hole_gate.py` regression on the production pass/fail pair: same verdicts and the same 18 reasons as the production gate]: the bad-SUPSYM blocks still had the correct RAS1 occupation (5.000 for three 2p, one hole), only in the wrong orbitals. Gate on the RAS1 orbital energy, or for CI-only runs (no orbital energies stored) on the overlap identity with a reference core orbital (`--ref-orb/--ref-mo`, > 0.9), **plus** the gap of the lowest core root to the ground state.
- A done-count includes only blocks that passed this gate (status claims: ../../qc-workflow/references/agent_conduct_checklist.md).

## L-edge (2p, 2s) core-hole states [validated 20–22 Nov 2026, a hydrated transition-metal anion project (metal L₃,₂ PFY/RIXS) and a thio-nucleobase project (S L₁, L₂,₃)]
Observables (XAS, RIXS, PFY), broadening, calibration and the spin-free + atomic-SO probe: [xray-spectroscopy ledge_rixs_pfy.md](../../xray-spectroscopy/references/ledge_rixs_pfy.md).
- **Replicate the published partition first.** For a transition-metal complex, start from the published RAS model of the same system (geometry, basis, partition, shift) and reproduce its static spectrum before changing anything; then change one thing at a time (roots, core model, IPEA, environment).
- **Partition (identical for every state, so RASSI can combine them):**
  - RAS1 = the three metal 2p (for a main-group L edge: the three heteroatom 2p for L₂,₃, or its 2s for L₁), **at most 1 hole**;
  - RAS2 = the metal d space plus the ligand donor/acceptor orbitals the spectrum needs (σ-donor e_g-type, π-donor, π\* acceptor), selected by computed character;
  - RAS3 (optional, ≤ 1 electron) for competing virtuals; probe virtuals by character (methods_soc_and_benchmarks.md).
- **Basis and Hamiltonian:** all-electron ANO-RCC (VTZP for the metal), DKH2 + AMFI, RICD (in `&GATEWAY`). Benchmark the 2p⁻¹ spin–orbit splitting first on a small molecule with a measured XPS splitting (an S 2p hydride came within ~3 % with RASSI/AMFI in cc-pVDZ and ANO-RCC) [validated 20 Nov 2026].
- **States:**
  - valence states CI-only in common orbitals (one SA-CASSCF), every irrep and spin multiplicity that SOC connects (e.g. both the ground-state spin and the next higher spin);
  - core states with `HEXS 1/1` **per irrep** (in a centrosymmetric complex the 2p hole is ungerade, so the core states of a gerade ground state are in the ungerade irreps); tens of roots per irrep and spin, then a convergence test with ~25 % more roots on the spectral region of interest;
  - two core models, compared at FC: relaxed (SA-RASSCF per irrep, 2p locked by `SUPSYM`) and CI-only (fixed orbitals). Choose by the ground-state gate (see "Relaxed vs CI-only" above; at the metal L₃ edge CI-only won).
- **Spin–orbit:** RASSI `SPINORBIT` over all valence + core JobIphs gives the L₃/L₂ split and the multiplet structure; SO dipoles must be built from `SFS_EDIPMOM` in this build (rassi_data_and_checks.md).
- **Gate every core block** (previous section) before RASSI: the L-edge failure above happened exactly here.
- **Dynamic correlation:** RASSCF-level L-edge multiplets overestimate crystal-field-type splittings; XMS-RASPT2 on the same model is the published standard. Budget the XMS coupling phase per state pair (methods_soc_and_benchmarks.md, "Cost").
- **Main-group L₁ / L₂,₃ edges along trajectories** (S 2s or the three S 2p in RAS1, CI-only core in the dynamics orbitals): use the dynamics Hamiltonian for the snapshot probe (SHARC_MOLCAS has no DKH key, so never reuse a DKH static shift for the bridge) and calibrate the bridge separately: [xray-spectroscopy](../../xray-spectroscopy/SKILL.md).

## Two core edges (N 1s + O 1s) in one RAS partition [validated 15 Nov 2026]
- **One partition for the valence, N-core and O-core JobIphs:**

  | Space | Content |
  |---|---|
  | inactive | all other 1s + occupied valence σ |
  | RAS1 | N 1s, O 1s (active positions 1, 2), at most 1 hole |
  | RAS2 | the full π space (occupied π incl. the N and O π lone pairs + π*) |
  | RAS3 | the lowest σ* (σ*(N–H), σ*(O–H), σ*(C–H), ring σ*), at most 1 electron |

  RASSI accepted the three JobIphs, and the full valence/N/O dipole matrix comes from one RASSI.
- **`HEXS` acts on a whole RAS space, not on an orbital** (manual: "eliminate the maximum occupation in one or more RAS/GAS"). With two 1s orbitals in RAS1 it cannot choose the site.
  - **N-core:** `HEXS 1/1` alone. The N-hole states are the lowest of what remains.
  - **O-core:** `HEXS 1/1` + `CRPR 2 33.0`. The projector on active orbital 2 (O 1s), shifted by 33 Eₕ, lifts every configuration with O 1s doubly occupied, i.e. the N-hole configurations.
  - **VAL:** no projection. The RAS1 hole is allowed but unused (n(1s) = 2.000 to 10⁻⁶).
- **`CRPR` is broken whenever NISH > 0 (v26.06 b65003763).**
  - `mkproj.F90` overlaps the core vector with CMO columns 1..NASH, i.e. with the *inactive* orbitals, so the projector is zero.
  - Symptom: the "O-core" run returns N 1s-hole roots (n(N1s) = 1).
  - Fix: offset the columns by NFRO + NISH: [patches/openmolcas/crpr_mkproj_nish.patch](../../../patches/openmolcas/crpr_mkproj_nish.patch) (LGPL-2.1; `check_patch.sh` tells whether it applies), built as a rasscf-only overlay or a full rebuild ([README](../../../patches/openmolcas/README.md), build_and_run.md).
  - With the fix: n(O1s) = 1.000, n(N1s) = 2.000.
- **Lock both 1s orbitals with `SUPSYM` in every run, valence included.** Syntax: `2 / 1 i / 1 j`, with the positions in INPORB order.
  - The projector is then exact on the target states (n(1s) = 1 exactly).
  - The 1s orbitals are identical in all JobIphs.
  - All other orbitals relax.
- **Identify each 1s by overlap with the SCF 1s before every stage.** Natural-orbital output may reorder RAS1 (expected overlaps: 1.000).
- **`HEXS`, `SUPSYM` and `TYPEINDEX` work together with orbital optimisation.**

## Convergence of RASSCF with a weakly occupied RAS3 [validated 15 Nov 2026]
- **The default THRS (1e-8, 1e-4, 1e-4) is unreachable.** Weakly occupied RAS3 orbitals make the RAS3–secondary rotations nearly redundant.
  - A 3-root valence test reached dE 1e-7 at iteration ~90, then oscillated by 1e-3 Eₕ (a quasi-Newton instability).
- **`THRS = 1.0e-6 1.0e-2 5.0e-4` converged** (energy / rotation / gradient). The rotation threshold is 100× looser than the default.
  - A tightened test (1e-2 → 1e-3 on one manifold, check the dipole change) is still missing [pending].
- **Restart from the running job's JobIph** (`JOBOLD` + `JOBIPH`, with explicit INACTIVE/RAS1/RAS2/RAS3). It saved ~1 h.
- **Fallback:** if a stage does not converge in 200 iterations, re-solve the CI exactly (CI only) in its last orbitals. The JobIph then always holds true eigenstates of the partition.
- **Typical runs (~96k CSFs):**

  | Run | Iterations | Time per iteration |
  |---|---|---|
  | 10-root valence | ~40 | ~1 min |
  | 12-root core | 55–80 | ~40 s |
  | 3-root core | ~115 | ~10 s |

  Final ΔE ~10⁻⁶ Eₕ, max BLB ~5·10⁻⁵.
- **A single-root RASSCF with an almost empty RAS3 diverged:** the 1s rotated into the secondary space and the energy rose by ~30 Eₕ. Use CI-only for such a reference.

## Which roots, and how to name them [validated 16 Nov 2026]
- **The number of state-averaged roots changes the order of near-degenerate core states.** At one N edge, SA-3 and SA-12 gave different lowest N 1s states (1s→π* vs 1s→σ*(N–H)).
- **Root window:** the valence average must contain every state that can mix with a target.
  - A bright state at the top of the window was split over two roots, and the orbital oscillation seen earlier was the symptom of root flipping at the window edge.
  - Enlarge the window (e.g. 10 → 16 roots).
- **Always match states by character across calculations, never by rank.**
  - In a RAS3 12 → 16 sensitivity test, two core states 0.25 eV apart swapped order.
  - Once matched by NTO character, their dipoles agreed within a few %.
- **Sensitivity RAS3 12 → 16** (subset RASSI): valence states moved by ±0.02 eV, core states by up to −0.25 eV, matched dipoles by < 10 %.
- **What such a space leaves out:**
  - the in-plane lone pairs and the occupied σ (no nσ*/σσ* states, no σ-hole shake-up);
  - RAS3 ≤ 1 electron, i.e. no 1s→σ* + π→π* shake-up.

  Acceptable for the lowest states; relevant above ~8 eV.
- **XMS-RASPT2 on core manifolds** mixes near-degenerate core pairs strongly. Report the PT2-mixed dipoles too (rassi_data_and_checks.md).
- **Converge the core-root count** before interpreting features near the top of the computed manifold (K- and L-edges
  alike): registered map-change criterion, flat state density, root count against the reference calculation
  ([xray-spectroscopy ledge_rixs_pfy.md](../../xray-spectroscopy/references/ledge_rixs_pfy.md), "Enough intermediate states").

## Two inequivalent core sites of one element in one RAS1, and state averaging [validated 18 Nov 2026, replication of the published N₂O core-hole coherence (Rodríguez-Cuenca 2024)]
- **Setup that reproduces the published (16e,12o) XMS-CASPT2:**
  - both N 1s in RAS1 (at most 1 hole), locked with `SUPSYM`;
  - `HEXS 1/1`; CE roots in the irrep the pump polarization selects (B₁ for x ⊥ axis in C₂ᵥ);
  - ground state in the same partition (1 root, no HEXS);
  - RASSI on the two JobMix files.
  - Each root's site comes from the RASSCF active density (2 − n(1s) on each RAS1 orbital = 1.000 / 0.000). XMS barely mixes the two sites.
- **Balance the SA window by hole site.** With SA-4, three of the four roots were hole-on-site-A states (the main line + two shake-ups ~7 eV up).
  - The averaged orbitals then favour site A: the RASSCF site gap was 5.96 eV and XMS-CASPT2 had to correct it by 3.4 eV.
  - The final gap was 2.56 eV against 3.6 eV measured.
  - **SA over only the states inside the pump window** (one per site) gave 3.71 eV.
  - **Rule:** equal numbers of roots per site, or only the target states. Check the RASSCF-vs-PT2 gap correction: a few-eV change in a relative energy means unbalanced orbitals.
- **Basis and IPEA:** ANO-L-VTZP → VQZP lowered both CE states by ~1.1 eV and left the site gap unchanged (±0.02 eV).
  - IPEA 0 → 0.25 shifted both by ~+0.13 eV (VQZP) and left the gap unchanged.
  - **The CASPT2 default IPEA is 0.25 unless `MOLCAS_NEW_DEFAULTS=YES`** (`procinp_caspt2.F90`). Assume 0.25 when a paper does not state it.
- **Imaginary shift 0.1 vs 0.3:** 0.1 produced an intruder in the 1s-ionized cation (a root at +60 eV), so 0.3 was kept for this setup. **It is not a safe default for core-excited PES or new basis variants:** on the 2D grid below 0.3 still gave intruders, and when 0.3 was reused for larger-basis variants they came back again (reference weights collapsed); 0.5 fixed both. Re-gate the reference weights for every new variant. [validated 18–21 Nov 2026]
- **Lower symmetry (bent geometries, Cₛ):** the 1s → σ\* states (A₁ at linear) fall into the same irrep as the in-plane π\* component (A′).
  - Here one 1s → σ\* lay *between* the two target π\* states and is dark for the pump.
  - **An SA including the σ\* roots split the degenerate A′/A″ components artificially by 0.1–0.7 eV at the linear geometry.**
  - The out-of-plane component (A″, no σ\*) reproduced the C₂ᵥ B₁ energies exactly.
  - **Root-selective weights failed:** `CIROot = 2 3` / `1 3` / `1 1` (syntax from `rasscf/proc_inp.F90`) picked the wrong roots, because the RASSCF ranking differs from the PT2 ranking (the second site lies ~2 eV higher at the RASSCF level). RASSCF then oscillated without converging.
  - **What works: site-selective, state-specific core states** (next section).
- **Site-selective, state-specific core states** [validated 18 Nov 2026]:
  - only this site's 1s in RAS1 (the other 1s inactive), SUPSYM on it, `HEXS 1/1`, **1 root**, single-state CASPT2;
  - HEXS then returns the lowest state with a hole on that site in the chosen irrep, so no root selection is needed;
  - the in- and out-of-plane components of a π\* state are exactly degenerate at the linear geometry;
  - the reference weights were 0.90 at every geometry, with no intruders even at imaginary shift 0.3;
  - vertical energies were closer to experiment (−0.1 vs −0.4 eV) than the SA XMS states, with the same site gap within 0.02 eV.
  - Use it for scans where SA root windows change character, e.g. bends that mix π\* and σ\*.
- **XMS-CASPT2 intruders on a core-excited PES** [validated 18 Nov 2026, 437-point 2D grid]:
  - **Signature:** CE reference weight 0.01–0.5 (typical 0.87) while the RASSCF energies stay smooth. At imaginary shift 0.3 this hit 7–16 % of the points.
  - **One intruder spoils both XMS roots:** the garbage eigenvalue (−200 Eₕ, or a few eV off) can land on either root. Gate on the *minimum* CE weight of the point.
  - **A point with weight 0.82 was still 0.48 eV off.** Set the gate just below the typical value (typical − 0.03), not at 0.8.
  - **Shift 0.5 removed every intruder** (weights 0.883 ± 0.003). Clean points shifted by +0.04 eV and the site gap by ≤ 0.002 eV.
  - **Rerun the whole grid at the new shift** rather than interpolating: 16 % of the points would have needed repair, including points under the initial wave packet. Mixing shifts point by point creates steps in the gradients.
  - **Two cheap per-point checks that catch it:** the reference-weight gate, plus a local-quartic residual of the vertical energies on the grid (clean: ≤ 3 meV).
- **Cost:** a full point (valence CASSCF + GS + SA-2 CE + XMS-CASPT2, ANO-L-VQZP, 3 atoms) takes ~1.5–2 min on one core (~1.3 min on milano). A 2D grid of a few hundred points is ~10–20 core-h.

## Two-site double core holes and Dyson orbitals (XPS of a core-excited state) [validated 18 Nov 2026, replication of the published N₂O two-site core-excited core-ionized energy]
- **Final ion A 1s⁻¹ B 1s⁻¹ π\*¹:**
  - use the same orbitals, inactive space and RAS sizes as the core-excited states, one electron fewer;
  - both 1s in RAS1 with up to 2 holes, `DEXS` followed by `1` / `1` (the HEXS syntax);
  - DEXS adds 2 to the elimination level (`rasscf/proc_inp.F90`), which removes the RAS1 occupations 4 and 3 and leaves exactly two 1s holes;
  - XMS-CASPT2 at the same level as the core-excited states.
  - The vertical energy came within 0.05 eV of the published XMS-CASPT2 value, with reference weights equal to the core-excited ones.
- **Three open shells give two doublets** (two spin couplings), ~1.3 eV apart here, and both carry Dyson intensity from each core-excited state.
  - Average over ≥ 2–3 roots and keep both.
  - A one-final-state model misses the second pair of photoelectron lines, which interferes as well.
- **Dyson orbitals:**
  - use RASSI `DYSO` + `DYSExport`;
  - `DYSExport` takes two numbers: how many spin-free and how many spin-orbit initial states to export (`readin_rassi.F90`);
  - it writes Molden files `$Project.dys.molden.SF.<i>`, one per exported initial state. In them `Ene` = binding energy (Eₕ) and `Occup` = Dyson intensity (norm²);
  - renormalize the coefficients to √Occup yourself.
- **RASSI needs identical hole limits** ("RAS SPECIFICATIONS DIFFER"; golden rule 2 in SKILL.md).
  - Recompute the core-excited states in the final-ion partition: RAS1 ≤ 2 holes + `HEXS 1/1`. HEXS removes only the no-hole occupation; the two-hole neutral states lie ~400 eV higher, so the low roots stay single-hole.
  - Here this partition lowered the two core-excited states by 0.04 and 0.15 eV. **Take the energies from the production partition and only the Dyson orbitals from the matching one.**
- **Phases: take every quantity that multiplies two paths from one set of CE vectors.**
  - An interference term such as µ_A µ_B d_A\* d_B (pump dipoles × ionization amplitudes) is invariant to the arbitrary CI signs only if the µ and the Dyson orbitals come from the same CE JobMix.
  - Rerun the ground state in the final-ion partition (1 root, no HEXS) and RASSI it against that JobMix.
  - Signed transition dipoles are in `rassi.h5` → `SFS_EDIPMOM` (3 × n × n); the log prints only oscillator strengths.
  - A first version that used |µ| for both paths had the beat phase off by π. [validated 18 Nov 2026]
- **Checks:**
  - each Dyson orbital is the 1s of the atom ionized, with a Mulliken population ≥ 0.99 on that atom;
  - the intensities per initial state sum to ≤ 1 (0.5–0.6 here over the two doublets; the rest goes to higher roots and shake-up).
- **Continuum for photoelectrons of hundreds of eV:** ../../ukrmolplus/references/dyson_coulomb_high_energy.md.

## Replicating a published RASSCF core calculation [validated 15 Nov 2026]
- **Notation:** (n, l/m/k) = electrons, then RAS1/RAS2/RAS3 orbitals. For example, (4,1/2/15) = 1s + HOMO, LUMO + 15 virtuals.
- **Papers may omit essentials** (here the maximum number of RAS3 electrons; ≤ 2 was used). Write down every assumption.
- **The ground state** of such a small-RAS2 reference needed CI-only in the SCF orbitals (see above).
- **The replication reproduced the published stick pattern after a constant shift that differed by ~1 eV from the paper's.** Compare relative energies and spectra aligned on the first peak, and print every shift.
- How to audit published numbers (tables vs figures): ../../case-studies/references/example_B_core_valence_dipoles.md.
