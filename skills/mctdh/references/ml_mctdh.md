# ML-MCTDH with open code: the Heidelberg scheme rebuilt from the literature

`scripts/ml_mctdh.py` is a multilayer MCTDH (ML-MCTDH) written from the published equations, for vibronic-coupling
models (the model JSON of `vc_wavepacket.py`). `scripts/ml_autotree.py` builds trees: automatically from the
Hamiltonian, or the published pyrazine trees of Vendrell & Meyer 2011. No Heidelberg code is used. The scheme below is
reconstructed from papers and the public Quantics documentation (the Heidelberg documentation site was unreachable when
this was written).
Tags: [validated 21 Dec 2026] = checked here against an exact or published reference; [run 21 Dec 2026] = run here, with
its status; [literature] = published; [documentation] = Quantics documentation (inherited from the Heidelberg package).

## 1. What the engine does
- **Ansatz:** a tree. Leaves are physical coordinates: HO-DVR modes and the electronic coordinate `el`. Every node z holds
  A_z[a_1 … a_k, j] over its children's SPFs (or a leaf's primitive functions); the root has one function.
- **Single-set:** the electronic states are one more coordinate, as in the published ML runs ("In ML-MCTDH, a multi-set
  formulation would be extremely cumbersome … the electronic DOF is hence just another coordinate", Vendrell & Meyer
  2011 p. 22). [literature]
- **Equations of motion** (constraint g = 0; Wang & Thoss 2003, Manthe 2008, Vendrell & Meyer 2011):
  - root: i ħ Ȧ = Σ_r (⊗_c h_r^c) A;
  - node z: i ħ Ȧ_z = (1 − P_z) Σ_r [(⊗_c h_r^c) A_z] (ρ_z⁻¹ M_r^z)ᵀ, with P_z = A_z A_z⁺;
  - h_r^z bottom-up, mean fields M_r^z and densities ρ_z top-down; ρ regularized as ρ + ε e^(−ρ/ε), ε = 10⁻⁸ (the
    documented default; the value used by Vendrell & Meyer is not stated);
  - terms acting only inside a subtree enter it with coefficient 1, terms acting only outside are projected out.
- **Speed:** the right-hand side caches operator signatures. A term looks the same inside a node's subtree as many
  others (e.g. every q₁₉ᵦ term at the (19b, 18b) node), so h and the applied tensor are computed once per distinct inner
  form and the mean fields once per distinct outer form; diagonal DVR operators are applied by broadcasting. On 24-mode
  pyrazine one right-hand side of the ML-8 tree takes about 0.4–0.5 s on one core, equal to the term-by-term version
  to 10⁻¹⁶. [run 21 Dec 2026]
- **Integrator:** variable mean field (VMF), as in the published ML runs (accuracy 10⁻⁷; 10⁻⁵ for ML-1) [literature].
  Here DOP853 is stepped directly and the outputs come from its dense output, so only the current state is in memory.
  Do not let a solver store every output state: at ML-8 size, 301 outputs × 8 MB ≈ 2.5 GB for 150 fs. The
  Heidelberg VMF default is ABM order 6 [documentation]; LSODA's Adams method needed more right-hand sides than DOP853
  on 24-mode ML-1 (4134 vs 2885 over 20 fs). [run 21 Dec 2026]
- **Restart:** a checkpoint every 10 fs and `--resume`; resumed = uninterrupted to 10⁻⁹ (4-mode test). Use it on
  preemptable queues, where preemption cancels a job. [validated 21 Dec 2026]
- **Observables:** diabatic populations, energy, a(t) and a(2t) = ⟨Ψ*(t)|Ψ(t)⟩ (bilinear tree contraction without
  conjugation, for real initial states), natural populations of every node, basis-edge populations of every mode, and
  the a(t)-vs-a(2t) self-consistency.

## 2. Validation [validated 21 Dec 2026, 4-mode pyrazine; exact = vc_wavepacket.Exact]
- **Full-SPF limit = exact:** 2-layer and 3-layer trees reproduce the exact propagation to 4 × 10⁻¹⁰ in P_S2 and
  1 × 10⁻¹⁰ in a(t), norm and energy to 10⁻¹⁰. Run this first: it tests the equations separately from truncation.
- **Truncated trees converge monotonically** (basis 32 × 32 × 24 × 20, 0–120 fs; tree root[el, (10a,6a), (1,9a)]):
  SPFs (8,6) / (16,10) / (24,16) / (32,20) give max |ΔP_S2| 3.8 × 10⁻² / 8.0 × 10⁻³ / 2.3 × 10⁻³ / 6.9 × 10⁻⁴; the
  smallest natural population (5 × 10⁻³ … 2 × 10⁻⁵) tracks the error at 7–45× below it.
- **Single-set costs more than multi-set at few modes:** the multi-set single-layer MCTDH of `vc_wavepacket.py`
  reaches 4.6 × 10⁻⁵ with 16 k coefficients in 2 min, the single-set (32,20) tree 6.9 × 10⁻⁴ with 44 k in 12 min. For
  2–6 modes prefer `vc_wavepacket.py mctdh`; ML-MCTDH pays off for many modes.

## 3. The pyrazine trees of Vendrell & Meyer 2011 [literature; coefficient counts validated 21 Dec 2026]
- **Model:** the 24-mode Raab 1999 model as the Heidelberg operator file (benchmark_pyrazine.md §1). HO-DVR grids of
  Larsson & Tannor 2017 Table I (the same DVR as Vendrell & Meyer), modes combined at the bottom as
  Q1 (10a, 6a), Q2 (1, 9a, 8a), Q3 (2, 6b, 8b), Q4 (4, 5, 3), Q5 (16a, 12, 13), Q6 (19b, 18b), Q7 (18a, 14, 19a, 17a),
  Q8 (20b, 16b, 11, 7b).
- **Tree (Fig. 9):** top node → [vibrational node (2 SPFs), el node (2 SPFs, the 2 states)]; vibrational node →
  [system {10a, 6a, 1, 9a, 8a} (N1), bath (N1)]; system → [Q1 (N2), Q2 (N2)]; bath → [B1 (N3), B2 (N3)];
  B1 → [Q3, Q4, Q5 (N4 each)]; B2 → [Q6, Q7, Q8 (N5 each, different per branch)]. ML-1 has a sixth layer below B2.
- **Table I** (N1, N2, N3, N4, (N5 of Q6, Q7, Q8); total coefficients; CPU time on one 2011 core):
  ML-1 22 444, 0:07 h; ML-2 [12,13,10,8,(8,8,8)] 206 660, 33:48 h; ML-3 [14,14,11,8,(12,8,8)] 238 054, 57:12 h;
  ML-4 [16,16,13,10,(13,10,10)] 294 820, 113:54 h; ML-5 [25,25,11,8,(12,8,8)] 288 324, 135:31 h;
  ML-6 [25,25,13,10,(13,10,10)] 337 408, 252:31 h; ML-7 [30,30,18,12,(15,12,13)] 456 584, 725:29 h;
  ML-8 [32,32,21,12,(17,12,14)] 512 560, 1123:38 h. A later re-run of ML-8 with the Heidelberg package 8.5.6.1 took
  36 h for 80 fs (Larsson & Tannor 2017).
- `ml_autotree.py pyrazine-vm2011 --rung k` writes these trees; its selftest reproduces all eight coefficient counts.
- **Unstated in the paper:** ε, the exact VMF integrator, re-orthonormalization, how unoccupied SPFs above the bottom
  layer are built, the output interval, the spectrum damping and prefactor. Bottom-layer unoccupied SPFs by
  x-multiplication + Gram–Schmidt, which for an HO ground state gives the HO eigenfunctions used here [documentation].

## 4. 24-mode pyrazine with the published trees [run 21 Dec 2026, this engine, one core]
- **ML-1** (22 444 coefficients): 10 181 right-hand sides for 150 fs. Against the digitized published curves
  (Vendrell & Meyer Fig. 10b, 20–70 fs): 0.049 from their ML-1, 0.039 from their ML-8 (their ML-1 is 0.033 from ML-8).
  ML-1 is too crude a rung to test an implementation: with 2 SPFs per node its result is set by the unstated choice of
  the initial unoccupied SPFs.
- **ML-2** (206 660 coefficients): 33 818 right-hand sides, 36 min, norm to 3 × 10⁻⁷, energy to 6 × 10⁻⁶ eV. Against
  their ML-2: 0.015 at most over 20–70 fs (peak |a| 0.078). At about half of the sampled times the two agree within
  0.0015 (0.0318 vs 0.0316 at 20 fs, 0.0155 vs 0.0145 at 50 fs); near 35 and 60 fs they differ by 0.006–0.010. Both
  ML-2 runs miss the same 55-fs shoulder of ML-8; our ML-2 is 0.040 from ML-8, theirs 0.034. The same rung reproduces
  the same characteristic error, not the same numbers.
- **The near-converged rungs ML-7 and ML-8** are the decisive comparison (details stop mattering when the result
  converges; Larsson & Tannor's re-run of ML-8 agrees with Vendrell & Meyer's to 0.003 / 0.007 over 20–70 / 70–150 fs).
  They have not been run with this engine yet.

## 5. Automatic choices: the published rules and what the scripts do with them
Rules [literature, Vendrell & Meyer 2011 unless stated]:
- "the smallest NP should be of the order of 10⁻⁵ to provide good results in many cases" (p. 16); "all layers have to
  be monitored when changing the basis size in some other layer" (p. 26);
- "The missing correlation within the logical coordinates in the lowest layer cannot be regained by having more SPFs in
  higher layers" (p. 16);
- keep correlated coordinates close in the tree (p. 21); separate system and bath at the top (p. 13); "group the
  electronic DOF with the coordinates that control the non-adiabatic coupling" (p. 23);
- the redundancy bound n_k² ≤ Π n_l over a node's neighbours [documentation];
- automatic SPF growth during a run when a natural population exceeds a threshold ("dynamicWF"; Mendive-Tapia & Meyer,
  J. Chem. Phys. 153, 234114 (2020), as cited in the Quantics documentation) [documentation].
What the scripts do:
- `ml_autotree.py` builds the tree from the Hamiltonian: system = the modes carrying 90 % of the initial state's band
  width (κ² + λ²), bottom groups by bilinear coupling strength within a grid cap, upper layers by agglomerative
  clustering, el at the top (or with the system node). On 24-mode pyrazine it picks system {10a, 6a, 1} and two of the
  published groups, (10a, 6a) and (19b, 18b), without being told. [run 21 Dec 2026]
- `ml_mctdh.py auto` grows a node by one SPF per decade by which its smallest natural population exceeds the threshold,
  bounded by the node's rank bound and a total-coefficient cap, and continues from the identical state (growth is
  exact: norm, energy and populations unchanged to 10⁻¹⁶).
- **Lesson: grow as a probe, then propagate the grown tree from t = 0.** On 4-mode pyrazine (0–30 fs) adaptive growth
  from (4,3) SPFs reached 3.9 × 10⁻⁴ (threshold 10⁻⁶; final (34,23)), while the same final tree from t = 0 gave
  2.0 × 10⁻⁵, 20× better; with threshold 10⁻⁴, 2.6 × 10⁻² vs 7.1 × 10⁻⁴. Correlation missed before a node grows is not
  recovered later. Check every integrator step, not only at outputs, and add several SPFs at once when the population
  is far above the threshold. [validated 21 Dec 2026]

## 6. Commands
```
python ml_mctdh.py selftest
python ml_autotree.py selftest
python ml_autotree.py model.json --nprim <one per mode> --out auto.json            # automatic tree, n0 = 4
python ml_mctdh.py auto model.json --nprim ... --tree auto.json --tf 60 --thr 1e-5 --nmax 32 --max-coef 250000 --out probe
python ml_mctdh.py model.json --nprim ... --tree probe_tree.json --tf 150 --dt 0.5 --rtol 1e-7 --atol 1e-9 --out run
python ml_autotree.py pyrazine-vm2011 --rung 8 --out ML-8.json                    # the published tree
```
Measured on one core (24-mode pyrazine): one right-hand side 0.023 s (ML-1), ~0.06 s (ML-2), ~0.4 s (ML-8 tree);
ML-2 ran 150 fs in 36 min. [run 21 Dec 2026]

## 7. References
- O. Vendrell, H.-D. Meyer, "Multilayer multiconfiguration time-dependent Hartree method: Implementation and
  applications to a Henon–Heiles Hamiltonian and to pyrazine," *J. Chem. Phys.* **134**, 044135 (2011).
  [doi:10.1063/1.3535541](https://doi.org/10.1063/1.3535541)
- H. Wang, M. Thoss, "Multilayer formulation of the multiconfiguration time-dependent Hartree theory," *J. Chem. Phys.*
  **119**, 1289–1299 (2003). [doi:10.1063/1.1580111](https://doi.org/10.1063/1.1580111)
- U. Manthe, "A multilayer multiconfigurational time-dependent Hartree approach for quantum dynamics on general
  potential energy surfaces," *J. Chem. Phys.* **128**, 164116 (2008). [doi:10.1063/1.2902982](https://doi.org/10.1063/1.2902982)
- M. H. Beck, A. Jäckle, G. A. Worth, H.-D. Meyer, *Phys. Rep.* **324**, 1–105 (2000).
  [doi:10.1016/S0370-1573(99)00047-2](https://doi.org/10.1016/S0370-1573%2899%2900047-2)
- H. R. Larsson, D. J. Tannor, *J. Chem. Phys.* **147**, 044103 (2017). [doi:10.1063/1.4993219](https://doi.org/10.1063/1.4993219)
- G. A. Worth, "Quantics: A general purpose package for Quantum molecular dynamics simulations," *Comput. Phys.
  Commun.* **248**, 107040 (2020). [doi:10.1016/j.cpc.2019.107040](https://doi.org/10.1016/j.cpc.2019.107040)
