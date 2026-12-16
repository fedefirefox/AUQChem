# Project folder layout and the results folder [validated 13–17 Nov 2026; reused for a new project]

One layout for every simulation project, so the user always finds results, status and the next action in the same
place. It is the layout of a validated production pipeline; new projects copy it instead of inventing one.

```text
<project>/
  commandNOW.sh        the ONE action the user runs next (dated header: what, cost, what follows); old ones -> logs/
  launch.sh status.sh  optional thin wrappers: `auqjob submit <stage>` (cluster gates) | `auqjob status` (one
                       screen, gate PASS per stage, one "Next:" line); see hpc-s3df references/auqjob.md
  QUICKSTART.md        table "you want -> run/look at", incl. "where the figures appear"
  METHOD.md            exact level of theory, every shift/approximation (updated at each gate)
  STRATEGY.md / PLAN.md  ranked routes, stages, gates, compute estimates
  PROGRESS.md          short state machine (stage, job ids, costs, next action) - for agent restarts
  DECISIONS.md         append-only decision log: true timestamps, evidence, what was decided and by whom
  COST_TO_FINISH.md    per stage: tasks x cores x wall (measured or extrapolated, marked), options with costs
  GOAL_AUDIT.md        the user's goal sentence checked item by item (done / gap -> action / who decides)
  AUQCHEM_MEMORY.md    the project's dedicated AUQChem memory: project-specific lessons, quirks, numbers, decisions
                       (private to the project; generic lessons are promoted to the shared tree)
  config/              stages.ini (the auqjob manifest: est_h, phases, restart, marker, gate per stage),
                       site.sh (project settings only; program paths come from site.conf / the software root), project.yaml, other settings
  inputs/              start geometries, measured pump spectrum, anything the stages read
  slurm/               NN_<stage>.slurm (source $AUQ_JOB_SH; auq_begin ... auq_end)
  tools/               all code (stage drivers, parsers, figures.py, results/analysis layer)
  work/NN_<stage>/     job outputs, one folder per stage, numbered like the slurm scripts
  run/                 per-job records written by the job wrapper (<key>.json, .hb, .progress, .end.json)
  logs/                Slurm .out files, jobs.jsonl (the submit ledger), commandNOW.d/ (versioned commandNOW
                       copies with run-once tokens), auqjob.log
  tests/               local code tests (seconds-scale, toy systems), mock-Slurm sandboxes
  experiment/          measured data as delivered + the experimentalists' processing (blind projects: empty
                       until the freeze)
  analysis/
    <MOL>_results.ipynb   built by build_notebook.py; only plots/tables, renders without a kernel
    build_notebook.py
    figures/              numbered global figures NNx_<topic>.png + .pdf + .csv (table view)
      README.md           figure index: figure -> tool -> stage -> content
      physics.md          interpretation: short answer first, method per figure, caveats
      trajectories/<name>/  per-trajectory figures and movies
```
Never per project: copies of shared builds (OpenMolcas, SHARC, UKRmol+, patched variants). They live once under the
software root (hpc-s3df [software_root.md](../../hpc-s3df/references/software_root.md)). Allowed: the project's own
Python env in `env/` (pinned).
Optional per project: `audit/` (blinding, failures, interface issues, hostility-review reports
`REVIEW_<date>_<moment>.md`),
`methods/` (preregistration), `frozen/`, `comparison/` (post-unblinding only).

## Rules
- **Figures appear automatically:** every stage ends with `tools/figures.py <kind>` and `build_notebook.py`, so the
  user sees a finished stage without asking. A failing figure never fails the stage (log it, continue).
- **Numbering by topic, fixed early** (e.g. 1 benchmarks, 2 absorption/initial conditions, 3 populations,
  4 structure/products, 5 observable, 6 movies) and written in `figures/README.md`; never renumber published figures.
- **Every figure ships its data** (`.csv`) and a PDF; theory and measurement are processed the same way
  (xray-spectroscopy figures_and_deliverables.md for spectra).
- **Rasterize large maps in PDFs** (`rasterized=True`): vector maps made PDF writing the slowest step. [validated 18 Nov 2026]
- **`analysis/figures/` holds global results only;** per-trajectory output goes to `figures/trajectories/<name>/`.
- **Stage folders are numbered like the stages** (`slurm/02_fc.slurm` -> `work/02_fc/`), each with a
  machine-written `summary.md` that the notebook embeds.
- **The notebook only plots** - numbers come from `tools/` - so it can be rebuilt any time by a job.
- When adapting an older project, move with `git mv` and update path references in one commit.
- **One live `commandNOW.sh` per project.** It carries a date and a version in its header, every step with a one-line
  why, and the guarded `scancel` lines of any dropped model; a superseded copy refuses to run (it checks a version
  file), and the report names the folder it lives in. A stale commandNOW run from the wrong folder once overwrote a
  guard backup. [general guidance; failure Nov 2026]
- **Project accounting** (`ACCOUNTING.md`, refreshed at milestones): AI tokens, $, agent-active hours and cache
  re-writes from [../scripts/ai_session_cost.py](../scripts/ai_session_cost.py) with a dated, user-verified price file
  (`ai_prices.example.json`); core-h per stage from `sacct` (or the `core_h` of `run/*.end.json`); per task the
  human time vs the core-h and AI cost it took, and what was wasted (reruns, dropped models, polling). Earlier ad-hoc
  reports used stale per-model prices and overstated the $ by about 38 %: always name the price file and its date.
  [validated 23 Nov 2026, ai_session_cost.py vs the earlier reports on the same transcripts]
- **Project-specific and private material has two homes:** the project's `AUQCHEM_MEMORY.md` (or the assistant's
  per-project memory), or a private documents folder outside the shared tree (`chmod 700`), e.g. for a project's
  private discussion. Never the shared tree, and never a private copy of the skills: such copies go stale and load as
  duplicate skills (auqchem maintainer_guide §4). [author's rule, validated at the 4 Dec 2026 cleanup]
- **True timestamps only.** DECISIONS/PROGRESS entries take the time from `date` or git, never a guessed clock time;
  corrections are appended, not rewritten. [validated, Example E]
- **One-page entry point.** `QUICKSTART.md` (or `WORKFLOW.md`) holds the stage table (stage, script, gate, state,
  output) on one screen, so a newcomer and an agent after a restart read the same thing. [validated Nov 2026, Example E]
- **Publication package** (paper or collaborator delivery): `analysis/publication/` with a manifest, one-page PDFs at
  journal width, SVG with live text, 300 dpi PNG, the plotted values (CSV/NPZ), `CAPTIONS.md` with every definition,
  and per-figure `VALIDATION.md` (input SHA256, an independent reconstruction of the headline number). Details:
  [xray-spectroscopy figures_and_deliverables.md](../../xray-spectroscopy/references/figures_and_deliverables.md).
  [validated 21–22 Nov 2026, Examples D and E]
