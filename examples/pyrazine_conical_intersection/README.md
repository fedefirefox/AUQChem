# Pyrazine S2/S1 conical intersection: MCTDH and tree tensor networks on the standard benchmark

After vertical excitation to S2 (ππ\*), pyrazine crosses to S1 (nπ\*) through a conical intersection within ~30 fs. This
example has the assistant solve the field's standard benchmark, the 4- and 24-mode vibronic-coupling models of Raab
et al. (1999). It uses open engines only: an exact grid, an MCTDH of AUQChem's own, and Renormalizer MPS and tree
tensor networks (the ML-MCTDH wavefunction format).

**What this example does and does not compute.** It solves the *nuclear quantum dynamics* on a *published model
Hamiltonian*: the 24-mode vibronic-coupling model of Raab et al. (1999), as distributed in the Heidelberg MCTDH
operator files, and its 4-mode subset. The example runs no electronic-structure code: the potential energy surfaces
and couplings are those of the model. Many MCTDH and ML-MCTDH papers propagate these operator files, so engines can be
compared number for number. Other papers use different pyrazine models or code the bilinear terms differently
(mctdh `references/benchmark_pyrazine.md` §1), so check the model before comparing with a paper. Building a vibronic
model from your own OpenMolcas data is described in the mctdh skill
(`references/vibronic_models_for_core_excitation.md`, `scripts/lvc_stencil.py`).

| Part | What it reproduces | Cost | Compare with |
|---|---|---|---|
| P1 | 4 modes: the build gate of both models, the exact propagation, and AUQChem's own MCTDH against it | ~15 min, 1 core | `results/fig_pyr4_engines.png` (a–c) |
| P2 | 4 modes: Renormalizer TDVP-MPS and tree tensor network against the exact propagation | ~5 min, 1 core | `results/fig_pyr4_engines.png` (b) |
| P3 | 24 modes: Renormalizer tree tensor network at one bond dimension (M = 32), a fixed-M reproduction and not a converged answer: S2 population, \|a(t)\| to 300 fs, S2 absorption band | ~1 h, 1 core | `results/fig_pyr24_tree.png` |

The prompts are in `PROMPTS.md`. Each part writes its runs to `<project-root>/runs/Pn/`; then
`make_results.py <project-root> --parts Pn` (in this folder) writes the CSVs, key numbers and plots. To check a run:
```
python3 <plugin-root>/examples/compare_results.py <plugin-root>/examples/pyrazine_conical_intersection <project-root> [--parts P1,P2]
```

**References:**
- A. Raab, G. A. Worth, H.-D. Meyer, L. S. Cederbaum, *J. Chem. Phys.* **110**, 936 (1999) (the model Hamiltonian).
- O. Vendrell, H.-D. Meyer, *J. Chem. Phys.* **134**, 044135 (2011) (the converged ML-MCTDH reference, Figs. 10–12).
- H. R. Larsson, D. J. Tannor, *J. Chem. Phys.* **147**, 044103 (2017) (primitive grids, Table I).
- E. W. Fischer, P. Saalfrank, *J. Chem. Phys.* **155**, 134109 (2021) (4-mode ML-MCTDH results).
- M. H. Beck, A. Jäckle, G. A. Worth, H.-D. Meyer, *Phys. Rep.* **324**, 1 (2000) (the MCTDH equations).
- J. Ren, W. Li, T. Jiang, Y. Wang, Z. Shuai, *WIREs Comput. Mol. Sci.* **12**, e1614 (2022) (Renormalizer, TD-DMRG).

**Codes and skills:**
- Codes: `vc_wavepacket.py` (exact propagation, MCTDH) and `vc_renormalizer.py` (Renormalizer, at the commit pinned by
  `setup_dynamics_env.sh`).
- AUQChem skill: mctdh (`references/benchmark_pyrazine.md`).

**How close a rerun gets:**
- **4 modes:** the exact numbers agree to 10⁻⁴; the deviations of the approximate engines from exact agree within
  1.5–3 × 10⁻⁴. The model with its bilinear terms entered once fails P1.
- **24 modes:** P3 checks that a rerun reproduces the shipped M = 32 run within the run-to-run spread of the tree
  network (0.02–0.03 in populations and |a(t)|). It does not test convergence, and the M ladder is not converged
  even at M = 48. Tree runs at M ≥ 32 and an MPS run at M = 40 pass; runs at M ≤ 20 fail. Some fail by small
  margins: the tree M = 20 run with the enlarged basis and dt 0.25 fs has |a(t)| 0.031 against 0.03 and P_S2 off by
  0.030 and 0.043 against 0.02 and 0.03. The band-centre number is a convention check (prefactor, energy axis, sign
  of the time evolution), not a dynamics check.
- Numbers and curves: `results/key_numbers.csv`, `expected.json`.
