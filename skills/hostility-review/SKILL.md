---
name: hostility-review
description: The critical check of AUQChem work - an adversarial ("hostile") review by an independent read-only auditor (a fresh sub-agent) or a clearly labelled self-audit, against the AUQChem gates, the user's goal and the project's METHOD/DECISIONS files rather than the worker's own story. Invoke it at the critical moments - before asking for production compute, before saying "done", "converged" or "validated", before waiving a costly gate, before delivering results, figures or a paper package, before a handoff or data package goes to collaborators (the audit then ships inside it as CRITICAL_AUDIT.md), before sealing or unblinding a blind prediction, after a striking result or a mid-campaign model change, when the user disputes a result or a completion claim, at milestones, and before an AUQChem release - or on request ("hostile/critical/independent review", "audit this", "verify done"). Covers light vs full review per moment, the auditor brief, evidence-backed findings (P0-P3), fix waves with observable predicates, bounded re-audits, the QC/dynamics/X-ray checks (state identity, spin-orbit and dipole conventions, shifts, convergence metrics, step-0/1, ensembles, comparison with measurement, job-status claims), the confirmed AUQChem failure-pattern ledger and the review report (CLEAN / FINDINGS REMAIN / INCONCLUSIVE).
---
# Hostility review: the critical check before AUQChem work counts

**"Done" is an evidence-backed review outcome, not the worker's declaration.** The worker (the agent that set up, ran
or analysed something) makes a claim; the auditor tries to show concretely how the claim fails its contract. The
auditor is not automatically right: every finding and every rebuttal is checked against the files.

Adapted for AUQChem from the author's hostility-review draft (Dec 2026). It turns the milestone audits of qc-workflow
[agent_conduct_checklist.md](../qc-workflow/references/agent_conduct_checklist.md) §9 into a procedure; those audits,
asked for by the user, found most of the hung-job and wrong-orbital losses of Nov 2026. [validated 4 Dec 2026 on two
reviews: the AUQChem 1.2.0 release (CLEAN after three rounds) and a surface-hopping handoff package (bounded stop after
three rounds; two P1 disclosure failures caught before the package left). The failures it targets are in
[failure_ledger.md](references/failure_ledger.md)]

This is a procedure, not a claim that a second reviewer exists. Use only the agents and tools actually available, and
never call a self-audit independent.

## When to invoke it: the critical moments
| Moment | Audit against | Review |
|---|---|---|
| **Before asking for production compute** (launch gate reported PASS) | qc-workflow rules 2–3 (minimum launch gate, smoke test), the cost-to-finish sheet, hpc-s3df cluster gates | full when the request is large (≈ 1k core-h or more, or > 1 day), light otherwise |
| **Before "done", "complete", "converged" or "validated"** for a stage, a phase or the project | the stage gate, `auqjob status` / `auqjob audit` (no CLAIM-MISMATCH), the registered convergence metric, the goal audit | light per stage; full at a phase or project end |
| **Before waiving a gate** (`--force "<reason>"`) on a stage that costs hours | the gate's text and the decision it protects | light |
| **Before delivering** results, figures or a paper package to the user | qc-workflow reporting checklist, figure rules, level of theory per result, publication `VALIDATION.md` | full |
| **Before a handoff or data package goes to external collaborators** | setup gates, convergence checks, energy conservation, completeness, internal consistency and self-checks, which measured data entered and how | full; the report also ships in the package (`<package>/<results or figures>/CRITICAL_AUDIT.md`) [author's rule, 4 Dec 2026] |
| **Blind prediction:** before the freeze/seal, and before the comparison | qc-workflow blind_prediction_protocol (sealing log, freeze before opening, pre-registered score) | full; the auditor never opens sealed files |
| **After a striking result or a mid-campaign model change** (active space, state set, method, basis) | `DECISIONS.md`, the benchmark behind the old model, agent conduct §8 | light; full if a deliverable changes |
| **The user disputes a result or a completion claim** | the user's words, then everything above | full, with an independent auditor |
| **An AUQChem release, or a tool or lesson tagged [validated]** | auqchem maintainer guide §3–5 | full |
| **Milestones, without being asked** (agent conduct §9) | the gates of every stage run since the last review | light |

**Light review:** one auditor pass over the stated scope, findings verified, a fix wave only for P0/P1, then the
report. **Full review:** the five moves below, up to three rounds. For a trivial edit say that a lighter check was used.

## Golden rules
1. **Audit against the external contract, never the worker's story:** the user's goal sentence and requests (quoted),
   the AUQChem gates by name, the project's `METHOD.md`, `DECISIONS.md`, preregistration and `CLAUDE.md`, the codes'
   documented conventions. No plan? Say so and rebuild a minimal checklist from the request and the gates.
2. **Separate roles.** Auditor = a fresh sub-agent, read-only, given the contract, the scope and the ledger but not the
   worker's justifications; another model where available. Without one: a labelled *self-audit*.
3. **Evidence or it is not a finding:** the violated gate or rule (quoted), the location (`path:line`, output file,
   job id, figure and its data file), the failure (condition → actual → expected), and the check with its outcome.
4. **Verify both sides** against the files: neither a finding nor a rebuttal wins by being persuasive. Evidence
   disputes are settled by checks; trade-offs and accepting a risk go to the user.
5. **No unearned green:** a gate, test, benchmark or review passed only if it ran and its output was seen (AUQChem hard
   limit). Unrun checks are listed as gaps, not as passes.
6. **The auditor is read-only and cheap:** it never cancels, submits, edits, patches or signals jobs, never commits,
   pushes, merges, tags or deletes branches, never opens sealed or blinded files, and never starts compute beyond
   seconds-scale reads. Checks that need compute go to the user with
   their cost (agent conduct §3); deletions and cancellations go through `commandNOW.sh`.
7. **Never close a finding by moving the target:** no theory shifted to fit the measurement, no pass criterion moved
   after the result (a dated REVISION instead), no gate weakened, no measured data "corrected".
8. **Bound it:** at most three rounds (audit + two re-audits) unless the user sets another limit; the outcome is then
   CLEAN, FINDINGS REMAIN or INCONCLUSIVE, never a silent pass.

## Procedure (detail and templates: [references/protocol.md](references/protocol.md))
1. **Brief a fresh auditor:** the claim, the scope, the contract files themselves, the ledger as leads, the record
   format, the read-only rule, plus the moment-specific line (protocol §1). **Gate: the scope and the contract are
   written down before the audit starts.**
2. **Verify, then debate:** each finding as a record H-NNN with severity:
   - **P0:** a delivered result is wrong, data loss, a blinding breach, or compute burning on a wrong or dropped model;
   - **P1:** a gate failed or never ran but is reported PASS, wrong states, signs, phases or units inside a result,
     the level of theory or a shift misreported, a cost estimate > 2× off;
   - **P2:** a missing check or remedy that should exist before "complete";
   - **P3:** wording.

   Each finding ends confirmed, refuted, disputed or closed by owner decision (recorded verbatim), with a one-line
   reason. Defects the worker finds while fixing get IDs too.
3. **Fix waves** by root cause, each with allowed scope, non-goals and a behavioural "done when": the gate script on
   the real outputs, the tool's selftest, an overlay against the reference, `auqjob status`. Show the check failing on
   the defect first when that is safe. Reruns that cost compute need the user's approval with a cost sheet.
4. **Re-audit the full current state** in scope, not only the changed lines: fixed vs hidden or moved, new problems,
   what never ran. The last round goes to a fresh auditor (contract, scope and ledger only). After the cap, an optional
   pass by an auditor, limited to the last round's IDs, may verify their fixes. A new P0–P2 it sees still blocks
   CLEAN (protocol §4). **Gate: no open P0–P2 and every
   agreed check ran, or a bounded stop with its reason.**
5. **Ratchet and report:**
   - confirmed patterns go into the project's `AUQCHEM_MEMORY.md`;
   - generic ones become a lesson in the tree and a ledger row;
   - a check that would have caught the defect becomes a script default.

   The report goes into `<project>/audit/REVIEW_<date>_<moment>.md`. For a handoff or data package, a copy also goes
   into the package's results or figures folder as `CRITICAL_AUDIT.md`, so the recipients see what was checked.

## The QC checks an auditor runs (only those in scope; tools and evidence in the ledger)
- **State identity:** states by character, not by root index; core holes present in every core block
  (`core_hole_gate.py`); snapshot mapping by signed CI overlaps (`xas_bridge.py`, `csf_map.py`); no root flips across
  geometries or restarts.
- **Spin–orbit, dipoles, conventions:** read `.h5` files through `auqlib.molcas_h5` (file order, the U^H convention of
  the SO eigenvectors, no re-sorted Kramers pairs); dipole phases, gauge, units and normalisation as documented in the
  code skill; printed vs recomputed oscillator strengths.
- **Energies and comparison:** the measured reference on every benchmark figure; at most one labelled shift, with the
  unshifted curve shown; theory never shifted in time; the experiment's own processing; the same species, charge state
  and detection mode as the experiment.
- **Convergence and benchmarks:** the verdict uses the registered metric and the criterion fixed before the result;
  roots, active space, basis and ensemble size each have a number, not an impression.
- **Dynamics:** step 0 = the prepared state (`check_step0.py`), step 0→1 consistency (`check_step1.py`), energy guard
  (`traj_guard.py`), hops consistent with populations (`hop_consistency.py`), no stale dipoles after restarts
  (`dm_check.py`), per-time averages with N(t).
- **Cluster and cost claims:** `auqjob status` and `auqjob audit` (no CLAIM-MISMATCH, no idle or dropped-model jobs),
  projected ends of long runs (`xms_progress.py`, WILL-TIMEOUT), measured timings behind every estimate.
- **Claims and reporting:** level of theory and what was not done next to each result; post-hoc explanations labelled
  as hypotheses with their decisive test; "bias toward a striking result" in the bias audit.

## The report (outcome line first)
1. **Outcome:** `CLEAN`, `FINDINGS REMAIN` or `INCONCLUSIVE`, and "independent auditor" or "self-audit".
2. **Scope and contract:** the claim; the files, stages, jobs or commits; the contract files used.
3. **Gate table cross-check:** skill | gate | claimed | re-checked | evidence.
4. **Findings** (ID, severity, status, evidence) and **fix waves** (changed, verified, disputed).
5. **Executed checks:** exact commands and outcomes; checks not run, and why.
6. **Residual risk, user decisions, next action** (one line; a `commandNOW.sh` when the user must act).

Never `CLEAN` because the worker said done, the tests passed, a simulated reviewer agreed or time ran out. A requested
independent audit that was unavailable gives `INCONCLUSIVE (independent audit unavailable)`.

## Pitfalls
- **Auditing the summary instead of the outputs.** The status said "13 of 16 done" while 7 of 8 core blocks had lost
  their hole; only reading the outputs against the gate found it (ledger). Hand the auditor files, not prose.
- **A persuasive finding that does not survive the files.** Verify before acting; a refuted finding stays in the
  record with its reason.
- **The auditor starts work:** cancelling jobs, rerunning stages, polling long waits (agent conduct §6). It proposes;
  the worker or the user acts.
- **Passing tests while the physics is wrong:** a selftest on toy data says nothing about this system's conventions;
  ask for the check on the real outputs.
- **Endless rounds on P3s.** Record them and stop.
- **A clean round is not a proof.** Report the scope that was reviewed and what was not.

## References
- [references/protocol.md](references/protocol.md): inputs and scope, the auditor brief with one line per moment,
  finding and wave records, the severity guide, re-audit and stop rules, ratchet, the report.
- [references/failure_ledger.md](references/failure_ledger.md): the confirmed AUQChem failure patterns (where each is
  documented, the check that catches it, its evidence tag) and the tools that generate evidence.

## Related skills
- [qc-workflow](../qc-workflow/SKILL.md): the gates, the agent conduct checklist (§1 status claims, §3 launch requests,
  §8 self-challenge, §9 audits), the reporting checklist, the blind-prediction protocol.
- [hpc-s3df](../hpc-s3df/SKILL.md): `auqjob status`, `auqjob audit`, `commandNOW.sh` for actions the user must run.
- [case-studies](../case-studies/SKILL.md): the bias audit (Example D) and sealing and freeze (Example E).
- The code skills ([openmolcas](../openmolcas/SKILL.md), [sharc](../sharc/SKILL.md),
  [xray-spectroscopy](../xray-spectroscopy/SKILL.md), [mctdh](../mctdh/SKILL.md),
  [ukrmolplus](../ukrmolplus/SKILL.md), [pyscf](../pyscf/SKILL.md)) for their own checks.
