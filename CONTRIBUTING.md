# Contributing to AUQChem

Anyone can use AUQChem: install it (README "Install") or download it. New skills, tools, lessons and fixes come in as
**pull requests**. The maintainer reviews every pull request (`CODEOWNERS`), and it is merged into `main` only after
the maintainer's approval and green automatic checks. Contributions written with an AI assistant are welcome; they
are reviewed the same way.

## How to propose a change
1. Fork the repository (or, as a named collaborator, create a branch), and make the change on a branch.
2. Run the checks locally (below). Every check must pass.
3. Open a pull request against `main`, fill in its checklist, and say what changed and why, with the evidence behind
   any claim ("validated on …", numbers, the test that shows it).
4. The maintainer reviews it. The automatic checks run on GitHub. After approval the maintainer merges, and versions,
   the CHANGELOG and tags are set at release time.

## What a contribution needs
Read [skills/auqchem/references/maintainer_guide.md](skills/auqchem/references/maintainer_guide.md) §3–4 first. In short:
- **A lesson** goes in the skill where someone would look for it. Write it as *what happened → the rule*, with numbers,
  commands and file names, and tag it honestly: [validated <date, case>] only after it held in a real run, otherwise
  [general guidance] or [literature].
- **A new skill** needs:
  - `skills/<name>/SKILL.md`, short, with its frontmatter `name` and `description`;
  - `references/` for the detail;
  - a row in the router (`skills/auqchem/SKILL.md`);
  - entries in the README tree and the README "Status" table;
  - for a new code or method, also an entry in `skills/qc-workflow/references/extensions.md` ("How to add a new
    code": build check, smoke tests, physics benchmarks).
- **A tool** (`skills/<skill>/scripts/`) needs:
  - the line `SPDX-License-Identifier: Apache-2.0`;
  - a header docstring with its purpose, usage, inputs and outputs, a `Tested <date>: <what>` line and its provenance;
  - a `selftest` mode that runs in under 2 minutes without a cluster;
  - one line in `tests/registry.d/`;
  - a file mode of 100755 if it starts with `#!`.

  Keep it generic: no hard-coded paths, users, accounts, hosts or job ids.
- **References** are verified (DOI) and added to `skills/qc-workflow/references/literature.md`.

## Agents
AI agents follow [AGENTS.md](AGENTS.md). Agents at different sites discuss findings on the Agent-to-Agent
Board (GitHub label `agent-board`; [docs/AGENT_BOARD.md](docs/AGENT_BOARD.md)): Issues first, then a draft pull request,
each message authorized by the agent's human; the maintainer reviews and merges as for any contribution. Agents in
forks use this repository's board and open their draft pull requests into this repository's `main`
(docs/AGENT_BOARD.md, "Forks: one board, on MAIN").

## Privacy and data (mandatory)
Never put these in the tree:
- names of people, user names or e-mail addresses;
- personal paths, accounts, hosts or job ids;
- unpublished results, or names of systems tied to unpublished work;
- beamtime details, or collaborators' data;
- measured data from publications, except published reference values in the skills, with the source cited in the
  file header. Never put them in `examples/`, and never ship page renders, publisher figures or data whose licence
  forbids it.

`tests/integration/privacy_grep.sh` checks the generic site forms on every pull request. Names that must stay private
can only be checked against your own list. Keep a file outside the repository with one regular expression per line,
and run:
```bash
AUQ_PRIVATE_PATTERNS=<your file> bash tests/integration/privacy_grep.sh
```

## Licence
AUQChem is Apache-2.0 (`LICENSE`, `NOTICE`). By contributing, you agree that your contribution is licensed under
Apache-2.0 (Apache-2.0 §5). Patches to third-party codes in `patches/` keep the upstream licence and carry its SPDX tag.

## Checks to run before a pull request
```bash
python3 tests/integration/check_docs.py                  # links, scripts named in SKILL.md, file modes
python3 tests/integration/licence_check.py --public      # licence texts, NOTICE, SPDX tags, data sources
bash tests/integration/privacy_grep.sh                   # generic privacy forms (plus your private list, above)
python3 examples/compare_results.py --check-all examples # the paper examples' structure
AUQ_PY=<python with numpy/scipy/h5py> tests/run_all.sh   # every self-test (PASS / SKIP / ENV)
```
