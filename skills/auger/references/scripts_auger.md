# Tools of the auger skill

Every tool has a self-test (`tests/registry.d/auger.txt`). The regressions were run on the N2 KLL run of
[Example D](../../case-studies/references/example_D_n2_kll_auger.md) (OpenMolcas v26.06), comparing against the
project tools each one was generalized from. Run them with a Python that has numpy + h5py (scipy and matplotlib for
the comparison tools), and with `MOLCAS` set.

| Tool | Purpose | Needs | Tag |
|---|---|---|---|
| `auger_mol.py` | spec → inputs → results (KE, widths, hole vectors, Γ_total, lifetime check) | numpy, h5py | [validated 11 Dec 2026] |
| `augeroca_step.sh` | in-run AugerOca step (race-safe; optional table override) | python3 | [validated 11 Dec 2026] |
| `augeroca_rerun.sh` | AugerOca only, on saved densities, with another table | python3 | [validated 11 Dec 2026] |
| `auger_assign.py` | assignment by character, scores, line figure on the measured spectrum | numpy, scipy, matplotlib | [validated 11 Dec 2026] |
| `auger_spectrum.py` | broadened spectrum (reflection approximation), r vs measured | numpy, scipy, matplotlib | [validated 11 Dec 2026] |
| `auger_gates.py` | gates G1, G3, G4 | numpy, h5py | [validated 11 Dec 2026] |
| `oca_table_check.py` | outliers and copies in an AugerOca OCA.dat | numpy | [validated 11 Dec 2026] |

## auger_mol.py
**Usage:**
```bash
auger_mol.py orbitals SPEC OUTDIR [--set key=value]          # -> <name>_orb.input (SCF + LOCALISATION)
bash ../../openmolcas/scripts/run_molcas.sh <name>_orb.input   # in OUTDIR
auger_mol.py prepare SPEC ORBDIR OUTDIR [--set ...]           # -> <name>.PartOrb, orbital_partition.json,
                                                              #    <name>_states.input, states_meta.json
bash ../../openmolcas/scripts/run_molcas.sh <name>_states.input
auger_mol.py collect SPEC STATEDIR [--oca NAME]               # -> results[_NAME].json, lines[_NAME].csv
```
- `--set` takes dotted keys, e.g. `--set pt2.mode=XMS`, `--set basis=ANO-RCC-VTZP`, or
  `--set 'geometry_angstrom=[["N1",0,0,0.5389],["N2",0,0,-0.5389]]'` for displaced geometries.
- **results.json `lines`:** mult, irrep, root, rassi_state, E_pt2, KE_eV (from the PT2 energies), KE_augeroca_eV
  (AugerOca's own; identical to < 1e-6 eV), gamma_au/gamma_meV, dominant_root_weight (max squared MS eigenvector
  component), holes.
- **summary:** IE_1s_eV, gamma_total_eV, core_hole_lifetime_fs, lifetime_check.
- **Labels** (linear molecules): `sg_s` (2σg), `su_s` (2σu), `sg_p` (3σg), `su_p` (3σu), `pu`, `pg`. Other molecules:
  `<irrep><k><g|u>`.
- **Holes** = 2 − n for orbitals whose SA-average occupation in that JobIph is > 1, else −n (particles).
- **Regression:** `prepare` wrote the same state input and partitioned orbital file as the project tool; `collect`
  reproduced all 240 lines (KE, Γ and hole vectors identical).

## augeroca_step.sh, augeroca_rerun.sh
- `augeroca_step.sh` is called by the state input after each RASSI: `>> SHELL bash <scripts>/augeroca_step.sh
  singlet --s $CurrDir`.
  - It runs `$MOLCAS/Tools/AugerOca/auger_main.py -d . --aes --s|--t --spec`, waits for AugerOca's background
    collection, copies `r2TM_*`, `auger_outputs/` and `auger.spectrum.out` to `$CurrDir/auger_<spin>/`, and clears them.
  - `AUQ_AUGEROCA_TABLE=<OCA.dat>` runs a temporary copy with that table.
  - Exit ≠ 0 without Auger densities (RASSI without TDYS).
- `augeroca_rerun.sh --table FILE --name NAME STATEDIR` writes `STATEDIR/oca_NAME/auger_<spin>/`.
- **Self-tests:** mock AugerOca with a delayed background collection, the table override, the missing-density error.
- **Regression:** the N2 run with the shipped vs the McGuire table: identical KEs; Γ_total 2.90 eV vs 94.7 meV.

## auger_assign.py
**Usage:**
```bash
auger_assign.py RESULTS.json REFERENCE.csv OUTDIR --measured SPECTRUM.csv [--tag T] [--xlim LO HI]
```
- **Reference CSV:** state, mult, irreps (`a1`, `b1+b2`, `a2+a1`), holes (JSON), ke_exp, ke_exp_err, ke_exp2, robust,
  yield_exp. Example: [examples/n2_kll_cryan2012_reference.csv](examples/n2_kll_cryan2012_reference.csv).
- **Outputs:** `<tag>_assignment.csv`, `<tag>_scores.json` (median |ΔKE| robust, relative RMS, mean signed errors vs
  both experiments, yield r), `11_<tag>_lines.{png,pdf}` + data CSV.
- **Refuses** without `--measured`, unless `--no-reference "<reason>"` (the figure is then stamped).
- **Refuses** when a hole label of the reference never occurs in the results (since 1.6.2). Without a shared label the
  hole cost carries no information and the assignment becomes an energy ranking: a results file of the project's
  older driver (labels `2su`, `pi_u`, …) put the N2 ³Πg line 3.0 eV off. Rerun `auger_mol.py collect` instead.
- **Regression:** the same state → root assignment as the project tool for all 9 N2 states; robust median 0.2365 eV.
  The relative RMS is 0.312 eV, from absolute energies; the project tool used the paper's rounded Rel. column and got
  0.307 eV.

## auger_spectrum.py
**Usage:**
```bash
auger_spectrum.py R0.json RM.json RP.json OUTDIR --delta 0.02 --omega-cm 2358.57 --mu-amu 7.0015 --instr-fwhm 0.13 \
    --measured SPECTRUM.csv --assignment <tag>_assignment.csv [--triplet-scale F] [--window LO HI]
```
- **Outputs:** `<tag>_spectrum_scores.json` (r unshifted/shifted, counts per eV and per bin), `<tag>_line_widths.csv`
  (slope, FWHM_vib per line), `12_<tag>_spectrum.{png,pdf}` + data.
- `--triplet-scale 0` gives singlets only; `2` turns the 1.5 triplet prefactor into 3.
- **Regression:** r = 0.870/0.928 (per eV) and 0.806/0.869 (per bin), shift −0.121 eV, as the project tool.

## auger_gates.py
`auger_gates.py SPEC STATEDIR --window-lo KE [--json OUT]` → G1, G3, G4 PASS/FAIL with notes. The N2 primary run
passes all three (with `active_expect`).

## oca_table_check.py
`oca_table_check.py OCA.dat [--factor 3]` checks:
- the G(1,2,1,0)/G(2,1,1,0) ratio per element vs its period;
- every entry vs the period median;
- identical values between elements.

Exit 1 on any FAIL. On the table shipped in v26.06: FAIL on N (OM-001), with Ar entries and shared third-row blocks
also flagged (OM-004). The PyPI McGuire table passes N.
