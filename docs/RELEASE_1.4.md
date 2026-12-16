# AUQChem 1.4.0: release notes

What changed is in `CHANGELOG.md` (1.4.0). How to maintain the tree is in
`skills/auqchem/references/maintainer_guide.md` (§5.1 for public releases). This file records how 1.4 was verified
and the decisions behind the first public release.

## Content
1. **First public release, prepared for GitHub.** The lab's guidance (Dec 2026): code is normally released on GitHub,
   work in a sensitive area goes through a review first, and the licence is Apache-2.0 (reuse with attribution).
2. **Release checks:**
   - `tests/integration/licence_check.py` (new, registered), including its `--public` gates;
   - `privacy_grep.sh --history` (new mode).
3. **Licence texts and tags:**
   - verbatim GPL-3.0 and LGPL-2.1 `COPYING` files in `patches/sharc` and `patches/openmolcas`;
   - the SPDX line of the OpenMolcas patch;
   - NOTICE with the copyright line;
   - `CITATION.cff`;
   - the README install line.

## Decisions (the author, 14 Dec 2026)
| Item (maintainer guide §5.1) | Decision |
|---|---|
| Sensitive-area review | Not needed: AUQChem is not in a sensitive area |
| Licence | Apache-2.0 (unchanged; `LICENSE` verbatim, SHA-256 checked) |
| Copyright holder (NOTICE) | "The Board of Trustees of the Leland Stanford Junior University, through SLAC National Accelerator Laboratory (subject to receipt of any required approvals from the U.S. Dept. of Energy)"; the developer credit is unchanged |
| Repository | The author's personal GitHub account: `fedefirefox/AUQChem` (name free on 14 Dec 2026) |
| History | A fresh root: the local branch `public` holds one commit of the 1.4.0 tree; the full history stays local |
| DOE CODE | After the first push (the submission needs the public URL); the DOI goes into `CITATION.cff` in the next release |

Published reference data in the tree, each with its source in the file header: the N2 KLL line table of case-studies
Example F (`skills/auger/references/examples/n2_kll_cryan2012_reference.csv`: Cryan et al. 2012, Sorensen et al.
2008).

## Why the history is not published
`privacy_grep.sh --history` with the author's private patterns fails on the full local repository.
- **The round-1 tool:** 15 hits, counted at v1.3.0 (94 commits, 8 refs).
- **The final 1.4.0 tool**, which adds merge diffs, `[joined]` literals, file names, identities, tags, the job-id form
  and the group account as a private pattern: 31 hits in 5 commits, on the 99 local commits before the round-3 fixes.
- **The classes of hits:**
  - 14 site-fact lines and 2 Slurm job ids in one 1.0-era commit;
  - one commit message that names a private project;
  - private tokens written as split string literals into an auqjob test (since 1.0.0);
  - the group account in the pattern lines of the privacy checks themselves, in their 1.0-era versions and in one
    1.4.0 working commit.

Every new local commit can change the count; the classes are what matter. The tree passes (Tests). The fresh-root
`public` branch is checked on its own clone.

## Tests (14 Dec 2026, Python 3.12 env)
- **`tests/run_all.sh`**, after the round-3 fixes, with the author's private patterns exported: 62 passed, 0 failed,
  3 skipped (65 registered), rc 0.
  - After the round-2 fixes it was 62/0/3 of 65 as well; the round-1 tree gave 61/0/3 of 64.
  - The skips need external codes or packages: `sharc_patches_dryrun` and `molcas_xray_crpr_patch_on_source`
    (SHARC, OpenMolcas), and `mctdh_renormalizer_t9` (Renormalizer not installed in this Python).
  - The slowest test is `ukr_dyson_coulomb_test`, at 452 s.
  - The new `integration_licence_check` and `integration_privacy_grep_selftest` pass, and so does the reworked
    auqjob privacy test (inside `hpc_auqjob_selftest`).
  - The `__pycache__/` left behind comes from the test interpreter wrapper (`python -E` ignores
    `PYTHONDONTWRITEBYTECODE`). It is removed before the commit and the install.
- **`auqjob selftest`:** 87 tests, 0 failed. The durations varied with node load: 147.2 s after the round-3 fixes,
  72.3 s after round 2, 73.8 s on the round-1 tree.
- **`licence_check.py`:** PASS, both release and `--public` (Apache-2.0 113, GPL-3.0-or-later 10, LGPL-2.1-only 1).
  On the 1.3.0 tree it fails twice (an untagged OpenMolcas patch, no GPL text in `patches/sharc`).
- **`check_docs.py`:** PASS.
- **`privacy_grep.sh`** (tree) with the author's private patterns: PASS.
- **`privacy_grep.sh --history`:**
  - the full repository: FAIL, as above;
  - a rehearsal of §5.1 items 7–8 on the round-3 candidate (local commit dd05465, not in the public history), run on a
    throw-away full clone:
    - `merge --no-ff`, `tag -a v1.4.0`, then `commit-tree 'v1.4.0^{tree}'` with the noreply identity;
    - HEAD stays on `master`, and `public` is one parentless commit whose tree equals the tag's;
    - `git clone --no-local --single-branch --no-tags --branch public` gives 1 commit and 241 files;
    - `--history` with the private patterns: PASS. The tree scan: PASS. `licence_check.py --public`: PASS;
    - the later-release form (`-p public`) gives a 2-commit chain.

    The post-cap auditor repeated it independently. An earlier rehearsal used `checkout --orphan` on 55afb36: a plain
    local clone of that branch held 64 commits (H-602). Rerun on the real `public` branch before the push;
  - a merge-resolution test repository: caught with `-m`, missed without it.
- **`patches/openmolcas/check_patch.sh selftest`:** PASS after the SPDX line was added.

## Hostility review
1. **Full release review, round 1** (independent read-only auditor, a model other than the worker's): FINDINGS
   REMAIN, no P0.

| ID | Sev. | Finding | Fix |
|---|---|---|---|
| H-501 | P1 | The release notes still had empty Tests/Review sections, and `run_all.sh` had not finished when the auditor looked (it seemed stalled at 26 of 64) | It finished, 61/0/3 with rc 0: the "stall" was `ukr_dyson_coulomb_test`, at 451 s. Both sections are now filled in. The merge and tag wait for the review outcome |
| H-502 | P2 | `--history` used `git log -p`, which prints no diff for merge commits, so a line introduced by a merge resolution went unseen | `-m` added; a test repository shows the miss before and the hit after; this repository's hits are unchanged (15) |
| H-503 | P2 | The commit and ref counts (94, 8) were stale at 96 and 9 | Dated "at v1.3.0" and the current count added |
| H-504 | P2 | The README repeated the copyright line without the DOE-approval qualifier and "All rights reserved." | The README now repeats NOTICE's line in full |

Checked by the round-1 auditor with no finding:
- `licence_check.py` (selftest, release, `--public`), `check_docs.py`, and the tree privacy grep with and without
  the private patterns;
- `auqjob selftest` (87/87);
- the executable bits;
- no remote, no `public` branch, no `v1.4.0` tag, and `master` untouched before the merge;
- the NOTICE line against the author's text, character for character;
- `CITATION.cff`, the COPYING checksums and the SPDX tags;
- the git commands of §5.1.

2. **Full release review, round 2** (a fresh independent auditor): H-501..H-504 confirmed fixed; FINDINGS REMAIN,
   one P0.

| ID | Sev. | Finding | Fix |
|---|---|---|---|
| H-601 | P0 | An auqjob test (`test_privacy_grep_clean`, since 1.0.0) held private tokens split into string literals (`"ab" + "cd"`): four private-pattern hits once joined, plus one more account-like token. The plain grep cannot see them, so "the tree is clean" was a false assurance, and the fresh-root commit would have published them | The test builds its pattern at run time: generic site forms plus `$AUQ_PRIVATE_PATTERNS` (read from the environment saved before the fixture drops `AUQ_*`). A probe pattern makes it fail; the real patterns pass. The fifth token was added to the private-patterns file, outside the tree. `privacy_grep.sh` gains a `[joined]` pass: the 1.3.0 tree fails it (2 records, that test), this tree passes |
| H-602 | P2 | The documented check clone (`git clone --single-branch --branch public` of a local path) copies every object, and tag auto-follow brings the old tags, so it fails, while the rehearsal had used `--no-local` | §5.1 item 8: `git clone --no-local --single-branch --no-tags --branch public`; this exact command is used for the rehearsal below |
| H-603 | P2 | `--history` scanned no author or committer identities, taggers or tag messages; `--author` alone leaves the committer local | Both scanned; §5.1 commits with `git -c user.name=… -c user.email=<noreply> commit` |
| H-604 | P2 | `--history` and the `-m` fix had no registered regression test | `privacy_grep.sh selftest` (registered) plants a tree line, a merge resolution, a commit message, an identity, a tag, a ref and a split literal; a clean repository passes. Mutation checks: removing `-m`, the identity scan, the tag scan or the joined pass each make it fail |
| H-605 | P3 | The COPYING files are the FSF-distributed revisions (http URLs, FSF postal address), not today's gnu.org files, as the README claimed | READMEs say so; `licence_check.py` also accepts the current gnu.org hashes (fetched 14 Dec 2026) |
| H-606 | P3 | §5.1 built `public` from a tag that only exists after §5; §6 called `public` done; there was no step for creating the GitHub repository | Order: release and tag (7), build and check `public` (8), push on the author's go (9, an empty repository, push only `public:main`), DOE CODE (10) |
| H-607 | P3 | "The same SPDX tag goes in every file" contradicted the GPL/LGPL tags of `patches/`; NOTICE did not mention the SHARC build script and interface subclass | Both reworded |
| H-608 | P3 | The main checkout holds `.ipynb_checkpoints/` (2 files, byte-identical to the live files) and `__pycache__/` | §5 has a line for them. At the merge they are moved to the private archive and the caches removed |

The tests ran on the round-1 tree; the round-2 auditor judged that later changes could not alter a result. They were
rerun after the round-2 fixes (Tests above).

3. **Full release review, round 3** (a fresh independent auditor; the last round of the cap): every round-1 and
   round-2 fix confirmed. The auditor's no-exemption scan of every tracked file found 0 private-pattern hits. It
   covered plain, joined, reversed, rot13, base64 and hex forms, Python string expressions, adjacent-word joins and
   Unicode normalisation. FINDINGS REMAIN, one P1, no P0.

| ID | Sev. | Finding | Fix |
|---|---|---|---|
| H-701 | P1 | Two Slurm job ids (`log/bench-<8 digits>.out`) in a ukrmolplus reference table, since v0.1.0; no check had a job-id form | Both now `log/bench-<jobid>.out`. The generic pattern (`privacy_grep.sh`, guide §4, the auqjob test) gains `(slurm\|bench\|job)[-_.][0-9]{6,}`; the selftest plants one |
| H-702 | P2 | The author's group Slurm account was shipped as a "generic site form" (grep pattern, guide line, auqjob test); a group account's core counts were in hpc-s3df | The account moved to the private-patterns file and out of the tree; the core counts are now an order of magnitude |
| H-703 | P2 | Gaps in `privacy_grep.sh`: (a) the exemptions (this file, the guide's grep lines, `<…>` lines) also covered the private patterns; (b) a missing root or pattern file gave PASS; (c) binary content, file names and files with a non-UTF-8 byte were not scanned | (a) The exemptions apply to the generic pattern only, and the guide exemption is narrowed to its exact command. (b) Exit 2, and the auqjob test fails on a set but missing file. (c) `LC_ALL=C grep -a`, NUL bytes blanked, file names scanned in the tree and in the history. The selftest plants one hit for each |
| H-704 | P2 | The history was reported as 15 hits in two classes; the round-2 tool already gave 21 (the split literals in old commits) | Recounted with the final tool and listed by class (above); other files name the classes, not a count |
| H-705 | P2 | §5.1 put the GitHub remote on the full-history repository, where pushing `master` or a tag, or `gh repo create --source . --push`, publishes the history | The push now goes from the single-branch check clone; the remote is never added to the full repository |
| H-706 | P3 | Rows 47–49 sat under the handoff section; the protocol's release line lacked the public checks | New ledger section 9 (rows 47–50, row 50 = this round's blind spots); moment line extended |
| H-707 | P3 | A frozen-core example was too specific | Generic wording |
| H-708 | P3 | The auqjob test's generic forms were case-sensitive; `--public` checked neither the CITATION version nor the copyright repetition; a cited hash is local | `re.I`; both checks added with selftest cases; "local commit" stated |

4. **After the cap: a verification pass limited to H-701..H-708** (a fresh independent auditor, protocol §4).
   H-701, H-702 and H-704..H-708 verified fixed; H-703 partly. The `commit-tree` procedure was verified by an
   independent rehearsal, including a push of `public:main` and the optional tag to a local bare repository (1
   commit, 299 objects, refs `main` and `v1.4.0` only). FINDINGS REMAIN: one new P2.

| ID | Sev. | Finding | Fix |
|---|---|---|---|
| H-801 | P2 | A pattern file with one invalid extended regex made GNU grep exit 2. `\|\| true` swallowed that, so no private pattern ran, yet the script printed PASS "+ private patterns". The real file is valid (history mode finds private hits), so no earlier result is wrong | The pattern file is validated once (`grep -E -f` on `/dev/null`): exit 2 with a message. Selftest case added; removing the validation makes the selftest fail |
| H-703 rest | P3 | `--history` did not read binary diffs (`git log -p` prints "Binary files differ") | `git log --text`. Selftest case (a committed binary with a site path); removing `--text` makes it fail. This repository's history count is unchanged (31) |
| — | P3 | A mistyped tag in `git branch public $(commit-tree …)` silently points `public` at `master` | `C=$(…) && git branch public "$C"`; a mistyped tag now stops with rc 128 and no branch (tested) |
| — | P3 | The Tests text described the orphan rehearsal, and the item-8 `[tested]` tag predated `commit-tree` | Both updated to the commit-tree rehearsal |

These four fixes were checked by the worker (selftest, mutations, tree and history scans, an integration-test run).
Then a last auditor verification limited to them (item 5).

5. **Verification of the post-cap fixes** (a fresh independent auditor, limited to H-801 and the three P3s): all four
   verified fixed.
   - Invalid lines of several kinds exit 2.
   - Committed binaries, including a `binary` gitattribute and a zip-like file, are found in the history.
   - The old commit-tree form pointed `public` at `master` on a typo; the new one stops with rc 128.

   FINDINGS REMAIN: one new P2 of the same class.

| ID | Sev. | Finding | Fix (worker-checked) |
|---|---|---|---|
| H-901 | P2 | An empty or blank-only pattern file ran no private pattern but printed PASS "+ private patterns" | Exit 2 ("no pattern lines"); the auqjob test also fails on it. Selftest cases; removing the guard makes the selftest fail |
| H-902 | P3 | A CRLF pattern file (every pattern then ends in `\r`) or a PCRE-style `(?i)` line (a grep warning, no match) silently disabled patterns | CRs stripped; any grep warning during the validation is an error (exit 2). Selftest cases; removing either guard makes the selftest fail |
| H-903 | P3 | The `history_lines` comment had a long line, and `--text` was inserted inside the `-m` sentence | Reworded |

**Outcome: bounded stop.** The review ran three full rounds and two limited verification passes, with no P0 open and
no P1 open. Every auditor-found P0–P2 through item 4 was verified fixed by an auditor. H-901..H-903 were fixed and
checked by the worker, with the selftest, a mutation per guard, the tree and history scans, the auqjob test and the
integration tests, but not re-audited: the round bound was reached. They are latent: the real pattern file is valid,
non-empty and LF-only, so no result above depends on them.

| Gate | Claimed | Re-checked by | Evidence |
|---|---|---|---|
| Tests (`run_all.sh`, `auqjob selftest`) | 62/0/3 of 65; 87/0 | auditors R2–R4 (logs) | `run_all_1.4_r4.log`, `auqjob_1.4_r4.log` |
| Licence and attribution | PASS (release, `--public`) | auditors R1–R4 | `licence_check.py` |
| Privacy of the tree | PASS with the private patterns (plain and joined) | auditors R2–R5, including scans beyond the regex in R3 | `privacy_grep.sh` |
| History not published | full repository FAIL; fresh-root clone PASS | auditors R3–R4 (rehearsals) | §5.1 items 8–9 |
| Author's decisions | NOTICE, README, CITATION.cff, repository, fresh root | auditors R1–R3 | character-for-character checks |

# AUQChem 1.4.1 (15 Dec 2026)

## Content
1. **`examples/`:** the four challenges of the AUQChem paper, five case folders. Each one is a simple worked example,
   not a bit-exact replica (the author's instruction, 14 Dec 2026): "allow a user to say replicate this or replicate
   that ... and they can get this done easily as example of the agent working".
   - Shipped: the prompts, the final plots and the CSVs of AUQChem's own results.
   - Not shipped: run data and measured data from publications. Uncertain items were left out: interim values,
     inferred rules, open discrepancies and questions to the author.
   - The author's decisions:
     - the final results on disk are the paper version;
     - the examples go public with this release;
     - no data, only prompts plus a few final plots and CSVs.
2. **The router and the checks:**
   - the router entry "replicate …";
   - `examples/compare_results.py` (`--upto`, `--check-all`, selftest);
   - `check_docs.py` link-checks `examples/` too.
3. **mctdh:** a project-specific example value in `trxps_detection.py` and `scripts_mctdh.md` was replaced by generic
   cones (one line was missed in the first pass, review H-1001). The detection selftest passes with a 60° cone.
4. **xray-spectroscopy:** the snapshot count in `ledge_rixs_pfy.md` §5b is corrected to three.

| Case | Parts | Numbers | Curves | Size |
|---|---|---|---|---|
| cyclobutanone_ued | 4 (static benchmarks, ensemble ~23k core-h, UED signals, one trajectory) | 6 | 4 | 0.8 MB |
| n2o_core_hole_coherence | 3 (surfaces ~15 core-h, wavepackets, molecular-frame TR-XPS) | 12 | 4 | 0.9 MB |
| photoionization_dipoles_ukrmol | 4 (N2 benchmark, N2 delays, cyclohexane σ/β, molecular frame) | 11 | 4 | 0.4 MB |
| paraaminophenol_dipoles | 4 (parents, 40-state tensor, K edges ~5.6k core-h, Raman/CARS) | 12 | 4 | 0.6 MB |
| ferricyanide_aqueous | 3 (UV-vis, bare Fe L3 PFY/RIXS, solvated vs dry ~13k core-h) | 10 | 3 | 0.4 MB |

How they were built: one assistant per case read its project's final results, hand-over notes and the author's
original prompts (locally). It wrote the folder to `examples/TEMPLATE.md`, then simplified it on the author's
instruction. The private provenance notes, which map each shipped file to its source and list what was excluded, are
kept outside the tree.

## Tests (1.4.1)
- **`tests/run_all.sh`:** 64 passed, 0 failed, 3 skipped (67 registered: the 65 of 1.4.0 and the two examples tests),
  rc 0. It ran on the pre-review candidate, after the round-1 and round-2 fixes, and on the final candidate
  (round-3 fixes). The skips are the same three as in 1.4.0.
- **Every case against its own results:** PASS. **`--check-all`:** PASS for 5 cases.
- **Gates:** `licence_check.py --public`, `check_docs.py` and `privacy_grep.sh` (tree, private patterns, joined) all
  PASS. The replaced example value is now a private pattern, and the tree holds no form of it.

## Hostility review (1.4.1)
1. **Full release review, round 1** (a fresh independent auditor): FINDINGS REMAIN, 2 P0, 2 P1 and 5 P2.

| ID | Sev. | Finding | Fix |
|---|---|---|---|
| H-1001 | P0 | `scripts_mctdh.md` still named the replaced example value in a regression line; the notes said it was gone | "a single cone"; every form of the value is a private pattern, and the grep is clean |
| H-1002 | P0 | The unpushed local `public` branch (the 1.4.0 snapshot) still held the replaced value; §5.1 would have appended 1.4.1 to it | `public` is built from v1.4.1 as a first release, and the old check clone is replaced by a fresh one; §5.1 forbids appending to a snapshot that holds anything unpublishable |
| H-1003 | P1 | The ferricyanide dynamics part was not settled | Dropped; the case is P1–P3 |
| H-1004 | P1 | `compare_results.py` passed a NaN curve and a 2-point curve; a missing column or a text value gave a traceback | Non-finite values fail; curves must cover 90 % of the reference range with 3 or more points; errors are FAIL lines; `--check-all` checks the columns and the TEMPLATE limits; `--upto 2` works; selftest cases |
| H-1005 | P2 | Missing required options in prompts (`fit_sop_model.py`, `renormalizer_coherence.py`, `core_xps_inputs.py`); an energy-guard rule the shipped tool cannot apply | Every command line checked against its script; the guard is written by the assistant, with its rule |
| H-1006 | P2 | The cyclobutanone README called the shipped (final, post-comparison) results a blind prediction | The README says the results are the final ensemble; P2 gives its rules up front |
| H-1007 | P2 | Numbers that the parts as written cannot produce; output files and columns not named | Those numbers dropped or their steps added; every part names its files, columns and key names |
| H-1008 | P2 | The ensemble tolerances were 2σ of one ensemble, so a correct rerun would often fail | About 2.5 × σ√2; noisy numbers dropped |
| H-1009 | P2 | Gate values contradicting the cited skills; "20 snapshots" in a skill against three in the project | The example's thresholds are stated as its own; the skill is corrected |
| H-1010 | P3 | Wording: four challenges vs five cases, "XAS" not shipped, version names in files, history wording, paths, overlapping labels, guide §6 | All corrected |

2. **Full release review, round 2** (a fresh independent auditor). H-1003, H-1005, H-1008 and H-1010 were confirmed
   fixed; FINDINGS REMAIN, with 1 P0, 1 P1, 5 P2 and 3 P3.

| ID | Sev. | Finding | Fix |
|---|---|---|---|
| H-1101 | P0 | The 1.4.1 notes themselves quoted the replaced example value and described where it came from | The notes, CHANGELOG and guide say only that a project-specific example value was replaced; every form of the value is a private pattern, and the tree grep passes |
| H-1102 | P1 | The old check clone of the 1.4.0 snapshot (still holding that value) would stay on disk as a push source | §5.1: every build of `public` gets a fresh check clone in a new, empty directory, and the old one is deleted |
| H-1103 | P2 | "Check only the parts you ran" failed for a part that does not start at P1; bad `--upto` values crashed | `--parts Pa,Pb`; argument errors exit 2; a replication without a `name` column fails (selftest) |
| H-1104 | P2 | Ferricyanide named none of its key rows; the solvent shift had no stated peak rule | Every part names its rows, files and columns; the shift rule is stated and gives the shipped value |
| H-1105 | P2 | Two "published" ferricyanide values had been read off figures | Only values stated in the cited papers' tables and text remain |
| H-1106 | P2 | The cyclobutanone UED curves had been computed with amplitudes other than the IAM-XED tables that P3 prescribes | Recomputed with the prescribed IAM-XED tables (MIT-licensed); the curves moved by at most 1.2e-3, and the numbers are unchanged |
| H-1107 | P2 | A cyclobutanone README narrative contradicted its data | Dropped; P2 states how trajectories end |
| H-1108 | P3 | N2O gate wording claimed that a skill's stricter gate passed | Stated as the example's own gates |
| H-1109 | P3 | Notes in the wrong tense; the second suite run not recorded | Corrected |
| H-1110 | P3 | Numbers that no part produces; an ambiguous computed/measured value; a curve check that passed the wrong method | Removed or clarified; the pAP K-edge checks now reject the RASSCF curve |

3. **Full release review, round 3** (a fresh independent auditor; the last round of the cap). Every P0 and P1 of rounds 1–2 was confirmed
   fixed, and the `public` rebuild was rehearsed in scratch: 1 commit, 0 tags, `--history` and `licence_check --public`
   PASS. FINDINGS REMAIN, with 3 P2 and 8 P3.

| ID | Sev. | Finding | Fix |
|---|---|---|---|
| H-1201 | P2 | Two para-aminophenol reference values labelled "published" had been read from a data file and an atlas curve | Only stated values remain, or the source is named exactly (see the case's README) |
| H-1202 | P2 | The main checkout (the plugin's install source) held another session's uncommitted work | That session committed it to its own branch and worktree; the checkout is clean before the merge. The merge does not use `git add -A` there |
| H-1203 | P2 | A new case-studies line named the systems behind the anonymised Examples B and C, whose files contain collaborator anecdotes | The line was removed; the examples do not link Examples B or C |
| H-1204 | P3 | Cyclobutanone: a history paragraph; an unparametrised filter; normalisation on the measured delays | Removed, parametrised, and normalised on a stated grid |
| H-1205 | P3 | Para-aminophenol: CSV columns that no part produces; unstable maxima annotated in a plot | Removed |
| H-1206 | P3 | UKRmol+: the shipped variant (length gauge, default initial state) was not stated | Stated in the README |
| H-1207 | P3 | N2O: the double-core-hole gate needs `--holes 2` | Added |
| H-1208 | P3 | About 14 references the examples cite are not in `qc-workflow/references/literature.md` | Open item for the next release (§6); the references are cited in full in the case files |
| H-1209 | P3 | The release record was incomplete | This record and the lists below |
| H-1210 | P3 | `compare_results.py` gave tracebacks for a missing folder or reference curve | Exit 2 or FAIL lines; selftest cases |
| H-1211 | P3 | Some prompts have the assistant write tools that AUQChem does not ship (RIXS over SO states, the SXRS/CARS model, the UED filter, a product classifier) | Open item (§6): promote them to tested tools if the author wants |

**Outcome: bounded stop after the cap.** No P0 or P1 is open. The three round-3 P2s were fixed by the worker and
checked with the case self-comparisons, `--check-all`, the privacy grep and the gates. They were not re-audited.

## Scope note and published references (1.4.1)
- **Scope (§5.1 item 2):** the release adds the paper's own results and names its systems. That was the author's
  decision; the material is not export-controlled or collaboration-confidential, so no sensitive-area review applies.
- **Published references the examples cite.** These appear in the text or as labelled reference lines, with
  citations, never as shipped data:

| Case | References |
|---|---|
| cyclobutanone | Green et al. 2025; Wang et al. 2025; Barbatti et al. 2026 (the challenge); Scharpen & Laurie 1968 |
| N2O | Rodríguez-Cuenca et al., PRL 132, 263202 (2024) and its SM; Gozem et al. 2015; Oana & Krylov 2007 |
| UKRmol+ | Marante et al. 2020; Sun et al. 2020; the public ePSproc N2 data (cited, not shipped) |
| para-aminophenol | Francis & Hitchcock 1992 (via the open gas-phase core-excitation database); Duflot et al. 2007; Urquhart & Hitchcock 1996; Turci et al. 1996; Kimura et al. 1964; Limão-Vieira et al. 2016; Biggs et al. 2012; Hua et al. 2016; Driver et al. 2026 |
| ferricyanide | Kunnus et al. 2016; Reinhard et al. 2023 |
