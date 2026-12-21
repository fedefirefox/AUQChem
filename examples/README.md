# AUQChem paper examples

The four challenges of the AUQChem paper ("Agentic ultrafast quantum chemistry on high-performance computing
clusters"), in five cases (the third challenge has two systems), packaged as worked examples of the assistant at
work. Install AUQChem, open an empty project folder and ask, for example:

- "Replicate the N2O core-hole coherence example."
- "Replicate part P1 of the ferricyanide example."
- "Replicate the cyclobutanone UED example, but only the static benchmarks."
- "Replicate part P1 of the pyrazine example."

The assistant reads the case's `PROMPTS.md`, runs the requested part(s) with the AUQChem skills, and compares its
numbers and plots with the case's `results/`. An independent run is not a bit-exact copy, because seeds, threads and
nodes differ, but it should land within the tolerances of `results/key_numbers.csv`.

| Case | What it shows (paper figure) |
|---|---|
| [cyclobutanone_ued](cyclobutanone_ued/README.md) | a prediction of a published MeV ultrafast-electron-diffraction experiment: XMS-CASPT2 surface hopping, ΔI/I and r·ΔPDF (Figs. 3–4) |
| [n2o_core_hole_coherence](n2o_core_hole_coherence/README.md) | a published core-hole-coherence and TR-XPS experiment reproduced with open codes: XMS-CASPT2 surfaces, grid and MPS wavepackets, Dyson + Coulomb-wave dipoles (Fig. 5) |
| [photoionization_dipoles_ukrmol](photoionization_dipoles_ukrmol/README.md) | UKRmol+ photoionization dipoles: an N2 benchmark and cyclohexane C 1s (Fig. 6) |
| [paraaminophenol_dipoles](paraaminophenol_dipoles/README.md) | valence and N/O 1s states of para-aminophenol with the complete core–valence dipole tensor and X-ray Raman maps (Fig. 7) |
| [ferricyanide_aqueous](ferricyanide_aqueous/README.md) | aqueous ferricyanide: UV-vis, and Fe L3 PFY/RIXS of the bare and the solvated ion (Figs. 8–9) |

**Further examples (published benchmarks, not among the paper's challenges):**

| Case | What it shows |
|---|---|
| [n2_kll_auger](n2_kll_auger/README.md) | the N2 KLL normal Auger spectrum after N 1s ionization (MS-RASPT2 + one-centre widths, nothing fitted) against Cryan et al. 2012: all 9 lines within −0.23 to +0.30 eV, spectrum r = 0.87 unshifted |
| [pyrazine_conical_intersection](pyrazine_conical_intersection/README.md) | the standard MCTDH benchmark, pyrazine S2/S1 (4 and 24 modes, Raab 1999 model): exact grid, AUQChem's own MCTDH, Renormalizer MPS and tree tensor networks; quantum dynamics on the published model Hamiltonian, no electronic-structure step |

## Highlights
Three results of the AUQChem paper:

**Attosecond core-hole coherence in N₂O** ([n2o_core_hole_coherence](n2o_core_hole_coherence/README.md)): one
attosecond pulse excites two N 1s → π\* states together; their time-resolved XPS signal beats with a period of about
1.1 fs.

![N2O core-hole coherence: time-resolved XPS beats](n2o_core_hole_coherence/results/fig_trxps.png)

**C 1s photoemission from one carbon of cyclohexane** ([photoionization_dipoles_ukrmol](photoionization_dipoles_ukrmol/README.md)):
the molecular-frame amplitude at 2, 5 and 10 eV, computed with UKRmol+.

![Cyclohexane C 1s molecular-frame photoemission](photoionization_dipoles_ukrmol/results/fig6efg_cyclohexane_C1_mf.png)

**Ferricyanide in water, seen by Fe L₃ RIXS** ([ferricyanide_aqueous](ferricyanide_aqueous/README.md)): the RIXS map of
the solvated ion and what the water changes against a dry control.

![Fe L3 RIXS of aqueous ferricyanide](ferricyanide_aqueous/results/p3_solvated_vs_dry.png)

**Check a run:** `python3 <plugin-root>/examples/compare_results.py <plugin-root>/examples/<case> <your-project>`. Add
`--parts P2` (or `--parts P1,P3`) to check only the parts you ran. `<plugin-root>` is the AUQChem checkout or the
installed plugin folder.

**What is shipped:**
- the prompts, the final plots and the final CSVs of AUQChem's own results;
- no run data;
- no measured data from publications. Cite and obtain those yourself; the assistant asks you for paywalled papers.

**Cost:** each case README gives the cost of each part. The cheap parts take minutes to hours; ensembles and grids take
thousands of core-hours on a cluster. To measure what your own run cost, ask: "what did this project cost?"
(`qc-workflow/scripts/ai_session_cost.py`, and core-hours from the job layer). The paper's resource tables were
measured that way.

**Cite the paper** when you use these examples: F. Vismarra et al., "Agentic ultrafast quantum chemistry on
high-performance computing clusters", [arXiv:2612.30509](https://arxiv.org/abs/2612.30509) (2026).

How the folders are built: [TEMPLATE.md](TEMPLATE.md).
