# AUQChem 1.6.0: release notes

What changed is in `CHANGELOG.md` (1.6.0). How to maintain the tree is in
`skills/auqchem/references/maintainer_guide.md`. This file records how 1.6 was verified.

## Content
Lessons, no new tools: an explicit QM first solvation shell (17-22 waters) inside the point-charge bath of liquid MD
snapshots, as the test of whether point charges are enough for a transition-metal anion's L-edge RIXS and its
excited-state dynamics. The lessons come from the campaign's independent pre-launch review (1 P0, 3 P1, the guard
found dead) and its first stage (one snapshot: SCF, binding gate, both starting-orbital gates). Tags say what is
validated (gate level, measured cost) and what is pending (the converged active spaces and the two comparisons).

## Verification
- **Science behind the [validated 18 Dec 2026] tags** (a project outside the tree): SCF of one snapshot, 26
  iterations, 8.8 h / 141 core-h; HOMO -7.33 eV with the QM shell vs -6.48 eV with point charges; canonical eg* 0.22 /
  0.18 -> rotated 0.70 / 0.69 (occupied orbitals bit-identical, C^T S C - 1 = 2e-12); both orbital gates PASS after
  the rotation; widened selection windows reproduce the point-charge picks exactly; the pre-registered valence metric
  v2 gives 1.6e-10 on the bare-ion control and 0.10-0.30 on six point-charge twins.
- **Checks:** check_docs, licence_check --public, privacy_grep with the private patterns, compare_results --check-all
  and run_all; GitHub Actions on the PR and on `main`.
