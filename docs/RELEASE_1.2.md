# AUQChem 1.2.1 — release notes

What changed is in `CHANGELOG.md` (1.2.0 content, 1.2.1 lessons); how to maintain the tree is in
`skills/auqchem/references/maintainer_guide.md`. This file records how 1.2 was verified: the hostility reviews of the
1.2.0 and 1.2.1 releases, the skill's first project use, and what is open.

## The new skill
`skills/hostility-review/` is the critical check of AUQChem work. It was adapted from the author's hostility-review
draft. Two things were added to the draft:
- *when* the check is invoked: a table of AUQChem's critical moments, each with its contract and a light or full
  review;
- the handoff rule: before a data package goes to collaborators, the audit covers setup gates, convergence, energy
  conservation, completeness, consistency and the measured data used, and ships in the package as `CRITICAL_AUDIT.md`.

The draft's safeguards were kept:
- an independent auditor, or a self-audit labelled as such;
- the evidence record for every finding;
- both sides verified against the files;
- no unearned green;
- at most three rounds;
- the outcomes CLEAN / FINDINGS REMAIN / INCONCLUSIVE.

## First hostility review: this release (4 Dec 2026)
- **Moment:** an AUQChem release (full review).
- **Claim:** "1.2.0 is ready to merge and release".
- **Auditor:** independent. A fresh read-only sub-agent on a different model than the worker, given:
  - the draft and the author's requests (quoted);
  - maintainer guide §3–5, `extensions.md`, `check_docs.py`, the router principles;
  - the uncommitted diff.
- **Round 1 outcome:** FINDINGS REMAIN.

| ID | Sev. | Finding | Verified by the worker | Fix |
|---|---|---|---|---|
| H-001 | P1 | README, CHANGELOG and the maintainer guide cited this file as holding the first review before it existed; the citations were code spans, so `check_docs.py` could not see them | confirmed: `ls docs/` had only 1.0 and 1.1 | this file was written; the citations became Markdown links, so the link check now fails while the file is missing; it failed on exactly the 4 citations before the file was written, then passed. Ledger row 31 |
| H-002 | P2 | The auditor's read-only rule had dropped the draft's git safeguards (push, merge, branch deletion) | confirmed: no git wording in the skill | SKILL.md rule 6 and the protocol brief now forbid commit, push, merge, tag and branch deletion |
| H-003 | P2 | `git status --short --ignored` lists `__pycache__/` in the release worktree | refuted for the worktree: the folders came from the test run then in progress, and the rule applies to the checkout the plugin installs from. Confirmed there: that checkout had `lib/auqlib/__pycache__/`, written by another session's tool run | the checkout is cleaned before `plugin update` (install step) |
| H-004 | P3 | The maintainer guide's "new skill → extensions.md" step reads as mandatory for every skill, but it only fits a new code | confirmed | the guide now scopes that step to code and method skills |

Checked by the auditor with no finding:
- check_docs and the privacy grep (generic patterns);
- version strings;
- the draft's safeguards and the author's three requests;
- 18 of 30 ledger rows against their cited sections, and every tool, flag and status string named;
- the section numbers of `agent_conduct_checklist.md`;
- consistency with the router principles (not a permission wall; the skill's own tags are honest).

- **Round 2 (re-audit of the fixes and the full diff), outcome FINDINGS REMAIN:**
  - H-001, H-002 and H-004 were fixed and verified, with a fresh `check_docs.py` PASS.
  - The H-003 rebuttal was accepted. It does not block the merge; cleaning the install checkout stays a tracked step
    before `plugin update`.
  - New finding **H-005 (P2):** the "Test results" below showed only the run made before the fix, which had failed.
    Confirmed. Fixed by rerunning the full suite on the final tree (results below).
  - Not verifiable by the auditor, and not claimed as verified by it: the private-patterns run (that file is private
    by design) and the auditor's model.
- **Round 3 (final): CLEAN.**
  - H-005 is confirmed fixed: the full suite, rerun on the final tree, passes all 55 registered tests (54, plus the
    one skip, which passes separately in a Renormalizer environment).
  - Nothing else changed since round 2, and no findings remain open.
  - Residual: the auditor could not verify its own model or the private-patterns run. The worker ran both, as
    stated above.

## Test results (4 Dec 2026, 1.2.0 tree)
- **Final tree:** `tests/run_all.sh --skip-needs none`, with this environment:
  - Python 3.12 + numpy/scipy/h5py + PySCF 2.15;
  - an OpenMolcas v26.06 checkout;
  - a clean SHARC 4.1 export.

  Result: **54 passed, 0 failed, 1 skipped**. The skip, `mctdh_renormalizer_t9`, PASSES in a Renormalizer
  environment, so all **55 of 55 registered tests pass**, including `integration_doc_links`.
- *History:* the first run on the 1.2.0 tree gave 53 passed, 1 failed, 1 skipped. The failure was
  `integration_doc_links`, the H-001 check failing while this file was missing.
- `auqjob selftest`: 87 tests, 0 failed (run directly as `bin/auqjob selftest`).
- `tests/integration/privacy_grep.sh`: PASS over the whole tree, with the private patterns file. The diff and the new
  files have no site-fact or private-pattern hits.

## Second use: a project's handoff audit (4 Dec 2026; added in 1.2.1)
- **Moment:** before a handoff or data package went to collaborators (full review).
- **Who:**
  - the worker and the auditor ran on different models;
  - rounds 1–2 used the same auditor, round 3 a fresh one given only the ledger.
- **Rounds:**

  | Round | P1 | P2 | P3 | What it found |
  |---|---|---|---|---|
  | 1 | 2 | 6 | 3 | disclosure failures; the numerics were sound |
  | 2 | 0 | 1 | 3 | |
  | 3 | 0 | 1 | 10 | |

- **Outcome:** a bounded stop. The last fixes were checked only by the worker, so the result was not reported as
  CLEAN. That is the rule working as intended.
- **Ledger:** ten generic patterns became failure_ledger.md §8, rows 32–41. Two of them were found by the worker
  while fixing.
- **Protocol gaps the review exposed, all closed in 1.2.1** (protocol §2 and §4):
  - there was no status for a finding closed by an owner decision;
  - defects the worker finds while fixing had no record;
  - it was unclear whether the last round needs a fresh auditor (it does: the fresh auditor found a P2 the first one
    had missed);
  - the last round's fixes were never re-audited, so 1.2.1 adds an optional fix-verification pass.

## Third review: the 1.2.1 release (4 Dec 2026)
- **Who:** a fresh, independent read-only auditor on a different model than the worker. It was given the source report
  of the handoff audit (verbatim), the tree rules and the diff.
- **Round 1, FINDINGS REMAIN:**

  | ID | Sev. | Finding | Fix |
  |---|---|---|---|
  | H-100 | P1 | The new fix-verification pass filed a *new* serious finding as residual risk while still allowing `CLEAN`, a loophole against the clean-round gate | protocol §4 and SKILL.md step 4: a new P0–P2 seen in the pass becomes a record and blocks `CLEAN`; only a new P3 is residual |
  | H-101 | P3 | The pass named no actor, so the worker could verify its own fixes | the pass is run by an auditor under rule 2; a pass by the worker does not count |
  | H-102 | P3 | This file's title still said 1.2.0, against the precedent of 1.1.1 | title and introduction updated |

  Also changed: the wording of ledger row 35's check (corrected in round 2, H-103).
- **Checked by the auditor with no finding:**
  - every number and attribution in the "Second use" section and in rows 32–41, against the source report;
  - the four protocol gaps, mapped one to one;
  - the tools and flags named in the new rows;
  - version strings, check_docs and privacy.
- **Round 2 (the same auditor; full current state), result: no open P0–P2.** This was an interim result, not
  the final one: under the rule this release adds, the last round needs a fresh auditor.
  - H-100, H-101 and H-102 were confirmed fixed and consistent across SKILL.md, protocol.md and CHANGELOG.
  - New P3, **H-103**: the round-1 rewording of row 35 named `prep/STOPPED_*.json`, which the tree uses only for
    lifted time caps, not for relaxed energy-guard limits. Fixed: row 35 now says that the tree has no archiving
    convention for a guard stop.
  - New P3, **H-104**: the "also changed" line above vouched for that rewording. Fixed with H-103.
  - The auditor noted that its round 2 was the last round but not by a fresh auditor, which is the rule this release
    adds. So a third round was run by a fresh auditor.
- **Round 3 (a fresh auditor given the contract, the scope and the ledger only), outcome FINDINGS REMAIN:**
  - Checked with no finding:
    - all 41 ledger rows (counted);
    - the attributions and tallies of rows 32–41 against the source report;
    - the tools, flags and stop-record kinds named in the new rows, incl. the per-segment binary checksum written by
      `run_trajectory.slurm`;
    - the consistency of the new rules across SKILL.md, protocol.md and CHANGELOG;
    - the H-100–H-104 fixes;
    - versions, check_docs and privacy.
  - **H-201 (P1):** the release's own review outcome was not recorded yet, although the version strings and the
    CHANGELOG already said 1.2.1 (maintainer guide §5 puts the outcome first).
    - The worker's rebuttal: the slot was reserved for round 3's own verdict.
    - The auditor did not accept it, so the finding is confirmed. Fixed by recording round 3 here and closing the
      review with the pass below.
  - **H-202 (P2):** round 2 was labelled CLEAN although it was not the final round. Confirmed and fixed: round 2 is
    now labelled interim.
- **Fix-verification pass (the same round-3 auditor, limited to H-201 and H-202; protocol §4), outcome CLEAN; scope:
  final fixes verified by a limited pass:**
  - Both findings were verified fixed: round 3's outcome is now recorded, and round 2 is no longer labelled CLEAN.
  - No new P0–P2.
  - One residual P3: H-201's disposition had to change from "refuted" to "confirmed". Done.
  - **Lesson for the next release** (ledger row and protocol §2 wording): the worker had written "refuted" before the
    auditor judged the rebuttal. The disposition is the auditor's call, recorded only after it re-checks the
    rebuttal (protocol §2); the worker records the rebuttal, not the verdict.
- **Tests on the 1.2.1 tree:**
  - `tests/run_all.sh --skip-needs none`: 54 passed, 0 failed, 1 skipped. The Renormalizer skip PASSES in its own
    environment, so 55 of 55.
  - `auqjob selftest`: 87 PASS.
  - check_docs PASS and privacy grep PASS (with private patterns), rerun after every later edit (Markdown only).

## Known limits
- hostility-review is validated on two reviews (above). Thresholds such as "full review from ≈ 1k core-h" are still
  general guidance.
- The rules without a shipped check (`failure_ledger.md`, last section) are in the maintainer guide §6 backlog.
- Licence and public release: as in `docs/RELEASE_1.1.md`.
