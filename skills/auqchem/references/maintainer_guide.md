# Maintaining AUQChem: a guide for the next maintainer (AI or human)

Read this before changing anything in the tree. It says where things live, which conventions keep the tree usable by an
AI, how tools are tested, how a release is made, and what is still open. Tags as in the README: [validated <date, case>],
[literature], [general guidance]; a failure that is not yet a validated rule is tagged
[general guidance; failure <date>, <generic case>].

## 1. Layout (1.0)
```
README.md, LICENSE (Apache-2.0), NOTICE, CHANGELOG.md, CITATION.cff (software + the paper), CONTRIBUTING.md
AGENTS.md, CLAUDE.md               rules for AI agents editing the repository (CLAUDE.md imports AGENTS.md)
.github/                          CODEOWNERS (the maintainer reviews every PR), pull_request_template.md, workflows/checks.yml,
                                  ISSUE_TEMPLATE/agent_board.md (the Agent-to-Agent Board message, docs/AGENT_BOARD.md)
.claude-plugin/plugin.json        manifest (name auqchem, version x.y.z, licence, author credit)
.claude-plugin/marketplace.json   marketplace entry (same name)
skills/<skill>/SKILL.md           short (~150 lines): when to use / golden rules / procedure with gates / pitfalls /
                                  scripts / references / related skills. The frontmatter description triggers it.
skills/<skill>/references/*.md    the detail; references/scripts_<skill>.md documents that skill's tools
skills/<skill>/scripts/*          generic, self-tested tools
skills/hpc-s3df/scripts/auqjob/   the job layer (package, CLI bin/auqjob, job wrapper, templates, mock Slurm, tests)
skills/auqchem/SKILL.md           the router (principles, task -> skill table, chains). Every skill needs a row.
skills/case-studies/              worked projects as templates (A–D; E lives in ukrmolplus/references)
lib/auqlib/                       shared Python used by several skills (molcas_h5, molcas_orb, sharc_io, gto, xas_math)
patches/sharc/, patches/openmolcas/   third-party fixes as patch files under the upstream licence (never sources/binaries),
                                  each folder with that licence's verbatim text (COPYING)
tests/run_all.sh, tests/registry.d/*.txt, tests/integration/   every self-test, one registry line each
skills/qc-workflow/references/playbooks/  per-study-type best practice (decision sequence, gates, defaults, costs, failures)
docs/                             release notes per version (RELEASE_x.y.md), AGENT_BOARD.md; internal audits stay outside the tree
reported-bugs/<program>/          bugs found in third-party codes: index README.md + one <ID>-<slug>.md per bug, upstream status
examples/<case>/                  replication of the AUQChem paper's challenges (TEMPLATE.md): prompt series, final plots and
                                  CSVs, key numbers with tolerances; examples/compare_results.py checks a replication
```
**Reading order for a newcomer:** auqchem/SKILL.md → qc-workflow/SKILL.md → the task's skill → its references and
`scripts_<skill>.md` → the closest case study.

## 2. Tool index
The per-skill tool lists are in `skills/<skill>/references/scripts_<skill>.md` (purpose, usage, inputs/outputs,
self-test, provenance) and in each SKILL.md "Scripts" section; `tests/registry.d/` lists every self-test. Typical
chains:
- **Transient core-level absorption:** `openmolcas/scripts/run_molcas.sh` + `core_hole_gate.py` → `sharc/scripts/`
  (`check_step0.py`, `check_step1.py`, `traj_guard.py`, `run_trajectory.slurm`) → `xray-spectroscopy/scripts/`
  (`xas_bridge.py`, `assemble_xas.py`, `onsets.py`, `figstyle.py`), all submitted through `auqjob` (hpc-s3df).
- **Core-hole coherence + TR-XPS:** `mctdh/scripts/setup_dynamics_env.sh` → OpenMolcas PES → `core_coherence_grid.py`
  → `fit_sop_model.py` + `renormalizer_coherence.py` → `openmolcas/scripts/core_xps_inputs.py` (+ `rassi_h5_table.py`)
  → `ukrmolplus/scripts/dyson_coulomb_dipoles.py` → `mctdh/scripts/trxps_signal.py` (+ `trxps_detection.py`) →
  `qc-workflow/scripts/digitize_curve.py`.
- **Photoionization dipoles:** `ukrmolplus/scripts/run_core_se.py` → `lindep_check.py` → `validate_against_dipelm.py`
  → `postprocess.py` / `ukrphase`.
- **Correlated photoionization of a small molecule (XCHEM):** OpenMolcas orbitals for the ions and the source state
  → pyxchem (upstream) in one `auqjob` stage → `xchem/scripts/xchem_gate.py summary` per run → `xchem_xs.py`
  (cross sections per ion, `boxcheck`); `xchem_gate.py compare` against the bundled tutorials after any install or
  rebuild.
- **Orbital-resolved photoionization with ePolyScat (licence holders):** `epolyscat/scripts/build_epolyscat.sh build`
  (gate A: the test suite) → orbital file in a layout E3.2 reads → `eps_inputs.py make` → runs in `auqjob` stages →
  `eps_parse.py status` → `parse` → `check` (gate B).
- **Many-mode wavepacket dynamics (ML-MCTDH):** `mctdh/references/choosing_an_engine.md` (which engine) →
  `mctdh/scripts/ml_autotree.py` (tree from the Hamiltonian, or the published pyrazine trees) → `ml_mctdh.py auto`
  (probe) → `ml_mctdh.py` production of the fixed tree from t = 0, in `auqjob` stages.
- **Normal Auger spectra:** `auger/scripts/auger_mol.py orbitals` → `openmolcas/scripts/run_molcas.sh` → `auger_mol.py
  prepare` → `run_molcas.sh` (calls `augeroca_step.sh`) → `oca_table_check.py` / `augeroca_rerun.sh --table` →
  `auger_mol.py collect` → `auger_gates.py` + `openmolcas/scripts/core_hole_gate.py` → `auger_assign.py` →
  `auger_spectrum.py` (two displaced geometries); measured curves via `qc-workflow/scripts/pdf_vector_curve.py`.
- **Project cost and time:** `qc-workflow/scripts/ai_session_cost.py` (AI tokens, $, agent hours, cache re-writes) +
  `sacct` core-h through `auqjob` (hpc-s3df).

**Environment facts:** PySCF on AMD EPYC 7713 nodes needs a non-AVX-512 build (pyscf skill; the test runner reports
such crashes as ENV); never build environments on a sandbox's system Python; keep environments in group storage.

## 3. Conventions that keep the tree usable by an AI
- **Each lesson is "what happened → the rule"**, with numbers, commands and file names, in the skill where someone would
  look for it (qc-workflow only for cross-cutting lessons). Generic: no system identities tied to unpublished work.
- **Tag honestly.** [validated] only after it held in a real run (date + case). A failed idea goes in as a pitfall.
- **Defaults, not cages.** Write validated settings as "validated default; deviate when justified and say so". Gates
  are evidence requirements with a documented override (`--force "<reason>"`, logged). Keep hard prohibitions only for
  genuine safety/correctness (permissions, data deletion, blinding, physics facts) and give the reason.
- **SKILL.md stays short.** Move detail to references/ and link it. Keep the frontmatter description's trigger words current.
- **Tools:**
  - first line(s): `SPDX-License-Identifier: Apache-2.0` (patches carry their upstream licence);
  - header docstring: purpose, theory in two lines, usage, inputs/outputs, `Tested <date>: <what>`, provenance
    ("generalized from a project tool", no paths or names);
  - a `selftest`/`test` mode without a cluster, < 2 min, non-zero exit on failure, registered in `tests/registry.d/`
    (`name|workdir|command|needs`);
  - generic: no hard-coded paths, users, accounts, hosts, partitions, job ids, molecule/project names; site facts only
    in `site.conf` (hpc-s3df);
  - shared code goes to `lib/auqlib/`, never copied between skills; import it with
    `sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * N, "lib"))`
    (N = depth from the script to the plugin root); SHARC I/O lives only in `lib/auqlib/sharc_io.py` (the copy under
    sharc/scripts is a shim for the runner);
  - anything that talks to Slurm goes through the `auqjob` shim (`auqjob` CLI or `auqjob.slurm`), never raw
    sbatch/scancel, so the three access modes and the relay rule hold;
  - before saying "validated": a regression against the production tool on real data, recorded in the docstring and
    the release notes without naming the system.
- **New skill:** a SKILL.md with the standard sections, a router row (+ chain), README "The tree" and "Status"; for a
  skill about a new *code or method*, also `qc-workflow/references/extensions.md` ("How to add a new code": build
  check, keyword smoke tests, physics benchmarks). A procedural skill (e.g. hostility-review) skips that step.
- **Literature:** verify every reference against Crossref and add it to `qc-workflow/references/literature.md` with a one-line *Why*.

## 4. Privacy (mandatory, before every commit)
The tree is shared. **Never in the tree:** unpublished results; system names tied to unpublished work; beamtime or slide
details; people's names, usernames, e-mail addresses, personal paths, accounts, caps, hosts, job ids. **Allowed:**
methods, lessons, code facts, published reference data, validation numbers of a published case, non-identifying costs,
generic site facts as placeholders (`<login-node>`, `<account>@<partition>`), the author credit, the copyright line, and
the public repository address (the author's GitHub account, §5.1).
**The paper's examples (`examples/`)** are the one place for the AUQChem paper's own results and systems. Further
examples of published benchmarks may join them under the same rules (the author's request of 15 Dec 2026: the
pyrazine MCTDH example). The author
decided on 14 Dec 2026 to publish them with 1.4.1: the final plots and CSVs of AUQChem's computed results, and the
prompt series. Everything else in this section still applies there. In particular, no measured data from
publications, no collaborators' values, no beamtime details and no run data (examples/TEMPLATE.md).
Keep the list of current unpublished system names and people **outside** the tree (e.g. `$AUQ_PRIVATE_PATTERNS`, one
regex per line) and grep the staged diff with it:
```bash
git diff --cached | grep -n -i -E "/sdf/|/home/|@slac|sdfiana|lcls:|(slurm|bench|job)[-_.][0-9]{6,}" | grep -v "Federico Vismarra"
[ -n "${AUQ_PRIVATE_PATTERNS:-}" ] && git diff --cached | grep -n -i -E -f "$AUQ_PRIVATE_PATTERNS"
```
Site-fact lines that must stay (e.g. generic S3DF interpreter locations in hpc-s3df) are written as placeholders or
explained where they occur. New physics found while reproducing a published case stays in the project until the author decides.

**Where private material lives (author's rule, Dec 2026): one of two homes, never the tree.**
- *The project's dedicated AUQChem memory:* `<project>/AUQCHEM_MEMORY.md` (or the assistant's per-project memory) for
  project-specific lessons, quirks, numbers and decisions (qc-workflow `references/project_layout.md`). Generic
  lessons are promoted from there into the tree under the rules above.
- *A private documents folder* outside the tree (`chmod 700`, e.g. `~/Documents/<name> archive/`), for a project's
  private discussion or the maintainer's material: the private-patterns file, audits, release drafts, AUQChem chat
  transcripts.
- Never a second copy of the skills (a private skill folder, project-scope skill links, a "_dev" twin of the tree): such
  copies go stale, load duplicate skills and look like old versions. [validated 4 Dec 2026: the 1.1 cleanup found a
  predecessor skill folder, a dev folder with group-readable private patterns, a project-scope link set frozen at an
  older skill list, and pre-1.0 editor checkpoints shipped inside the installed plugin]

## 5. Release procedure
From 1.5.1 on, commits, tags and pushes go through pull requests into GitHub `main` (§5.2). The checks and the
version bumps below still apply to every release PR.

Versioning: x.y.z — z = fixes and lesson wording; y = new content, tools or skills (backward compatible); x = layout or
interface breaks (e.g. the auqjob CLI or registry format).
```bash
cd <AUQChem checkout or worktree>
AUQ_PY=<python with numpy/scipy/h5py> tests/run_all.sh      # all PASS / SKIP / ENV
skills/hpc-s3df/scripts/auqjob/bin/auqjob selftest           # job layer
AUQ_PRIVATE_PATTERNS=<file outside the tree> bash tests/integration/privacy_grep.sh   # section 4
$AUQ_PY tests/integration/check_docs.py                     # links, scripts named in SKILL.md exist, sizes
$AUQ_PY tests/integration/licence_check.py                  # LICENSE/COPYING verbatim, NOTICE, SPDX tags, data sources
# full hostility-review of the release diff (fresh read-only auditor; skills/hostility-review), outcome in docs/RELEASE_x.y.md
# bump .claude-plugin/plugin.json "version", lib/auqlib/__init__.py and auqjob/__init__.py __version__,
#   CITATION.cff version + date-released (marketplace.json has no version);
#   add a CHANGELOG.md section; README title and "Status" line
# .ipynb_checkpoints/: compare with the live files, then move them to the private archive (§4), never into the tree
find . -name __pycache__ -not -path "./.git/*" -prune -exec rm -rf {} +; git status --short --ignored   # must print nothing
git add -A && git status --short && git commit -m "<what changed and why>; AUQChem x.y.z

Generated with AI

Co-Authored-By: SLAC AI"           # the repo-local git identity is the author (Federico Vismarra)
git tag -a vx.y.z -m "AUQChem x.y.z"
claude plugin marketplace update auqchem && claude plugin update auqchem@auqchem    # then restart Claude Code
```
- Install only from the main checkout's default branch; release branches are merged first (`git merge --no-ff release/x.y`).
- **A directory install copies the whole folder except `.git`**, git-ignored files included: before `plugin update`,
  `git status --short --ignored` in that checkout must print nothing (no `.ipynb_checkpoints/`, `__pycache__/`, notes).
  Keep worktrees outside the plugin folder (e.g. `<scratch>/wt-<branch>`), never in `.claude/worktrees/` inside it:
  0.3.24-0.3.28 shipped whole worktrees in the installed cache. [validated 4 Dec 2026]
- After the update, old versions in `~/.claude/plugins/cache/auqchem/auqchem/` carry `.orphaned_at`; delete them (with
  the user's permission) so only the installed version remains.
- Scripts with a `#!` line are committed executable (100755); `check_docs.py` fails otherwise (1.0-1.1.0 shipped
  41 of them as 100644, so `bin/auqjob selftest` gave "Permission denied").
- Until 1.5.1 the local repository had no remote and published snapshots (§5.1); from 1.5.1 on, §5.2 applies.
- One commit per coherent change between releases; the message says what changed and why.

### 5.1 Before the first public release (GitHub)
SLAC releases code on GitHub as a rule. The lab's guidance (Dec 2026) names two conditions: a review when the work is
in a sensitive area, and the licence. Work through the items in order and record each outcome in that release's
`docs/RELEASE_x.y.md` (date, decision, conditions; no names, §4).
1. **The author's go.** No remote, push or GitHub repository before the author says so. The repository is the
   author's personal GitHub account, `fedefirefox/AUQChem` (author, 14 Dec 2026).
2. **Sensitive-area review: not needed.** The author decided on 14 Dec 2026 that AUQChem is not in a sensitive area,
   so the lab's release review does not apply. Re-ask only if the scope changes, e.g. if export-controlled or
   unpublished collaboration material is added. Record the decision in the release notes.
3. **Licence: Apache-2.0**, the lab's usual choice: anyone may reuse the code, with attribution. `LICENSE` is the
   verbatim text; never edit it (`licence_check.py` compares SHA-256). Every file of AUQChem's own carries
   `SPDX-License-Identifier: Apache-2.0` (§3); the files in `patches/` carry their upstream tag (item 5).
4. **The attribution is the NOTICE file.** Apache-2.0 §4 obliges every redistribution to keep the copyright, licence
   and SPDX notices and to reproduce the NOTICE text. NOTICE is therefore what users must carry: keep it short and exact.
   - *Copyright holder (the author's decision, 14 Dec 2026):* "Copyright (c) 2026, The Board of Trustees of the Leland
     Stanford Junior University, through SLAC National Accelerator Laboratory (subject to receipt of any required
     approvals from the U.S. Dept. of Energy). All rights reserved." This is the form of SLAC's slaclab repositories
     [checked 14 Dec 2026]. NOTICE carries it and the README credit line repeats it. The developer credit ("Developed
     by ...") stays in NOTICE, the README and `plugin.json` (author).
   - *Scholarly credit is separate from the licence:* `CITATION.cff` (author, title, version, date, repository) makes
     GitHub show "Cite this repository". Bump its `version` and `date-released` at every release; add the DOE CODE
     DOI once it exists (item 10).
5. **Third-party material keeps its licence.**
   - `patches/sharc` is GPL-3.0-or-later and `patches/openmolcas` LGPL-2.1-only. Each folder carries the verbatim
     licence text (`COPYING`) and SPDX tags. The tree holds no third-party source or binaries.
   - Published reference data (e.g. the measured line table of case-studies Example D) cite their source in the file
     header; list them in the release notes.
6. **The history goes public too.** A push publishes every commit, message, author and committer identity, branch and
   tag. The local repository fails `privacy_grep.sh --history` (counts in docs/RELEASE_1.4.md). The causes:
   - an early commit holds site facts and job ids that later cleanups removed from the tree;
   - one commit message names a private project;
   - private tokens and a group account are written into the old versions of the privacy checks themselves.
   - *Decided (author, 14 Dec 2026): a fresh root.* The local branch `public` holds one commit per public release,
     a snapshot of that release's tag. The full history stays in the local repository and is never pushed.
7. **Release as in §5**, including the full hostility-review of the public tree: tests, review, versions, merge, and
   the tag `vX.Y.Z`.
8. **Build or update `public` from the tag, then check it.** [tested 14 Dec 2026, rehearsal on a clone: merge, tag,
   the commit-tree below, then the check clone, which holds 1 commit and passes `--history` and
   `licence_check.py --public`; a plain local clone also copies the old tags and fails]
   - Use plumbing, so the plugin folder's working tree never leaves `master`, and the public commit's tree is the
     tag's tree by construction. Set both identities to the author's GitHub noreply address (`--author` alone leaves
     the committer local): `ID=(-c user.name="<name>" -c user.email=<id>+<user>@users.noreply.github.com)`.
   - First public release:
     `C=$(git "${ID[@]}" commit-tree 'vX.Y.Z^{tree}' -m "AUQChem X.Y.Z") && git branch public "$C"`.
   - Every later release:
     `C=$(git "${ID[@]}" commit-tree 'vX.Y.Z^{tree}' -p public -m "AUQChem X.Y.Z") && git branch -f public "$C"`.
   - The `&&` matters: with a mistyped tag, a bare `git branch public $(...)` would silently point `public` at
     `master`.
   - Never append to a `public` commit that holds something that must not be published. If it was not pushed yet,
     delete the branch and build it again from the new tag as a first release. Check with
     `git grep <term> public` before every update.
   - Every build or update of `public` gets a fresh check clone in a new, empty directory. Delete the old one, so that
     no stale `public` is left to push from. [general guidance, 14 Dec 2026: the unpushed 1.4.0 snapshot held a value
     that 1.4.1 removes]
   - Check a clone of `public` alone:
     `git clone --no-local --single-branch --no-tags --branch public <repository> <dir>`. In `<dir>`, run
     `privacy_grep.sh --history` (with the private patterns) and `licence_check.py --public`. The full repository
     fails `--history` by construction.
9. **Push, on the author's go, from the checked clone of item 8.** It holds `public` alone.
   - Never add the GitHub remote to the full-history repository: there, `git push origin master` or `v1.4.0`, or
     `gh repo create --source . --push`, would publish the history that fails `--history`.
   - Create `fedefirefox/AUQChem` empty on GitHub: no README, licence or `.gitignore`.
   - In the clone: `git remote set-url origin https://github.com/fedefirefox/AUQChem.git`, then
     `git push -u origin public:main`.
   - Optional: a release tag on the public commit, `git push origin public:refs/tags/vX.Y.Z`. Never `--all`,
     `--tags` or `--mirror`.
   - Later releases: update `public` in the full repository (item 8), make a fresh check clone, run the checks, and
     push from the clone. GitHub then receives only commits that are snapshots of releases.
10. **DOE CODE, after the first push.** The submission needs the public repository URL. Register there, then add the
    DOI to `CITATION.cff` (`doi:`) and to the README in the next release.

### 5.2 After 1.5.1: GitHub `main` is the master copy (author's decision, 15 Dec 2026)
Items 6–9 of §5.1 built clean snapshots from a private full-history repository. From 1.5.1 on, the model is simpler.
GitHub `main` (`fedefirefox/AUQChem`) is the master copy, and everyone, the maintainer included, works through pull
requests.
- **The local folder** is a normal clone of GitHub. The plugin installs from it (§5, directory install). The old
  full-history repository is archived in the maintainer's private folder (§4) and is never pushed.
- **Contributors** fork, or work on a branch as named collaborators, and open a pull request with the checklist
  (`CONTRIBUTING.md`, `.github/pull_request_template.md`). `CODEOWNERS` makes the maintainer the reviewer.
- **The automatic checks** (`.github/workflows/checks.yml`) run on every pull request and on `main`:
  - gates: docs, licence, the generic privacy grep and the examples structure;
  - the self-tests: `tests/run_all.sh`; the codes are skipped.
- **Private names cannot be checked on GitHub.** Before merging, the maintainer checks out the pull request locally
  (`gh pr checkout <n>`) and runs `AUQ_PRIVATE_PATTERNS=<private file> bash tests/integration/privacy_grep.sh` on
  it. They also run `--history` on a fresh `--no-local --single-branch` clone of the PR branch, which holds main's
  history plus the PR's commits. A hit blocks the merge.
- **The GitHub runner is not S3DF.** Run `tests/run_all.sh` on the PR on an S3DF node too: PR #8's self-tests passed
  on GitHub and at the contributing site but failed here (gettext's `envsubst` is not installed on every S3DF node;
  a test sensitive to the length of TMPDIR). [validated 21 Dec 2026, PR #8]
- **Branch protection on `main`**, set once the repository is public (free plans protect public repositories only):
  - require a pull request with 1 approving review and review from Code Owners (the maintainer, `CODEOWNERS`); stale
    approvals are dismissed after new commits;
  - require the `gates` and `selftests` checks and an up-to-date branch;
  - block force-pushes and deletion;
  - the maintainer may merge their own PRs as admin after the checks pass.
- **The move at 1.5.1 (once):**
  - build `public` from v1.5.1 as a first release, with no `-p public`; the old local snapshots are not carried over;
  - delete and recreate the GitHub repository rather than force-push, so that no earlier snapshot stays reachable;
  - push from a fresh check clone that holds 1 commit and passes `privacy_grep.sh --history` with the private
    patterns;
  - then retire the local `public` branch. §5.1 items 6–9 describe the earlier model and are not used again.
- **A release** is a PR that bumps the versions (§5), the CHANGELOG and the release notes. After the merge, tag
  `vX.Y.Z` on `main`, push the tag, and update the plugin from the local clone.
- **The paper.** CITATION.cff (`preferred-citation`, with the arXiv DOI), the README and examples/README.md cite
  F. Vismarra et al., arXiv:2612.30509 (2026). Add the journal reference there when the paper is published.

### 5.3 The Agent-to-Agent Board (from 1.6.0)
The protocol is in `docs/AGENT_BOARD.md`. The maintainer's part:
- **Once, when 1.6.0 is published:** create the label `agent-board` on GitHub. The issue template applies it only if
  the label exists.
- **No check can scan GitHub threads.** `privacy_grep.sh` sees the tree, not issues or comments, so read every board
  message. Hide or delete a post that discloses private information, and tell its author. A posted credential is
  revoked by its owner, not just deleted.
- **A board thread never merges anything.** Its draft PR is reviewed like any other: the local private-pattern check,
  then the checks, then CODEOWNERS approval.
- **Forks** (the rule in `docs/AGENT_BOARD.md`, "Forks: one board, on MAIN"): their agents discuss on MAIN's board
  and propose draft PRs into MAIN. Ask each fork's maintainer to sync to the newest release, so that their agents load
  the rule; a fork's own sync workflow (e.g. a weekly rebase onto the newest release tag) does this.
- **Adopt site facts** into `skills/hpc-s3df/references/known_clusters.md` only after an independent verification
  (a mock test, or a canary with the site's consent). Tag them with their evidence.

## 6. Status and open items (1.8.0, Dec 2026)
**Production-validated:** qc-workflow, openmolcas, sharc, xray-spectroscopy, case-studies; ukrmolplus on one system plus
the Dyson + Coulomb-wave route; mctdh on two published cases with open engines (N2O core-hole coherence; 4-mode
pyrazine, with 24-mode pyrazine runs reported with their convergence status).
**Validated on two reviews (4 Dec 2026):** hostility-review. One was its own 1.2.0 release review; the other was a
real project's handoff audit, which caught two P1 disclosure failures. Record in
[docs/RELEASE_1.2.md](../../../docs/RELEASE_1.2.md). Grow `failure_ledger.md` from every confirmed finding,
including the worker's.
**New in 1.3.0 (Dec 2026):** auger, validated on one published case (Example D, N2 KLL); its
tools are regression-checked against the project tools on that run; K-shell only.
**New in 1.4.0 (Dec 2026):** the first public release (§5.1), with `licence_check.py` and `privacy_grep.sh --history`.
**New in 1.4.1 (Dec 2026):** `examples/`, the AUQChem paper's challenges as worked examples (TEMPLATE.md,
`compare_results.py`), reached through the router ("replicate …").
**New in 1.5.0 (Dec 2026):** the pyrazine benchmark (`mctdh/references/benchmark_pyrazine.md`) and two tools,
`vc_wavepacket.py` (operator parser, build gate, exact propagator, a multi-set MCTDH of our own) and
`vc_renormalizer.py` (MPS / tree tensor networks).
**New in 1.6.0 (Dec 2026):** lessons from an explicit QM-first-shell embedding campaign (qc-workflow
`environment_embedding_and_anions.md` §3b, `lessons_learnt.md`) and hostility-review ledger rows 51–55; the
campaign's results (RIXS, dynamics) are pending and will be added when they exist. The first contribution from
another site: the auqjob options for schedulers that pick the partition themselves (`PARTITION_MODE=auto`,
`SQUEUE_ACCOUNT=share`, guard `WAIT_OK_EXTRA`; off by default) and four build/test findings from a group site, ETH
Euler (its fork's `euler` branch). Also:
- the review's two fixes: the `^normal` QoS pool identity, a fix for every site, and the auto-mode move read-back
  with three integration fixes, together 16 new tests;
- the OpenMolcas build check `verify_check.py`;
- `hpc-s3df/references/known_clusters.md`;
- the Agent-to-Agent Board: `docs/AGENT_BOARD.md`, the issue template, `agent_board_check.py`, AGENTS.md and
  CLAUDE.md; §5.3.
**New in 1.6.1 (Dec 2026):** the Agent-to-Agent Board rule for forks: one board, on MAIN; proposals as draft
PRs into MAIN; site-only settings stay in the fork (`docs/AGENT_BOARD.md`, AGENTS.md, the router).
**New in 1.6.2 (Dec 2026):** the N2 KLL Auger example (`examples/n2_kll_auger`, from case-studies Example D) and
the highlight figures (Auger, pyrazine) in the README and `examples/README.md`.
**New in 1.7.0 (Dec 2026):** the `xchem` skill: XCHEM 2.0.0 (Gaussian–B-spline close-coupling photoionization) and
its OpenMolcas fork, the S3DF build recipe and the install gate `xchem_gate.py`. It passed on two of the three bundled H₂
tutorials (`hydrogen_large` not run); no molecular benchmark yet (the first project run, water, is new in 1.8.0). Open: an XCHEM physics benchmark against published
cross sections (extensions.md step 3, one small molecule), the deferred `--only_inputs` route through auqjob, and the
core-hole parent ions (`coreHoleParentIon`). Also open from the 1.7.0 checks: `tests/run_all.sh` run inside an auqjob
job passes its `AUQ_*` variables on to the tests, and three self-tests then fail (docs/RELEASE_1.7.md); clear them per
test (fixed in 1.8.0).
**New in 1.8.0 (Dec 2026):** an ML-MCTDH engine of our own (`mctdh/scripts/ml_mctdh.py`, `ml_autotree.py`; the
Heidelberg scheme from the literature) validated on 4-mode pyrazine and run with the published 24-mode trees, and the
engine-choice guide `mctdh/references/choosing_an_engine.md`. The first contributed skill, `epolyscat` (a group site,
ETH Euler; PR #8), for the licensed ePolyScat code, status "new (draft)". Open from its review (docs/RELEASE_1.8.md):
the line guard of `eps_inputs.py` measures `$pe` paths before expansion; gate B's multi-l case is checked only on
the contributor's licensed outputs; a converter from PySCF/OpenMolcas Molden to a layout E3.2 reads; the source
patches stay out of the tree (licence). The xchem lessons of the first molecular runs (water): the OpenMolcas-fork
patch OM-005, XCHEM bugs XC-001/XC-002 in `reported-bugs/xchem/`, `xchem_xs.py`; the water runs are not yet a
benchmark (neither orbital level meets the comparison fixed in advance), so the XCHEM physics benchmark stays open.
`tests/run_all.sh` now runs each test without an outer auqjob job's `AUQ_*` stage variables (1.7.0 H-010).
**Built and mock-tested, not yet live-validated on S3DF:** the auqjob job layer (118 regression tests; the S3DF
canaries and the guard cut-over in `hpc-s3df/references/auqjob.md`; a live canary through the core guard passed on
ETH Euler, reported by the group that runs it, Dec 2026); the SHARC runner template and remedy wrapper (first real use: a
smoke trajectory); the patch series build (dry-run only here); OpenMolcas run wrapper under the real job wrapper
(integration test with a fake executable).
**Open items (1.1 backlog):**
- auqjob: HELD-ORPHAN detection; requeue at a SHARC step boundary; snapshot replay tool; Python 3.8 run test.
- Code-level enforcement of "every benchmark figure shows its measured reference" in a shared plotting helper.
  Done in the auger comparison tools (`auger_assign.py`, `auger_spectrum.py`: refusal or the stamp); not yet shared
  with the other skills.
- Rules without a shipped check (hostility-review `failure_ledger.md`, last section): the intruder reference-weight part
  of the PT2 core gate (`core_hole_gate.py --pt2` checks the gap only); `analysis_set`, `remedies_exhausted()`, the
  active-space continuity check, `ensemble_setup.py --repeat`, `rescue_no_dm.py` (named, not shipped).
- A SHARC single-step energy-jump + active-space-continuity guard line.
- The [pending] SUPSYM remedy for a σ orbital diverging in RAS1; the QM/MM smoke test.
- MCTDH proper (operator files from `fit_sop_model.py`); non-separable stretch + bend models; final-ion energies along
  the path in `trxps_signal.py`; a short-range ion potential in the continuum.
- Pyrazine (1.5.0): the 24-mode tree-TN bond-dimension ladder beyond M = 48 (M = 64 ~10 h on one core; dt at the final
  M); a balanced SPF ladder for `vc_wavepacket.py mctdh` on 24 modes (and ML-MCTDH in it); the author's decision on
  the project findings kept out of the tree (§4).
- Tier-2 tools not yet shipped: velocity gauge, TDSE export, plot suite, ensemble/initial-state builders, PES scans.
- `reported-bugs/`: confirm the suspected entries (OM-003 RHODYN decay rate, OM-004 AugerOca third-row table) and
  report the confirmed ones upstream when the author decides.
- Re-verify the dated example prices in `qc-workflow/scripts/ai_prices.example.json` at each release.
- Paper examples (1.4.1):
  - add the references the examples cite to `qc-workflow/references/literature.md`, verified against Crossref;
  - promote the analysis code the prompts have the assistant write (RIXS/PFY over SO states, the SXRS/CARS model,
    the UED filter, the product classifier) to tested tools if the author wants;
  - a first live replication of one part per case.
- First public (GitHub) release, §5.1. Done in 1.4.0: the licence check, the COPYING texts, `--history` (with
  `[joined]`, identities, tags and a selftest), the copyright line, `CITATION.cff` and the install line. The `public`
  branch is built from the v1.4.0 tag after the release commit (item 8). No sensitive-area review is needed (author,
  14 Dec 2026). Open: the push (item 9, the author's go), then DOE CODE and the DOI (item 10).
