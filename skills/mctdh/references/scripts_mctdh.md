# mctdh scripts: what each one does, how to run it, how it is tested

All scripts live in `../scripts/`. Each has a header with the theory, usage, inputs/outputs, a `Tested <date>` line and a
self-test that runs without a cluster. Call them in place or copy them into your project. Python 3.10–3.12 with
numpy + scipy; build an isolated environment with `setup_dynamics_env.sh` (Renormalizer and PySCF are optional extras).
Self-tests are registered in `tests/registry.d/dyn_ukr.txt` (run `tests/run_all.sh --only mctdh`).

## Order of use (core-hole coherence, wavepacket + TR-XPS)
1. `setup_dynamics_env.sh` builds the environment and runs every self-test.
2. Parameters: `lvc_stencil.py` (stencil → ω, κ, Δκ, γ, LVC purity) as a first estimate, then a PES grid.
3. Dynamics: `core_coherence_grid.py` (exact 2D grid) and/or `fit_sop_model.py` → `renormalizer_coherence.py` (MCTDH-type
   TDVP-MPS on the same polynomial Hamiltonian, the grid-vs-MPS gate).
4. Observable: `trxps_signal.py` (TR-XPS, nuclear factor from step 3) with its detection layer `trxps_detection.py`.

## Order of use (vibronic-coupling models, e.g. the pyrazine benchmark: references/benchmark_pyrazine.md)
1. `vc_wavepacket.py parse-op model.op --out model.json` (or write the JSON), then `moments model.json`: the build gate.
2. Reference: `vc_wavepacket.py exact` on the model (≤ 4–5 modes) or on a reduction of it.
3. `vc_wavepacket.py mctdh` with SPFs = primitive basis on a small grid (must equal `exact`), then the SPF ladder;
   `vc_renormalizer.py run --engine mps|ttns` with an M ladder on the same model.
4. `vc_wavepacket.py spectrum` (or your own) on a(t) / a(2t), with the prefactor stated (`--prefactor`); compare
   with published curves after fitting the axis shift, and show the unshifted curve too.
5. Many modes: `ml_autotree.py model.json --nprim ... --out auto.json` (or a published tree), `ml_mctdh.py auto` as a
   probe (SPF growth by natural populations), then `ml_mctdh.py` on the grown tree from t = 0 (references/ml_mctdh.md).

## Scripts
| Script | Purpose | Usage | Self-test (time, needs) |
|---|---|---|---|
| `setup_dynamics_env.sh` | isolated venv: numpy < 2.3, scipy < 1.16, Renormalizer pinned to the tested commit, optional PySCF 2.15; then all self-tests | `setup_dynamics_env.sh <venv> [python] [--with-pyscf]` | runs the tests below (~8 min with the full grid test; network for pip) |
| `lvc_stencil.py` | 1 + 2n + 2n(n−1)-point energy stencil in n internal coordinates → GS harmonic ω and modes (Wilson GF, G from a chain, any B matrix, or given), per-state κ and γ in dimensionless normal coordinates, Δκ of a pair, LVC |S(t)|², purity and 1/e time | `lvc_stencil.py points --ncoord 2`; `lvc_stencil.py analyse stencil.json [--out r.json]` | `selftest`: quadratic surfaces vs an independent Cartesian Hessian (1e-11), κ/γ (1e-10), purity formula vs a grid wavepacket overlap (2e-6), incomplete stencil refused (< 1 s, numpy) |
| `core_coherence_grid.py` | exact 2D split-operator grid (Wilson G) for two core-excited surfaces: impulsive Condon launch or explicit attosecond pump (RWA, 3 states, carrier tune/mid/value, Auger widths); χ_AB(t), populations, purity | `core_coherence_grid.py impulsive --pes pes.npz --masses m1,m2,m3 --out dyn`; `... pump --mu µA,µB --fwhm 0.3 --intensity 1e16 --w0 tune` | `test --quick`: displaced oscillators vs the analytic overlap (7e-6) + pump norm (5e-13), ~30 s; full `test` adds the 50/50 carrier tuning (~6 min, too slow for the registry) (numpy, scipy) |
| `fit_sop_model.py` | polynomial sum-of-products fit of the S0/A/B surfaces in S0 dimensionless normal coordinates (the potfit role), fit RMS/max per surface; `--poly-npz` writes the polynomial back on the grid for the identical-Hamiltonian check | `fit_sop_model.py --pes pes.npz --masses m1,m2,m3 --out model.json [--order 6 --window 3.0 --poly-npz poly.npz]` | `test`: exact-polynomial PES → GF ω (4e-16), RMS ~0, coefficients (1e-7) (< 1 s, numpy, scipy) |
| `renormalizer_coherence.py` | MCTDH-type TDVP-MPS (Renormalizer, Apache-2.0) on the fitted model: coherent launch, χ12(t), purity | `renormalizer_coherence.py run --model model.json --out DIR [--tmax 10 --dt 0.02 --nbas 40 --bond 16]` | `test` (T9): two displaced oscillators vs the analytic overlap (6.6e-11), ~5 s; needs `renormalizer` (install with `setup_dynamics_env.sh`) |
| `trxps_signal.py` | TR-XPS of a core-hole coherence: pump TDSE (exact 3×3 steps) + first-order probe into common final ions, partial-wave dipoles, several final ions; modes `mf` (aligned, one direction), `int` (aligned, angle-integrated), `ro` (random orientation, total yield); nuclear factor s(τ) linear in χ (+ bend overlaps); final-ion Lorentzian; optional `lmax_truncate` (partial-wave convergence) and a `detection` block (below) | `trxps_signal.py run config.json --out DIR` | `selftest`: beat period 2πħ/ΔE and full contrast, then the detection tests T1–T4 (~10 s, numpy, scipy) |
| `trxps_detection.py` | detection layer used by `trxps_signal.py`: acceptance cones (rings about ε or any lab axis; every half-angle a ring edge), exact pump per orientation over the **full** cos β range, fixed orientations, ion-coincidence axis cut, ground-state XPS background of the unexcited molecules, detector figure of merit (bin modulation m, best bin by m²f, counts 9/m², electrons 9/(m²f), shots 9/(m²fn)) | via the `detection` block of the `trxps_signal.py` config; `trxps_detection.py selftest` | `selftest`: T1 cone solid angles (2e-16) and an isotropic emitter (2e-13); T2 full-sphere grid = angle-integrated products, grid about ε and about a perpendicular axis (1e-4, quadrature); T3 full-range ensemble with exact products = `ro` (4e-12) and β ≠ 180° − β for a direction-resolved cone; T4 GS background leaves the beat unchanged (0) and lowers m (~5 s) |
| `vc_wavepacket.py` | VC model JSON + Heidelberg operator parser (`KE`, `q`, `q^2`, `S_i&j`, parameter products) + exact ⟨H⟩/σ build gate; exact HO-DVR Chebyshev propagator; multi-set MCTDH (combined modes, VMF/CMF, ε, term compression by QR + SVD); a(t), a(2t), spectra | `parse-op f.op --init 2 --out m.json`; `moments m.json`; `exact m.json --nprim ...`; `mctdh m.json --nprim ... --nspf ... [--groups "0,1;2,3" --integrator cmf --tau 0.1 --eps 1e-10]`; `spectrum run.npz --tau 30 --emin --emax [--prefactor none\|model\|abs --offset] --out s.csv` | `selftest`: parser (2.0*kb literal, S1&2 symmetric), moments vs a DVR matrix (3e-16), exact vs the analytic displaced oscillator (3e-15), MCTDH full-SPF limit = exact for single and combined particles (≤ 1e-11), CMF vs VMF (3e-7), a(2t) trick (1e-15), spectrum: Poisson line position (1e-16) (~12 s, numpy, scipy) |
| `vc_renormalizer.py` | the same model JSON in Renormalizer: TDVP-MPS or a tree TN (ML-MCTDH format; electronic root + binary tree of contracted modes, or Renormalizer's binary/ternary trees), fixed M, TDVP-PS; populations, a(t), a(2t), basis-edge populations and ⟨n⟩ per mode | `run m.json --engine mps\|ttns --nbas ... --M 20 --tf 120 --dt 0.25 [--order a,b,...]` | `selftest`: MPS and tree TN vs the exact engine on a 2-state 2-mode model: P, a(t), a(2t) (≤ 1.3e-10) and the a(t)-vs-a(2t) self-consistency written to the json (≤ 3e-11) (~5 s, needs renormalizer) |
| `ml_mctdh.py` | multilayer MCTDH of our own (single-set, `el` a coordinate; VMF DOP853 with dense output; ρ + ε e^(−ρ/ε)); operator-signature caching; populations, energy, a(t), a(2t), natural populations per node, basis edges, self-consistency; checkpoint every 10 fs; automatic SPF growth (`auto`, inspired by dynamicWF; completeness, sibling-rank and coefficient bounds); a resume of another run is refused | `m.json --nprim ... --tree t.json --tf 150 --dt 0.5 --rtol 1e-7 --atol 1e-9 --out X [--resume]`; `auto m.json ... --thr 1e-5 --nmax 32 --max-coef N --out P` | `selftest`: synthetic 2-mode model: full-SPF limit = exact (2-/3-layer, ≤ 7e-11), cached RHS = term-by-term (4e-16), Dirac–Frenkel residual on truncated trees (≤ 1.2e-11), growth exact, the root's two children grow, resume = uninterrupted (3e-12) and refused for another dt, adaptive run conserves norm and energy and respects any coefficient cap (~30 s, numpy + scipy) |
| `ml_autotree.py` | ML-MCTDH tree from the Hamiltonian (our choices: system = 90 % of the band width, bottom groups by bilinear coupling within a grid cap, clustering above, el at the top or with the system), or the published pyrazine ML-1 … ML-8 trees | `m.json --nprim ... --out t.json`; `pyrazine-vm2011 --rung 8 --out t.json` | `selftest`: synthetic 6-mode model (every coordinate once, caps, system modes, coupled pair combined, propagates) + the 8 published trees = Table I (~7 s) |

## The detection layer in one paragraph
For a random gas with pump and probe along lab ε, a molecule at angle β is pumped with µ sin β (µ cos β for a parallel
transition), exactly per orientation, and probed with sin β d^⊥ + cos β d^∥ in its own frame. The cone products
M = Σ w d\* d′ are summed over the detector directions and the molecule's azimuth (one azimuth is exact for a cone about
ε). The β sum must cover the **full** range of cos β: for direction-resolved detection β and 180° − β put the two
emitters in swapped places relative to the detector and the two-centre phase changes sign. Only the total yield is
symmetric (so `ro` may use half the range, and T3 checks that both agree there). The ground-state XPS of the unexcited
molecules ends in different ions: it adds without interfering, dominates the count rate and sets the shot noise. Quote
m relative to all electrons in the bin and choose the bin by m²f.

## Regressions on real data (the N2O reproduction, case-studies Example B)
- `trxps_signal.py` `mf`/`int`/`ro`: arrays and summary unchanged by the detection extension (bit-identical).
- `trxps_detection.py`, one acceptance cone along ε, 32 β nodes, GS background: modulation, best bin, window share, τ of the
  maximum and GS share equal the validated project tool to ≤ 7e-16 relative; the exact-products full-sphere contrast is
  bit-identical (~5 min on one core).
- `lvc_stencil.py` on the XMS-CASPT2 two-stretch stencil: ω, κ, Δκ, 1/e time and purity bit-identical to the project tool.
- `fit_sop_model.py` after the refactor into `fit()`: model JSON and `--poly-npz` byte-identical.

## Notes
- The `renormalizer_coherence.py` usage line used to show `--dt 0.01 --nbas 50 --bond 20`; the code defaults are
  0.02 / 40 / 16 and the usage line now shows those. Converge dt, nbas and bond for each model (references/validation_and_staged_plan.md).
- Production cost of the detection layer grows with the number of directions × (lmax + 1)² × β nodes × azimuths; a
  single cone at lmax 30 with 32 β nodes and the GS background took ~5 min on one core; a full sphere ~3× more. Keep cones about ε (one azimuth) when you can.
- Linear molecules (or a cylindrically symmetric pumped transition) only, in `ro` and in the detection layer.
