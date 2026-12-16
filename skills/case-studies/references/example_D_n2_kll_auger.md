# Example D: N2 KLL normal Auger spectrum against a published measurement (published case, named)

- **Experiment:** Cryan et al., "Molecular frame Auger electron energy spectrum from N2", *J. Phys. B* 45, 055601
  (2012).
  - Unaligned-ensemble spectrum (their Fig. 5) and Table 1: 9 assigned N2²⁺ final states with absolute KE, FWHM and
    yields.
  - Second experiment, compiled in the same table: Sorensen et al., *Chem. Phys. Lett.* 456, 1 (2008).
- **Goal:** a running, scalable code that predicts the KE of Auger lines (and their intensities), checked against a
  simple molecule.
- **Tools:** the [auger](../../auger/SKILL.md) skill. Built and validated in Dec 2026.

## Pipeline and cost (one core)
| Stage | What | Gate | Cost |
|---|---|---|---|
| reference | Table 1 transcribed and cross-checked against the PDF text (135 cells); Fig. 5 extracted from the PDF vector paths (`qc-workflow/scripts/pdf_vector_curve.py`: 129 bins, tick residual 0.002 eV) | every cell found in the PDF text; extraction matches the page render | minutes |
| pass criteria | written before the first dication PT2 energy existed | DECISIONS log times | — |
| orbitals | ANO-RCC-VQZP (DKH2), C2v, RHF + Pipek–Mezey 1s | — | 6 s |
| states | localized N 1s hole (other 1s inactive, SUPSYM), full-valence RAS2 by character; 30 roots × 4 irreps × singlet/triplet; MS-RASPT2 (IPEA 0, imag 0.25, FROZen 0); 2 RASSI TDYS + DYSON; AugerOca | G1 partition, G2 core hole, G3 roots, G4 character, G5 IE | 1189 s |
| widths | R ± 0.02 Å, the same chain | G1–G5 | 2 × ~1190 s |
| sensitivity | VTZP, IPEA 0.25, XMS | G1–G5 | ~1000–1200 s each |
| review | independent read-only auditor (another model) | CLEAN after one fix wave (2 P2, 8 P3) | — |

Total: about 2 core-h on a login node.

## Results
- **Line energies:** all 9 lines lie within −0.23 to +0.30 eV of Cryan's KEs, with no shift.
  - The median |ΔKE| over the 4 lines where both experiments agree within 0.2 eV is 0.24 eV.
  - The relative-pattern RMS over all 9 lines is 0.22 eV (`auger_assign.py`, from absolute energies; 0.20 eV with
    the paper's rounded Rel. column).
  - The calculation agrees with Cryan's revised assignments: the RMS against Sorensen's is 0.77 eV (0.73 eV with the
    Rel. column).
  - The ninth line, Cryan's "(2σu)⁻² ¹Σg⁺", is assigned by exclusion: the third ¹Σg⁺ has only 0.95 holes in 2σu
    (3σg 0.71, 1πu 0.70; assignment cost 3.1). Its error is +0.10 eV, and it is not among the 4 scored lines.
- **1s ionization energy:** 409.57 eV vs 409.98 eV measured (the experimental value as tabulated by Huang & Evangelista,
  *J. Chem. Theory Comput.* 2024, doi:10.1021/acs.jctc.4c00835, Table 1).
- **Spectrum:** reflection-approximation widths, Γ_total as the Lorentzian, 0.13 eV instrument Gaussian, nothing
  fitted. Pearson r vs Fig. 5 is 0.87 unshifted and 0.93 with one shift of −0.12 eV (mean over the robust lines).
  - Computed vibrational FWHM: ¹Πu 1.36 eV vs 1.3 (Cryan) / 1.4 (Víkor et al., *Nucl. Instrum. Methods B* 124, 393 (1997), as compiled in Cryan Table 1); ¹Πg 0.80 vs 0.89 / 0.84; X 0.49 vs 0.73 / 0.5.
- **Intensities** (McGuire table): yield r = 0.36 vs Cryan's fitted yields. (1πu)⁻² ¹Σg⁺/¹Δg come out at 12 %/19 %,
  against 38 %/19 % measured and 10.5 %/8.0 % in Cryan's own calculation. Report only: the measured yields come from a
  model-dependent fit.
- **Sensitivity:**
  - VTZP → VQZP: −0.5 eV on every line (the absolute KE is not basis-converged);
  - IPEA 0.25: ≤ 0.12 eV;
  - XMS: +0.1–0.3 eV;
  - the relative pattern stays within 0.24 eV RMS throughout.

## Decisions that mattered
1. **The localized core hole by partition.** The shipped AugerOca N2 example (both 1s in RAS1) is resonant Auger,
   not a normal-Auger template.
2. **RAS2 virtuals by character.** The energy-lowest a1 virtual of ANO-RCC-VQZP is a diffuse s-type σg; picking it
   would have dropped 3σu.
3. **Score only on lines the two experiments agree on.** Cryan and Sorensen differ by 0.3–1.6 eV on 5 of the 9 lines,
   because their assignments differ.
4. **The integral table.** The table shipped with OpenMolcas v26.06 gave Γ_total = 2.9 eV and inverted yields; a
   10× nitrogen 2s–2p entry was found ([reported-bugs OM-001](../../../reported-bugs/openmolcas/OM-001-augeroca-nitrogen-integrals.md)).
   - The McGuire table of PyPI auger-oca 2.0.0 was chosen as the primary table: an unmodified published set and the
     source the AugerOca paper cites.
   - The choice was made after seeing the unphysical total width and the anticorrelated yields, but before any
     spectrum comparison.
   - The spectrum verdict passes with every table (per eV); per bin, only the defective table fails.
5. **Counts per bin vs per eV.** Fig. 5's bins are uniform in flight time and the paper does not say which one is
   plotted, so both readings were scored.

## Failures and fixes
| Failure | Fix |
|---|---|
| EMIL refused `SHELL rm` in the state input; the run stopped at 0 s | the AugerOca step moved into a script (`augeroca_step.sh`) |
| AugerOca's `--spec` writes the spectrum in a background shell: an empty file was read | wait until `tmp.spectrum.out` is gone |
| the ¹Σg⁺/¹Δg (1πu)⁻² pair lies within 0.012 eV: degeneracy-based assignment tied | the Δ a1 component = the a1 state with the a2 component's hole vector |
| the figure's frame edges were read as two 14 eV histogram bins; longer marker lines were read as ticks | drop frame-length segments; ticks = the most common short length |
| the step script passed its own test without Auger densities (`set -e` suspended in a tested command) | explicit checks |

## Not done (open)
- A complete-basis-set step for the absolute KE.
- Resolved vibrational structure and core-hole nuclear dynamics.
- Angular distributions.
- H2O and CO (both edges).
- The imaginary-shift and non-relativistic sensitivity runs.
