# Normal Auger spectra of molecules with OpenMolcas + AugerOca: method, gates, numbers

Validated on one published case (N2 KLL vs Cryan et al. 2012, [Example D](../../case-studies/references/example_D_n2_kll_auger.md)).
Tags as in the README.

## 1. What is computed
- **Kinetic energy** of line i: KE_i = E(N−1, core hole) − E(N−2, final i), both at the (X)MS-RASPT2 level, vertical at
  the given geometry.
  - The core hole is a relaxed, state-specific RASSCF state localized on one atom (§2).
  - The final states are dication (N2²⁺-type) singlets and triplets per irrep, from SA-RASSCF + MS-RASPT2.
- **Partial width** Γ_i in the one-centre approximation (OCA): AugerOca (Tenorio et al., JCTC 18, 4387 (2022))
  contracts the RASSI two-electron Auger densities (`TDYS`) with tabulated atomic integrals < 1s | I J > of the
  decaying atom.
  - It first projects the MOs onto that atom's minimal basis.
  - Output per final state: KE and Γ = 2 × prefactor × 2π Σ|M|², with prefactor 1 for singlets and 1.5 for triplets
    as coded. Γ is in a.u.
  - Σ_i Γ_i = the total Auger width, hence the core-hole lifetime τ = ħ/Γ.
- **Table coverage:** AugerOca tabulates 1s holes of C, N, O, F, Ne, Mg, Al, P, S, Cl and Ar, with final holes in
  2s, 2p, 3s, 3p. L-shell holes are not covered (§7).
- **Spectrum:** Σ_i Γ_i × line shape (§5). Line positions and intensities are the two results; they fail independently
  (golden rule 1).

## 2. The localized core hole and the spec
- **Partition (one per molecule, the same in every run):**
  - SCF, then Pipek–Mezey localisation of the 1s orbitals (`LOCALISATION`, `NORBitals`);
  - the 1s with Mulliken weight ≥ 0.95 on the decaying atom → RAS1 (max 1 hole); the other 1s → inactive;
  - RAS2 = full valence;
  - SUPSYM puts each 1s in its own group (indices of the partitioned file actually read: openmolcas golden rule 6).
- **Why:** with both 1s in RAS1, the hole spreads over the sites in the CI, and its relaxation is that of a
  delocalized hole. The localized relaxed hole gave the N 1s IE within 0.41 eV (409.57 vs 409.98 eV).
  [validated 11 Dec 2026]
- **Equivalent atoms** carry separate labels (`N1`, `N2`) in the geometry, so C2v (generators `xy y`, z = axis)
  keeps them apart. The final states keep the full point-group character; `inversion_map` gives the g/u labels.
- **Spec keys:**

| Key | Meaning | N2 value |
|---|---|---|
| `geometry_angstrom` | [[label, x, y, z], ...] | N1/N2 at ±0.54885 Å (r_e 1.0977 Å) |
| `symmetry`, `irreps` | generators and irrep order (OpenMolcas `IRREP_LABELS`) | `xy y`, a1 b1 a2 b2 |
| `basis` | OpenMolcas label (ANO-RCC → DKH2) | ANO-RCC-VQZP |
| `core_atom`, `core_label`, `core_irrep` | decaying atom, TDYS centre label, irrep of its 1s | N1, "N1 1s", 1 |
| `n_core_per_irrep` | 1s orbitals to localize | 2 0 0 0 |
| `ras2_per_irrep` | full valence per irrep | 4 2 0 2 |
| `ras2_virtual_select` | per irrep, one selector per RAS2 virtual: {parity: ±1, l} | a1 {−1, 1} (3σu); b1, b2 {+1, 1} (1πg) |
| `dication_spins`, `roots_per_irrep` | final-state manifolds | [1, 3], 30 |
| `pt2` | mode MS/XMS, IPEA, imaginary shift | MS, 0.0, 0.25 |
| `linear`, `inversion_map`, `active_expect` | labelling and gate G4 | true, auto, see the example |
| `tau_min_fs` | lifetime sanity limit | 1.0 |

## 3. Run chain and cost (N2, ANO-RCC-VQZP, 30 roots × 4 irreps × 2 spins, one core) [validated 11 Dec 2026]
1. `auger_mol.py orbitals` + `run_molcas.sh`: 6 s.
2. `auger_mol.py prepare`: the partitioned orbital file and the state input. The state input contains:
   - 10 RASSCF (GS 3 s, core hole 39 s, ~30 s per singlet and ~60 s per triplet dication manifold);
   - 10 PT2 (GS and core seconds, ~50 s per 30-root MS-RASPT2);
   - 2 RASSI with EJOB, TDYS, DYSON (~160 s each);
   - AugerOca (~20 s per spin).
   The whole input lands in 1189 s.
3. `auger_mol.py collect`: seconds.
4. **Two displaced geometries for the widths** (R ± 0.02 Å): two more full runs, ~1190 s each.
5. **Environment:** a Python with numpy + h5py (AugerOca) and pyparsing (pymolcas) first on `PATH`; `MOLCAS` set.
   Do not use `MOLCAS_ENV` to point at a conda env: its `lib/` on `LD_LIBRARY_PATH` can shadow the build's
   MKL/gfortran libraries.

## 4. The integral table (OCA.dat): check it, and the workaround [validated 11 Dec 2026]
- **The problem:** the table shipped in OpenMolcas v26.06 (`Tools/AugerOca/auger_oca/OCA.dat`, Walters–Bhalla set)
  has the nitrogen 2s–2p entries 10× too large ([reported-bugs OM-001](../../../reported-bugs/openmolcas/OM-001-augeroca-nitrogen-integrals.md)).
- **N2 with the shipped table:**
  - Γ_total = 2.90 eV (τ = 0.23 fs);
  - the s–p channels dominate;
  - the (1πu)⁻² ¹Σg⁺/¹Δg lines drop to 0.7 %/0.5 % (measured 38 %/19 %);
  - the yields anticorrelate with the measured ones (r = −0.46).
- **With the McGuire table of PyPI auger-oca 2.0.0:** Γ_total = 94.7 meV (τ = 7.0 fs), yield r = +0.36.
- **The KEs are identical with every table.**
- **Check any table:** `oca_table_check.py OCA.dat`. It compares each element with its period, and flags copied
  values.
  - Shipped table: FAIL on N.
  - Both tables: argon entries 3.2× the third-row median, and 3s/3p blocks shared by Al–Ar
    ([OM-004](../../../reported-bugs/openmolcas/OM-004-augeroca-third-row-integrals.md), suspected).
- **Workaround:** get the PyPI table, then point AugerOca at it.
  - `python3 -m pip download auger-oca==2.0.0 --no-deps -d <dir>`; the table is `auger_oca/OCA.dat` inside the wheel.
  - In the run: `AUQ_AUGEROCA_TABLE=<that file>`.
  - Afterwards: `augeroca_rerun.sh --table <file> --name mcguire <statedir>` + `auger_mol.py collect --oca mcguire`.
  - The OpenMolcas install is never modified (a temporary copy is used).
- **Cross-check:** a decimal-corrected Walters–Bhalla table gave Γ_total 66.7 meV and the same B3 verdict.

## 5. Gates, benchmarks and the spectrum model
| Gate | Criterion | Tool | N2 (Example D) |
|---|---|---|---|
| G1 partition | RAS1 weight ≥ 0.95 on the core atom; RAS2 virtuals of the requested parity and l | `auger_gates.py` | PASS (1.0015) |
| G2 core hole | one hole in RAS1, RAS1 energy, gap, overlap with the localized 1s | openmolcas `core_hole_gate.py --ref-orb <orb>.local.h5 --ref-mo 1,2` | PASS (−16.56 Eh, 410.06 eV, 1.00) |
| G3 root coverage | every manifold reaches below the lowest measured KE | `auger_gates.py --window-lo` | PASS (334–339 eV) |
| G4 character | active orbitals keep parity and labels after every SA-RASSCF | `auger_gates.py` | PASS |
| G5 1s IE | within ~0.5 eV of the measured XPS value | `collect` IE_1s_eV | 409.57 vs 409.98 eV (exp. as tabulated in Huang & Evangelista, JCTC 2024, doi:10.1021/acs.jctc.4c00835) |
| KE (robust lines) | median \|ΔKE\| over the lines where two experiments agree | `auger_assign.py` | 0.24 eV (no shift) |
| pattern | RMS of KE relative to a reference line | `auger_assign.py` | 0.31 eV (robust), 0.22 eV (all 9; relative energies from absolute values) |
| spectrum | Pearson r vs the measured curve, no fitted width; one labelled shift at most | `auger_spectrum.py` | 0.87 unshifted, 0.93 with −0.12 eV |
| yields | OCA vs measured (fit-model dependent) | `auger_assign.py` | r = 0.36 (report only) |

- **Line shape:** pseudo-Voigt with
  - a Lorentzian FWHM equal to Γ_total;
  - a Gaussian FWHM √(FWHM_vib² + FWHM_instr²);
  - FWHM_vib = 2.3548 σ_R |dKE/dR| (reflection approximation, harmonic v = 0; σ_R = 0.03195 Å for ¹⁴N2 from
    ωe 2358.57 cm⁻¹), with a centre shift ½ KE″σ_R².
  - dKE/dR and KE″ come from central differences over R ± δ.
- **Tracking:** lines are followed to the displaced geometries by hole vector + ΔKE, never by root number.
- **Assignment** (`auger_assign.py`): spin + irrep + hole vector. Multi-component states (Π: b1+b2; Δ: a2+a1) are
  matched to their anchor by identical hole vector and energy before the remaining a1 states are assigned. For N2 the
  ¹Σg⁺(1πu⁻²) and ¹Δg lie within 0.012 eV.
- **Reference rule:** both comparison tools refuse to plot without the measured spectrum, or stamp
  `NO MEASURED REFERENCE (<reason>)`.
- **Extracting the measured curve:** vector PDF figures → `qc-workflow/scripts/pdf_vector_curve.py`; raster
  figures → `digitize_curve.py`.

## 6. Sensitivity and accuracy (N2) [validated 11 Dec 2026]
| Variant | N 1s IE | median \|ΔKE\| (robust) | relative RMS | mean signed ΔKE (9 lines) |
|---|---|---|---|---|
| VQZP, MS, IPEA 0 | 409.57 | 0.24 | 0.31 | +0.16 |
| VTZP | 409.98 | 0.69 | 0.35 | +0.68 |
| VQZP, IPEA 0.25 | 409.61 | 0.22 | 0.32 | +0.10 |
| VQZP, XMS | 409.57 | 0.37 | 0.23 | +0.34 |

- **Basis:** the largest effect. VTZP → VQZP moves every KE by about −0.5 eV, so the absolute KE is not converged at
  the 0.1 eV level.
- **Relative pattern:** stable to ≤ 0.24 eV.
- **A correct IE is not a correct KE:** VTZP reproduces the 1s IE exactly while its KEs are 0.7 eV high. Gate G5
  checks the core-hole side only.
- **Reference weights:** every root assigned to a measured line had a PT2 reference weight ≥ 0.952; the minimum per
  manifold was 0.86–0.89, in high roots below the window.
- **Triplet prefactor:** 1.5 vs 3 changed the spectrum r by ≤ 0.02. The singlet-only spectrum gave r 0.85/0.91.

## 7. Limitations, and other codes for what is not covered
- **Approximations:**
  - vertical energies with the reflection approximation;
  - no nuclear motion in the core-hole state (lifetime-vibrational interference), no resolved vibrational structure;
  - one-centre intensities, spin-free;
  - full-valence active space (satellites outside it are missing);
  - no angular distributions (compare with orientation-averaged spectra).
- **L-shell (2p) holes, Coster–Kronig, spin–orbit:** need 2p one-centre integrals (Walters & Bhalla, PRA 4, 2164
  (1971); Chelkowska & Larkins, ADNDT 49, 121 (1991)) and a spin–orbit rotation of the spin-free `r2TM_*` Auger
  densities with the RASSI SO eigenvectors. [pending]
- **Widths from first principles beyond OCA:**
  - complex-variable / Feshbach–Fano EOM-CCSD (Q-Chem, commercial);
  - Fano-ADC with Stieltjes imaging (no public release found).
- **Interatomic Coulombic decay:** non-local by construction, so the one-centre approximation cannot describe it.
- **Atomic rates and cascades:** FAC (GPL-3.0, open), JAC (MIT, open).
- **X-ray-laser cascades and damage:** XATOM/XMOLECULE/XMDYN (XRAYPAC, CFEL-DESY): Linux binaries under a free
  non-commercial licence on request, no source.
- **Resonant Auger:** AugerOca `--raes` (core-excited initial states). Not validated here.
