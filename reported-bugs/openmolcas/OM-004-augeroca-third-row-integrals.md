# OM-004: Tools/AugerOca `OCA.dat`, third-row integrals: an Ar outlier and blocks shared between elements
- **Program / version:** OpenMolcas v26.06 `Tools/AugerOca/auger_oca/OCA.dat`, and also the McGuire table of PyPI
  auger-oca 2.0.0. The issue is the same in both.
- **Found:** 2026-12-11 by `skills/auger/scripts/oca_table_check.py` (smoothness along a period). Not used in any run
  yet: no third-row K-shell Auger spectrum has been computed.
- **Status:** **suspected** (no source table checked, no spectrum compared). Upstream: not reported.
- **Observation 1, Ar outlier:**
  - The Ar (1,J,1,M) and (5,J,1,M) entries are 3.2–3.3× the third-row median. For example, G(1,2,1,0) is −0.0091
    for Ar, against −0.0025 to −0.0030 for Mg, Al, P, S and Cl.
  - Ar's G(1,2,1,0)/G(2,1,1,0) = 1.88 matches the second-row elements (1.8–2.0), not the third row (0.61–0.64).
  - Possibly a different source or convention for Ar.
- **Observation 2, shared blocks:** many 3s/3p entries (I or J = 5–8: KLM and KMM channels) are identical to all
  digits across Al, P, S, Cl and Ar (15–26 shared entries per pair, e.g. G(5,5,0,0) = 0.000387). Mg shares 1 entry
  only, and its G(5,5,0,0) is 0. These look like
  placeholder or copied values, not element-specific integrals.
- **Effect if confirmed:**
  - Ar KLL partial widths would be off by up to ~10× in rate.
  - KLM/KMM intensities of third-row elements would carry a placeholder error.
  - KLL lines of S, Cl and P are affected only through observation 2 (the 2s/2p entries vary smoothly).
- **Check (to do):** compare with Walters & Bhalla, At. Data 3, 301 (1971), and with McGuire's tables. For one third-row
  molecule, compare Γ_total with the Krause & Oliver atomic K width, then compare the spectrum with experiment.
- **Workaround until then:** treat third-row K-shell OCA intensities as unvalidated. The kinetic energies are not
  affected.
