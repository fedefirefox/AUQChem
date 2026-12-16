# Orientation, photoselection and pump/probe polarization

Status tags as in kedge_along_trajectories.md. The project tools (`scenarios.py` for trajectory ensembles, `orientation.py` for fixed geometries) are **pattern, not shipped** (Tier 2). Shipped: the photoselection weight 0.6(1 + 2cos²α) and probe polarisation in `lib/auqlib/xas_math.py`, used by `assemble_xas.py traj --eps/--pump-geometry`.

## Ask for, and use, the polarization geometry [validated 14 Nov 2026]
- **Ask the experimentalists early** whether pump and probe are parallel, perpendicular or at the magic angle. Then compare that case first; other geometries are labelled checks.
- **Parallel pump and probe:**
  - project the probe transition dipoles on each trajectory's pump polarization ε;
  - use the photoselected bleach with the same ε.
  - A small molecule rotates on a ps timescale, so the pump-made alignment persists over ~150 fs.
- **It changes results qualitatively:** iso vs parallel changed the *sign* of one window for a test trajectory, and scaled the others by ~2–3×.
- **Figures show only the experimental geometry.** Keep the isotropic case as an internal check. Collaborators found extra scenarios confusing.
- **Explain orientation effects with the parallel geometry itself**, e.g. cos² between the pump polarization and a breaking bond.

## Photoselection [validated]
- **Excitation probability per orientation:** p_exc(ε) = εᵀMε, with M = Σ_k I_pump(E_k) Re(μ_k μ_k†) in the molecular frame, from each geometry's transition dipoles. Its orientation average uses |μ_k0|²/3.
- **Importance sampling:** geometries ∝ p̄, random ε, weight p_exc(ε)/p̄ (../../sharc/references/initial_conditions_and_coherent_launch.md).
- **Diagnostics to report:**
  - the fraction of the excitation along each molecular axis at the S₀ minimum;
  - ⟨cos²(ε, axis)⟩ uniform (1/3) vs weighted;
  - the effective sample size.

## Four scenarios to separate the effects [validated 14 Nov 2026]
The same trajectories with spectra, averaged four ways:

| Scenario | Weights | Probe |
|---|---|---|
| A: no orientation selection (geometries are still drawn by absorption) | 1 | isotropic |
| B: photoselection | p_exc | isotropic (= magic angle) |
| C: photoselection, the experiment | p_exc | parallel |
| D: photoselection | p_exc | perpendicular = (3·iso − par)/2, because iso = (par + 2·perp)/3 for a \|ε·t\|² probe |

- **K-edge anisotropy** per window: r = (C − D)/(C + 2D), where the signal exceeds 15 % of its maximum.
- **Onsets per scenario:** the same onset fit (IRF included), with a 68 % bootstrap over trajectories (300 resamples).
- **What we learned:** photoselection and probe polarization moved the onset delay only by ~1 fs, within the bootstrap. They changed the window *amplitudes* much more (1.4–1.7×), and the anisotropy differs by window. So timing comparisons are fairly robust to orientation, and amplitude comparisons are not.

## Channel differences can be alignment, not electronics [validated 15 Nov 2026]
- **With pump ∥ probe, one product channel can dominate a window through alignment alone.** This happens when the pump transition dipole of that channel lies along the breaking bond and the probe line is polarised along the same bond.
- **Before calling a channel difference electronic:**
  - compute ⟨cos²(pump ε, bond)⟩ per channel (random = 1/3);
  - compare the channels' line energies and strengths at fixed alignment.

## Orientation maps at a fixed geometry (collinear pump and probe) [validated 16 Nov 2026]
- **Only the direction of ε in the molecular frame matters** (rotation about ε is irrelevant), and ε ≡ −ε, so a hemisphere map covers every orientation.
- **Signal of one molecule for pump state k and probe line k → c:** P_k(ε) · f_ε = 3(ε·μ̂_0k)² × 2ΔE(ε·μ_kc)².
- **Check:** the numerical sphere average must reproduce 0.6(1 + 2cos²α) f_iso, where α is the angle between μ_0k and μ_kc. Use an exact quadrature (Gauss–Legendre in cos θ × uniform φ; agreement 9e-16).
- **Geometric consequence:** if the pump dipole is in plane and the probe line is out of plane (e.g. 1s → π(hole)), the signal comes from molecules tilted ~45° to ε. With ε in the plane or along the normal there is none, because one of the two factors is 0.
- **Report "the fraction of molecules giving half of the signal"** as an intuitive selectivity number.
- **Figures that worked:**
  - Lambert equal-area disks seen down the ring normal, with the molecule drawn inside (rim = ε in plane at the drawn angle), markers for the pump/probe dipole axes and the best ε;
  - a per-direction figure: top and side view of ε, pump f bars vs f_iso, and ΔA = ESA − bleach vs the random-ensemble average;
  - ipywidgets θ/φ sliders in the notebook (installed into the project venv).
- **Lab-frame tensors:** rotate the dipole matrix into the lab for sampled orientations (an exact SO(3) quadrature with weights, lab Z = polarization). Check ⟨μ_a μ_b⟩ = |μ|²/3 δ_ab (7e-14).
  - Plot |ε·μ_ij| for ε ∥ x, y, z, for two 45° tilts, and the random-orientation average |μ|/√3.
- **Notebook sliders hang under headless execution.** `ipywidgets.interact` cells that display a figure hang under `nbclient` (a notebook builder's headless `--run`): the kernel stays busy until the cell timeout, even for a simple plot. A plain display of the same figure takes 2 s.
  - Pattern that works: the builder sets `<PROJ>_HEADLESS=1` before executing (the kernel inherits it), and cells do `if LIVE: interact(...) else: show(static pngs)`.
