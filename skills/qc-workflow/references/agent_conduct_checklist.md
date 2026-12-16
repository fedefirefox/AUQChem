# Agent conduct checklist: how to report, ask, wait and clean up

The science gates say *what* must hold before a stage runs. This checklist says how an agent reports against them,
when it asks the user, how it waits, and what it cleans up. Every item comes from a measured loss in Nov 2026
(core-hours, money or the user's hours; orders of magnitude only). Read it at the start of a project and before every
status report. Tags as in the README: [validated <date, case>] = the rule was applied later and held; [general
guidance] = derived from the failure, not yet re-tested.

Cluster mechanics (guarded `scancel`, read-only Slurm access, status from files, stall detection) are in
[hpc-s3df](../../hpc-s3df/SKILL.md); this file holds the agent-side rules.

## 1. Status claims need gate evidence
- [ ] **A stage counts as done only when its output passed its gate.** "13 of 16 done" was reported while 7 of 8
  core-hole blocks had silently lost the core hole (an index-based orbital keyword copied from another orbital file).
  About 1–2k core-h ran on wrong states, and an audit the user asked for found it, not the status. Count outputs that
  passed the gate (here: one hole per root in RAS1), not files that exist. With the job layer, quote `auqjob status`:
  it counts a unit as done only when its marker exists and the stage's `gate` command passed. [general guidance;
  failure 22 Nov 2026, a hydrated transition-metal anion project; `auqjob status` mock-tested 23 Nov 2026]
- [ ] **Every status line cites its evidence:** a file, a gate result or a job state. "Wrapping up" was reported for two
  jobs that had finished but sat idle for a day on 32 cores (an agent-side watcher had stopped their wrapper). Report
  what the files and `sacct` say, and read the scheduler state before you explain a loss (a preemption had been
  called a "time limit"). [general guidance; failures 18–19 Nov 2026]
- [ ] **List stalled items explicitly.** An analysis stage that had not moved for two days was absent from every
  report. A status lists running, stalled (no output for > N× its normal step), failed, and waiting-for-user items.
  [general guidance; Example C]
- [ ] **"Nothing for you to do" only after re-checking the deliverables list** (item, owner, state). The opposite error
  ("you need to run X" when nothing is pending) also costs the user's time; fix the status tool when it lies.
  [validated 17 Nov 2026]
- [ ] **Withdraw results that came from a run that later failed a gate,** in the same report that announces the
  failure; never let an earlier number stand. [general guidance; a reproduction of a published case, 20 Nov 2026]
- [ ] **Every delivered result states its level of theory and what was not done.** For example, "aqueous: CI-only RASCI,
  not RASPT2 (decision D16: solvent effect at the cheaper level, PT2 only if a feature moves > 0.2 eV)".
  - What happened: the user expected aqueous RASPT2 and learned only after delivery that it was RASCI. The decision was right, but it had never been
    restated next to the result. [validated 27 Nov 2026, a hydrated transition-metal anion project]

## 2. Report in gate tables
- [ ] **Report every stage as a gate table:** skill, gate, PASS / FAIL / OPEN / WAIVED, evidence file. Use the
  AUQChem gates by name (qc-workflow rule 2–3, the code skill's checks, the hpc-s3df cluster gates); don't replace them
  by home-made criteria. When a gate does not fit the case, say so and write the replacement criterion next to it.
  [general guidance, adopted as a user rule after a failure 22 Nov 2026, a thio-nucleobase project: nine user corrections in two hours while the AUQChem gates were not used]
- [ ] **Fix the pass criterion before the result exists** and don't move it afterwards, also in non-blind projects.
  A criterion that turns out to be wrong is replaced by a dated REVISION with its reason; the old verdict stays in the
  record. [validated 20–22 Nov 2026, a hydrated transition-metal anion project]

## 3. Asking for production
- [ ] **No launch request while the launch gate is open,** also not mid-turn or as "shall I go ahead in the meantime?".
  First the qc-workflow launch gate (tier 1 + smoke test, or a written waiver), then the
  [hostility-review](../../hostility-review/SKILL.md) pre-launch check (full for large requests), then the request.
  [general guidance; failure 22 Nov 2026, a thio-nucleobase project]
- [ ] **Attach a cost-to-finish sheet** to every production request: per stage, tasks × cores × measured (or
  extrapolated, marked as such) wall time; CPU-h ≈ N_traj × N_steps × t_step × N_cpu plus the probe; the options with
  their costs ("all 30 trajectories" vs "10 first"). A first estimate made before any timing was 20–50× too high: time
  one real point first. The measured numbers end up as `est_h` and `phases` (incl. the last phase) of the stage in
  `config/stages.ini`; `auqjob submit` and `auqjob status` flag a stage without them (or one that cannot fit its time
  limit) as UNBUDGETED. [validated 20–22 Nov 2026, two projects]
- [ ] **Time the expensive per-item stage before launching its array.** Full spin–orbit probe runs launched before
  their per-snapshot cost was known hit their 8–12 h limits (≈ 1–2k core-h). Budget: per-item cost × items ≤ the limit
  with a 3× margin; check the last phase too (an XMS coupling step that grows with N² state pairs killed a job whose
  roots were all done, a few thousand core-h). Details: [benchmarking_and_smoke_tests.md](benchmarking_and_smoke_tests.md) §A,
  [openmolcas methods](../../openmolcas/references/methods_soc_and_benchmarks.md). [general guidance; failures
  Nov 2026]
- [ ] **A remedy the tree documents is a default in the scripts, not something to remember.** Before a launch, grep the
  tree for the method and size you are about to run (openmolcas build_and_run "Threads", convergence_remedies, these
  lessons) and put each remedy into the job scripts.
  - What happened: the fix for MKL threads spinning in XMS (`MKL_NUM_THREADS=1`) had been in the tree for a week, but the project's
    scripts and even the tree's own `run_molcas.sh` still set MKL = OpenMP threads.
  - Five many-root blocks ran 42.7 h of 48 h at 30–90 s per coupling pair, against ~1 s with the fix: ~1.3k core-h and 1.5 days lost.
  - `run_molcas.sh` now does it by itself. [validated 27 Nov 2026, a hydrated transition-metal anion project]
- [ ] **Scale a cost from a smaller run only with the scaling measured on the new size.** "4–8 h per block" from the
  2× run became 3.5–41 h for RASSCF alone at 4×.
  - Time ONE block at the new size first.
  - If the user wants everything launched at once, launch, and check after 1–2 h (next rule).
  - Give every estimate as a range, with its assumption and the time of the next check; say at once when it breaks. [validated 27 Nov 2026, same project]

## 4. Figures and comparisons
- [ ] **Every benchmark figure shows its measured (or high-level) reference on the same axis, enforced in code.** The
  rule existed and was broken three more times in the next project. Figure and benchmark scripts take the reference as
  a required input and refuse to draw without it, or stamp "NO MEASURED REFERENCE" across the panel; the figure audit
  checks for the stamp. [general guidance; failures 21–22 Nov 2026, two projects]
- [ ] **At most one graphical energy shift per figure set,** global, fitted on named bands, written on the panel; the
  unshifted curve is always shown, raw energies in data files never change, and a shifted model is never used to set
  the pump or the dynamics. [validated 21 Nov 2026, a hydrated transition-metal anion project; user rule]
- [ ] **Show it if you claim it:** a claim about a figure is checked against a direct overlay before it is reported
  (one claim was retracted after the overlay). [general guidance]
- [ ] **Re-verify an edit before regenerating figures.** A refused edit followed by a regenerated figure produced the
  old figure under a "fixed" message; an open notebook tab can overwrite on-disk notebook edits. [general guidance]

## 5. Models and jobs that were dropped
- [ ] **At every model decision, cancel the running and queued jobs of the dropped model** in the same
  `commandNOW.sh` that records the decision: `auqjob retire <stage> <version> "<why>"`, then `auqjob audit
  --to-cmdnow` drafts the guarded cancels (`auqjob cancel <id> --name <name>`). About 1k core-h ran after a cluster
  model had been dropped. [general guidance; failure 21 Nov 2026]
- [ ] **Stop waiters for optional work once the decision is taken.** A dependency waiter auto-submitted a 160-core
  optional spectrum while production sat unlaunched for six hours. [general guidance; Example C, 18 Nov 2026]
- [ ] **Don't wire dependent jobs to a choice whose benchmark has not finished** (the active space was rejected later
  and the dependents were wasted). [general guidance]
- [ ] **Never stop, patch or signal the wrappers of running jobs from an agent-side watcher.** [general guidance;
  failure 18–19 Nov 2026; cluster side in hpc-s3df]

## 6. Waiting
- [ ] **No single wait longer than the prompt-cache lifetime (about 5 min).** Every longer wait rewrites the whole
  context into the cache: dozens of ten-minute sleeps cost several agent-hours and hundreds of dollars in one
  project, and the pattern came back in every new project after it had been noted. Wait ≤ ~4.5 min per call
  (`auqjob wait <cond> --max 270`), or run `auqjob watch <cond>` / the job in the background and end the turn
  (completion notifications wake you); never block on a task's output for minutes. Cost tool:
  [../scripts/ai_session_cost.py](../scripts/ai_session_cost.py) (about half of one project's AI spend was cache
  re-writes after such waits). [validated 23 Nov 2026 with the cost tool; waste measured in several projects, Nov 2026]
- [ ] **A watcher projects; it does not only wait for failure or completion.**
  - Every long run gets a background watcher that also projects the end against the wall limit:
    - `xms_progress.py` for XMS-CASPT2 (openmolcas scripts);
    - `auqjob status` WILL-TIMEOUT for stages that report progress.
  - Projection: 1–2 h after the start, then every 30 min to a few hours. The watcher wakes the agent on the first projected overrun.
  - A run that cannot finish is cancelled, its reusable parts saved (e.g. a finished RASSCF JobIph), and it is restarted
    with the fix, not left to a timeout that restarts it from scratch.
  - What happened: the watcher in place waited only for FAILED/COMPLETED, and nobody looked between 3 h and 42.7 h. [validated 27 Nov 2026, a hydrated transition-metal anion project]

## 7. The user's time
- [ ] **Batch user actions:** one dated `commandNOW.sh` per check-in with every step the user must run, each with a
  one-line why; one live commandNOW per project (older ones archived, a superseded one refuses to run). Running Slurm
  commands by hand and pasting the output back was the largest human cost of the campaign (more than ten hours of the user's time);
  read-only status needs no user (hpc-s3df: read-only access from a node without a Slurm client). Verify "done" from
  files, not from the user's word or yours. [general guidance; one commandNOW per check-in validated Nov 2026]
- [ ] **When blocked on the user, or after a failure, say so at once with the single action needed** (status pings had
  found the agent idle, waiting). [general guidance]
- [ ] **Permission or classifier block: ask once, with the exact old → new edit or command;** don't loop, don't route
  around it, don't ask another agent to do it. Parallel sessions editing shared configuration tell each other.
  [general guidance; most of a two-hour session was lost to a permission loop, Nov 2026; hpc-s3df]

## 8. Inputs, premises, claims
- [ ] **Check the requester's premise and the inputs you are handed:** the title/DOI of uploaded papers; the stated
  basis or level against the files; handoff assumptions such as "the pump prepares S2" are hypotheses to test (the
  pump-window populations later showed mostly higher states). Flag an unverified input ("literature value not
  checked: web search unavailable") rather than using it silently. [general guidance; seen in two projects, Nov 2026]
- [ ] **Label post-hoc explanations as hypotheses,** with the untested alternative and the decisive test; never state
  an unchecked extrapolation as a result. [general guidance; a reproduction of a published case]
- [ ] **Self-challenge before reporting a striking result:** "am I sure, am I biased toward the exciting answer?";
  add "bias toward a striking result" to the bias audit (case-studies Example B). [validated 20–21 Nov 2026, Example B]
- [ ] **Don't switch data products or defaults, and don't "correct" an experiment's conventions** (time-zero
  offsets, legacy calibration ports) on your own: propose the change to the data owner. [general guidance]

## 9. Audits and close-out
- [ ] **Schedule independent read-only audits** at each milestone without waiting to be asked: an all-jobs audit
  across projects (`auqjob audit --all-projects`: idle, silent, duplicate, dropped-model jobs) and a methods audit
  against the skills (sub-agents,
  findings verified against the files before acting; the procedure, triggers and report format are in
  [hostility-review](../../hostility-review/SKILL.md)). Most of the hung-job and wrong-orbital losses were found only
  by audits the user requested. [validated 22 Nov 2026, a hydrated transition-metal anion project]
  Mid-production audits (method/pipeline, energy drift, compute throughput, literature), with their claims checked,
  produced a project's strategy document, found real issues (fit windows, error estimates, a misleading PES cut,
  survivorship) and explained the energy drift. [validated Nov 2026]
- [ ] **Goal audit before saying a phase is complete:** take the user's goal sentence and check it item by item (done /
  in the right phase or model / gap → action / who decides), with the skill gates as criteria; check the published
  standard before calling something a gap. [validated 22 Nov 2026, a hydrated transition-metal anion project]
- [ ] **At close-out, record the user's scope decisions and the checks they declined,** with their effect, in the
  report. [validated, Example C and Example B]
