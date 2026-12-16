# Benchmark: the pyrazine S2/S1 conical intersection (4- and 24-mode Raab 1999 models)

The classic MCTDH test: after vertical excitation to S2 (ππ*), pyrazine crosses to S1 (nπ*) within ~20–30 fs through a
conical intersection (coupling mode 10a, tuning modes 6a, 1, 9a). The 4-mode model can be solved exactly; the 24-mode
model cannot (10 points per mode would already be 10²⁴ amplitudes) and is the standard test of MCTDH and ML-MCTDH.
Use it to validate any wavepacket engine, operator builder or spectrum pipeline before production.
Tags: [validated 14 Dec 2026] = 4-mode case run here with open codes and closed against an exact reference;
[run 15 Dec 2026] = 24-mode runs here, with their convergence status; [literature] = published.

## 1. The Hamiltonian: where to get it, and the conventions that decide the answer
- **Source:** the Heidelberg MCTDH operator files `pyr4+.op` (4 modes, 24 terms) and `pyr24+.op` (24 modes, 172 terms),
  "bi-linear VC model, Raab, Worth, Meyer & Cederbaum, JCP 110, 936 (1999)". Public copies are in the MIT-licensed
  MPSQD repository (github.com/qiangshi-group/MPSQD, `examples/tools`; its `pyr4+.op` lacks `el` in the modes line).
  The operator file is the operational definition behind the MCTDH reference results. Parse it
  (`scripts/vc_wavepacket.py parse-op`) rather than retyping tables: transcriptions of these tables differ.
  [validated 14 Dec 2026: parsed; identical term by term to an independent transcription]
- **Conventions (read from the file, not from memory):**
  - harmonic part `w|KE` + `0.5*w|q^2` = ω/2 (p² + q²) on both states; E₁,₂ = ∓0.423 eV about the FC midpoint;
  - quadratic terms `kq|q^2` = γ q² (**no ½**);
  - **every bilinear term is `2.0*kb q_i q_j`, intra- and interstate** (the tabulated kb enters twice);
  - `S1&2` = |1⟩⟨2| + |2⟩⟨1|.
- **The factor 2 is not cosmetic:** with the bilinears entering once, the exact 4-mode populations miss the reference
  MCTDH curve by up to 0.096 (0.0035 with 2·kb). pyTTN's open `pyrazine_hamiltonian.py` (Apache-2.0) enters the 29
  interstate bilinears once, so results computed with it belong to a slightly different Hamiltonian. Renormalizer's
  `vibronic/tests/test_pyr4.py` builds 2·kb implicitly (its term loop visits both (i, j) and (j, i)). [validated 14 Dec 2026]
- **Build gate (seconds, before any dynamics):** the exact ⟨H⟩ and σ of the start state |S2⟩|0…0⟩ from the term list
  (`vc_wavepacket.py moments`): pyr4+ 0.65026 / 0.21529 eV; pyr24+ 2.40141 / 0.24953 eV (ZPE 0.23305 / 2.02100 eV).
  A factor-2 or ½ slip moves σ in the third digit. [validated 14 Dec 2026]
- **Not the same model:** the 4-mode MRCI linear model of Worth, Meyer & Cederbaum 1996 (ω₁₀ₐ = 0.0936 eV, Δ = 0.4617,
  λ = 0.1825) and the 4 + 20 system–bath models of 1996/1998 are different Hamiltonians, used by several later papers.
- **Grids:** the published 24-mode grids are large for some modes (80 and 72 functions for 18b and 19b, Larsson &
  Tannor Table I). Check the diabatic Hessians of a quadratic model and the basis-edge populations of every mode:
  soft directions set the grid. [literature grids; general guidance]

## 2. Published reference data you can compare with
| result | model | form | notes |
|---|---|---|---|
| MCTDH diabatic populations, 0–120 fs every 0.5 fs | pyr4+ | machine readable, shipped with Renormalizer's tests (`vibronic/tests/mctdh_data.py`) | run settings undocumented; deviates from exact by ≤ 2 × 10⁻⁴ to 30 fs and up to 3.5 × 10⁻³ near 100 fs (§3) |
| Fischer & Saalfrank 2021 (thermofield ML-MCTDH), Figs. 2, 4, 5: populations (incl. the ρMCTDH of Raab, Burghardt & Meyer 1999), \|a(t)\| to 300 fs, spectrum (τ = 30 fs) | pyr4+ and linear | vector figures | its spectrum axis needs a fitted shift (below) |
| Vendrell & Meyer 2011 (ML-MCTDH), Figs. 10–12: \|a(t)\| to 300 fs and spectra (cos² filter, E incl. ZPE) for MCTDH-1/2/3 and ML-1…8; Table I: SPFs, coefficients, CPU h | pyr24+ | vector figures | the converged reference (ML-8); MCTDH-1 = Raab's original run |
| Larsson & Tannor 2017, Table I (primitive grids, combined modes), Fig. 4 (\|a\|: unpruned MCTDH and an ML-8 re-run) | pyr24+ | vector | ML-8 re-run vs Vendrell's ML-8: 0.003 (20–70 fs), 0.007 (70–150 fs): a realistic tolerance |
| pyTTN 2025 Table I / Fig. 8 (tree TN ladder, single-core times) | pyr24 as coded in pyTTN | vector | half-strength interstate bilinears (§1) |
| Measured gas-phase S2 band (e.g. Stener et al. 2011, synchrotron, 298 K: numerical table in the MPI-Mainz UV/VIS Spectral Atlas) | experiment | numerical | room temperature (hot bands) vs a 0 K Condon model; an absolute energy shift is needed |
- **Check a target against a second independent result before relying on it:** for this benchmark, one published
  4-mode result could not be reproduced with any published version of the 4-mode model under any energy zero,
  conjugation, time scale or basis truncation tried, and one published 24-mode |C(t)| disagrees with every MCTDH and
  ML-MCTDH result. [validated 14 Dec 2026 (4 modes); run 15 Dec 2026 (24 modes)]
- **Digitizing:** these are vector PDFs; read the curve paths, calibrate on ≥ 2 labelled ticks per axis, overlay to
  check (`qc-workflow/scripts/pdf_vector_curve.py`). Precision reached: ±2 × 10⁻⁴ in populations, ±3 × 10⁻⁵ in \|a\|.
- **Energy axes, prefactors and filters differ between papers.** Fit the axis shift, plot the unshifted curve too,
  and state the prefactor (none / E on the model axis / E absolute) and the filter. Heidelberg spectra are on H as
  written (incl. ZPE; the 24-mode band at 2.15–2.6 eV): our 24-mode spectrum lands on Vendrell & Meyer's axis within
  3 meV without a shift. Against the measured band, E_abs = E(H as written) + 2.490 eV (one fitted shift, ±0.01 eV;
  the published Raab-model comparisons imply 2.48 eV). [run 15 Dec 2026]
- **Metrics:** clip every comparison window to the overlap of both curves, and give our and the published spectra the
  same window, including the S1-origin lines at 1.39–1.53 eV (a grid that stopped at 1.6 eV inflated the rms by ~20 %
  here; a ±0.2 eV shift scan silently dropped the 1.385 eV line). [run 15 Dec 2026]

## 3. Results with open engines (4 modes, one core) [validated 14–15 Dec 2026]
- **Exact** (Chebyshev in the full HO-DVR product basis): 40 × 40 × 30 × 24 × 2 = 2.3 × 10⁶ amplitudes, 49 min to
  150 fs; the 983 040-amplitude basis agrees to 4 × 10⁻⁵ (P) and 2 × 10⁻⁵ (\|a\| to 300 fs); edge ≤ 2 × 10⁻⁴.
- **vs references:** the MCTDH curve shipped with Renormalizer: 1.4 × 10⁻⁵ to 10 fs, 2 × 10⁻⁴ to 30 fs, max 3.5 × 10⁻³
  at 100 fs. Fischer & Saalfrank ML-MCTDH: P_S2 1.9 × 10⁻³ and their ρMCTDH 2.2 × 10⁻³ (digitization ±2 × 10⁻⁴);
  \|a(t)\| 8 × 10⁻³ to 240 fs (0.016 at 263 fs, where our two bases agree to 2 × 10⁻⁵); spectrum shape rms 0.008 after
  moving their curve by +0.459 eV (fitted: E_ours = E_theirs + 0.459 eV; not explained by the stated energy zero).
- **Own MCTDH** (multi-set, single-mode particles, VMF), max |ΔP_S2| vs exact over 0–120 fs: SPF (4,4,3,3) 8 × 10⁻²,
  (6,6,4,4) 3 × 10⁻², (8,8,6,5) 4 × 10⁻³, **(12,12,8,6) 9 × 10⁻⁵ in 143 s** (16 k coefficients; ε = 10⁻⁸;
  4.6 × 10⁻⁵ with ε = 10⁻¹⁰ and the shipped tool, 112 s [validated 15 Dec 2026]).
- **Renormalizer** (TDVP-PS, dt 0.25 fs): MPS M = 10 / 20 / 40: 9 × 10⁻³ / 3 × 10⁻⁴ / 2 × 10⁻⁴ (25 / 64 / 201 s); tree TN
  (binary tree, electronic leaf) M = 10 / 20: 3 × 10⁻² / 4 × 10⁻⁴ (39 / 66 s).
- **Choose the tree by size:** with the shipped driver's default `--tree elroot` (electronic node at the root,
  the tree run at 24 modes) the 4-mode M = 20 run is 5.5 × 10⁻³ from exact, against 3.2 × 10⁻⁴ with `--tree binary`
  (both against the exact run in the same 32 × 32 × 24 × 20 basis; the values above are against the 2.3 × 10⁶-amplitude
  reference); its a(t)-vs-a(2t) self-consistency (0.019 vs 8 × 10⁻⁴) flags it. Use `binary` for a few modes; at 24
  modes only `elroot` was run. [validated 15 Dec 2026, 4-mode pyrazine, M = 20]
- These runs used the project versions of the engines; `vc_wavepacket.py` and `vc_renormalizer.py` reproduce them
  (exact: 2 × 10⁻¹⁶; MCTDH: 4 × 10⁻⁶ over 10 fs).
- **Lessons:**
  - With SPFs = primitive basis, MCTDH must reproduce the exact propagation (here 2 × 10⁻¹⁰, single and combined
    particles). Run this check first: it tests the equations of motion separately from the truncation.
  - The regularization ε matters when a state starts empty (its SPFs are unoccupied): at 10 fs and small SPF
    numbers the error was 4 × 10⁻⁴ (ε = 10⁻⁶), 8 × 10⁻⁵ (10⁻⁸, the guide default) and 7 × 10⁻⁶ (10⁻¹⁰). Over 120 fs
    the SPF truncation dominated. Test ε = 10⁻⁸ vs 10⁻¹⁰ on a short window.
  - CMF (second-order midpoint, τ = 0.05 fs) = VMF to 2 × 10⁻⁶ (5 fs) and 1.4 × 10⁻⁵ (120 fs); for 4 modes VMF was 3×
    faster; CMF pays off when mean fields are expensive (many particles).
  - Mode combination (10a,6a)(1,9a) with (16,10) SPFs (42 688 coefficients) was worse than single modes with
    (12,12,8,6) (15 984): combine modes to cut the number of mean fields, not to gain accuracy at a fixed budget.

## 4. Results with open engines (24 modes, one core) [run 15 Dec 2026]
Settings: Larsson & Tannor's primitive sizes ("published" basis) and the same with the 4–6-function modes raised to
8–10 ("enlarged"; mode 11 had 2–3 × 10⁻³ in its top two functions with 6, 3–6 × 10⁻⁶ with 10); tree TN = electronic
node at the root above a binary tree of contracted single-mode SPFs; MPS = electronic site first, modes in the order
of the published combined modes; TDVP-PS, 150 fs → a(t) to 300 fs by the a(2t) trick (as the published runs). Max
||a| − |a_ML8|| against Vendrell & Meyer's ML-8 (peak |a| = 0.078); spectrum shape rms against their Fig. 12 (cos²
filter over 300 fs, E prefactor, axis fitted within ±50 meV, 1.38–2.92 eV for ours and the published ladder alike);
one core per run:

| run | \|a\| 20–70 fs | 70–150 fs | 150–300 fs | spectrum rms | wall |
|---|---|---|---|---|---|
| tree TN, enlarged basis, M = 20 / 32 / 48 | 0.015 / 0.004 / 0.010 | 0.022 / 0.009 / 0.020 | 0.039 / 0.027 / 0.026 | 0.047 / 0.033 / 0.033 | 16 min / 1.0 h / 3.9 h |
| MPS, published basis, M = 20 / 40 | 0.022 / 0.0055 | 0.020 / 0.019 | 0.032 / 0.026 | 0.032 / 0.030 | 53 min / 3.6 h |
| own MCTDH, 8 combined particles, 3 SPFs each, CMF | 0.023 | 0.059 | 0.117 | 0.079 | 55 min |
| published MCTDH-1 (Raab 1999) / MCTDH-3 / ML-7 | 0.033 / 0.015 / 0.0044 | – / 0.017 / 0.0076 | – / 0.027 / 0.019 | 0.053 / 0.025 / 0.0095 | 156 / 3722 / 725 CPU h |

- **Where the open engines stand:** over 20–70 fs the tree TN is within the range of the published MCTDH-3 and ML-7
  runs; over 70–150 fs it goes from ML-7 level (M = 32) to slightly worse than MCTDH-3 (M = 48); after 150 fs at the
  MCTDH-3 level — about MCTDH-3 quality within our own uncertainty (next bullets), in 1–4 h on one core. The spectrum lies between MCTDH-2 (0.044) and MCTDH-3 and stalls at M ≥ 32.
- **The fixed-M ladder is not converged at M = 48:** M = 32 → 48 changes |a| by 0.008 / 0.017 / 0.024 (per window) and
  P_S2(150 fs) by 0.017, more than M = 32's distance to ML-8 over 20–150 fs, so a single M close to the reference proves
  nothing.
  At M = 32 the time step (0.125 vs 0.25 fs) changes |a| by 0.002 / 0.004 / 0.012 and the basis by
  0.003 / 0.005 / 0.011. Report run-to-run changes along M, dt and basis, not only the distance to a reference.
  Uncertainty here: ~0.01 (20–70 fs) and ~0.02 (70–300 fs) in |a|, ~0.03 in P_S2. The next rung (M = 64) costs
  ~10 h on one core.
- **Self-consistency of an approximate wavefunction:** |⟨Ψ(0)|Ψ(t)⟩| and the a(2t) value |⟨Ψ*(t/2)|Ψ(t/2)⟩| are equal
  for the exact wavefunction (4 modes: 0 exact, ≤ 8 × 10⁻⁴ for MPS / tree M = 20). At 24 modes they differ by
  0.011–0.016 (20–70 fs) and 0.013–0.023 (70–150 fs) for every tree M ≥ 32 and MPS M ≥ 20 run (0.07 for our 3-SPF
  MCTDH), more than the spread being judged; with the direct a(t), M = 32 and M = 48 swap order against the reference
  over 20–70 fs. Compute both and quote
  their difference with any a(2t)-based comparison (`vc_renormalizer.py` writes it). [run 15 Dec 2026]
- **Tree vs MPS:** at equal M (20) and basis the accuracy is comparable but the MPS costs 3.2× more; at equal wall
  time (~1 h) the tree is 2–5× closer to ML-8 up to 150 fs.
- **A pure-Python multi-set MCTDH runs the 24 modes** with the published mode combination ([10a,6a] [1,9a,8a] [2,6b,8b]
  [4,5,3] [16a,12,13] [19b,18b] [18a,14,19a,17a] [20b,16b,11,7b]; 104 → 54 correlated terms after compression; CMF) but
  does not approach convergence at affordable budgets: 3 SPFs per particle match Raab's MCTDH-1 over the first 70 fs,
  a larger unbalanced set (5,4,3,3,3,4,3,3) is worse (0.040), and at this level the CMF step (0.1 vs 0.05 fs) changes
  |a| by 0.006. Use it as an implementation check on a real 24-mode operator, not as the production engine.
- **Experiment:** with E_abs = E(H as written) + 2.490 eV the computed band matches the measured gas-phase S2 band
  (298 K) to 4.4–4.6 % rms of the peak (τ = 50 fs, E prefactor); along the tree ladder the residual falls and
  plateaus there once |a| is within ~0.01 of the reference. That the plateau is set by the 0 K Condon model (no hot
  bands) is a hypothesis; the decisive test is a Boltzmann-weighted spectrum.
- **Costs measured here** (production runs, s per fs of propagation, one core, dt 0.25 fs): tree TN M = 20 / 32 / 48:
  6 / 24 / 95; MPS M = 20 / 40: 21 / 86; own MCTDH (3 SPFs per particle, CMF τ = 0.1 fs): 22.
