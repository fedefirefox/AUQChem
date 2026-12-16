# Aqueous ferricyanide [Fe(CN)6]3-: UV-vis LMCT and Fe L3 RIXS of the bare and the solvated ion

The assistant computes the charge-transfer (LMCT) absorption and the Fe L3-edge PFY and RIXS of ferricyanide, first
for the bare ion and then in liquid water against a matched dry control. This is Challenge 4 of the AUQChem paper
(Figs. 8-9, including Fig. 9c).

| Part | What it reproduces | Cost | Compare with |
|---|---|---|---|
| P1 | UV-vis LMCT bands, SO-XMS-RASPT2 with LMCT-relaxed orbitals (Fig. 8e) | ~1.2k core-h, < 1 day | `results/p1_uvvis_lmct.png` |
| P2 | Fe L3 PFY/RIXS of the bare ion, XMS-RASPT2, 4x core roots (Fig. 9b,d,e) | ~5.5k core-h, ~2 days | `results/p2_feL3_bare_ion.png` |
| P3 | Liquid model, electron binding, solvated vs dry Fe L3 PFY/RIXS (Figs. 8d, 9c); uses the RIXS script and settings of P2 | ~13k core-h, 2-3 days | `results/p3_solvated_vs_dry.png` |

**References (citations only):** Reinhard et al., Nat. Commun. 14, 2443 (2023), doi:10.1038/s41467-023-37922-x
(aqueous UV-vis); Kunnus et al., J. Phys. Chem. B 120, 7182 (2016), doi:10.1021/acs.jpcb.6b04751 (aqueous Fe L3 PFY
and RIXS, reference RASPT2 model). Published values are quoted only from the text and tables of these papers (page or
table given in PROMPTS.md) and appear in the plots as labelled reference lines.

**Codes and skills:** OpenMolcas v26.06 (+ `patches/openmolcas`), PySCF 2.15, OpenMM 8.6.1; AUQChem skills auqchem,
qc-workflow, openmolcas, xray-spectroscopy, pyscf, hpc-s3df.

**How close a rerun gets:** the bare-ion numbers (P1, P2) within ~0.1-0.15 eV. P3 samples a new liquid, so its
numbers agree within the snapshot-to-snapshot spread.

**Check:** `python3 <plugin-root>/examples/compare_results.py <plugin-root>/examples/ferricyanide_aqueous <your-results-dir> [--upto Pn]`
(10 numbers in `results/key_numbers.csv`, 3 curves in `expected.json`; e.g. `--upto P2` after the first two parts).
