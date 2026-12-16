# Prompts: aqueous ferricyanide [Fe(CN)6]3-

Replace `<project-root>` and `<account>@<partition>`. The ion is low-spin Fe(III), a doublet, charge −3. Every part
uses the same geometry: D4h, Fe-C 2 × 1.921 and 4 × 1.943 Å, Fe-N 2 × 3.107 and 4 × 3.127 Å (the CASPT2 structure of
Kunnus et al. 2016). Cluster jobs go through auqjob, held, and start after you approve the cost.

**Dependencies:** P1 and P2 are independent. P3 reuses the RIXS/PFY script and the broadening of P2: run P2 first, or
let the assistant write that script as P2 describes.

**Results:** each part writes its CSV into `<project-root>/results/` and appends its rows to
`<project-root>/results/key_numbers.csv` (columns `name,value,unit,tol_abs,tol_rel,level_of_theory,figure,prompt`;
only `name` and `value` are compared), with the names given in the part.

---

## P1. UV-vis LMCT bands of the bare ion (~1.2k core-h, < 1 day)

```text
Use AUQChem (auqchem router, then qc-workflow and openmolcas). In <project-root>, compute the UV-vis LMCT bands of bare
[Fe(CN)6]3- (doublet, charge -3) at the SO-XMS-RASPT2 level. Geometry: D4h, Fe-C 2 x 1.921 and 4 x 1.943 A, Fe-N
2 x 3.107 and 4 x 3.127 A; run in D2h. OpenMolcas: ANO-RCC-VTZP, DKH2, AMFI and RICD 1e-6 in GATEWAY.
- Active space, checked by orbital character: RAS1 = the 9 ligand-pi donors (t1u, t2u, t1g), at most 1 hole; RAS2 =
  2 sigma(eg) + 3 t2g + 2 eg + 3 weakly occupied t2g-type Fe 3d' orbitals; 27 electrons.
- Roots per irrep (ag b3u b2u b1g b1u b2g b3g au): doublets 8/10/10/8/10/8/8/6, quartets 6 each (4 in au).
- Orbitals: SA-5 CASSCF(9,10) of 2B1g for all blocks, except the bright doublet blocks b1u, b2u, b3u: give them their
  own SA-RASSCF orbitals optimised for their 10 roots (gerade donors inactive there). Then CI-only RASSCF in each
  block's orbitals.
- XMS-RASPT2 per block (IPEA 0, imaginary shift 0.3, MKL_NUM_THREADS=1), then RASSI spin-orbit with EJOB.
- Spectrum: optical_spectrum.py rassi.h5 --log rassi.log --so --fwhm 0.25 --grid 2.0 5.5 701 (absorption from the
  lowest Kramers pair, validated against the RASSI print); normalise to the maximum in 2.5-5.0 eV; no energy shift.
Write results/uvvis_bare.csv with columns E_eV, absorption (2.0-5.5 eV). Append to results/key_numbers.csv the two
strongest band maxima in 2.5-5.5 eV: uvvis_band1 (eV, the lower) and uvvis_band2 (eV). Plot the spectrum with labelled
reference lines at 3.10 eV (400 nm, excitation into the 2T1u LMCT) and 4.13 eV (300 nm, the 2T2u LMCT centre), the
values stated in the text of Reinhard et al. 2023 (pp. 2-3).
```
**Done when:** every block ends with "Happy landing" and its output files; optical_spectrum.py reports the SO f in
agreement with the RASSI print; the lowest bright doublet is LMCT by character.

**You should see:** uvvis_band1 **2.91 ± 0.10 eV** and uvvis_band2 **4.21 ± 0.10 eV** (the 2T2u band of the aqueous
ion is centred near 300 nm, 4.13 eV). Plot: `results/p1_uvvis_lmct.png`.

---

## P2. Fe L3 PFY and RIXS of the bare ion (~5.5k core-h, ~2 days)

```text
Use AUQChem (openmolcas core_hole_states.md, L-edge section; xray-spectroscopy ledge_rixs_pfy.md). In <project-root>,
compute the Fe L3,2 RIXS and PFY of bare [Fe(CN)6]3-. Geometry: D4h, Fe-C 2 x 1.921 and 4 x 1.943 A, Fe-N 2 x 3.107 and
4 x 3.127 A; D2h; ANO-RCC-VTZP, DKH2, AMFI, RICD.
- One partition for every state: RAS1 = the three Fe 2p, at most 1 hole; RAS2 = 9 electrons in 2 sigma(eg) + 3 t2g +
  2 eg + 3 t2g-type Fe 3d' orbitals.
- Valence: CI-only in SA-5 CASSCF(9,10) 2B1g orbitals, 20 doublets + 12 quartets per gerade irrep.
- Core: HEXS in each ungerade irrep, 120 doublets + 96 quartets per irrep (2496 core SO states), relaxed SA-RASSCF
  with the 2p locked by SUPSYM (index read from the orbital file this stage uses), level shift 1.0.
- XMS-RASPT2 for all blocks (IPEA 0, imaginary shift 0.3, MKL_NUM_THREADS=1). Before RASSI, gate every core block:
  core_hole_gate.py --core <core blocks>.rasscf.h5 --valence <valence blocks>.rasscf.h5 --edge-ev 710, and again
  with --pt2. Then RASSI spin-orbit with EJOB.
- RIXS (AUQChem has no script for it; write one with a selftest): coherent Kramers-Heisenberg sum over all core SO
  states with the isotropic average of ledge_rixs_pfy.md section 5; 90 deg horizontal scattering, pi-polarised
  incident beam, both outgoing polarisations; Lorentzian FWHM 0.3 eV (L3) and 0.6 eV (L2); Gaussian 0.5 eV incident,
  1.0 eV loss, plus 0.5 eV inhomogeneous; incident and loss grids of 0.05 eV. PFY = RIXS summed over losses -4 to 12 eV.
- One calibration shift: the first PFY maximum (height >= 0.2 of the maximum) is set to 705.6 eV. Keep raw energies in
  files; label the shift on plots.
Write results/feL3_pfy_bare.csv with columns E_in_eV (calibrated), pfy (normalised to its maximum). Append to
results/key_numbers.csv: feL3_calibration_shift (eV), feL3_pfy_main_peak (eV, the strongest PFY maximum),
feL3_loss_710_dominant (eV, the strongest maximum above 1 eV loss in the cut at incident 710.0 eV, normalised to its
own maximum) and feL3_pfy_712p5_rel (PFY at 712.5 eV divided by the PFY maximum). Plot the RIXS map and the PFY with
labelled reference lines at the resonances 705.6, 710.0 and 712.5 eV of Kunnus et al. 2016 (Table 1).
```
**Done when:** core_hole_gate.py passes on all 8 core blocks at both levels; RASSI ends with "Happy landing"; the RIXS
selftest passes.

**You should see:** feL3_calibration_shift **−3.24 ± 0.15 eV** (the published RASPT2 used −3.3 eV, Kunnus et al.
2016, Methods); feL3_pfy_main_peak **710.55 ± 0.15 eV** (published bM 710.0 eV, Table 1); feL3_loss_710_dominant
**4.20 ± 0.15 eV** (published 2bM at 4 eV, Table 2). The PFY has no peak at the published third resonance (cM,
712.5 eV): feL3_pfy_712p5_rel 0.05. Plot: `results/p2_feL3_bare_ion.png`.

---

## P3. What water does to the Fe L3 PFY and RIXS (~13k core-h, 2-3 days; needs the RIXS script of P2)

```text
Use AUQChem (qc-workflow environment_embedding_and_anions.md and playbooks/solvated_static_spectroscopy.md; the
difference-map method of xray-spectroscopy ledge_rixs_pfy.md section 5b). In <project-root>, compare the Fe L3 RIXS of
[Fe(CN)6]3- in water with a matched dry control.
1. Liquid (OpenMM): the ion rigid at D4h (Fe-C 2 x 1.921 and 4 x 1.943 A, Fe-N 2 x 3.107 and 4 x 3.127 A) with ESP
   charges from UKS-B3LYP/def2-TZVP, Li-Merz Fe3+ and GAFF2 c1/n1 Lennard-Jones, 3 K+ (Joung-Cheatham), 2063 TIP3P in a
   40 A cubic box, PME, 300 K NVT, 2 fs. After 200 ps, take 3 snapshots at least 50 ps apart; record the seed. Point
   charges per snapshot: every whole water with O within 20 A of Fe, plus the K+ inside.
2. Electron binding: VDE = E(N-1) - E(N) by UKS CAM-B3LYP/def2-TZVP Delta-SCF in the point charges (PySCF, with a
   stability analysis). It must exceed 3.5 eV.
3. One chain for the 3 snapshots and the dry control (same geometry, no charges): C1; RAS1 = Fe 2p (at most 1 hole),
   RAS2 = 9 electrons in 2 sigma(eg) + 3 t2g + 2 eg + 3 Fe 3d' (nActEl 15 1 0 for valence and core); SA-5 CASSCF(9,10)
   doublet orbitals in the charges, Fe 2p moved to RAS1; CI-only RASCI with 80 doublets + 48 quartets (valence) and HEXS
   120 doublets + 96 quartets (core), HROOt ~10 %, SDAV 1000, CIMX 80, a residual check on every root; XMS-RASPT2 in
   windows of at most 40 roots; RASSI spin-orbit with EJOB; point charges (XFIELD) in every module. Gate the CI-only
   core blocks by orbital identity: core_hole_gate.py --core ... --valence ... --edge-ev 710 --ref-orb <SCF orbital
   file> --ref-mo <the three Fe 2p indices>. RIXS and PFY with the script and settings of P2.
4. One calibration for all: the dry control's first PFY maximum at 705.6 eV. Average the 3 raw snapshot maps with equal
   weights on a common 0.05 eV incident grid; normalise each map to its own maximum.
Write results/feL3_aqueous_minus_dry_705p6.csv with columns loss_eV, diff (aqueous minus dry normalised map, incident
705.6 eV). Append to results/key_numbers.csv: vde_liquid_camb3lyp (eV, mean over the snapshots); aq_solvent_shift (eV,
mean over the snapshots of the shift of the lowest core SO state relative to the dry control, which equals the shift of
the first PFY maximum); aq_map_change (||aq - dry|| / ||dry||, Frobenius norm over incident 704-716 eV and all losses);
aq_difference_max_abs (the largest |aq - dry| in the same window). Plot the aqueous map, the aq - dry difference on a
diverging scale, and the dry and aqueous PFY.
```
**Done when:** the VDE exceeds 3.5 eV on every snapshot; the CI residual check and core_hole_gate.py pass on all four
structures; one dry calibration is used for all.

**You should see:** vde_liquid_camb3lyp **≈ 7.5 ± 1 eV** (bound well above the LMCT bands); aq_solvent_shift
**−0.024 ± 0.015 eV**;
aq_difference_max_abs **0.065 ± 0.03** of the map maximum: water changes the RIXS by a few per cent. Plot:
`results/p3_solvated_vs_dry.png`.
