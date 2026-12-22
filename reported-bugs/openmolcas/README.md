# OpenMolcas: bugs found (incl. Tools/AugerOca and the RHODYN module)

Base: OpenMolcas v26.06, git `b65003763` (the shared AUQChem build), unless stated otherwise (OM-005: the XCHEM fork,
branch `xchemqc`).

| ID | Component | Title | Status | Upstream | Fix / workaround |
|---|---|---|---|---|---|
| [OM-001](OM-001-augeroca-nitrogen-integrals.md) | Tools/AugerOca `OCA.dat` | nitrogen 2s–2p one-centre integrals 10× too large | confirmed (2026-12-11) | not reported | McGuire table of PyPI auger-oca 2.0.0; [skills/auger](../../skills/auger/SKILL.md) |
| [OM-002](OM-002-crpr-ignored-with-inactive.md) | RASSCF `CRPR` (MKPROJ) | core projector does nothing when NFRO + NISH > 0 | confirmed (2026-11-15) | not reported | [patches/openmolcas/crpr_mkproj_nish.patch](../../patches/openmolcas/README.md) |
| [OM-004](OM-004-augeroca-third-row-integrals.md) | Tools/AugerOca `OCA.dat` (shipped and PyPI 2.0.0) | third row: Ar 2s–2p entries 3.2× the period median; 3s/3p blocks identical across Al–Ar | **suspected** (table check, no run) | not reported | treat third-row OCA intensities as unvalidated |
| [OM-003](OM-003-rhodyn-decay-rate.md) | RHODYN `prepare_decay`/`equation` | phenomenological Auger decay looks 2π too slow and one-sided | **suspected** (code reading, untested) | not reported | none yet; test on a two-level model first |
| [OM-005](OM-005-expcsf-unset-lex.md) | `EXPCSF` / `INIT_LEX` (molcas_ci_util), XCHEM fork | unset `LEX` entries drop determinants from printed CSF expansions; XCHEM `&rdm` stops ("CSF … is not unitary") | confirmed in the fork (2026-12-21); v26.06 same code, not reproduced | not reported | [patches/openmolcas/xchemqc_expcsf_lex_init.patch](../../patches/openmolcas/README.md); [skills/xchem](../../skills/xchem/SKILL.md) |
