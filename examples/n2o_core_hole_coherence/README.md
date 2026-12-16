# N₂O core-hole coherence and TR-XPS with open codes (Challenge 2)

An attosecond X-ray pulse excites the terminal (Nt) and the central (Nc) N 1s → π\* states of N₂O together. The two
states beat with a period of about 1.1 fs until nuclear motion destroys their coherence. This example has the assistant
reproduce that published prediction with open codes only: OpenMolcas surfaces, an exact wavepacket grid with an
MCTDH-type cross-check, and a Dyson-orbital TR-XPS probe.

| Part | What it reproduces | Cost | Compare with |
|---|---|---|---|
| P1 | The S₀, Nt and Nc surfaces over the two stretches: 437 XMS-CASPT2 points (Extended Fig. 1b,c) | ~15 core-h, ~1 h on 16 cores | `results/fig_pes_cuts.png` |
| P2 | The wavepackets and the stretch electronic purity, exact grid vs Renormalizer (Fig. 5a–c, Extended Fig. 2) | minutes, 1 core | `results/fig_purity.png`, `results/fig_wavepackets.png` |
| P3 | The molecular-frame TR-XPS at fixed nuclei, and its 1.1 fs beats (Fig. 5d,e) | ~1–2 core-h | `results/fig_trxps.png` |

The prompts are in `PROMPTS.md`. Each part writes its CSVs and key-number rows to `<project-root>/results/` under the
names used here. To check a run:
```
python3 <plugin-root>/examples/compare_results.py <plugin-root>/examples/n2o_core_hole_coherence <project-root> [--upto P2]
```
`--upto Pn` checks only parts P1 to Pn.

**References:**
- E. Rodríguez-Cuenca et al., *Phys. Rev. Lett.* **132**, 263202 (2024), and its Supplemental Material.
- Dyson orbitals: Oana & Krylov, *J. Chem. Phys.* **127**, 234106 (2007).
- Coulomb waves: Gozem et al., *J. Phys. Chem. Lett.* **6**, 4532 (2015).

**Codes and skills:**
- Codes: OpenMolcas v26.06 (XMS-CASPT2), Renormalizer (TDVP-MPS, at the commit pinned by `setup_dynamics_env.sh`) and
  PySCF 2.15.
- AUQChem skills: openmolcas, mctdh, ukrmolplus, hpc-s3df and case-studies Example B.

**How close a rerun gets:** at the same level of theory, the energies agree within 0.05 eV, the purity within 0.01
and the beat maxima within 0.06 fs (`results/key_numbers.csv`, `expected.json`).
