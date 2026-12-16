# X-ray spectroscopy scripts: what each tool does, how to run it, pitfalls (AUQChem 1.0)

All scripts are in `scripts/`. Each has a self-test (`<tool> selftest`, no cluster, a few seconds), registered in
`tests/registry.d/molcas_xray.txt`; run `tests/run_all.sh --only molcas_xray`. Shared code is in `lib/auqlib`:
- `molcas_h5`: RASSI/RASSCF reader (build quirks detected, not assumed: SOS_EDIPMOM zeros, `SOS_COEFFICIENTS` stored as U^H, HSO diagonal, SFS orientation, TRD i ≤ j);
- `molcas_orb`: orbital files;
- `sharc_io`: the one SHARC I/O library (merged in 1.0 with the sharc skill's module; `skills/sharc/scripts/sharc_io.py` is a thin shim): SHARC ↔ RASSI component ordering, QM.in/QM.out/output.dat/output.lis readers and writers, stale-DM detection (`stale_dm_steps`), sign recovery `recover_signs(n, edges, roots) -> (p, worst, missing, components)`;
- `xas_math`: absorption algebra;
- `gto`: basis on grids.

The method behind the bridge is in kedge_along_trajectories.md, and the figure rules are in figures_and_deliverables.md.

| Tool | Purpose | Needs | Status |
|---|---|---|---|
| `xas_bridge.py` (+ `xas_bridge_tests.py`) | core-level lines of dynamics states per snapshot: stage A/B inputs, signed gated mapping, coherent spectrum | numpy, scipy, h5py; OpenMolcas for the stages | [validated 23 Nov 2026] |
| `csf_map.py` | CSF index map for exact ⟨VAL\|CAS′⟩ CI overlaps | numpy | [validated 22 Nov 2026] |
| `run_bridge_xas.sh` | one snapshot end to end: lock, stage A, stage B, analysis, pruning | bash | [mock] |
| `assemble_xas.py` | ground-state fit to a measured static spectrum, ensemble reference, ΔA(E,t) maps (full/population/coherence), window traces | numpy, scipy, matplotlib | [test-model]; algebra [validated] |
| `onsets.py` | onset t₀ and rise times with one model ⊗ IRF for measured and computed traces, bootstrap | scipy | [test-model] |
| `wavefunction_grid.py` | ρ, ELF/TDELF, Mulliken/Löwdin/Becke charges from (transition) densities | numpy, h5py, scipy | [validated 23 Nov 2026] |
| `figstyle.py` | palette, widths, labels/units, "measured reference always drawn", PNG + PDF + _data.npz | matplotlib | [test-model] |

## xas_bridge.py
**What it does, per snapshot:**
1. **Stage A** (dynamics partition): CI-only CAS′ roots in the JobMix orbitals; RASSI `SPINORBIT EJOB` gives the CAS′ properties; RASSI `STOVerlaps` gives W = ⟨CAS′|MIX⟩.
2. **Stage B** (core partition built from the CAS′ orbitals):
   - RAS1 = the requested core shell(s) of the probe atom, max 1 hole;
   - RAS2 = the dynamics active orbitals;
   - RAS3 = n3 selected virtuals, max 1 electron;
   - VAL = CI-only valence roots (plus `valextra` intruder candidates); CORE = HEXS roots;
   - one RASSI with `EJOB`, spin-free, or with `SPINORBIT` (`so`).
3. **Analysis** (`compute_bridge`):
   - SHARC phases from SHARC's DM/SOC against Wᵀ·props·W;
   - VAL ↔ CAS′ by exact CI overlaps (CSF maps, Löwdin-orthonormalised; this handles rotations as well as swaps), else by a signed permutation (energies + permanent dipoles + sign edges);
   - intruder VAL roots dropped by their projection on CAS′;
   - RASSI eigenstate signs undone;
   - t_fk and ω_fk for every SHARC MCH and diagonal state;
   - the gate `mapping_ok` (below);
   - the S₀ reference taken straight from stage B.

**Usage:**
```
xas_bridge.py example-config > bridge.json      # edit: dynamics (states, inactive, ras2, nactel, gateway = the SHARC_MOLCAS
                                                #  Hamiltonian, JobMix file pattern), probes (element, atom, shells by (n,l),
                                                #  n3, RAS3 selector, core roots per multiplicity, cionly|relaxed, so, ejob,
                                                #  valextra, so_model), gates, csf_maps directory
xas_bridge.py from-traj --traj T --every 2 --config bridge.json         # snapshots from output.dat + per-step JobIph files
xas_bridge.py from-qm   --qmdir QM --out SNAP --config bridge.json      # one SHARC QM dir (QM.in, QM.out, savedir)
run_bridge_xas.sh --snap SNAP --config bridge.json --probe L1 --variant L1_sf_n35hcs_x2_c16
xas_bridge.py spectrum --snap SNAP --variant V --probe-pol iso|x,y,z    # full / population / coherence absorption
```

**RAS3 selectors:**

| Selector | Virtuals taken (from the first `pool` virtuals) |
|---|---|
| `lowest` | the lowest n3 |
| `element` | the n3 richest in the probe atom; `exclude_pi` drops z-odd (π) orbitals of planar molecules in the xy plane |
| `hrich` | n3−1 H-rich (σ*(X–H), Rydberg-like) + the one most probe-atom-rich |
| `elements` | the n3 richest in the listed elements |
| `list` | explicit MO indices |

**Core shells** are chosen by (n, l), not by orbital index:
- a candidate needs > 0.9 Mulliken population on the probe atom;
- n comes from the contraction index of its largest coefficient, plus l;
- that n must agree with the MO order within each l;
- if the two disagree, the tool refuses and prints the table.

**Gate `mapping_ok`** (`diagnostics.json` → `gate_checks`). Every check must pass:
- SHARC-vs-recomputed dipole and SOC residuals < 0.02 (dipoles skipped with `--soc-signs`, which needs one connected sign tree);
- W orthonormality < 0.02;
- VAL mapping: min singular value of ⟨VAL|CAS′⟩ > 0.90 (overlap path), or dipole residual < 0.15 + connected blocks + relative energy shifts < 0.3 eV (permutation path);
- mapped-state norm deviation < 0.05;
- no mixed core/valence SO states;
- RASSI eigenstate purity > 0.99.

A failing snapshot exits with 2 and is dropped from the maps; it is never interpolated over.

**Pitfalls (validated):**
- Stage A must use exactly the SHARC_MOLCAS Hamiltonian: basis, `RICD`/`CDThreshold`, `AMFI`, and no DKH if SHARC had none. Static (DKH) energy shifts cannot be reused for the bridge.
- **"8 lowest virtuals" as RAS3:** it reproduced a static spectrum but changed near-degenerate valence states at the CI level, so the dipole permutation failed its gate (residual 0.27).
  - Use the CI-overlap mapping (CSF maps).
  - Use a character-selected RAS3 (`hrich`/`element`).
  - Add `valextra` 2 for intruders.
- A SHARC step without dipoles (the restart bug): `from-traj` marks it `dm_stale` in `state.npz` and `analyze` uses SOC-only signs. This is checked at every pass: skipping the check once flipped ~290 rescued delays to "failed".
- RAS3 is re-selected at every snapshot. Check `variant.json` → `orbitals` for jumps along a trajectory.
- Interim and final jobs on the same delay crash each other. `run_bridge_xas.sh` takes a per-snapshot lock tied to its owner (Slurm job, or local host + pid).

**[validated 23 Nov 2026]** `analyze` on two production bridges, read-only, output to scratch:

| Bridge | Snapshots | Gate verdicts identical | Agreement |
|---|---|---|---|
| 1: spin-free L₁, CI-overlap mapping, 2 intruder roots | 132 (117 pass, 15 fail) | 132/132 | MCH f to 5e-17; wavepacket \|Σ_k d_k t_fk\|² to 6e-18 |
| 2: spin-orbit carbon K-edge, dipole permutation, SOC-only signs where SHARC had no dipoles | 300 delays | 300/300 | Σ\|t\|² to 6e-13; \|Σ d t\|² to 2e-17; ω to 6e-14 eV |

Bridge 1 detail: diagonal-state quantities differ only inside (near-)degenerate SHARC eigenpairs (eigh freedom; group sums agree to 2e-8).

**Self-test:**
- the source project's 10 synthetic tests, parametrised over two state counts;
- W orthonormality < 1e-6;
- coherent absorption: iso = mean of x, y, z; no coherence for one state;
- input generation on a synthetic CASP h5 (core shell by (n,l), RAS3 selectors, RASSI job layout, refusal of a missing shell);
- `from-traj` with a stale-DM step.

## csf_map.py
**Usage:** `csf_map.py --cas-log cas.log --val-log val.log --nras2 10 --out csfmap_<probe>_r1<n1>_n3<n3>_<S|T>.npz`.

**How it works:**
- Input: two single-root RASSCF logs with `PRWF 0.0` (every CSF printed).
- The map depends only on the space (electrons, RAS sizes, spin), not on the geometry: build it once per probe set-up.
- `xas_bridge.py` finds it through `csf_maps` in bridge.json and the file name above.

Production use, 22 Nov 2026: 4950/4950 CAS′ CSFs matched; singular values 0.97–0.999.

## run_bridge_xas.sh
**Usage:** `run_bridge_xas.sh --snap DIR --config bridge.json --probe NAME --variant V [-- extra input-b options]`.

**Behaviour:**
- Restartable: finished stages are skipped; the analysis always reruns.
- Lock: the owner is the Slurm job id, or `local:<host>:<pid>`. A lock is taken over when its owner is gone:
  - squeue, when Slurm is reachable, or the `BRIDGE_JOB_ALIVE` hook;
  - otherwise when the lock is older than `BRIDGE_LOCK_MAX_AGE`.
- Prunes regenerable OpenMolcas files and slims the B rassi.h5 when mapping_ok.

**Exit codes:**
- 0: mapping_ok, or skipped because a live job owns the snapshot;
- 2: mapping failed;
- 3/4/75: stage failure (run_molcas codes).

## assemble_xas.py
**`ground`:**
- Usage: `ground --results V*/result.npz --measured static.csv --pre-edge lo hi --fit-range lo hi --step-range lo hi --out DIR`.
- Fits y = A·G(E − shift; FWHM) + B·step(E − E₀) + C, per variant, with A > 0 and the FWHM and E₀ inside their ranges.
- Writes `recommended.json`, the lowest-rms variant.
- Parameters at a bound are flagged (`at_bound`).
- `ensemble-gs` refits the shift and the residual instrument width on the Wigner mean.

**`traj`:**
- Usage: `traj --snaps "T/xas/step_*/V/result.npz" --shift S --gauss W --grid lo hi n --windows w1=284:287 ... --out T/xas_V.npz`.
- **coherent** mode (default):
  - impulsive probe of the wavepacket from t_diag/ω_diag/d;
  - full, population and coherence = full − population;
  - isotropic and, with `--eps` (the trajectory's lab polarization), the parallel probe.
- **population** mode:
  - |c_k|² × the lines of each SHARC MCH component;
  - photoselection 0.6(1 + 2cos²α) with the pump dipole of the start state (`--pump-geometry parallel|perpendicular|iso`).
- The bleach is the S₀ spectrum at the trajectory's **own** start geometry. `--gs-ref` adds the ensemble-reference variant.
- `--contiguous Δt` builds interim maps.
- `plot` redraws from the npz. Use it after archiving: `traj` would rebuild from missing snapshots.
- The figure draws the measured traces when given, with one least-squares factor per window, computed only where both traces exist. A factor never flips a sign.

**Pitfalls:**
- An unconstrained edge step lands on the peak: keep `--step-range` above the bound resonances.
- Use calculation-axis energies with the calculation grid (E_calc = E_exp − shift); otherwise the result is off by 4–15 %.
- A Wigner-ensemble pump-off reference can make a window look positive where the own-start reference cancels it.

**Self-test:**
- 2-state snapshots against the analytic Lorentzian ΔA;
- population = full without coherences; coherence present for a superposition;
- the failing snapshot dropped and listed;
- the static fit recovers a planted shift/width (3.100/0.450 eV);
- window trace = ROI mean;
- population mode;
- figure + data file.

## onsets.py
**Models** (Gaussian IRF, closed forms with erfcx):
- `rise`: A[1 − e^(−x/τ)] ⊗ IRF.
- `rise_fall`: A[e^(−x/τ_f) − e^(−x/k)] ⊗ IRF.
- Fitted values: t₀, t₁₀, t₅₀, t₉₀ and the 10–90 % rise, all **read from the fitted curve**. In a rise+fall fit the two time constants are interchangeable.

**Computed traces:** zeros are prepended before the pump, the trace is convolved with the same IRF, and the same window is used. A computed trace without a rising signal of the expected sign is flagged invalid.

**Usage:**
- `fit --csv traces.csv --models w1=rise,w2=rise_fall,w3=-rise --irf-fwhm 5 [--computed]`. `-rise` fits −y (a bleach) and the physical sign is kept in the figure.
- `compare --measured m.csv --computed c.csv --ref w2 --bootstrap-npz ens.npz` gives the 68 % interval of the delays over trajectories.

**Pitfalls:**
- The measured fit SEM underestimates the onset error: bootstrap the sweeps or trajectories.
- A computed t₀ before the pump is an artefact.
- Never shift the theory in time.

**Self-test:** synthetic t₀ recovered within 0.5 fs (rise, rise-fall, computed path); invalid sign detected; bootstrap interval.

## wavefunction_grid.py
**Usage:**
- `check --h5 x.h5`: the analytic AO overlap against `AO_OVERLAP_MATRIX`. It must be ~1e-15: auqlib.gto renormalises contracted functions as Molcas does. The production evaluator lacked this and was off by 1.1e-6 (cc-pVDZ) and 1.7e-8 (ANO-RCC).
- `charges --rassi x.rassi.h5 [--coeff c.npy | --state k]`: Mulliken, Löwdin and Becke charges, Tr(PS).
- `plane ... --origin --u --v --extent --step --out plane.npz`: ρ and ELF (TDELF from Im P) on a plane.

**Coefficients:** SF-state coefficients; only same-multiplicity pairs are combined (spin-free density). For a SHARC wavepacket, express it in CAS′ states first: c = W·(phases·c_MCH) per multiplicity, as `xas_bridge` does.

**Pitfalls:**
- ELF is localization, not charge: show Δρ and Becke Δq next to it.
- Absolute Mulliken/Löwdin fragment charges are unusable with diffuse ANO-RCC during fission.
- RASSI stores only i ≤ j densities.

**[validated 23 Nov 2026]** Becke S₀ charges at two snapshots of a production trajectory reproduce the production `charges.npz` to 9e-9 e; the grid electron count equals Tr(PS) to 1e-5.

**Self-test:**
- sphere weights = 4π;
- Becke cell weights sum to 1;
- grid electrons = Tr(PS) to 1e-5;
- charges sum to Z − N;
- ELF = 1 for one doubly occupied orbital;
- TDELF = 1 for one complex orbital, while the static formula gives < 1.

## figstyle.py
**Use:**
- `fs.apply()`;
- `fs.figure("single"|"double")` (3.4 / 7.0 in);
- `fs.theory_vs_measured(ax, (E, y, "theory"), measured=(Em, ym, "label"[, err]), scale=k, shift=s)`;
- `fs.label(ax, "energy", "dA")`;
- `fs.save(fig, base, data={...})` writes `base.png`, `base.pdf` and `base_data.npz`.

**Conventions:**
- Okabe-Ito categorical order; measured data in ink, theory in blue.
- The measured reference is **always** drawn when given, first, with its own label. `require_measured=True` refuses theory-only plots.
- Scale and shift go into the theory label.
- No twin y-axes.
- Diverging maps with symmetric limits (`symmetric_limits`), the same colormap for computed and measured.
- Labels and units come from `LABELS` (eV, fs, ΔOD as measured, computed ΔA in arb. u. with the factor stated).
- `check_print()` rasterises the PDF at print size when `AUQ_PDFTOPPM` points to poppler's pdftoppm.

## Running the bridge as a cluster stage
- Per-delay (per-snapshot) arrays are `restart = rerun` in `config/stages.ini`: a snapshot is idempotent (finished stages are skipped), so a preempted or requeued task only reruns it.
- `auqjob submit` chunks the arrays at the site's MaxArraySize; no `%N` throttle under the core guard ([hpc-s3df auqjob.md](../../hpc-s3df/references/auqjob.md)).
- Every OpenMolcas stage goes through `openmolcas/scripts/run_molcas.sh` (exit codes 0/3/4/75), supervised by the job wrapper when it is sourced.

## Not shipped in 1.0 (patterns in the references)
These stay "pattern, not shipped" in the references. They are Tier-2 candidates (maintainer guide §6):
- NTO line labels (`kedge_lines`), FC state tables, the orientation/scenario analysis;
- ELF basins and unpaired electrons;
- per-trajectory summary, ensemble and final figures, movies;
- the results notebook builder.
