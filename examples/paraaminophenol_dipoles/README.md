# 4-aminophenol: valence and N/O 1s states, one dipole tensor, X-ray Raman (paper Challenge 3b)

This example computes the valence and N 1s and O 1s core-excited states of 4-aminophenol (para-aminophenol) at one
Franck–Condon geometry, with the complete signed transition-dipole tensor from one OpenMolcas RASSI. The method is
first benchmarked on aniline and phenol. The tensor then predicts which valence coherences attosecond stimulated
X-ray Raman and two-colour CARS select at each edge.

| Part | Reproduces | Cost | Compare with |
|---|---|---|---|
| P1 Parent benchmark | aniline N 1s and phenol O 1s alignment shifts; parent Lb energies (Fig. 7a,b, text) | ~1k core-h, ~1 day | `results/fig7ab_kedge_theory.png` (dotted) |
| P2 State basis and tensor | the 40-state RASSI: 780 pairs (Fig. 7d) | ~0.4k core-h, ~1 day | `results/fig7d_dipole_magnitudes.png` |
| P3 XMS-RASPT2 energies and K edges | 4-aminophenol N and O 1s spectra; Lb energy (Fig. 7a,b; Ext. Fig. 4a) | ~5.6k core-h, ~3 days | `results/fig7ab_kedge_theory.png` |
| P4 X-ray Raman and CARS | 1D-SXRS at each edge; two-colour CARS maps (Fig. 7e; Ext. Fig. 5) | seconds, local | `results/fig7e_sxrs.png`, `results/extfig5_cars_maps.png` |

P3 and P4 start from the files of P2. The headline numbers are in `results/key_numbers.csv`. Each part names the
files and columns it writes into `<run-dir>/results/`. To check a run:
```bash
python3 <plugin-root>/examples/compare_results.py <plugin-root>/examples/paraaminophenol_dipoles <run-dir>
python3 <plugin-root>/examples/compare_results.py <plugin-root>/examples/paraaminophenol_dipoles <run-dir> --upto P2
```
The second command checks parts P1–P2 only.

**References (cited, not shipped).**
- Benchmark calculation: W. Hua et al., Chem. Sci. 7, 5922 (2016), doi:10.1039/C6SC01571A.
- Aniline N 1s: Turci, Urquhart & Hitchcock, Can. J. Chem. 74, 851 (1996), doi:10.1139/v96-094. The N anchor is
  band A at 401.1 eV, as stated in Duflot et al., Phys. Rev. A 75, 052719 (2007).
- Phenol O 1s: Francis & Hitchcock, J. Phys. Chem. 96, 6598 (1992), doi:10.1021/j100195a018. The O anchor, 534.65 eV,
  is the first-band peak of the measured spectrum in the open gas-phase core-excitation database (data of Francis &
  Hitchcock 1992).
- 1D-SXRS: Biggs et al., J. Chem. Phys. 136, 174117 (2012).
- The attosecond experiment on the 4-aminophenol cation: Driver et al., Nat. Phys. 22, 1459 (2026).

**Codes and skills.**
- Codes: OpenMolcas v26.06 with `patches/openmolcas` (the CRPR fix), PySCF 2.15 + geomeTRIC, Python
  (numpy/scipy/h5py).
- Skills: openmolcas, pyscf, xray-spectroscopy, qc-workflow, hpc-s3df, hostility-review.

**How close a rerun gets.**
- Excitation energies within 0.05–0.1 eV; alignment shifts and core lines within 0.1 eV.
- Spectra with a Pearson correlation of at least 0.95 (N K edge), 0.93 (O K edge) and 0.75 (SXRS).
- These tolerances pass a correct curve shifted by the 0.1 eV scalar tolerance: r = 0.985 (N), 0.973 (O) and about
  0.90 (SXRS).
- The K-edge checks reject the RASSCF curve in place of XMS-RASPT2 (r = 0.906 at N, 0.842 at O).
- The SXRS peak positions are checked by the scalar rows.
- The shipped plots show calculations only. The measured parent spectra come from the cited papers.
