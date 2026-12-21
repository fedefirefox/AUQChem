# ML-MCTDH with open code: the Heidelberg scheme rebuilt from the literature

`scripts/ml_mctdh.py` is a multilayer MCTDH (ML-MCTDH) for vibronic-coupling models (the model JSON of
`vc_wavepacket.py`). `scripts/ml_autotree.py` builds trees: automatically from the Hamiltonian, or the published pyrazine
trees of Vendrell & Meyer 2011. No Heidelberg code is used. The scheme below is reconstructed from papers and the
public Quantics documentation, which inherited the Heidelberg input and integrators; the Heidelberg documentation site
was unreachable when this was written.
Tags as in SKILL.md: [validated <date, case>], [literature], [general guidance] (our judgement or the program
documentation, untested here). Page numbers "p." refer to the arXiv version of Vendrell & Meyer (arXiv:1012.4625).

## 1. What the engine does
- **Ansatz:** a tree. Leaves are physical coordinates: HO-DVR modes and the electronic coordinate `el`. Every node z holds
  A_z[a_1 … a_k, j] over its children's SPFs (or a leaf's primitive functions); the root has one function.
- **Single-set:** the electronic states are one more coordinate, as in the published ML runs ("In ML-MCTDH, a multi-set
  formulation would be extremely cumbersome … the electronic DOF is hence just another coordinate", p. 22). [literature]
- **Equations of motion** as given by Vendrell & Meyer (§II), written in the single-hole notation of the pyTTN paper
  (Lindoy et al. 2025, §II); the multilayer formulation itself is Wang & Thoss 2003 and Manthe 2008 (cited, not
  consulted here):
  - root: i ħ Ȧ = Σ_r (⊗_c h_r^c) A;
  - node z: i ħ Ȧ_z = (1 − P_z) Σ_r [(⊗_c h_r^c) A_z] (ρ_z⁻¹ M_r^z)ᵀ, with P_z = A_z A_z⁺;
  - h_r^z bottom-up, mean fields M_r^z and densities ρ_z top-down; ρ regularized as ρ + ε e^(−ρ/ε), ε = 10⁻⁸ (the
    documented default; the value used by Vendrell & Meyer is not stated);
  - terms acting only inside a subtree enter it with coefficient 1, terms acting only outside are projected out.
- **Initial state:** a Hartree product. Unoccupied SPFs: HO eigenfunctions for single modes, which is what the
  documented x-multiplication + Gram–Schmidt gives for an HO ground state [general guidance]; for combined modes and
  upper layers the lowest-excitation products of the children's SPFs. That second choice is ours: the Heidelberg one is
  not documented.
- **Speed:** the right-hand side caches operator signatures. Many terms look the same inside a node's subtree (e.g.
  every q₁₉ᵦ term at the (19b, 18b) node), so h and the applied tensor are computed once per distinct inner form and
  the mean fields once per distinct outer form; diagonal DVR operators are applied by broadcasting. The cached right-hand
  side equals the term-by-term one to 10⁻¹⁶ on the 24-mode ML-1 and ML-2 trees. [validated 21 Dec 2026, 24-mode pyrazine]
- **Integrator:** variable mean field (VMF), as in the published ML runs (accuracy 10⁻⁷; 10⁻⁵ for ML-1) [literature].
  Here DOP853 is stepped directly and the outputs come from its dense output, so only the current state is in memory.
  Do not let a solver store every output state: at ML-8 size, 301 outputs × 8 MB ≈ 2.5 GB for 150 fs. The Heidelberg
  VMF default is ABM order 6 [general guidance, documentation]. `--method adams` is LSODA (Adams, switching to BDF with a
  dense Jacobian when it detects stiffness: small trees only); on 24-mode ML-1 it needed 4134 right-hand sides over
  20 fs against 2885 for DOP853. [validated 21 Dec 2026, 24-mode pyrazine ML-1]
- **Restart:** a checkpoint every 10 fs and `--resume`; the checkpoint records model (coefficients, frequencies, initial
  state), grid, tree, ε, dt and integrator, and a resume of another run is refused; a model that differs only in its
  mode names is not detected. Resumed = uninterrupted to 10⁻⁹ (4-mode test). Use it on preemptable queues,
  where preemption cancels a job. [validated 21 Dec 2026, 4-mode pyrazine]
- **Observables:** diabatic populations, energy, a(t) and a(2t) = ⟨Ψ*(t)|Ψ(t)⟩ (bilinear tree contraction without
  conjugation, for real initial states), natural populations of every node, basis-edge populations of every mode, and
  the a(t)-vs-a(2t) self-consistency.

## 2. Validation
- **Full-SPF limit = exact** (vc_wavepacket.Exact): 2-layer and 3-layer trees reproduce the exact propagation to
  4 × 10⁻¹⁰ in P_S2 and 1 × 10⁻¹⁰ in a(t), norm and energy to 10⁻¹⁰. With complete nodes the projectors vanish, so this
  tests the leaf operators, the root and the overlaps, not the mean fields. [validated 21 Dec 2026, 4-mode pyrazine]
- **Dirac–Frenkel on truncated trees:** the engine's time derivative, mapped to the full space, leaves a residual
  orthogonal to the tree's tangent space (selftest: ≤ 1.2 × 10⁻¹¹ relative, el inside a node, one-child nodes, a leaf
  under the root; an independent audit check on six truncated trees: ≤ 4 × 10⁻¹¹). This tests the mean fields, the
  densities and the projectors. In the same audit, re-shaped trees spanning the same manifold agreed to 5 × 10⁻¹¹ over
  20 fs.
  [validated 21 Dec 2026, synthetic model and 4-mode pyrazine]
- **Truncated trees converge monotonically** (basis 32 × 32 × 24 × 20, 0–120 fs, ε = 10⁻¹⁰, rtol 10⁻⁸; tree
  root[el, (10a,6a), (1,9a)]): SPFs (8,6) / (16,10) / (24,16) / (32,20) give max |ΔP_S2| 3.8 × 10⁻² / 8.0 × 10⁻³ /
  2.3 × 10⁻³ / 6.9 × 10⁻⁴; the smallest natural population (5 × 10⁻³ … 2 × 10⁻⁵) tracks the error at 7–45× below it.
  [validated 21 Dec 2026, 4-mode pyrazine]
- **Single-set costs more than multi-set at few modes:** the multi-set single-layer MCTDH of `vc_wavepacket.py`
  (SPFs (12,12,8,6), 16 k coefficients) reaches 9 × 10⁻⁵ in 2.4 min with ε = 10⁻⁸ (4.6 × 10⁻⁵ with ε = 10⁻¹⁰), the
  single-set (32,20) tree 6.9 × 10⁻⁴ with 44 k coefficients in 12 min. For 2–6 modes prefer `vc_wavepacket.py mctdh`;
  ML-MCTDH pays off for many modes. [validated 21 Dec 2026, 4-mode pyrazine]

## 3. The pyrazine trees of Vendrell & Meyer 2011 [literature; coefficient counts validated 21 Dec 2026]
- **Model:** the 24-mode Raab 1999 model; here the Heidelberg operator file of benchmark_pyrazine.md §1 (that it is
  identical to what Vendrell & Meyer ran is not stated). HO-DVR grids of Larsson & Tannor 2017 Table I (the same DVR as
  Vendrell & Meyer), modes combined at the bottom as Q1 (10a, 6a), Q2 (1, 9a, 8a), Q3 (2, 6b, 8b), Q4 (4, 5, 3),
  Q5 (16a, 12, 13), Q6 (19b, 18b), Q7 (18a, 14, 19a, 17a), Q8 (20b, 16b, 11, 7b).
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
- **Not stated in the paper:** ε; the exact VMF integrator, its order and initial step; re-orthonormalization; how
  unoccupied SPFs of combined modes and upper layers are built; the output interval; the spectrum damping, prefactor
  and shift; the HO-DVR parameters of the 24 modes; the initial state and operator file actually used.

## 4. 24-mode pyrazine with the published trees [run 21 Dec 2026, 24-mode pyrazine, this engine, one core]
- **ML-1** (22 444 coefficients): 10 181 right-hand sides for 150 fs, norm to 1.9 × 10⁻⁵, energy to 5 × 10⁻⁵ eV,
  self-consistency 0.053. Against the digitized published curves (Vendrell & Meyer Fig. 10b, 20–70 fs): 0.049 from
  their ML-1, 0.039 from their ML-8 (their ML-1 is 0.033 from ML-8). ML-1 is too crude a rung to test an
  implementation: with 2 SPFs per node its result can hinge on details the paper does not give (the initial unoccupied
  SPFs, ε, and the accuracy: they ran ML-1 at 10⁻⁵, we at 10⁻⁷). Which of them matters is not tested.
- **ML-2** (206 660 coefficients): 33 818 right-hand sides, 36 min, norm to 3 × 10⁻⁷, energy to 6 × 10⁻⁶ eV,
  self-consistency 0.031 (at 60 fs, inside the window). Against their ML-2: 0.015 at most over 20–70 fs (peak |a|
  0.079); within 0.0015 at 55 % of the times on a 5-fs grid (31 % of the 99 digitized points), e.g. 0.0318 vs 0.0316
  at 20 fs and 0.0155 vs 0.0145 at 50 fs; near 35 and 60 fs they differ by 0.006–0.010. Both ML-2 runs miss the same
  55-fs shoulder of ML-8; our ML-2 is 0.040 from ML-8, theirs 0.034. The same rung reproduces the same characteristic
  error, not the same numbers; the run's own self-consistency (0.031) is larger than the agreement.
- **ML-3 … ML-8** (238 054 … 512 560 coefficients; norm to 1 × 10⁻⁷, energy to 2 × 10⁻⁶ eV for ML-8): max
  \| \|a\| − \|a_ref\| \| from the digitized published ML-8 (Fig. 10a), with |a| from the a(2t) trick:

  | | ML-3 | ML-4 | ML-5 | ML-6 | ML-7 | ML-8 | published ML-7 |
  |---|---|---|---|---|---|---|---|
  | 20–70 fs | 0.028 | 0.020 | 0.019 | 0.013 | 0.007 | **0.003** | 0.004 |
  | 70–150 fs | 0.021 | 0.019 | 0.017 | 0.017 | 0.018 | **0.006** | 0.008 |
  | 150–300 fs | 0.040 | 0.034 | 0.021 | 0.020 | 0.019 | 0.017 | 0.019 |
  | wall, one core | 40 min | 55 min | 52 min | 64 min | 1.8 h | 2.4 h | |

- **ML-8 reproduces the published converged result:** 0.003 / 0.006 from Vendrell & Meyer's ML-8 and 0.004 / 0.008
  from Larsson & Tannor's re-run (Fig. 4, to 160 fs) over 20–70 / 70–150 fs, about as far as the two published ML-8
  curves are from each other (0.003 / 0.007). This is the decisive comparison: details stop mattering when the result
  converges.
- **Our own ladder does not yet confirm it after 70 fs:** ML-7 → ML-8 changes \|a\| by 0.006 / 0.018 / 0.019 and P_S2
  by up to 0.020, while the published ML-7 is 0.004 / 0.008 from their ML-8. Before 70 fs our ladder converges like
  theirs; after 70 fs the same rung does not give the same error. The a(t)-vs-a(2t) self-consistency of ML-8 (0.023)
  is larger than its distance from the published curves. Report ML-8 with these numbers, not as converged by itself.

## 5. Automatic choices: the published rules and what the scripts do with them
Rules [literature, Vendrell & Meyer 2011 unless stated]:
- "the smallest NP should be of the order of 10⁻⁵ to provide good results in many cases" (p. 16); "all layers have to
  be monitored when changing the basis size in some other layer" (p. 26);
- "The missing correlation within the logical coordinates in the lowest layer cannot be regained by having more SPFs in
  higher layers" (p. 16);
- keep correlated coordinates close in the tree (p. 21); separate system and bath at the top (p. 13); "group the
  electronic DOF with the coordinates that control the non-adiabatic coupling" (p. 23);
- the redundancy bound n_k² ≤ Π n_l over a node's neighbours [general guidance, documentation];
- the Heidelberg dynamicWF option grows SPFs during a run when a natural population exceeds a threshold
  (Mendive-Tapia & Meyer 2020; the documentation describes stopping and extending by one SPF) [general guidance,
  documentation].
What the scripts automate, and with which of our own choices:
- `ml_autotree.py`: the tree from the Hamiltonian. Our numbers: system = the modes carrying 90 % of the initial state's
  band width (κ² + λ², each Hermitian pair once); bottom groups by mean bilinear coupling within a 6000-point grid cap
  and 4 modes; upper layers by agglomerative clustering, ≤ 3 children; el at the top (or with the system node). On
  24-mode pyrazine it picks system {10a, 6a, 1} and two of the published groups, (10a, 6a) and (19b, 18b), but puts
  9a and 8a (system modes in the published tree) into the bath. [validated 21 Dec 2026, 24-mode pyrazine]
- `ml_mctdh.py auto`: inspired by dynamicWF, not the same rule. After every integrator step a node whose smallest
  natural population exceeds the threshold gets one SPF per decade above it, built from (1 − P) H φ of its most
  populated SPF; bounded by completeness, by the rank its siblings allow (siblings that bound it grow first, e.g. the
  root's two children) and by a total-coefficient cap. Growth is exact: norm, energy and populations unchanged to
  10⁻¹⁶. [validated 21 Dec 2026, synthetic model]
- **Still manual:** the primitive grids (`--nprim`), the threshold, the SPF cap and the coefficient cap; a convergence
  ladder over these is still needed.
- **The automatic route on 24-mode pyrazine** (the `ml_autotree.py` tree, a 0–60 fs probe at threshold 10⁻⁵ with
  `--nmax 32 --max-coef 250000`, then the grown tree from t = 0): 151 growth events, the last at 12.7 fs left the tree
  16 coefficients below the cap (249 984; probe 1.6 h), and the production run's smallest natural populations at
  150 fs (1.9 × 10⁻⁴ to 1.5 × 10⁻²) stay far above the threshold: the cap, not the threshold, set the size. Against
  the published ML-8 the production run is 0.014 / 0.018 / 0.031 over 20–70 / 70–150 / 150–300 fs. The published-tree
  rung of about its size, ML-3 (238 054), is 0.028 / 0.021 / 0.040, and ML-6 (337 408) is 0.013 / 0.017 / 0.020:
  before 150 fs the automatic tree matches a published rung with 35 % more coefficients. After 150 fs the ranking
  depends on the reference: against the published ML-7 it is 0.020 (ML-6 0.021), against MCTDH-3 0.021 (ML-6 0.026),
  and the published ML-7 and ML-8 differ by 0.019 there. Its own a(t)-vs-a(2t) self-consistency (0.028) is larger
  than every difference from ML-6. One threshold and one cap, no ladder over them. The starting tree came from an earlier `ml_autotree.py` that counted
  each Hermitian λ pair twice; the shipped version gives the same tree except that modes 5 and 6b trade places between
  two bath groups. Its wall time (3.4 h on a shared interactive node) is not comparable
  with the Slurm rungs. [run 21 Dec 2026, 24-mode pyrazine]
- **Lesson: grow as a probe, then propagate the grown tree from t = 0.** 4-mode pyrazine, basis 12 × 12 × 8 × 8,
  0–30 fs, start (4,3) SPFs (4.9 × 10⁻² fixed): adaptive growth reached 3.6 × 10⁻⁴ (threshold 10⁻⁶, final (34,23)) and
  3.0 × 10⁻² (10⁻⁴, final (19,11)), while the same final trees from t = 0 gave 1.9 × 10⁻⁵ and 7.7 × 10⁻⁴. Correlation
  missed before a node grows is not recovered later. [validated 21 Dec 2026, 4-mode pyrazine] Checking at every step
  and adding several SPFs when the population is far above the threshold are design choices, not tested against the
  alternatives. [general guidance]

## 6. Commands
```
python ml_mctdh.py selftest
python ml_autotree.py selftest
python ml_autotree.py model.json --nprim <one per mode> --out auto.json            # automatic tree, n0 = 4
python ml_mctdh.py auto model.json --nprim ... --tree auto.json --tf 60 --thr 1e-5 --nmax 32 --max-coef 250000 --out probe
python ml_mctdh.py model.json --nprim ... --tree probe_tree.json --tf 150 --dt 0.5 --rtol 1e-7 --atol 1e-9 --out run
python ml_autotree.py pyrazine-vm2011 --rung 8 --out ML-8.json                    # the published tree
```
Cost on one core (24-mode pyrazine, 150 fs, dt 0.5 fs output, rtol 10⁻⁷): ML-1 34 min, ML-2 36 min (local); ML-3 …
ML-8 40 min, 55 min, 52 min, 64 min, 1.8 h and 2.4 h (one Slurm core each, 28 000–33 000 right-hand sides)
[run 21 Dec 2026, 24-mode pyrazine]. Expect 2–4× longer on a busy shared node.

## 7. References
- O. Vendrell, H.-D. Meyer, "Multilayer multiconfiguration time-dependent Hartree method: Implementation and
  applications to a Henon–Heiles Hamiltonian and to pyrazine," *J. Chem. Phys.* **134**, 044135 (2011).
  [doi:10.1063/1.3535541](https://doi.org/10.1063/1.3535541)
- L. P. Lindoy, D. Rodrigo-Albert, Y. Rath, I. Rungger, "pyTTN: An open-source toolbox for open and closed system
  quantum dynamics simulations using tree tensor networks," *J. Chem. Phys.* **163**, 202501 (2025).
  [doi:10.1063/5.0301775](https://doi.org/10.1063/5.0301775)
- H. Wang, M. Thoss, "Multilayer formulation of the multiconfiguration time-dependent Hartree theory," *J. Chem. Phys.*
  **119**, 1289–1299 (2003). [doi:10.1063/1.1580111](https://doi.org/10.1063/1.1580111)
- U. Manthe, "A multilayer multiconfigurational time-dependent Hartree approach for quantum dynamics on general
  potential energy surfaces," *J. Chem. Phys.* **128**, 164116 (2008). [doi:10.1063/1.2902982](https://doi.org/10.1063/1.2902982)
- D. Mendive-Tapia, H.-D. Meyer, "Regularizing the MCTDH equations of motion through an optimal choice on-the-fly
  (i.e., spawning) of unoccupied single-particle functions," *J. Chem. Phys.* **153**, 234114 (2020).
  [doi:10.1063/5.0035581](https://doi.org/10.1063/5.0035581)
- M. H. Beck, A. Jäckle, G. A. Worth, H.-D. Meyer, *Phys. Rep.* **324**, 1–105 (2000).
  [doi:10.1016/S0370-1573(99)00047-2](https://doi.org/10.1016/S0370-1573%2899%2900047-2)
- H. R. Larsson, D. J. Tannor, *J. Chem. Phys.* **147**, 044103 (2017). [doi:10.1063/1.4993219](https://doi.org/10.1063/1.4993219)
- G. A. Worth, "Quantics: A general purpose package for Quantum molecular dynamics simulations," *Comput. Phys.
  Commun.* **248**, 107040 (2020). [doi:10.1016/j.cpc.2019.107040](https://doi.org/10.1016/j.cpc.2019.107040)
