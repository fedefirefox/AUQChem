# XCHEM: bugs found

- **Base:** XCHEM 2.0.0 (gitlab.com/xchem/xchem_public, tag 2.0.0 = commit `bb0846c1`), its pyxchem driver and the
  `srcScat/` programs.
- **Skill:** [skills/xchem](../../skills/xchem/SKILL.md). The bug in the XCHEM fork of OpenMolcas is
  [OM-005](../openmolcas/OM-005-expcsf-unset-lex.md).

| ID | Component | Title | Status | Upstream | Fix / workaround |
|---|---|---|---|---|---|
| [XC-001](XC-001-dta-scatlabel-ignored.md) | pyxchem `&dta` → `ComputeProjections` | the window label goes out as `-scatlabel`, which `ComputeProjections` does not know: every `&dta` with `cm=spec` (any `trans` but `cc`) projects window 1 only | confirmed (2026-12-21) | not reported | call `ComputeProjections` with `-scatlabellist 1:2:…` ([workflow_and_inputs.md](../../skills/xchem/references/workflow_and_inputs.md) §2) |
| [XC-002](XC-002-hsle-dta-unformatted-read.md) | `ComputeDipoleTransitionAmplitudes` with `cm=hsle` | reads the formatted box-state spectrum `H_Spectrum` as unformatted, then fails with "insufficient virtual memory" | confirmed (2026-12-21) | not reported | use `cm=spec` (pyxchem's default) |
