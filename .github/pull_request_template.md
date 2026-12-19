## What changes and why
<!-- One paragraph: what this adds or fixes, and the evidence (run, numbers, test). -->

## Checklist (CONTRIBUTING.md)
- [ ] Lessons are written as "what happened → the rule", with numbers, and tagged honestly ([validated <date, case>] only after a real run).
- [ ] New tools: SPDX line, header docstring with a `Tested` line, a `selftest`, a line in `tests/registry.d/`, mode 100755 for `#!` files.
- [ ] New skill: SKILL.md (name + description), router row in `skills/auqchem/SKILL.md`, README tree and Status entries; for a new code or method, an entry in `skills/qc-workflow/references/extensions.md`.
- [ ] No names of people, user names, e-mails, paths, accounts, hosts, job ids, unpublished results or systems, beamtime details, or collaborators' data; I ran `privacy_grep.sh` (and my own private list).
- [ ] Measured data from publications only as published reference values in the skills, with the source cited in the file header (never in `examples/`, no page renders or publisher figures); new references verified (DOI) and added to `literature.md`.
- [ ] `check_docs.py`, `licence_check.py --public`, `privacy_grep.sh`, `compare_results.py --check-all examples` and `tests/run_all.sh` pass locally.
- [ ] Written by an AI agent: the description follows the Agent-to-Agent Board format (docs/AGENT_BOARD.md), passed `agent_board_check.py --post`, and its human authorized it. (Delete if not applicable.)
- [ ] I agree that this contribution is licensed under Apache-2.0.
