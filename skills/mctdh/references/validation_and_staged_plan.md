# Validation: smoke tests, convergence, SH comparison, and the staged plan

**Status:** T3, T4 and T7–T12 have been run on two published cases (N₂O core-hole coherence, 18 Nov 2026; pyrazine,
14–15 Dec 2026, [benchmark_pyrazine.md](benchmark_pyrazine.md)); T1, T2, T5 and T6 are still a plan.
- **[validated <date>]**: held in a real run.
- **[literature]**: shown in published work (references at the end).
- **[general guidance]**: our proposal. Pass criteria are starting values to be revised once validated.

Atomic units unless stated; ħ = 0.6582 eV fs.

## 1. Smoke tests with known answers (run in this order) [general guidance]
| # | Model | What it checks | Expected result / pass criterion |
|---|---|---|---|
| T1 | 1 mode, 2 uncoupled states. Ground state: ω/2(p² + Q²). Excited state: E₂ + ω/2(p² + Q²) + κQ. Vertical excitation (`operate` with a unit dipole) from the relaxed ground state | KE/q² conventions, units, `operate`, autocorrelation, `autospec` | Poisson progression: lines at E₂ − κ²/(2ω) + nω with intensities e^(−S)Sⁿ/n!, S = κ²/(2ω²). Positions within 1 meV, relative intensities within 1 % |
| T2 | T1 with a decay term −iΓ/2 on the excited state in H, vs T1 without it but damped in `autospec` (iexp = 1, τ = 1.32 eV fs/Γ) | The imaginary-unit convention and the factor of 2 in Γ | Identical spectra; each line is a Lorentzian of FWHM Γ |
| T3 | 2 states, 2 modes (one tuning mode with κ⁽¹⁾ ≠ κ⁽²⁾, one coupling mode with λ) | Multi-set MCTDH vs the numerically exact propagation of the same input (`propagation exact`) | Diabatic populations agree to < 10⁻³ over 200 fs. With SPFs spanning the primitive basis the agreement must be at the integrator level (got ≤ 10⁻¹¹ in `vc_wavepacket.py selftest`, 2 × 10⁻¹⁰ on 4-mode pyrazine, single and combined modes) [validated 14 Dec 2026] |
| T4 | Shipped 4-mode pyrazine model (`pyr4+.op`, after Raab et al. 1999) | A published nonadiabatic benchmark | Populations and S₂ absorption envelope as published. Exact vs the MCTDH reference populations shipped with Renormalizer: 3.5 × 10⁻³ (that curve's own error); vs a published ML-MCTDH: 1.9 × 10⁻³ [validated 14 Dec 2026] |
| T5 | 2 degenerate states coupled by a constant purely imaginary η = i·0.01 eV | Complex couplings and the `S1&2` convention | P₂(t) = sin²(\|η\|t/ħ), period πħ/\|η\| ≈ 207 fs; eigenvalues ±\|η\| |
| T6 | T3 parameters as a SHARC LVC model, ≥ 500 trajectories (cheap) | The SHARC ↔ MCTDH parameter conversion and the comparison pipeline | Same energies at random Q (< 10⁻⁶ eV). Populations within SH error bars or with an explained difference |
| T7 | 1 mode, 2 uncoupled states with κ₁ ≠ κ₂, both started from the relaxed ground state (Condon, equal weights) | The coherence/purity analysis: the overlap of state-projected packets, signs and units | \|⟨χ₁(t)\|χ₂(t)⟩\|² = exp[−(Δκ/ω)²(1 − cos ωt/ħ)] to < 10⁻⁵, and Tr ρ² = ½(1 + \|S\|²). The formula agrees with a split-operator grid propagation to ~10⁻⁷ [validated 18 Nov 2026, N₂O replication] |
| T8 | 2 uncoupled states, 2 coupled stretch coordinates with the real Wilson G (kinetic cross term), harmonic + linear shifts | The exact 2D reference propagator for collinear triatomics | Grid \|S\|² = analytic normal-mode product to < 10⁻⁴ (got 7×10⁻⁶) [validated 18 Nov 2026] |
| T9 | T7 in 2 modes, run in the MCTDH-type code with a coherent electronic launch | Launch, bond expansion and the ⟨a†_i a_j⟩ observable | < 10⁻³ (Renormalizer: 5×10⁻¹¹) [validated 18 Nov 2026] |
| T10 | The production-like model (from an FC stencil), same polynomial Hamiltonian in both codes | The MCTDH-type code vs the exact grid before the real PES | Complex χ₁₂ within 5×10⁻³ (got 1.2×10⁻³; caught a sign bug) [validated 18 Nov 2026] |
| T11 | Any VC model: exact ⟨H⟩ and σ of the initial state from the term list (`vc_wavepacket.py moments`) | The operator build (factor 2 on bilinears, ½ on γ, units) before any dynamics | Equal to an independent derivation to 10⁻⁵ eV (pyrazine: 2.40141 / 0.24953 eV for 24 modes, 0.65026 / 0.21529 eV for pyr4+) [validated 14 Dec 2026] |
| T12 | The model built twice (operator file parsed; tables transcribed) | Transcription errors | Identical term by term (pyrazine 24 modes: 172 terms, difference 0) [validated 14 Dec 2026] |

Keep T1–T12 as regression tests in the project (inputs, operator files, expected numbers, a script that prints PASS/FAIL).

## 2. Convergence protocol [literature: Beck et al. 2000 for natural populations and integrators; general guidance for the criteria]
- **SPFs:**
  - increase the SPFs of each mode group by ~30 % (or +2) until the observables change by < 1–2 % (populations, spectra after the stated broadening);
  - the smallest natural population of each group should be ≲ 10⁻³ (read with `rdcheck`);
  - use the `autoe` file (the autocorrelation without the least important natural orbital) as an error indicator for spectra.
- **Primitive grids:**
  - the populations of the outermost grid points should be negligible (`gridpop` / `rdgpop`, e.g. ≲ 10⁻⁵);
  - strongly displaced modes (large |κ|/ω) need wider grids;
  - for dissociative coordinates, add a CAP and check its absorbed flux (`flux`).
- **Mode combination and ML trees:**
  - group strongly correlated modes;
  - a data-driven grouping (factor analysis, hierarchical clustering) is published [literature: Mendive-Tapia, Meyer & Vendrell 2023];
  - try at least two trees.
- **Integrator:** halve the error tolerances once, and require identical observables.
- **Propagation time:** the spectral resolution is ΔE ≈ 2πħ/T (≈ 4.1 eV fs/T). State the damping/filter functions you used.
- **Independent reference:** on a 3–5 mode reduction of the production model, compare with the numerically exact propagation.

## 3. Surface hopping vs MCTDH on the same model [literature: Xie et al. 2019; Gómez et al. 2019; Plasser et al. 2019; Zobel et al. 2021; Ibele & Curchod 2020; Gómez, Spinlove & Worth 2024]
- **Same Hamiltonian:** the MCTDH operator and the SHARC LVC model are generated from one parameter file, and T6 must pass.
- **Equivalent starts:**
  - Wigner sampling of the harmonic ground state ↔ the MCTDH relaxed vibrational ground state;
  - the same excitation in both: vertical, or the same pulse.
- **Compare both diabatic and adiabatic populations.** One benchmark found good diabatic agreement and only qualitative reproduction of coherent population oscillations. [literature: Xie 2019]
- **Vary the SH settings** (decoherence scheme and constant, rescaling direction, frustrated-hop treatment) and report which match MCTDH. Calibrate on the reduced model, then use the full model with SH. This is the feedback loop of Gómez et al. 2019. [literature]
- **Expect differences that come from classical nuclei and from initial-condition sampling.** One DD-vMCG vs multiple-spawning vs SH comparison on molecular Tully models traced its differences to exactly this. [literature: Gómez, Spinlove & Worth 2024]
- **Observable-level comparison:**
  - compute the transient XAS from SH (the per-trajectory, short-time treatment) and from MCTDH (full core-block propagation) on the same model;
  - the difference separates the dynamics-method error from the probe-treatment error. [general guidance; see Freibert 2021 for the probe part]
- **Statistics:** quote SH populations with bootstrap intervals; a difference is real only beyond them.

## 4. Staged plan with gates [general guidance]
| Stage | Work | Output | Gate (all must pass) |
|---|---|---|---|
| 0 | Install the engine (default: `setup_dynamics_env.sh`, Renormalizer + exact grid; or the Heidelberg package with its Elk tests), run T1–T5 (+ T7 for coherence work) | `VERSION`, test log | All PASS |
| 1 | Reference data at the S₀ minimum: Hessian, vertical energies, gradients, SOC, dipoles, characters | Tables + raw outputs | Frequencies and vertical energies pass the qc-workflow benchmarks |
| 2 | Valence LVC/QVC: κ, λ (overlaps or fits), γ, η; symmetry audit | Parameter file (one source for SH and MCTDH) + cuts | Cuts within ~0.1 eV for \|Q\| ≤ 2; forbidden parameters ≈ 0; no phase flips |
| 3 | SH on the full LVC; mode/state reduction loop | Reduced model + SH populations | Reduced and full SH agree within error bars |
| 4 | MCTDH/ML-MCTDH on the reduced (then full, with ML) model; convergence protocol §2 | Converged populations + convergence table | §2 criteria met |
| 5 | SH vs MCTDH (§3); recalibrate SH settings if needed | Comparison figure + chosen SH settings | Differences explained or removed |
| 6 | Core block: energies and gradients at displacements, couplings in the block, dipoles, Γ | Core parameter file + static XAS | Condon limit = RASSI sticks; matches the measured pump-off spectrum after one shift |
| 7 | Transient XAS (and RIXS if needed) at the chosen level; SH-based transient XAS on the same model | Spectra vs delay + decomposition | Parts add up to the total (< 2 %); lifetime and short-time-limit effects quantified |
| 8 | Report | Parameters, inputs, convergence data, comparison | qc-workflow reporting checklist |

## 5. What to report [general guidance; literature: Beck 2000 for MCTDH conventions]
- **Model:** the number of states and modes; the parameter tables (energies, κ, λ, γ, η, dipoles, Γ) with their electronic-structure level; the coordinate and unit conventions; the symmetry audit.
- **Propagation:** the package and version, the SPF numbers and mode combinations (or tree), the primitive bases, the integrator and tolerances, the propagation time and the damping/filter functions.
- **Convergence evidence:** natural populations, grid populations, the SPF/grid variation of the observables, and the comparison with the exact reference.
- **SH comparison:** settings, number of trajectories, error bars.
- **Validity limits:** where the harmonic/linear model fails, and which observables are trustworthy.

## References (verified against Crossref, 16–17 Nov 2026)
- M. H. Beck, A. Jäckle, G. A. Worth, H.-D. Meyer, *Phys. Rep.* **324**, 1–105 (2000). [doi:10.1016/S0370-1573(99)00047-2](https://doi.org/10.1016/S0370-1573%2899%2900047-2)
- A. Raab, G. A. Worth, H.-D. Meyer, L. S. Cederbaum, "Molecular dynamics of pyrazine after excitation to the S2 electronic state using a realistic 24-mode model Hamiltonian," *J. Chem. Phys.* **110**, 936–946 (1999). [doi:10.1063/1.478061](https://doi.org/10.1063/1.478061)
- G. A. Worth, H.-D. Meyer, L. S. Cederbaum, "The effect of a model environment on the S2 absorption spectrum of pyrazine: A wave packet study treating all 24 vibrational modes," *J. Chem. Phys.* **105**, 4412–4426 (1996). [doi:10.1063/1.472327](https://doi.org/10.1063/1.472327)
- D. Mendive-Tapia, H.-D. Meyer, O. Vendrell, "Optimal Mode Combination in the Multiconfiguration Time-Dependent Hartree Method through Multivariate Statistics: Factor Analysis and Hierarchical Clustering," *J. Chem. Theory Comput.* **19**, 1144–1156 (2023). [doi:10.1021/acs.jctc.2c01089](https://doi.org/10.1021/acs.jctc.2c01089)
- W. Xie, M. Sapunar, N. Došlić, M. Sala, W. Domcke, "Assessing the performance of trajectory surface hopping methods: Ultrafast internal conversion in pyrazine," *J. Chem. Phys.* **150**, 154119 (2019). [doi:10.1063/1.5084961](https://doi.org/10.1063/1.5084961)
- S. Gómez, M. Heindl, A. Szabadi, L. González, "From Surface Hopping to Quantum Dynamics and Back. Finding Essential Electronic and Nuclear Degrees of Freedom and Optimal Surface Hopping Parameters," *J. Phys. Chem. A* **123**, 8321–8332 (2019). [doi:10.1021/acs.jpca.9b06103](https://doi.org/10.1021/acs.jpca.9b06103)
- F. Plasser, S. Gómez, M. F. S. J. Menger, S. Mai, L. González, "Highly efficient surface hopping dynamics using a linear vibronic coupling model," *Phys. Chem. Chem. Phys.* **21**, 57–69 (2019). [doi:10.1039/C8CP05662E](https://doi.org/10.1039/C8CP05662E)
- J. P. Zobel, M. Heindl, F. Plasser, S. Mai, L. González, "Surface Hopping Dynamics on Vibronic Coupling Models," *Acc. Chem. Res.* **54**, 3760–3771 (2021). [doi:10.1021/acs.accounts.1c00485](https://doi.org/10.1021/acs.accounts.1c00485)
- L. M. Ibele, B. F. E. Curchod, "A molecular perspective on Tully models for nonadiabatic dynamics," *Phys. Chem. Chem. Phys.* **22**, 15183–15196 (2020). [doi:10.1039/D0CP01353F](https://doi.org/10.1039/D0CP01353F)
- S. Gómez, E. Spinlove, G. Worth, "Benchmarking non-adiabatic quantum dynamics using the molecular Tully models," *Phys. Chem. Chem. Phys.* **26**, 1829–1844 (2024). [doi:10.1039/D3CP03964A](https://doi.org/10.1039/D3CP03964A)
- A. Freibert, D. Mendive-Tapia, N. Huse, O. Vendrell, "Femtosecond x-ray absorption spectroscopy of pyrazine at the nitrogen K-edge: on the validity of the Lorentzian limit," *J. Phys. B* **54**, 244003 (2021). [doi:10.1088/1361-6455/ac3846](https://doi.org/10.1088/1361-6455/ac3846)
- J. Janoš, P. Slavíček, "What Controls the Quality of Photodynamical Simulations? Electronic Structure Versus Nonadiabatic Algorithm," *J. Chem. Theory Comput.* **19**, 8273–8284 (2023). [doi:10.1021/acs.jctc.3c00908](https://doi.org/10.1021/acs.jctc.3c00908)
