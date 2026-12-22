# OM-005: `EXPCSF` reads `LEX` entries that `INIT_LEX` never sets and drops determinants from printed CSF expansions
- **Program / version:** the XCHEM fork of OpenMolcas (gitlab.com/xchem/OpenMolcas, branch `xchemqc`, commit
  `faf92af3`, on OpenMolcas of Sep 2018); `src/molcas_ci_util/expcsf.f` with `INIT_LEX` in the same file. OpenMolcas
  v26.06 (`b65003763`) has the same code in `expcsf.F90` and `init_lex.F90`.
- **Found:** 2026-12-21, the first XCHEM water run (neutral CAS(8,6)/cc-pVDZ source state, xchem skill).
- **Status:** confirmed in the fork; v26.06: same code, not reproduced. Upstream: not reported.
- **Symptom:** XCHEM's `&rdm` stops in CSF2Det with "Transformation from CSF 29 is not unitary 0.667". In the fork's
  OpenMolcas the printed CSF expansion (`PRSD`) is wrong, with no error. In v26.06 the same loop also writes the
  GronOR VecDet files (`EXPCSF(..., LuVecDet)`), so those may lose determinants too (not checked).
- **Cause:** `EXPCSF` assigns alpha or beta to each singly occupied orbital by comparing its SOMO index with
  `LEX(ILEX)` and advances `ILEX` at every alpha. `INIT_LEX(NSOMO, NALPHA, LEX)` in the fork (`INIT_LEX(K, LEX)` in
  v26.06) writes only `LEX(1:NALPHA)`, and `LEX` is an output-only argument in v26.06. Once the last alpha is placed, `ILEX = NALPHA + 1`, and the later SOMOs
  are compared with an entry nobody set. When that undefined value equals a later SOMO index, a beta becomes an alpha
  and one determinant of the expansion is lost. In the water run the singlet CSF `2uu2dd` printed 5 of its 6
  determinants (`|2aa2bb|` missing); XCHEM builds its GUGA tables from that printout, so the CSF-to-determinant
  transformation lost norm (0.667).
- **Effect:** the read is undefined, so whether a determinant is lost depends on what the memory holds; another build
  or compiler may pass the same input. Only CSFs with at least one beta after the last alpha are exposed. In XCHEM
  the loss is loud, not silent: CSF2Det checks unitarity and `&rdm` stops. Both H₂ tutorial gates passed with the
  unpatched fork (xchem 1.7.0), and `hydrogen_tiny` also passes with the patch (`hydrogen_small` was not rerun on it).
  So a passing install gate does not show the build is free of the bug.
- **Workaround / patch:** [patches/openmolcas/xchemqc_expcsf_lex_init.patch](../../patches/openmolcas/README.md)
  (LGPL-2.1): set `LEX(NALPHA+1:NLEV) = 0` after `INIT_LEX` (no SOMO index is 0). Applied as an overlay that relinks
  the 7 fork executables containing `EXPCSF`. Not written for v26.06.
- **Check:** with the patch:
  - CSF 29 prints 6 determinants (norm 1);
  - the fork's `test/standard/000` and `003` pass with `MOLCAS_TEST=CHECK`;
  - the `hydrogen_tiny` gate passes 4/4;
  - the water CAS(8,6)/cc-pVDZ inputs that stopped before now run from `&rdm` through `&dta` and `&plot` (xchem skill
    `install_and_test.md` §5).
  No install check detects a missing patch: the H₂ gates passed without it, and only XCHEM's loud stop shows it.
