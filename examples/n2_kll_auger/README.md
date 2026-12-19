# N2 KLL normal Auger spectrum after N 1s ionization, against a published measurement

After N 1s ionization, N2⁺ decays by Auger–Meitner emission to the N2²⁺ final states. This example has the assistant
compute the kinetic energies and widths of these lines from first principles: MS-RASPT2 with a localized core hole,
and one-centre (OCA) partial widths. It then computes the broadened spectrum, with nothing fitted, and compares both
with published measurements (Cryan et al. 2012).

![The computed N2 KLL spectrum, with the published line positions](results/fig_n2_kll_spectrum.png)

| Part | What it computes | Cost | Compare with |
|---|---|---|---|
| P1 | the line energies at the equilibrium geometry: localized N 1s hole, 30 roots × 4 irreps × singlet and triplet dications, MS-RASPT2, RASSI with Dyson orbitals, AugerOca widths; the 9 measured lines assigned by character | ~25 min, 1 core | `results/fig_n2_kll_lines.png` |
| P2 | the spectrum: the same chain at R ± 0.02 Å, reflection-approximation vibrational widths, Γ_total as the Lorentzian, a 0.13 eV instrument Gaussian; the comparison with the measured spectrum you supply | ~45 min, 1 core | `results/fig_n2_kll_spectrum.png` |

**What it shows:**
- All 9 measured lines are reproduced within −0.23 to +0.30 eV of Cryan's kinetic energies, with no shift. The median
  error is 0.24 eV on the 4 lines on which two experiments agree.
- The computed relative pattern supports Cryan's revised assignment: an RMS of 0.22 eV against it, and 0.77 eV
  against the older assignment of Sorensen et al.
- The spectrum correlates with the measured one (Cryan, Fig. 5) at r = 0.87 unshifted, and 0.93 with one labelled
  shift of −0.12 eV.
- The total core-hole width is 94.7 meV, a lifetime of 7.0 fs.

The prompts are in `PROMPTS.md`. Each part writes its runs to `<project-root>/runs/Pn/`. Then
`make_results.py <project-root> --parts Pn` (in this folder) writes the CSVs, key numbers and plots. To check a run:
```
python3 <plugin-root>/examples/compare_results.py <plugin-root>/examples/n2_kll_auger <project-root> [--parts P1]
```
A rerun with the same settings lands within 0.05 eV on every line, and its spectrum matches the shipped one with
r ≥ 0.99.

**Measured data are not shipped.** The figures mark the published line positions as cited reference ticks. For the
spectrum comparison, supply Cryan's Fig. 5 yourself (`<measured-data>`, a CSV of KE and counts): extract it from the
paper's vector PDF with `qc-workflow/scripts/pdf_vector_curve.py`. The assistant asks you for the paper. Without it,
the tools run with `--no-reference "<reason>"` and stamp their own figures.

**References:**
- Cryan et al., *J. Phys. B* **45**, 055601 (2012) (the measurement: Table 1 and the unaligned spectrum, Fig. 5).
- Sorensen et al., *Chem. Phys. Lett.* **456**, 1 (2008) (the earlier line positions and assignment).
- Tenorio et al., *J. Chem. Theory Comput.* **18**, 4387 (2022) (AugerOca, the one-centre widths).
- The 1s ionization energy, 409.98 eV, as tabulated by Huang and Evangelista,
  *J. Chem. Theory Comput.* (2024), doi:10.1021/acs.jctc.4c00835 (gate G5).

**Codes and skills:**
- Codes: OpenMolcas v26.06 (RASSCF, MS-RASPT2, RASSI with TDYS and DYSON); AugerOca (`Tools/AugerOca`), with the
  McGuire integral table of PyPI `auger-oca` 2.0.0, because the table shipped with OpenMolcas v26.06 has wrong
  nitrogen entries (`reported-bugs/openmolcas/OM-001`).
- AUQChem skills: auger (`auger_mol.py`, `auger_assign.py`, `auger_spectrum.py`, `auger_gates.py`), openmolcas
  (`run_molcas.sh`, `core_hole_gate.py`); the full case in case-studies Example D.
