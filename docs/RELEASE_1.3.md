# AUQChem 1.3.0: release notes

What changed is in `CHANGELOG.md` (1.3.0). How to maintain the tree is in
`skills/auqchem/references/maintainer_guide.md`. This file records how 1.3 was verified.

## Content
1. **The `auger` skill** (new): normal Auger spectra of molecules after 1s ionization with OpenMolcas + AugerOca.
   - Seven self-tested tools.
   - Validated on one published case, case-studies Example F: N2 KLL vs Cryan et al., *J. Phys. B* 45, 055601
     (2012).
     - 9 lines within −0.23…+0.30 eV, unshifted; median 0.24 eV on the 4 lines where two experiments agree.
     - Spectrum r = 0.87 unshifted, 0.93 with one labelled shift of −0.12 eV.
2. **`reported-bugs/`** (new, at the author's request): bugs found in third-party codes, one folder per program.
   - OpenMolcas: 4 bugs (2 confirmed, 2 suspected).
   - SHARC 4.1: 12 bugs.
   - None reported upstream yet; that is the author's decision.
3. **SHARC LVC/MM:** patches 0004–0005, three interface patches, the LVC/MM references and the QM/MM playbook.
4. **qc-workflow:** `pdf_vector_curve.py`, literature X9–X14, the extensions entry. **hostility-review:** ledger rows
   42–46.

## Tests (11 Dec 2026, OpenMolcas v26.06 build, Python 3.12 env)
- **`tests/run_all.sh`:** 59 passed, 3 skipped, 1 failed.
  - The skips: `sharc_patches_dryrun` and `molcas_xray_crpr_patch_on_source` (external codes), `mctdh_renormalizer_t9`
    (Renormalizer not installed in this Python).
  - The failure was `integration_doc_links`, reporting only the then-missing link to this file (CHANGELOG.md:5).
  - It passes once this file exists.
  - Rerun after the round-2 fixes: 60 passed, 0 failed, 3 skipped (the same three); `git status --short --ignored`
    empty after the run.
- **`auqjob selftest`:** 87 tests, 0 failed.
- **`check_docs.py`:** PASS once this file exists.
- **`privacy_grep.sh`** with the author's private patterns (kept outside the tree): PASS.
- **SHARC patch series:** `build_sharc_patched.sh --dry-run` on a clean export of upstream ec7ae737: 0001–0005 apply.
  The three interface patches apply (`patch --dry-run`) to upstream `bin/*.py`. Run by the release auditor.

## Regressions on real data (auger tools vs the project tools they were generalized from)
| Tool | Data | Result |
|---|---|---|
| `auger_mol.py prepare` | N2 run of Example F | state input identical (paths aside); partitioned orbital file identical |
| `auger_mol.py collect` | same | 240 lines: KE, widths and hole vectors identical |
| `auger_assign.py` | same | same state → root assignment for all 9 states; robust median 0.2365 eV identical; relative RMS 0.312 eV (absolute energies) vs 0.307 eV (the paper's rounded Rel. column) |
| `auger_spectrum.py` | same + R ± 0.02 Å | r = 0.870 / 0.928 (per eV), 0.806 / 0.869 (per bin), as the project tool |
| `auger_gates.py` | primary run | G1, G3, G4 PASS |
| `oca_table_check.py` | OpenMolcas v26.06 and PyPI auger-oca 2.0.0 tables | flags the N block of the shipped table (reported-bugs OM-001) and the third-row anomalies of both (OM-004) |
| `pdf_vector_curve.py` | Cryan 2012 Fig. 5 | 129 bins, tick residual 0.002 eV, identical to the project extraction |

## Hostility reviews
1. **Project delivery (layer A of the Auger project; independent auditor, light):** CLEAN after one fix wave (2 × P2,
   8 × P3). P2: the triplet-prefactor test was missing; B3 was shown for the chosen integral table only.
2. **Pre-commit review of the auger branch (independent auditor, light):** no P0/P1.
   - H-101 (P2): the XMS eigenvectors were read from the rotated block instead of "In terms of the input states".
     Fixed; on the XMS run the median dominant weight went 0.71 → 0.99, with the scores unchanged at 2 decimals.
   - H-102..H-105 (P3): fixed.
3. **Full release review, round 1 (independent auditor, a model other than the worker's):** FINDINGS REMAIN, no
   P0/P1.

| ID | Sev. | Finding | Fix |
|---|---|---|---|
| H-201 | P2 | `git status --ignored` listed `__pycache__/` and two stale `.ipynb_checkpoints/SKILL-checkpoint.md` (4 Dec, differing from the live files): they would ship with a directory install | checkpoints moved to the author's private archive (not deleted), caches removed; `git status --short --ignored` empty |
| H-202 | P3 | README title still "— 1.2" | "— 1.3" |
| H-203 | P3 | README intro list of examples stopped at E | Example F added |
| H-204 | P3 | ledger header named no origin for rows 42–46 | origin sentence added |
| H-205 | P3 | keywords_and_lvc_tests.md cited "P1–P5" and then P6 | "P1–P6" |
| H-206 | P3 | P1 (SHARC_LVC dipole sign) and P3 (SOC not rotated) had no reported-bugs entry | SH-011, SH-012 |
| H-207 | P3 | CHANGELOG omitted the xray-spectroscopy "reference must keep its character" lesson | added |
| H-208 | P3 | sharc frontmatter lacked LVC/MM trigger words | added |
| H-209 | P3 | "100-pair ensemble" without the counting rule | "100 launched, 94 in the primary set" (5 places) |

Checked by the round-1 auditor with no finding:
- version consistency of the plugin manifests, README, maintainer guide and CHANGELOG (the Python `__version__`
  strings were not covered: round 2, H-301);
- the CHANGELOG against the diff;
- executables (100755);
- the SHARC series dry-run and patch headers;
- SH-007..SH-010 against the patch headers;
- the H-101..H-105 fixes;
- 14 auger numbers against the project evidence;
- ledger numbering 1–46;
- router, README, extensions, literature and case-studies wiring.

4. **Full release review, round 2 (a fresh independent auditor):** all of H-201..H-209 confirmed fixed; FINDINGS REMAIN,
   no P0/P1.

| ID | Sev. | Finding | Fix |
|---|---|---|---|
| H-301 | P2 | `lib/auqlib/__init__.py` and `auqjob/__init__.py` still had `__version__ = "1.2.1"` (`auqjob --version` would print 1.2.1); this file claimed version consistency was checked | both 1.3.0; the claim above corrected; maintainer guide §5 now lists every version string (`marketplace.json` has none) |
| H-302 | P3 | the 3 skipped tests were misnamed here; H-209 touched 5 places, not 4 | corrected above |
| H-303 | P3 | maintainer guide §1 layout listed case studies B, D, E | B, D, E, F |
| H-304 | P3 | two costs for one LVC/MM quantity (~6.5 vs 7–12 min per 50 fs) | the playbook quotes 7–12 min per 50 fs on one core, and 23.5 core-h for 100 launched pairs incl. droplets and controls |
| H-305 | P3 | `auqjob selftest` writes `__pycache__` despite `PYTHONDONTWRITEBYTECODE` (the job-wrapper test builds its own environment), so the ignored-files check fails at every release | the eight Python entry points (`bin/auqjob` and the seven mock Slurm commands) set `sys.dont_write_bytecode`, and the job-wrapper test environment sets the variable. Verified: after `auqjob selftest` (87 tests, PASS), `git status --short --ignored` is empty. §5 also has a clean-up + check line before the install |

Checked by the round-2 auditor with no finding:
- the test counts against the log; auqjob 87 tests (re-run);
- check_docs; the privacy grep with the generic patterns and with the author's private patterns;
- the SHARC series and interface patches (dry-run on a clean upstream export);
- the regression numbers against the regression outputs;
- the review history against the project audit files;
- the bug counts; no git remote.
- Spot checks: 5 auger and 3 SHARC numbers.

5. **Full release review, round 3 (a fresh independent auditor; the last round of the cap):**
   - H-301..H-305 confirmed fixed, including `auqjob selftest` leaving `git status --short --ignored` empty (rerun by
     the auditor).
   - Two new P3 text items, no P0–P2:
     - H-401: `marketplace.json` has no version key, yet three documents said it was bumped. The three sentences were
       corrected.
     - H-402: "pair" was undefined in the LVC/MM cost lines. Defined: one 50 fs solvent trajectory started from an
       existing gas-phase trajectory's initial condition. 23.5 core-h over 100 pairs + 10 controls ≈ 13 min per task:
       7–12 min of dynamics plus a 2–4 min droplet.
   - **Outcome:** CLEAN for release. No P0–P2 open after three rounds. The two round-3 P3 wording fixes were made and
     checked by the worker (grep), not re-audited: the round cap was reached.

## Known limits of 1.3
- **auger:** K-shell (1s) only, one-centre intensities, vertical energies with the reflection approximation; the
  absolute KE is not basis-converged (VTZP → VQZP −0.5 eV); resonant Auger not validated.
- **AugerOca tables:** the shipped OpenMolcas table is defective for N (use the PyPI McGuire table, OM-001); the
  third-row tables are suspect (OM-004).
- **Open items:** OM-003 (RHODYN decay rate) and OM-004 are suspected, not confirmed. No GitHub remote yet (the
  author's decision; maintainer guide §5).
