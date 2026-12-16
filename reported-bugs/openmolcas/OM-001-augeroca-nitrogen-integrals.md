# OM-001: Tools/AugerOca `OCA.dat`, nitrogen 2s–2p one-centre integrals 10× too large
- **Program / version:** OpenMolcas v26.06 (git `b65003763`), `Tools/AugerOca/auger_oca/OCA.dat`. Its header reads
  "Atomic integrals Notation from WALTERS and BHALLA ... updated Jul 2023".
- **Found:** 2026-12-11, N2 KLL normal-Auger benchmark against Cryan et al., J. Phys. B 45, 055601 (2012)
  ([case-studies Example F](../../skills/case-studies/references/example_F_n2_kll_auger.md)).
- **Status:** confirmed. Upstream: not reported.
- **Symptom:** N 1s normal-Auger spectra with absurd widths and inverted intensities.
- **Cause:** in the nitrogen block, `1 2 1 0`, `1 3 1 1` and `1 4 1 -1` (< N 1s | 2s 2p >, l = 1 continuum) are
  −0.05791254.
  - The ratio (1,2,1,0)/(2,1,1,0) is 18.5 for N, against 2.01 (C), 1.97 (O), 1.83 (F), 1.93 (Ne) and 1.88 (Ar).
  - Every other N entry is 0.84–0.93 times the O value.
  - A decimal shift (−0.005791254) gives a ratio of 1.85.
  - The McGuire table shipped with PyPI auger-oca 2.0.0 has N (1,2,1,0) = −0.00679, ratio 1.77.
- **Effect (N2, MS-RASPT2/ANO-RCC-VQZP, localized N 1s hole):**
  - total Auger width 2.90 eV (lifetime 0.23 fs), against 94.7 meV with the McGuire table and 66.7 meV with the
    decimal fix;
  - the s–p final states (2σ⁻¹1π⁻¹, 2σ⁻¹3σ⁻¹) dominate;
  - the (1πu)⁻² ¹Σg⁺/¹Δg lines (38 % / 19 % measured) drop to 0.7 % / 0.5 %;
  - the yields anticorrelate with the measured ones (r = −0.46; +0.36 with the McGuire table).
  - Kinetic energies are unaffected (they come from the PT2 energies).
- **Signs:** the shipped N block also has every L = 1 and L = 2 channel (and F its L = 1 channels) flipped in sign relative to C/O/Ne (e.g.
  (2,1,1,0) −0.00313, (2,2,2,0) −0.00642 vs +0.0033/+0.0075). The flip is uniform within each (L, M) channel, so it
  cannot change a rate as AugerOca computes it (|M_LM|² summed over channels). `oca_table_check.py` reports it as INFO.
  The McGuire table has consistent signs.
- **Second anomaly (unverified):** the same table gives C and O the same (1,2,1,0) = 0.0066121555109 to 13 digits,
  while every other C/O entry differs by 1–2 %.
- **Workaround:** run AugerOca with the McGuire table: `skills/auger/scripts/augeroca_rerun.sh --table <OCA.dat>`
  (skills/auger, references/auger_spectra.md §4).
- **Check:** `skills/auger/scripts/oca_table_check.py <OCA.dat>` flags the N block. For a computed spectrum,
  `auger_mol.py collect` prints Γ_total; a second-row K-shell lifetime below ~1 fs is wrong.
