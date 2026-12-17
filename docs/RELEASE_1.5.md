# AUQChem 1.5.0: release notes

What changed is in `CHANGELOG.md` (1.5.0). How to maintain the tree is in
`skills/auqchem/references/maintainer_guide.md`. This file records how 1.5 was verified.

## Content
The mctdh skill's second validated case, the pyrazine S2/S1 conical-intersection benchmark (4- and 24-mode models of
Raab, Worth, Meyer & Cederbaum 1999), run with open engines only: an exact HO-DVR propagator, a multi-set MCTDH
written from the equations of Beck et al. 2000 (the Heidelberg guide), Renormalizer TDVP-MPS and Renormalizer tree
tensor networks (the ML-MCTDH format). Two new self-tested tools (`vc_wavepacket.py`, `vc_renormalizer.py`), a new
reference (`benchmark_pyrazine.md`), lessons promoted to [validated] for the 4-mode case and 24-mode results tagged
[run 15 Dec 2026] with their convergence status.

## Verification
- **Science behind the [validated] tags** (a project outside the tree; numbers in `benchmark_pyrazine.md`):
  - 4 modes: exact reference converged in two primitive bases (983 040 and 2 304 000 amplitudes, agreement 4 × 10⁻⁵)
    and gated by the edge population; our MCTDH equals it to 2 × 10⁻¹⁰ with SPFs spanning the primitive basis;
    published curves reproduced within their own precision;
  - 24 modes: tree TN, MPS and own-MCTDH ladders against the digitized ML-MCTDH reference; open convergence items
    listed in the reference file.
- **The benchmark runs used the project versions of the engines;** the shipped tools reproduce them (exact: identical
  to 2 × 10⁻¹⁶; MCTDH: 4 × 10⁻⁶ over 10 fs), checked by the independent auditor.
- **Hostility review** (skills/hostility-review, full; a fresh read-only auditor on the release diff and on the project
  claims behind it): round 1 found 0 P0, 1 P1, 11 P2, 6 P3 (H-001 … H-018). Outcome: see "Hostility review" below.
- **Checks run for the release:** see "Checks" below.

## Hostility review
Full review (skills/hostility-review), three rounds by fresh read-only auditors, then a limited pass:
- **Round 1:** P0 0, P1 1, P2 11, P3 6. The P1: two "exact" reference curves (other published 4-mode models, used only
  to test whether a published curve was computed with them) failed the basis-edge gate; rerun in two larger bases
  each, comparisons redone. The P2s: claims stronger than the ladders (24-mode placement, spectrum ranking), missing
  run-to-run changes (M, dt, basis, CMF step), the experiment comparison, windows not clipped to the curve overlap,
  wording of the reference curves. All fixed with reruns or text changes.
- **Round 2:** 9 fixes verified, 8 partial; 4 new P2 (the 24-mode placement over 70–150 fs, an unreported internal
  check — |a| directly vs from a(2t) differ by 0.011–0.023 at 24 modes —, spectrum window, uncertainty statements)
  and 11 new P3. Fixed: the internal check is now computed for every run, written by `vc_renormalizer.py` and a
  lesson in SKILL.md.
- **Round 3** (cap): no new P0–P2; the 70–150 fs placement wording partial; 4 P3. Fixed.
- **Limited pass** (that wording alone): verified in all five places.
- **Outcome: CLEAN — final fixes verified by a limited pass.** One item is not a defect but the author's decision
  (maintainer guide §4): findings that are new from reproducing the published case stay in the project until the
  author decides; the tree carries only the generic lessons. Open.

## Public release (§5.1)
1. The author's go: not given for 1.5.0; no remote, no push. `public` is updated locally (item 8) and checked.
2. Sensitive-area review: not needed (the author's decision of 14 Dec 2026; the scope is unchanged, published
   benchmark only).
3. Licence: both new scripts carry `SPDX-License-Identifier: Apache-2.0`; `licence_check.py` PASS.
5. Third-party material: none added. The new reference quotes published numbers with their citations; the tools
   read the Hamiltonian from the user's operator file and ship no parameter data.

## Checks (15 Dec 2026, after the last fix wave)
- `tests/run_all.sh`: 58 passed, 0 failed, 11 skipped with the Renormalizer python (no matplotlib, pyscf, pillow,
  pymupdf); 65 passed, 0 failed, 4 skipped with a plotting python (no Renormalizer). Every test ran with at least one
  of them, except the two that need a SHARC or Molcas source tree (skipped as in earlier releases).
- `auqjob selftest`: 87 tests, 0 failed.
- `check_docs.py`: PASS. `licence_check.py`: PASS. `privacy_grep.sh` with the author's private patterns (plain and
  joined literals): PASS. After the tag, on the fresh check clone of `public`: `privacy_grep.sh --history` and
  `licence_check.py --public` (§5.1 item 8).


# AUQChem 1.5.1 (15 Dec 2026)

## Content
1. **case-studies:** lessons that lived only in a case file now sit in the
   skills (case-studies golden rules, qc-workflow agent conduct §9 and the gas-phase playbook, xray-spectroscopy
   K-edge and figure references), with their technical content and dates.
2. **The contribution kit:** CONTRIBUTING.md, `.github/` (CODEOWNERS, the PR checklist, `workflows/checks.yml`), and
   maintainer guide §5.2.
3. **The paper citation** (arXiv, placeholder identifier) in CITATION.cff, the README and examples/README.md.

## Publication (the author's decisions, 15 Dec 2026)
- **History:** the private GitHub repository is recreated and receives one fresh commit of v1.5.1 as its whole
  history.
- **The master copy:** from now on, GitHub `main` (§5.2).

## 1.5.2 (16 Dec 2026)
- **README:** new section "The tools: what they compute and how they work". It covers the shipped tools grouped by
  what they compute (`wavefunction_grid.py` for ELF/TDELF and charges first), links the seven `scripts_*.md`
  references, and describes only what each tool's docstring states.
- **case-studies:** the worked examples are labelled A–E, with the files renamed and every reference and validation
  tag following.
- **CI:** `actions/checkout@v7` and `actions/setup-python@v7`.
- **Checks:** check_docs, licence_check --public, privacy_grep with the private patterns, compare_results --check-all
  and run_all; GitHub Actions on `main`.

## 1.5.3 (17 Dec 2026)
- **examples:** the pyrazine S2/S1 conical-intersection further example (non-paper; P1–P3, P3 a fixed-M reproduction,
  not a converged answer), with the mctdh tree-shape pitfall. Merged from GitHub PR #1, the first PR under §5.2; the
  contributor branch was transplanted onto `main` under the noreply identity, with the tree unchanged.
- **Checks:**
  - check_docs, licence_check --public, privacy_grep with the private patterns, compare_results --check-all
    (6 cases) and run_all;
  - GitHub Actions on PR #1 and on `main`.

