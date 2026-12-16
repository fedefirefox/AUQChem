# Photoionization dipoles with UKRmol+: N₂ benchmark and cyclohexane C 1s (paper Fig. 6)

The assistant builds the open R-matrix suite UKRmol+, tests it on N₂ (3σg)⁻¹ photoionization against a public
ePolyScat calculation, and then computes C 1s photoionization of twist-boat cyclohexane, including emission from a
single carbon in the molecular frame. Each part below can be run on its own (`PROMPTS.md`).

| Part | What it reproduces | Cost | Plot to compare with |
|---|---|---|---|
| P1 | N₂ σ and β against ePolyScat (Fig. 6a,b), with the UKRmol+ build | ~1.5 h on one node (~45 core-h, mostly the test job); the N₂ run takes minutes | `results/fig6abc_n2_ukrmol.png` a,b |
| P2 | N₂ molecular-frame delay difference τ(0°) − τ(45°) (Fig. 6c) | seconds | `results/fig6abc_n2_ukrmol.png` c |
| P3 | cyclohexane C 1s σ and β, six coupled channels (Extended Table 3) | ~1 h on one 32-core node (~30 core-h) | `results/cyclohexane_c1s.png` a,b |
| P4 | molecular-frame C 1s amplitude of one carbon (Fig. 6e-g, as magnitude) | minutes | `results/fig6efg_cyclohexane_C1_mf.png` |

P3 and P4 use the length gauge and the UKRmol+ default initial state, which the shipped tools cover. The paper's
final figure uses the HF initial state and the velocity gauge, an AUQChem extension. With that variant the total σ
maximum is 6 % lower (6.10 Mb, at the same energy), while β and I(+z)/I(−z) at 5 eV agree to two digits. Fig. 6e-g
also colour the surface by phase; P4 shows the magnitude.

**References.**
- UKRmol+: Z. Mašín et al., Comput. Phys. Commun. 249, 107092 (2020).
- ePolyScat: F. A. Gianturco, R. R. Lucchese, N. Sanna, J. Chem. Phys. 100, 6464 (1994); A. P. P. Natalense,
  R. R. Lucchese, J. Chem. Phys. 111, 5344 (1999).
- N₂ reference output: P. Hockett, ePSproc, arXiv:1611.04043 (github.com/phockett/ePSproc). It is cited, not shipped.
- Localized core holes: Marante et al., Phys. Rev. A 102, 012815 (2020).
- PySCF: Q. Sun et al., J. Chem. Phys. 153, 024109 (2020). geomeTRIC: L.-P. Wang, C. Song, J. Chem. Phys. 144,
  214108 (2016).

**Codes and skills.** UKRmol-in 3.3.0, UKRmol-out 3.3.0.1, GBTOlib 4.0.0 and PySCF 2.15, driven by the AUQChem skills
`ukrmolplus` (run_core_se.py, lindep_check.py, postprocess.py, validate_against_dipelm.py, ukrphase), `pyscf` and
`hpc-s3df`.

**How close a rerun gets.** The N₂ parts are deterministic and land within 2 % (σ) and a few attoseconds (Δτ). In
P3 and P4 the assistant optimises its own twist-boat geometry, so the tolerances allow 10 % in σ, 0.1 in β and 0.08
in the intensity ratio.

**Check a rerun** from your project folder (`<plugin-root>` = the AUQChem installation):
`python3 <plugin-root>/examples/compare_results.py <plugin-root>/examples/photoionization_dipoles_ukrmol <project-root>/replication --upto Pn`.
