# AUQChem 1.1.1 — release notes

What changed is in `CHANGELOG.md` (1.1.0 content, 1.1.1 fixes); how to maintain the tree is in
`skills/auqchem/references/maintainer_guide.md`. This file records how 1.1 was verified and what is still open.
Regressions against the production tools on real data are unchanged from `docs/RELEASE_1.0.md`.

## Test results (4 Dec 2026, 1.1.1 tree)
- `tests/run_all.sh`: **55 of 55 registered tests pass**:
  - 54 PASS, 0 failed, with `--skip-needs none`, a Python 3.12 environment with numpy/scipy/h5py and PySCF 2.15
    (`ukr_dyson_coulomb_test` 425 s), an OpenMolcas v26.06 checkout (`molcas_xray_crpr_patch_on_source`) and a clean
    export of SHARC 4.1 ec7ae737 (`sharc_patches_dryrun`; a checkout with local edits fails at patch 0001, see
    `patches/sharc/README.md`);
  - the one skip there (`mctdh_renormalizer_t9`) PASSES with a Renormalizer environment.
  - The 1.1.0 tree gave the same results (50 PASS with a Python 3.11 numpy/scipy/h5py environment; the 5 skips PASS
    with the environments and sources above).
- `auqjob selftest`: 87 tests, 0 failed (mock Slurm), run directly as `bin/auqjob selftest` (1.1.0: "Permission
  denied" that way; 87 PASS through `$PY bin/auqjob`).
- `tests/integration/check_docs.py`: PASS, including the new check 5 (every `#!` file executable; the 1.1.0 tree
  fails it with 41 problems) and its selftest.
- `tests/integration/privacy_grep.sh`: PASS over the whole tree, with the private patterns file.

## Release hygiene found at the 1.1 audit (fixed or documented)
- 41 scripts with a `#!` line were stored as 100644 since 1.0, so the direct calls in the docs failed ("Permission
  denied"); fixed, and guarded by check_docs.
- A directory-source install copies git-ignored files: the installed 1.1.0 contained pre-1.0 editor checkpoints
  (an old README and qc-workflow SKILL.md), and 0.3.24-0.3.28 contained whole git worktrees. Procedure in the
  maintainer guide §5 (empty `git status --short --ignored`, worktrees outside the plugin folder, orphaned caches
  removed after an update).
- Copies of the skills outside the tree (a predecessor skill folder, a dev twin of the tree, project-scope skill
  links) are retired by the author's rule in maintainer guide §4: private material lives in the project's
  `AUQCHEM_MEMORY.md` or a private documents folder.
- The README title still said 1.0 and two places gave 85 auqjob tests instead of 87.

## Known limits and what the user decides
- **Job layer:** still mock-tested only; live canaries and the guard cut-over as in `docs/RELEASE_1.0.md`.
- **SHARC:** the patch series is dry-run tested; build it and run a smoke trajectory before production use.
- **Licence:** Apache-2.0 is set; confirm it and the notice with the institution's software-release process before a
  public remote, and register in DOE CODE (`NOTICE`).
- **Backlog:** maintainer guide §6.
