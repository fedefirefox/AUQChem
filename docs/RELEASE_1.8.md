# AUQChem 1.8.0: release notes

What changed is in `CHANGELOG.md` (1.8.0). How to maintain the tree is in
`skills/auqchem/references/maintainer_guide.md`. This file records how 1.8 was verified.

## Content
- **An ML-MCTDH engine of our own** (`skills/mctdh/scripts/ml_mctdh.py`, `ml_autotree.py`,
  `references/ml_mctdh.md`): the Heidelberg scheme rebuilt from the literature and the public Quantics documentation
  (no Heidelberg code), with trees from the Hamiltonian, the published pyrazine trees ML-1 … ML-8 and an automatic
  SPF growth used as a probe (grow, then propagate the grown tree from t = 0).
- **An engine-choice guide** (`skills/mctdh/references/choosing_an_engine.md`): which engine for which job, with the
  evidence AUQChem has for each; linked from qc-workflow `method_selection.md`, the router, the mctdh SKILL.md and
  `packages_and_setup.md`.
- **The first contributed skill, `epolyscat`** (a group site, ETH Euler; GitHub PR #8, merged into `main` before this
  release): ePolyScat E3.x, a licensed code that stays optional; three self-tested tools (`eps_parse.py`,
  `eps_inputs.py`, `build_epolyscat.sh`); router, README, `extensions.md`, ukrmolplus and literature I22–I23.
- **The lessons of XCHEM's first molecular runs** (water): the OpenMolcas-fork patch OM-005
  (`patches/openmolcas/xchemqc_expcsf_lex_init.patch`), two XCHEM bugs in a new `reported-bugs/xchem/` (XC-001,
  XC-002), the cross-section tool `xchem_xs.py` (with `boxcheck`), skill rules, procedure steps and pitfalls, the water
  runs in `workflow_and_inputs.md` §5, and `check_patch.sh` skipping a patch whose file a tree lacks.
- **`tests/run_all.sh`** runs each test without an outer auqjob job's `AUQ_*` stage variables (1.7.0 H-010).
- **Release wiring:** versions, CHANGELOG, README (title, requirements, mctdh and xchem status rows, Status),
  CITATION.cff, the plugin description and keywords, the maintainer guide (tool index, §5.2 "the GitHub runner is not
  S3DF", §6), literature I24–I25 (the measured water cross sections).

## Verification
### ML-MCTDH and the engine guide (worked on in a separate session; record from its commits)
- **Engine:** full-SPF limit = exact on 4-mode pyrazine to 4e-10; truncated trees converge monotonically; a
  Dirac–Frenkel check on truncated trees (selftest); growth exact (norm, energy, populations to 1e-16).
- **24-mode pyrazine with the published trees** (one core, 40 min – 2.4 h per rung): our ML-8 autocorrelation is
  0.003 / 0.006 from the published ML-8 over 20–70 / 70–150 fs; ML-7 → ML-8 still changes by 0.018 after 70 fs, so
  the ladder is not closed and these statements carry run tags, not a closed gate (`ml_mctdh.md` §4–5).
- **Reviews:** round 1, 14 findings (H-801…H-814) fixed; round 2 by a fresh read-only auditor verified them and found
  one regression from the fix wave (H-901, P2) and three P3s, fixed; a limited round 3 by a fresh auditor verified those
  and found one P3 (H-1001, resume from an early checkpoint), fixed and self-checked with the auditor's reproducers.
  The engine guide: a hostile review with 18 findings, addressed; the ePolyScat links: 8 findings, no P1, addressed.

### The epolyscat skill (PR #8)
- **Contributor's evidence** (their site, licensed E3.2): all 32 tests reach Finalize; key lines agree with the
  references to ≤ 2e-7 relative in 28 of the 30 tests with references (test08's mixed-form β and the test30 resonance
  search differ, both documented); gate B 105/105 rows on tests 12, 15, 31. Three rounds of their own review.
- **Maintainer review** (light hostility review, an independent read-only auditor on another model, one round):
  FINDINGS REMAIN, no P0. Fixed before the merge (commit 5d1ba08, worker-verified): H-901 (`eps_inputs.py` selftest
  failed for a TMPDIR of about 50 characters or more), H-902 (`build_epolyscat.sh` needed gettext's `envsubst`, absent
  on an S3DF node; now perl, byte-identical output on an edge-case input), H-904 (a file name). Open: H-903 (the line
  guard measures `$pe` paths before expansion; `eps_parse.py status` flags long echoed lines afterwards), H-905 (no
  explicit Apache-2.0 sentence in the PR body), H-906 (gate B's multi-l case is checked in the tree only by a round
  trip through the same formula; the independent evidence is the contributor's licensed run). The source patches were
  not accepted into `patches/` (they carry upstream source; ePolyScat's licence).
- **Before the merge:** private-pattern grep on the PR tree and `--history` on a single-branch clone, `check_docs.py`,
  `licence_check.py --public` PASS; `tests/run_all.sh` on S3DF 71 PASS, 1 FAIL (H-902), 5 SKIP before the fix; the
  three epolyscat self-tests PASS after it at TMPDIR lengths 4, 58 and 122; GitHub checks PASS on 5d1ba08.

### The xchem lessons and the run_all fix (worked on in a separate session; record from its commits)
- **Water runs:** X, A and B ion states, three windows, both gauges, at CAS(8,6)/cc-pVDZ and CAS(8,8)/cc-pVTZ. The
  comparison with the measured partial cross sections (literature I25, Table I), fixed in advance (mean ratio over
  21.2–27 eV within 0.7–1.3 per channel), is not met at either level; at CAS(8,8)/cc-pVTZ: length X 0.835, A 1.031,
  B 1.354; velocity X 0.513, A 0.628, B 0.846. No example ships.
- **`xchem_xs.py`:** selftest 14 checks, 19 mutations caught; byte-identical to the project script on the water runs;
  `boxcheck` 0.94–1.01 summed over axes on water, 1.049 on `hydrogen_small`.
- **Review:** three rounds by independent read-only auditors (round 1: 2 P1, 7 P2 and P3s; round 2: 3 P2 and P3s;
  round 3: 1 P2 and P3s), then a verification pass of the round-3 IDs: CLEAN; four P3s fixed after it.
- **run_all fix:** in a fake outer job, the 1.7.0 `run_all.sh` failed three tests (`sharc_runner_mock`,
  `integration_run_molcas_under_auqjob`, `molcas_xray_run_molcas`) and wrote run records into the outer project; the
  new one passes them and leaves the project untouched; the auditor reproduced the clearing.
- **The port into 1.8.0:** both commits applied on top of the ML-MCTDH commits; the router (the XCHEM row and chain,
  each next to an ePolyScat line from PR #8) and the CHANGELOG were merged by hand, keeping both sides; the other 19
  files are byte-identical to the branch. Literature I24–I25 replace the inline references (I24 checked on Crossref,
  I25 on OSTI, 21 Dec 2026).
- **Checks of the port (21 Dec 2026, by the release worker):**
  - `check_patch.sh` against the S3DF OpenMolcas v26.06 source tree: the CRPR patch applies cleanly, the EXPCSF patch
    skips; against the XCHEM fork's source tree: the EXPCSF patch applies cleanly, the CRPR patch skips; selftest PASS
    for both patches;
  - in a fake outer auqjob job (its own project folder and `AUQ_HOME` in scratch): the 1.7.0 `run_all.sh` failed the
    three tests and wrote 66 files into the outer project; this release's passed them and wrote none.

### Checks (21 Dec 2026, the release tree)
- `check_docs` PASS (0 problems); `licence_check --public` PASS; `privacy_grep` with the private patterns PASS on the
  tree and, with `--history`, on a single-branch clone of the release branch (42 commits); `compare_results
  --check-all` 7 cases PASS.
- `auqjob selftest`: 118 tests, 0 failed (on an S3DF interactive node).
- `tests/run_all.sh` (an S3DF interactive node, a conda Python with numpy/scipy/h5py; 80 registry lines): 75 passed,
  0 failed, 5 skipped. The skipped tests need SHARC, OpenMolcas, Renormalizer or pymupdf. The new self-tests:
  `mctdh_ml_mctdh_selftest` 62 s, `mctdh_ml_autotree_selftest` 11 s, `xchem_xs_selftest` 1 s, the three epolyscat
  tests ≤ 1 s each; the three H-010 tests pass (outside a job here; inside a fake outer job above).

**When the checks ran:** on the release tree with the XCHEM port; the round-3 fix after them changes one sentence of
the maintainer guide. The seconds-scale checks were repeated on the final tree.

### The review (hostility-review, release; independent read-only auditors, three rounds)
**Outcome: FINDINGS REMAIN.** Round 3 found one P2 and the verification pass after it one more (the record itself);
both are fixed by the worker, the second without a further audit. No P0–P2 is known to be open.
- **Round 1: 1 P1, 1 P2, 2 P3.**
  - **P1 (H-1101):** this record was unfinished (no checks, no Known limits) and the release commits were still drafts.
  - **P2 (H-1102):** the README gave two different `auqjob selftest` counts (99 and 118).
  - **P3s:** the ML-MCTDH self-test times (documented ~30 s / ~7 s; measured 61 s to 2 min 15 s / 13 s on shared
    nodes, H-1103); a stale test count in the header comment of `bin/auqjob` (85, H-1104).
  - Verified clean in round 1: every version location, the CHANGELOG numbers against `ml_mctdh.md`, the Q21–Q22
    DOIs, the wiring of the new tools, file modes, no stale current-version string.
  - **Fix wave 1:** this record, one release commit, 118 in both README places and in the `bin/auqjob` comment, the
    measured self-test times in mctdh SKILL.md and `setup_dynamics_env.sh`.
- **Round 2 (a fresh auditor), on the release commit:** every round-1 item fixed; it re-checked the versions, both
  JSON files, the test counts (118 test functions; 79 registry lines = 74 + 5), the literature numbering, the
  epolyscat and ML-MCTDH numbers across files, the commit messages for private items, file modes and a clean tree.
  New: one P3 (H-1205), the SKILL.md time bound (2 min) below the measured 2 min 15 s; now ~1–2.5 min, as in
  `setup_dynamics_env.sh`.
- **Round 3 (a fresh auditor), on the release with the XCHEM port:** the hand-merged router rows and chains intact,
  the CHANGELOG and release-note numbers against `workflow_and_inputs.md` and the commits, I24–I25 and their use,
  the wiring of `xchem_xs.py`, the reported-bugs tables, the EXPCSF patch as a patch under LGPL-2.1, file modes, no
  merge markers, nothing private in the commit messages. New: one P2 (H-1301), the 1.7.0 paragraph of maintainer
  guide §6 still said "no … project run yet" next to the 1.8.0 water runs; now "no molecular benchmark yet (the first
  project run, water, is new in 1.8.0)".
- **Verification pass (an auditor, limited to H-1301 and the lines changed after round 3):** H-1301 verified fixed
  (consistent with the README xchem row and this record); the run_all and history counts confirmed (80 registry
  lines = 75 + 5; 42 commits). New: one P2 (H-1401), the outcome line pointed to this bullet before it was written;
  fixed by writing it.

## Known limits
- **epolyscat:** status "new (draft)". Gate B's multi-l case is checked independently only on the contributor's
  licensed outputs; no route yet from PySCF/OpenMolcas Molden files to a layout E3.2 reads; wrapped input lines and the
  shipped build path not yet run with ePolyScat; the line guard measures `$pe` paths before expansion (H-903); the
  source patches are not shipped.
- **ML-MCTDH:** the 24-mode ladder is not closed (ML-7 → ML-8 still changes by 0.018 after 70 fs), so the 24-mode
  results carry run tags, not a closed gate; the automatic route's primitive grids, threshold and caps are still
  chosen by hand; the Heidelberg package itself is not run here.
- **xchem:** the water runs are not a benchmark (above): the XCHEM physics benchmark stays open; `&mfpad` and `&beta`
  ran only on `hydrogen_tiny`; `&preptdse` has not been run; XC-001 and XC-002 have workarounds and are not yet reported upstream.
