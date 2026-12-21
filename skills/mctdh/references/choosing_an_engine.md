# Choosing a wavepacket engine, installing it and chaining it with the other skills

Use this page to advise which engine fits a quantum-dynamics task, what to install, and how to combine it with the
electronic-structure and probe skills. The rows rest on what AUQChem has run: the evidence is in
[benchmark_pyrazine.md](benchmark_pyrazine.md), [ml_mctdh.md](ml_mctdh.md) and case-studies
[Example B](../../case-studies/references/example_B_core_hole_coherence_open_codes.md). Tags as in
[SKILL.md](../SKILL.md): [validated …] held in a run here, [run …] a 24-mode result with its convergence stated.

## 1. First: wavepackets or trajectories? ([method_selection.md](../../qc-workflow/references/method_selection.md) §3)
- **Wavepackets** (this skill) when a model Hamiltonian holds the physics: a few coupled states, coherence or
  interference in the observable, core-hole lifetimes of a few fs, vibronic spectra, conical intersections near the
  Franck–Condon region. They need a vibronic-coupling model (LVC/QVC) or a fitted surface.
- **Trajectories** ([sharc](../../sharc/SKILL.md)) for full dimensionality, bond breaking, many states, 100 fs – ps.
  Harmonic diabats cannot dissociate: no LVC/QVC model for bond fission or ring opening (SKILL.md "When to use").
- **Both** when you can: SHARC on the same LVC model is the cross-check of the wavepacket result.

## 2. Which engine for which job
The vibronic-coupling engines share one model JSON: real coefficients, terms up to q² products (`vc_wavepacket.py`).

| Job | Engine (script) | Evidence in AUQChem | Cost on one core |
|---|---|---|---|
| ≤ 4 modes (5 if states × Π nᵢ amplitudes fit in memory); the reference for everything else | exact HO-DVR grid (`vc_wavepacket.py exact`) | 4-mode pyrazine, 2.3 × 10⁶ amplitudes, two bases agree to 4 × 10⁻⁵ [validated 14 Dec 2026, 4-mode pyrazine] | minutes to ~1 h |
| two-coordinate core-hole surfaces (stretches), Auger widths per state, explicit pump, TR-XPS | exact 2D split-operator grid (`core_coherence_grid.py`) | the N₂O core-hole coherence reproduction (Example B) [validated 18 Nov 2026, Example B] | minutes |
| 2 to ~6 modes, a few states, high accuracy | multi-set MCTDH of our own (`vc_wavepacket.py mctdh`) | 4-mode pyrazine 9 × 10⁻⁵ of exact in 2.4 min (4.6 × 10⁻⁵ with ε = 10⁻¹⁰) [validated 15 Dec 2026, 4-mode pyrazine] | minutes |
| ~7–15 modes | tree tensor network (`--tree binary` first) or our ML-MCTDH; our multi-set MCTDH is plain Python, run at 4 modes, and at 24 modes it did not approach convergence (benchmark_pyrazine.md §4); the Heidelberg MCTDH handles ~12 modes routinely ([packages_and_setup.md](packages_and_setup.md)) | not run at this size here [general guidance] | — |
| tens of modes (LVC/QVC), production | Renormalizer tree tensor network (`vc_renormalizer.py run --engine ttns --tree elroot`) | 24-mode pyrazine M = 32: 0.004 / 0.009 from published ML-MCTDH over 20–70 / 70–150 fs, about MCTDH-3 quality, the M ladder not converged at M = 48 [run 15 Dec 2026, 24-mode pyrazine] | ~1 h (M = 32), ~4 h (M = 48) |
| tens of modes, a chain-like model | Renormalizer MPS (`vc_renormalizer.py run --engine mps`) | 24-mode pyrazine: M = 40 as accurate as the tree at M = 32 over 20–70 fs, worse after 70 fs; at equal M = 20, 3.2× the cost of the tree [run 15 Dec 2026, 24-mode pyrazine] | ~4 h (M = 40) |
| tens of modes, the Heidelberg scheme (published trees, natural-population convergence per node) | ML-MCTDH of our own (`ml_mctdh.py`, trees from `ml_autotree.py pyrazine-vm2011` or from the Hamiltonian) | full-SPF limit = exact [validated 21 Dec 2026, 4-mode pyrazine]; 24-mode pyrazine ML-8 0.003 / 0.006 from the published ML-8 over 20–70 / 70–150 fs, about as close as two published ML-8 runs are to each other; our own ML-7 → ML-8 still changes by 0.018 after 70 fs (ml_mctdh.md §4) [run 21 Dec 2026, 24-mode pyrazine] | 34 min (ML-1) to 1.8 h (ML-7), 2.4 h (ML-8) |
| no global model possible, quantum nuclei needed | DD-vMCG (Quantics) | not run here [literature] | cluster |
| reference implementation, CMF for multilayer trees, potential fitting (Potfit), eigenstates, complex operators | Heidelberg MCTDH package or Quantics | not run here; distributed on request (packages_and_setup.md) [general guidance] | cluster |

- **Tree shape for few modes:** with `vc_renormalizer.py --engine ttns` use `--tree binary`, not the default `elroot`:
  4-mode pyrazine M = 20 is 3.2 × 10⁻⁴ (binary) vs 5.5 × 10⁻³ (elroot) from exact [validated 15 Dec 2026, 4-mode pyrazine].
- **Automatic trees and SPF growth** (`ml_autotree.py`, `ml_mctdh.py auto`): a probe, then the grown tree from t = 0
  (ml_mctdh.md §5). On 24-mode pyrazine, against the published ML-8, this matched the published ML-6 tree before
  150 fs with 26 % fewer coefficients; after 150 fs the ranking depends on the reference curve, and the run's own
  self-consistency (0.028) is larger than its difference from ML-6; one threshold and one cap [run 21 Dec 2026,
  24-mode pyrazine]. Use it when no published tree exists, and run a rung by hand next to it.
- **Converge whatever you choose:** report run-to-run changes along the basis, the SPF or bond-dimension ladder and
  the time step, and the a(t)-vs-a(2t) self-consistency; one setting is not a converged answer (SKILL.md pitfalls).
  Agreement with a published curve is not convergence (ml_mctdh.md §4: ML-8 matches it, our ladder does not yet).
- **Run two engines** on the same model when the result matters: the exact grid against MCTDH on a reduced model,
  the tree network against ML-MCTDH or MPS at full size.

## 3. Decay, spin–orbit coupling, temperature, many states [general guidance]
- **Core-hole decay, the same Γ for every core state and no coupling back:** propagate without it and damp a(t)
  afterwards (`vc_wavepacket.py spectrum --tau`, τ = 2ħ/Γ = 1.32 fs·eV / Γ; SKILL.md golden rule 6).
- **Different Γ per state:** `core_coherence_grid.py` for two core surfaces; beyond that, −iΓ/2 terms need the
  Heidelberg package or Quantics, since the model JSON is real.
- **Spin–orbit coupling:** complex SOC elements do not fit the real model JSON; transform to a real-valued spin basis
  or use the Heidelberg operator files, which accept the imaginary unit
  ([vibronic_models_for_core_excitation.md](vibronic_models_for_core_excitation.md) §2 "Spin–orbit models").
- **Temperature:** every engine here propagates a pure 0 K state; finite temperature needs density operators or
  thermal sampling (SKILL.md pitfalls).
- **States:** the vibronic-coupling engines have run 2-state models here; check the cost before planning many states.

## 4. What to install
- **All open engines** (exact grid, our MCTDH and ML-MCTDH, Renormalizer MPS and tree networks, TR-XPS tools):
  `scripts/setup_dynamics_env.sh <venv> [python] [--with-pyscf]`, one venv; its self-tests must pass (~8 min).
- **Electronic structure for your own model:** OpenMolcas ([openmolcas](../../openmolcas/SKILL.md)).
- **Photoionization dipoles for photoelectron or attosecond probes:**
  - UKRmol+ ([ukrmolplus](../../ukrmolplus/SKILL.md)), used here for photoionization dipoles
    (examples/photoionization_dipoles_ukrmol);
  - Dyson orbitals + Coulomb waves (in ukrmolplus) for photoelectrons of hundreds of eV;
  - XCHEM ([xchem](../../xchem/SKILL.md)) for small molecules with correlated channels and resonances: installed and
    gated on H₂ tutorials, not yet benchmarked on a molecule here; needs classic ifort;
  - ePolyScat ([epolyscat](../../epolyscat/SKILL.md), licence holders only) for single-channel static-exchange σ, β and
    complex dipoles per orbital: rebuilt and gated on its test suite (status draft); orbitals from PySCF or OpenMolcas
    Molden files are not yet read (epolyscat rule 4). The free route for the same step is ukrmolplus.
- **Licence-restricted, on request only:** the Heidelberg MCTDH package, Quantics and ePolyScat. Check the licence
  before planning on them.

## 5. Chains (orchestration)
1. **Published model, vibronic spectrum or populations:** `vc_wavepacket.py parse-op` → `moments` (build gate) →
   engine from §2 by size → `vc_wavepacket.py spectrum` → compare with the published curves (benchmark_pyrazine.md §2).
2. **Your own model from electronic structure:** [openmolcas](../../openmolcas/SKILL.md) at Q = 0 and displaced
   geometries →
   - ω, κ, γ: `lvc_stencil.py` for a few internal coordinates (1 + 2n + 2n(n−1) points);
   - λ: overlap diabatization (vibronic_models_for_core_excitation.md §2; SHARC's `setup_LVCparam.py` /
     `create_LVCparam.py`, not yet run here) or frozen-orbital CI diabatization (§2b);
   - → write the model JSON yourself: no converter from the `lvc_stencil.py` output or a SHARC LVC template yet → `moments`
     → engine → observable → experiment.
   Check the dark states: a 2-state model can miss a state that lies between the bright ones [general guidance].
3. **Core-hole coherence and TR-XPS:** openmolcas (core-excited surfaces, double core holes, Dyson orbitals) →
   `core_coherence_grid.py` (exact) → `fit_sop_model.py` → `renormalizer_coherence.py` (MPS cross-check) →
   `trxps_signal.py` with Dyson + Coulomb-wave dipoles ([ukrmolplus](../../ukrmolplus/SKILL.md)) (Example B).
4. **Photoelectron or attosecond probe of a wavepacket:** engine → populations / coherences in the diabatic basis →
   photoionization dipoles per state from ukrmolplus (molecules, broad energy range), xchem (small molecules,
   correlated channels, resonances) or, for licence holders, epolyscat (single channel, per orbital of one SCF
   determinant, so each state must be close to one configuration; a cross-check of ukrmolplus) → probe signal. No reader yet takes these dipole files into the probe tools (`trxps_signal.py` reads
   the Dyson + Coulomb-wave format); not yet run end to end in AUQChem [general guidance].
5. **Cross-check with trajectories:** the same LVC model in [sharc](../../sharc/SKILL.md) (SHARC_LVC). This needs
   the model in SHARC's LVC format; no converter verified (vibronic_models_for_core_excitation.md §2).
- **Compute:** small models run on one core interactively; ladders and 24-mode production go to Slurm through the
  job layer ([hpc-s3df](../../hpc-s3df/SKILL.md)), with checkpoints on preemptable queues.
