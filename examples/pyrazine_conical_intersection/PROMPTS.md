# Pyrazine S2/S1 conical intersection: prompts

The example has three parts: "replicate part P3 of the pyrazine example". Every part needs the models of P1 steps 1–2
(minutes); P2 also uses the exact run of P1. Write `<project-root>` for a folder on group or scratch storage and
`<plugin-root>` for the AUQChem checkout or the installed plugin folder. Everything runs on one core of an interactive
node or a small batch job. There is no electronic-structure step: the Hamiltonian is the published model (README).

**Results for the check.** Each part writes its runs to `<project-root>/runs/Pn/` under the names given in the prompt.
Then `python <plugin-root>/examples/pyrazine_conical_intersection/make_results.py <project-root> --parts Pn` writes
`<project-root>/results/` (CSVs, key numbers, plots), and `compare_results.py` checks it (see README).

## P1. Build gate, exact propagation and our own MCTDH, 4 modes (~15 min, 1 core)
```text
Use AUQChem (mctdh skill, references/benchmark_pyrazine.md). Build the dynamics environment once with
mctdh/scripts/setup_dynamics_env.sh <project-root>/venv (its self-tests must pass) and run everything with its python.
1. Hamiltonians: download pyr4+.op and pyr24+.op from github.com/qiangshi-group/MPSQD (examples/tools; MIT licence;
   the Heidelberg MCTDH operator files of Raab et al. 1999) into <project-root>/models/. Do not retype the tables:
   parse the files, which define every bilinear term as 2.0*kb q_i q_j (intra- and interstate) and the quadratic
   terms without a factor 1/2. The pyr4+.op copy lacks "el" in its modes line; the parser handles it.
   vc_wavepacket.py parse-op models/pyr4+.op --init 2 --out models/pyr4.json, and the same for pyr24+.op.
2. Build gate (seconds): vc_wavepacket.py moments on both models. The exact S2-band moments of the start state must be
   <H> = 0.65026 eV, sigma = 0.21529 eV (pyr4) and <H> = 2.40141 eV, sigma = 0.24953 eV (pyr24). Stop if not.
3. Exact reference: vc_wavepacket.py exact models/pyr4.json --nprim 32 32 24 20 --tf 120 --dt 0.5
   --out runs/P1/exact (HO-DVR basis for 10a, 6a, 1, 9a; Chebyshev propagation, ~12 min).
4. Our MCTDH: vc_wavepacket.py mctdh models/pyr4.json --nprim 32 32 24 20 --nspf 12 12 8 6 --eps 1e-10 --tf 120
   --dt 0.5 --out runs/P1/mctdh (multi-set, one mode per particle, VMF; ~2 min). Use eps = 1e-10: S1 starts
   empty, and with the default 1e-8 regularization the error doubles (9e-5 instead of 5e-5).
5. make_results.py <project-root> --parts P1. Plot P_S2(t) of both runs, their difference and |a(t)| to 240 fs
   (from a(2t), which the runs store as C2).
```
**Done when:**
- The build gate matches to 10⁻⁵ eV.
- The MCTDH run is within 2 × 10⁻⁴ of the exact P_S2 over 0–120 fs.

**You should see:**
- P_S2 = 0.607 at 20 fs and 0.150 at 120 fs (exact).
- MCTDH within 5 × 10⁻⁵ of exact.
- The curves as in `results/fig_pyr4_engines.png`.
- If you digitize the ML-MCTDH populations of Fischer & Saalfrank 2021 (Fig. 2; qc-workflow `pdf_vector_curve.py`,
  ±2 × 10⁻⁴): they lie within 2 × 10⁻³ of the exact curve.

## P2. Renormalizer MPS and tree tensor network, 4 modes (~5 min, 1 core)
```text
Use AUQChem (mctdh skill). With the venv of P1, on models/pyr4.json and the exact run of P1:
1. vc_renormalizer.py run models/pyr4.json --engine mps --nbas 32 32 24 20 --M 40 --tf 120 --dt 0.25
   --out runs/P2/mps_M40 (TDVP-PS at fixed bond dimension; ~3 min).
2. vc_renormalizer.py run models/pyr4.json --engine ttns --tree binary --nbas 32 32 24 20 --M 20 --tf 120
   --dt 0.25 --out runs/P2/ttns_M20 (~1 min). Use --tree binary for this 4-mode model: the default elroot tree (the
   tree run at 24 modes) is 17 times further from exact here (5e-3).
3. make_results.py <project-root> --parts P2. It prints the run checks: norm, energy drift and, from each run's
   json, the self-consistency |a(t)| directly vs from a(2t), which must be below 2e-3 (it is 0 for the exact
   wavefunction; the elroot tree gives 0.02 here). Plot the deviations from exact next to the MCTDH one.
```
**Done when:**
- Both runs are within 5 × 10⁻⁴ of the exact P_S2 over 0–120 fs.
- Both self-consistency values are below 2 × 10⁻³.

**You should see:**
- Against the exact run of P1 (same 32 × 32 × 24 × 20 basis): MPS M = 40 within 1.6 × 10⁻⁴, the tree network M = 20
  within 3.2 × 10⁻⁴.
- `results/fig_pyr4_engines.png` (b).

## P3. Tree tensor network, 24 modes (~1 h, 1 core)
```text
Use AUQChem (mctdh skill, references/benchmark_pyrazine.md §4). With the venv of P1, on models/pyr24.json (if P1 was
not run, do its steps 1-2 first: models and build gate):
1. vc_renormalizer.py run models/pyr24.json --engine ttns --tree elroot --M 32 --dt 0.25 --tf 150 --dtout 0.5
   --order 10a,6a,1,9a,8a,2,6b,8b,4,5,3,16a,12,13,19b,18b,18a,14,19a,17a,20b,16b,11,7b
   --nbas <one value per mode, in the order of the model's "modes" list>
   --out runs/P3/ttns_M32
   HO basis per mode: 10a 40, 6a 32, 1 20, 9a 12, 8a 10, 2 8, 4 24, 5 10, 6b 10, 3 10, 8b 24, 7b 8, 16a 24, 17a 10,
   12 20, 18a 10, 19a 10, 13 8, 18b 80, 14 20, 19b 72, 20b 10, 16b 32, 11 10 (the grids of Larsson & Tannor 2017,
   Table I, with the smallest raised to 8-10). 18b and 19b need their large bases: the S2 surface is very soft
   along them. Read --nbas from models/pyr24.json "modes"; do not assume the order above.
2. make_results.py <project-root> --parts P3: P_S2(t) to 150 fs, |a(t)| to 300 fs from a(2t), and the S2 band with a
   cos^2 filter over 300 fs and the E prefactor, on the energy axis of H as written (incl. the zero-point energy
   2.021 eV), as in the Heidelberg papers. It prints the run checks: the edge population of the top two basis
   functions below 1e-3 for every mode (json edge_top2_final), the norm 1 and the energy drift below 1e-6 eV.
3. State the convergence honestly: one bond dimension is not a converged answer. If you have ~4 h, add M = 48 and
   report the change of |a(t)| between M = 32 and 48 over 20-70, 70-150 and 150-300 fs.
```
**Done when:**
- The edge, norm and energy checks pass.
- The run-to-run spread is reported if you ran more than one M.

**You should see:**
- P_S2 = 0.243 at 50 fs and 0.260 at 150 fs (M = 48: 0.247 and 0.253).
- The S2 band with its first moment at 2.416 eV over 1.3–3.0 eV, on the axis of H as written.
- A self-consistency of 0.016 in the run's json: quote it with any comparison of |a(t)|.
- `results/fig_pyr24_tree.png`.
- If you digitize the ML-MCTDH reference (Vendrell & Meyer 2011, Fig. 10, ML-8): |a(t)| within 0.004 over 20–70 fs and
  0.009 over 70–150 fs. Our own uncertainty is larger (0.01–0.02: the run's self-consistency is 0.016, and M = 32 → 48
  changes |a| by 0.008 over 20–70 fs, 0.017 over 70–150 fs and 0.024 over 150–300 fs), so this is about MCTDH-3
  quality, not resolvable more finely, and the M ladder is not converged at M = 48. The spectrum lands on their
  Fig. 12 energy axis within 3 meV without a shift.
