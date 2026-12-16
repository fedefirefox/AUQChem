# Cyclobutanone after 200 nm: MeV-UED prediction (Challenge 1)

The assistant simulates the 200 nm photochemistry of cyclobutanone with XMS-CASPT2 surface hopping. It then computes
the ultrafast electron diffraction (UED) signals that two experiments measured.

**The shipped results are the final version of the ensemble, not the blind prediction.** P2 gives the rules that
produce it.

| Part | What it reproduces | Cost | Plot |
|---|---|---|---|
| P1 | Static benchmarks, pump selection, ground-state check (Ext. Table 1) | about 1k core-h, about a day | `results/uv_spectrum.png` |
| P2 | 30-trajectory ensemble: states and products (Ext. Table 1) | about 23k core-h, 4-6 days | `results/ensemble_theory.png` |
| P3 | r·ΔPDF and ΔI/I lineouts (Fig. 3) | minutes | `results/fig3_theory_diffraction.png` |
| P4 | One trajectory as geometries and ELF (Fig. 4) | hours, about 250 core-h | `results/fig4_trajectory.png` |

**References**
- M. Barbatti et al., *J. Chem. Phys.* **165**, 040401 (2026), doi:10.1063/5.0344957 (the challenge).
- J. Janoš et al., *J. Chem. Phys.* **165**, 020902 (2026), doi:10.1063/5.0338792 (the Perspective).
- A. E. Green et al., *J. Chem. Phys.* **162**, 184303 (2025), doi:10.1063/5.0266559. Data:
  doi:10.5281/zenodo.15227006 (SLAC).
- T. Wang et al., *J. Chem. Phys.* **162**, 184201 (2025), doi:10.1063/5.0267186 (SJTU).
- L. H. Scharpen, V. W. Laurie, *J. Chem. Phys.* **49**, 221 (1968), doi:10.1063/1.1669813 (the puckering potential).
- A. Udvarhazi, M. A. El-Sayed, *J. Chem. Phys.* **42**, 3335 (1965), doi:10.1063/1.1696427 (the VUV spectrum).

**Codes and skills.**
- Codes: OpenMolcas v26.06, SHARC 4.1 with `patches/sharc`, PySCF 2.15, and the IAM-XED 1.1.0 electron tables.
- AUQChem skills: qc-workflow (incl. `ued_iam.py`), openmolcas, sharc, pyscf, xray-spectroscopy, hpc-s3df.

**How close a rerun gets.**
- **P1** repeats single calculations at a fixed method, so its numbers match closely.
- **P2-P3** draw a new set of 30 trajectories. A rerun therefore differs from the shipped numbers by about σ√2, where
  σ is the bootstrap spread over the trajectories. The tolerances are about 2.5 σ√2.

**Checking a rerun:**
```
python3 <plugin-root>/examples/compare_results.py <plugin-root>/examples/cyclobutanone_ued <your-folder> [--upto P1]
```
- `<your-folder>/results/` holds the files that the parts write.
- With `--upto Pn`, only parts P1 to Pn are checked.
