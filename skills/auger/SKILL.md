---
name: auger
description: Normal (non-resonant) Auger-Meitner electron spectra of molecules after 1s (K-shell) ionization with OpenMolcas + AugerOca - kinetic energies of Auger lines (KLL, KVV), one-centre (OCA) partial widths and intensities, core-hole lifetimes, line assignment by character, broadened spectra with reflection-approximation vibrational widths, and benchmarks against measured Auger electron spectra. Covers the localized core-hole partition (other 1s inactive, the decaying 1s alone in RAS1, SUPSYM), RAS2 virtuals chosen by parity and l, singlet and triplet dication manifolds with (X)MS-RASPT2 (FROZen 0), RASSI TDYS + DYSON, AugerOca and its integral tables (the OCA.dat shipped in OpenMolcas v26.06 is wrong for nitrogen - use the PyPI McGuire table; check any table with oca_table_check.py), the gates (core hole, 1s ionization energy, root coverage, active-space character) and the measured-reference figure rule. Bundled, self-tested tools - auger_mol.py (orbitals, prepare, collect), augeroca_step.sh, augeroca_rerun.sh, auger_assign.py, auger_spectrum.py, auger_gates.py, oca_table_check.py. Validated on one published case (N2 KLL vs Cryan et al. 2012, case-studies Example D). Use it to predict Auger electron kinetic energies or spectra, estimate core-hole lifetimes, assign Auger lines, or check AugerOca results. Not for L-shell or spin-orbit Auger, interatomic Coulombic decay, angular distributions or X-ray-laser damage cascades (other codes in the references).
---
# Auger–Meitner electron spectra of molecules (normal Auger after 1s ionization)

Built from one project and validated on one published case (Dec 2026): N2 KLL against Cryan et al., *J. Phys. B* 45,
055601 (2012) → [case-studies Example D](../case-studies/references/example_D_n2_kll_auger.md); worked example with prompts and
checks: [examples/n2_kll_auger](../../examples/n2_kll_auger/README.md). Method detail:
[references/auger_spectra.md](references/auger_spectra.md); tools: [references/scripts_auger.md](references/scripts_auger.md).

**Status tags:** [validated <date, case>], [literature], [general guidance], [pending].

## When to use / when not
- **Use:**
  - kinetic energies and intensities of normal Auger lines after a 1s hole (C, N, O, F, Ne, Mg, Al, P, S, Cl, Ar:
    the elements AugerOca tabulates);
  - core-hole lifetimes Γ = Σ partial widths;
  - assigning measured Auger lines to dication states;
  - Auger spectra as the decay channel of a core hole in a dynamics project.
- **Not here:**
  - core-hole states, RASSI and convergence remedies: [openmolcas](../openmolcas/SKILL.md);
  - X-ray absorption, RIXS, PFY: [xray-spectroscopy](../xray-spectroscopy/SKILL.md);
  - core-hole decay as a width in wavepacket dynamics: [mctdh](../mctdh/SKILL.md);
  - photoelectrons and continuum dipoles: [ukrmolplus](../ukrmolplus/SKILL.md).
  - **Not covered yet** (references §7): L-shell/Coster–Kronig and spin–orbit Auger, interatomic Coulombic decay,
    Auger angular distributions, multi-step cascades and X-ray-laser damage.
  - **Resonant Auger:** AugerOca can do it (`--raes`); it is not validated here.

## Golden rules
1. **KE comes from the electronic structure; OCA gives only the intensities.**
   - KE_i = E(core hole) − E(final i) at the (X)MS-RASPT2 level.
   - A wrong integral table leaves every KE right and every intensity wrong.
   - Judge energies and intensities separately. [validated 11 Dec 2026, Example D]
2. **Localize the core hole by the partition, not by the CI.**
   - Pipek–Mezey-localize the 1s orbitals; the other atom's 1s is inactive; the decaying 1s is the only RAS1 orbital
     (max 1 hole); SUPSYM locks each one.
   - Use the same partition in every run so RASSI can combine them.
   - This gave the relaxed localized hole: N 1s IE 409.57 vs 409.98 eV measured; gate overlap 1.00.
   - The AugerOca N2 example puts both 1s in RAS1, but it is a resonant-Auger case. [validated 11 Dec 2026]
3. **Choose RAS2 virtuals by computed parity and l, never by energy** (`ras2_virtual_select`).
   - With ANO-RCC-VQZP the lowest a1 virtual of N2 is a diffuse s-type σg; 3σu is the next one.
   - Check the active orbitals again after every SA-RASSCF (G4). [validated 11 Dec 2026]
4. **Check the integral table before trusting a width** (`oca_table_check.py`; [reported-bugs](../../reported-bugs/openmolcas/README.md)).
   - The OCA.dat shipped in OpenMolcas v26.06 has the nitrogen 2s–2p entries 10× too large.
     - N2: Γ_total 2.90 eV (lifetime 0.23 fs), (1πu)⁻² lines at 0.7 % instead of 38 %, measured yields anticorrelated
       (r = −0.46).
   - The McGuire table of PyPI auger-oca 2.0.0 gives 94.7 meV (7.0 fs) and r = +0.36.
   - Third-row tables (Ar outlier, shared 3s/3p blocks) are suspect: OM-004.
   - A second-row K-shell lifetime below ~1 fs is wrong (`collect` flags it). [validated 11 Dec 2026]
5. **Assign by character.** A final state = spin + irrep + hole vector (holes per labelled valence orbital, mixed with the
   squared MS eigenvectors). The N2²⁺ ¹Σg⁺ and ¹Δg (1πu)⁻² lie within 0.012 eV: degeneracy alone mislabels them; the Δ
   a1 component is the state with the a2 component's hole vector (`auger_assign.py`). [validated 11 Dec 2026]
6. **Compare against the measured spectrum, not just a line table.**
   - Fitted line positions from different experiments disagree by up to 1.6 eV (assignment dependent).
   - Score on the lines both experiments agree on, and on the measured curve with no fitted widths.
   - At most one labelled global shift, with the unshifted curve shown. The tools refuse without a measured reference
     (`--no-reference "<reason>"` stamps the figure). [validated 11 Dec 2026; qc-workflow rule 2]
7. **Converge the basis before quoting an absolute KE.**
   - VTZP → VQZP moved every N2 line by −0.5 eV, while the relative pattern changed by ≤ 0.24 eV RMS.
   - IPEA 0.25 vs 0: ≤ 0.12 eV. XMS vs MS: +0.1–0.3 eV. [validated 11 Dec 2026]

## Standard procedure (gates in bold)
1. **Spec** (JSON; example [references/examples/n2_kll.json](references/examples/n2_kll.json)):
   - geometry with separate labels for equivalent atoms (`N1`, `N2`), C2v or lower, ANO-RCC (DKH2 automatic);
   - n_core per irrep, RAS2 per irrep (full valence), virtual selectors, roots per irrep, spins [1, 3], PT2 settings.
2. **Orbitals:** `auger_mol.py orbitals` → run it with openmolcas `run_molcas.sh` (seconds).
3. **Prepare:** `auger_mol.py prepare`. **Gate G1:** RAS1 weight ≥ 0.95 on the core atom; the virtuals have the
   requested character (`orbital_partition.json`).
4. **State run:** neutral GS, core hole (HEXS), dication manifolds, MS-RASPT2, 2 RASSI, AugerOca. N2 / VQZP / 30 roots
   took 20 min on one core.
   - **Gate G2:** `core_hole_gate.py --ref-orb <orb>.local.h5 --ref-mo 1,2`.
   - **Gate G5:** vertical 1s IE within ~0.5 eV of the measured XPS value.
5. **Collect:** `auger_mol.py collect` (`--oca NAME` after `augeroca_rerun.sh`).
   - Check Γ_total and the lifetime flag.
   - **Gates G3/G4:** `auger_gates.py --window-lo <lowest measured KE>`.
6. **Compare:** `auger_assign.py` (line table + figure on the measured spectrum).
   - Then two displaced geometries R ± δ (same spec, `--set geometry_angstrom=...`) → `auger_spectrum.py`.
   - Fix the pass criteria before the results (qc-workflow rules 2 and 11).
7. **Sensitivity:** basis (VTZP vs VQZP), IPEA, MS vs XMS; report the absolute KE together with its basis shift.
8. **Before "done":** [hostility-review](../hostility-review/SKILL.md) (light), with the gate table and review outcome.

## Pitfalls
- **AugerOca `--spec` race:** it collects `auger.spectrum.out` in a background shell it does not wait for. Read it only
  after `tmp.spectrum.out` is gone; `augeroca_step.sh` does this. [validated 11 Dec 2026]
- **EMIL refuses `SHELL rm`** inside an OpenMolcas input: put shell steps in a script. [validated 11 Dec 2026]
- **`set -e` is suspended inside a tested command** (`( … ) && …`): a shell step's checks must be explicit. The step
  script once passed with no Auger densities in its selftest. [validated 11 Dec 2026]
- **Only the last RASSCF of an input survives** in `$Project.rasscf.h5`: the driver copies each one
  (`<name>_<tag>.rasscf.h5`). [openmolcas]
- **Two RASSIs in one WorkDir:** clear `r2TM_*` between the singlet and the triplet runs, or AugerOca mixes them (the
  step script does).
- **Triplet prefactor:** AugerOca uses 1.5 (`--t`); a comment in its code mentions 3. For N2 the choice changes the
  spectrum r by ≤ 0.02 (triplets carry 7.5 of 94.7 meV). Report it as an open uncertainty.
- **Measured spectra from time-of-flight spectrometers** often have bins uniform in flight time (0.045 → 0.23 eV over
  14 eV in Example D). Say whether counts are per bin or per eV; score both if the paper does not say.

## Scripts [tested 11 Dec 2026: self-tests; regression on the N2 KLL run]
Details: [references/scripts_auger.md](references/scripts_auger.md).
- [scripts/auger_mol.py](scripts/auger_mol.py) `orbitals | prepare | collect | selftest`: spec → OpenMolcas inputs →
  results (KE, widths, hole vectors, Γ_total, lifetime check).
- [scripts/augeroca_step.sh](scripts/augeroca_step.sh): the in-run AugerOca step; `AUQ_AUGEROCA_TABLE` swaps the
  integral table in a temporary copy.
- [scripts/augeroca_rerun.sh](scripts/augeroca_rerun.sh) `--table FILE --name NAME STATEDIR`: AugerOca only, on the
  saved densities.
- [scripts/auger_assign.py](scripts/auger_assign.py): assignment by character, scores, line figure on the measured
  spectrum.
- [scripts/auger_spectrum.py](scripts/auger_spectrum.py): broadened spectrum (reflection approximation, lifetime,
  instrument), r vs measured, one optional shift.
- [scripts/auger_gates.py](scripts/auger_gates.py): G1 (partition), G3 (root coverage), G4 (active-space character).
- [scripts/oca_table_check.py](scripts/oca_table_check.py): outliers and copied values in an OCA.dat.
- Upstream, not shipped: AugerOca itself (`$MOLCAS/Tools/AugerOca/auger_main.py`; PyPI `auger-oca`).
- Elsewhere: `openmolcas/scripts/run_molcas.sh` and `core_hole_gate.py`; `qc-workflow/scripts/pdf_vector_curve.py`
  (measured curves from vector PDF figures).

## References in this skill
- [references/auger_spectra.md](references/auger_spectra.md):
  - theory (KE, OCA, what AugerOca computes);
  - the partition and spec keys, the run chain with costs;
  - the gates and benchmarks with the N2 numbers;
  - the integral-table problem and its workaround;
  - sensitivity, limitations, and other codes for what this skill does not cover.
- [references/scripts_auger.md](references/scripts_auger.md): every tool (usage, inputs/outputs, self-test,
  regression).
- [references/examples/](references/examples/n2_kll.json): the N2 spec and the published N2 reference line table
  (`n2_kll_cryan2012_reference.csv`).

## Related skills
- [openmolcas](../openmolcas/SKILL.md): core-hole states (HEXS, SUPSYM, core_hole_gate.py), RASSI, PT2 settings and
  remedies.
- [xray-spectroscopy](../xray-spectroscopy/SKILL.md): absorption-side spectra; figure and comparison conventions.
- [mctdh](../mctdh/SKILL.md): core-hole lifetimes as −iΓ/2 in wavepacket models; resonant Auger with nuclear motion.
- [qc-workflow](../qc-workflow/SKILL.md): pass criteria before results, the measured-reference rule, reporting.
- [case-studies](../case-studies/SKILL.md): Example D (N2 KLL vs Cryan 2012).
- [hostility-review](../hostility-review/SKILL.md): the check before "done".
