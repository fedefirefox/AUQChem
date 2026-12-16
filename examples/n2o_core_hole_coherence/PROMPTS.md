# N₂O core-hole coherence: prompts

The example has three parts, and each can be run on its own: "replicate part P2 of the N₂O example". P2 and P3 start
from the surfaces of P1. Write `<project-root>` (group or scratch storage) and `<account>@<partition>` for your site.
The reference is Rodríguez-Cuenca et al., PRL 132, 263202 (2024), with its Supplemental Material. Ask the user for the
PDFs if you need them.

**Results for the check.** Each part writes its CSVs to `<project-root>/results/`, with the column names given in the
prompt, and appends its rows to `<project-root>/results/key_numbers.csv` (header `name,value,unit`). Then run
`compare_results.py` (see README).

## P1. Core-excited potential surfaces (about 15 core-h, 1 h of wall time on 16 cores)
```text
Use AUQChem (openmolcas skill, core_hole_states.md; hpc-s3df for the cluster). In <project-root>, compute the S0, Nt 1s->pi*
and Nc 1s->pi* surfaces of N2O over the two bond stretches.
Level: OpenMolcas, ANO-L-VQZP, C2v with z along the axis. Label the atoms N1 (terminal), N2 (central) and O3, and put no
"=" in the Coord title.
Orbitals: inactive O 1s, 4sigma, 5sigma; RAS1 both N 1s (at most one hole, each locked with SUPSYM); RAS2 6sigma,
7sigma, the two sigma* and the 1pi, 2pi, 3pi* pairs (16 electrons in 12 orbitals). At every geometry, start from a
valence CASSCF of S0, then check by Mulliken character that RAS1 holds the two N 1s.
States: the ground state is 1 root in A1, without HEXS, with single-state CASPT2. The core-excited states are in B1 with
HEXS 1/1, a state average over exactly two roots (one per hole site) and XMS-CASPT2. Use IPEA 0.25 and FROZen = O 1s.
Name each root by its hole site from the RASSCF density, never by its order.
1. Check at R_NN = 1.128 A, R_NO = 1.184 A with an imaginary shift of 0.3 Eh.
2. Grid: 19 x 23 points, R_NN from 0.98 to 1.43 A and R_NO from 1.00 to 1.55 A, imaginary shift 0.5 Eh at every point,
   orbitals continued from the neighbouring point. Run it as a Slurm array with auqjob (held submission, cost test
   first) on <account>@<partition>. Gate every point. If any point fails, fix the setting and rerun the whole grid;
   never interpolate.
3. Save pes.npz with rnn, rno (A) and gs, Nt, Nc (Eh).
4. Write results/pes_cuts.csv with the columns r_A, NO_cut_S0, NO_cut_Nt, NO_cut_Nc, NN_cut_S0, NN_cut_Nt and NN_cut_Nc,
   for r_A from 1.05 to 1.42 A in steps of 0.005 A. These are cuts through the S0 minimum of a bicubic spline: NO_*
   varies R(N-O), NN_* varies R(N-N), and each state is given relative to its own energy at the minimum (eV). Plot them.
   Append E_vert_Nt and E_vert_Nc (eV, at the check geometry) and site_gap (eV, Nc - Nt) to results/key_numbers.csv.
```
**Done when:**
- All 437 points pass this example's gates:
  - one clean hole site per state;
  - a minimum core-excited CASPT2 reference weight of at least the typical value minus 0.03;
  - a local-quartic smoothness residual of the vertical energies of at most 5 meV. The stricter 3 meV of
    core_hole_states.md is a target for finer grids.
- `auqjob status` shows gate PASS.

**You should see:**
- Vertical energies of 400.61 and 404.32 eV.
- A gap of 3.71 eV; the published calculation gives 3.63 eV.
- The cuts as in `results/fig_pes_cuts.png`.

## P2. Wavepackets and electronic purity (minutes on one core)
```text
Use AUQChem (mctdh skill). Build the environment with mctdh/scripts/setup_dynamics_env.sh <venv> <python> --with-pyscf
(its self-tests must pass). Run everything below with that venv's python, on pes.npz from P1.
1. Exact grid: core_coherence_grid.py impulsive --pes pes.npz --keys rnn,rno,gs,Nt,Nc
   --masses 14.003074,14.003074,15.994915 --n 128 --dt 0.002 --tmax 10 --nout 100 --out dyn
   This puts the S0 vibrational ground state on both core-excited surfaces with weight 1/2 each. dyn/dynamics.csv
   holds purity (no Auger decay), chi_re, edge_pop and the mean bond lengths r1_A, r2_A, r1_B, r2_B (A = Nt, B = Nc).
   Repeat with --n 192 and with --dt 0.001 to check convergence.
2. MCTDH-type cross-check:
   - fit_sop_model.py --pes pes.npz --keys rnn,rno,gs,Nt,Nc --masses 14.003074,14.003074,15.994915 --order 6
     --window 3.0 --out model.json --poly-npz poly.npz
   - core_coherence_grid.py impulsive --pes poly.npz --masses 14.003074,14.003074,15.994915 --tmax 10 --nout 100
     --out dyn_poly   (the same polynomial on the grid)
   - renormalizer_coherence.py run --model model.json --out mps --dt 0.01 --nbas 50 --bond 20 --tmax 10
     (writes mps/renorm.csv)
   Compare chi12 of mps with dyn_poly, then the purity of mps with dyn.
3. Write results/purity_stretch.csv (t_fs, purity_grid, purity_mps, re_chi12; 0 to 7 fs in steps of 0.1 fs) and
   results/wavepacket_mean_paths.csv (t_fs, Nt_R_NN_A, Nt_R_NO_A, Nc_R_NN_A, Nc_R_NO_A, dR_NO_A = Nc_R_NO_A - Nt_R_NO_A;
   0 to 10 fs). Append purity_3fs, purity_7fs, grid_vs_mps_max_dev (the maximum |purity_grid - purity_mps| over 0-7 fs)
   and dR_NO_8fs (A) to results/key_numbers.csv. Plot the purity, and wavepacket snapshots at 0, 2, 4, 6 and 8 fs with
   the mean paths.
```
**Done when:**
- The setup self-tests pass.
- mps and dyn_poly agree to |Δχ₁₂| ≤ 2×10⁻³.
- n = 192 and dt = 0.001 change the purity by ≤ 10⁻³.
- `edge_pop` in dyn/dynamics.csv stays at or below 10⁻⁴ up to 7 fs (this example's gate). The tool's stricter
  < 10⁻⁶ is a target for larger grids.

**You should see:**
- Purity 0.668 at 3 fs and 0.508 at 7 fs.
- A separation of 0.13 Å between the mean N–O distances of the Nc and Nt wavepackets at 8 fs.
- The curves of `results/fig_purity.png` and the snapshots of `results/fig_wavepackets.png`.

## P3. Time-resolved XPS in the molecular frame, fixed nuclei (about 1–2 core-h)
```text
Use AUQChem (openmolcas core_hole_states.md, "Two-site double core holes and Dyson orbitals"; ukrmolplus
dyson_coulomb_high_energy.md; mctdh trxps_signal.py). Work at the S0 minimum of P1, at the P1 level with an imaginary
shift of 0.5 Eh.
1. Write gateway.txt (the &GATEWAY/&SEWARD block of P1 at the S0 minimum) and core orbitals whose a1 orbitals 2 and 3
   are the two N 1s. Then run openmolcas/scripts/core_xps_inputs.py --gateway gateway.txt --inporb core_start.RasOrb
   --inactive "3 0 0 0" --ras1 "2 0 0 0" --ras2 "4 3 3 0" --ras3 "0 0 0 0" --nactel 16 --holes 2 --sym-gs 1
   --sym-ce 2 --sym-dch 2 --nroots-ce 2 --nroots-dch 3 --supsym "2|1 2|1 3|0|0|0" --frozen "1 0 0 0" --ipea 0.25
   --imag 0.5 --steps gs_xps,ce_xps,dch,dys,mu --out xps
   Run the five inputs in that order. They compute the ground state, the core-excited states (HEXS) and the final ions
   Nt 1s^-1 Nc 1s^-1 pi*^1 (DEXS 1/1, doublets, both spin couplings) in one partition with up to 2 holes. Then the dys
   step forms the Dyson orbitals (one Molden file per core-excited root) and the mu step the signed pump dipoles
   (rassi.h5 SFS_EDIPMOM, read with rassi_h5_table.py). Name each core-excited root by its hole site.
2. dyson_coulomb_dipoles.py run --dyson Nt=<Molden file of the Nt-hole root> --dyson Nc=<Molden file of the Nc-hole root>
   --nfinal 2 --final-names DCH1,DCH2 --eps x --lmax 30 --emin 388 --emax 402 --de 1 --out dipoles_x
   Run dyson_coulomb_dipoles.py test for the gates.
3. trxps_signal.py run config.json --out trxps, with this config (energies relative to the S0 minimum; core-excited
   vertical energies from the P1 grid at the minimum; final-ion energies from step 1):
   {"states": ["Nt", "Nc"], "final_names": ["DCH1", "DCH2"], "finals": [1],
    "ce_energies_eV": [E_Nt, E_Nc], "mu_au": [mu_Nt, mu_Nc], "gamma_ce_eV": [0.152, 0.118],
    "final_energies_eV": [E_DCH1, E_DCH2], "gamma_final_eV": 0.27, "dipoles_perp": "dipoles_x/dipoles.npz",
    "mf_direction": [1, 0, 0], "pump": {"fwhm_fs": 0.7, "intensity_Wcm2": 1e16, "w0": "mid"},
    "probe": {"fwhm_fs": 0.7, "w": "2w0"}, "tau_fs": [-1.0, 8.0001, 0.05], "Epe_eV": [386.0, 400.0001, 0.02]}
   This is molecular frame (mode mf, electron along x, perpendicular to the axis), fixed nuclei, DCH1 only.
4. In trxps/trxps.npz, take the slice of mf_P at the energy (Epe) where mf_Pcoh has the largest standard deviation over
   0 < tau < 4 fs, and normalise it to its maximum. Write results/trxps_mf_slices.csv (tau_fs, fixed). Append
   DCH1_energy (eV), trxps_slice_energy (eV) and trxps_max1_fixed, trxps_max3_fixed and trxps_max5_fixed to
   results/key_numbers.csv: the delays (fs) of the 1st, 3rd and 5th maxima after the pump-probe overlap maximum. Plot
   the map and the slice.
```
**Done when:**
- The final ions pass the core-hole gate with two holes: `core_hole_gate.py --core dch.rasscf.h5 --valence gs_xps.rasscf.h5
  --holes 2 --edge-ev 400`, with the rasscf.h5 files of the dch and gs_xps runs. It exits 0 on PASS.
- Each Dyson orbital sits on the ionised atom.
- µ_Nt·µ_Nc < 0, with the dipoles and the Dyson orbitals taken from one core-excited JobMix.
- `dyson_coulomb_dipoles.py test` passes its gates G1 and G2, and dipoles.json shows the l_max and Coulomb-centre checks.
- `trxps_signal.py selftest` passes.

**You should see:**
- The double-core-hole ion at 812.53 eV; the published value is 812.48 eV.
- The slice at 395.02 eV.
- The fixed-nuclei maxima at 1.60, 3.85 and 6.05 fs (1st, 3rd and 5th after the overlap), as in `results/fig_trxps.png`.
