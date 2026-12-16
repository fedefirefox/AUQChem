# Playbooks: best practice per type of study

The skills are organised by code (openmolcas, sharc, xray-spectroscopy, ...). A playbook is organised by the *task*: the
sequence of decisions and gates for one type of study, the validated defaults, the measured costs and the failures
already seen. It links into the code skills instead of repeating them. Start a new project from the closest playbook;
when a project teaches something, the lesson goes into the code skill, and the playbook's sequence or defaults are
updated if they change.

| Playbook | Study type | Status |
|---|---|---|
| [gas_phase_photodynamics.md](gas_phase_photodynamics.md) | isolated molecule, UV pump, on-the-fly SHARC with SO-XMS-CASPT2, a core-level or UED probe | validated (Example E and a K-edge production project) |
| [solvated_static_spectroscopy.md](solvated_static_spectroscopy.md) | solute in solution at fixed geometries: valence UV-vis and core spectra (K/L edge, RIXS) with bulk embedding | validated (a hydrated transition-metal anion project) |
| [solvated_dynamics_qmmm.md](solvated_dynamics_qmmm.md) | excited-state dynamics in solution: QM/MM or point-charge SHARC, or a vibronic (LVC) model | code reading + tests; no production run yet |

**Every playbook has the same sections:** scope; the decision sequence with its gates (what each gate protects, its
pass criterion, the action on FAIL); validated defaults; measured costs; failures already seen; links. Tags as in the
skills: [validated <date, case>], [test-model], [code reading], [general guidance].

**Rules that hold for every playbook** (cross-cutting; details in [agent_conduct_checklist.md](../agent_conduct_checklist.md)
and [lessons_learnt.md](../lessons_learnt.md)):
- Remedies the tree documents are defaults in the job scripts before the launch (e.g. `MKL_NUM_THREADS=1` for CASPT2,
  set by openmolcas `run_molcas.sh`); grep the code skills for the method and size first.
- Time one unit (block, snapshot, trajectory step) at the production size before an array; estimates are ranges with
  their assumption and the next checkpoint.
- Every long run has a watcher that projects its end against the wall limit (openmolcas `xms_progress.py`, `auqjob
  status` WILL-TIMEOUT), from 1–2 h after the start.
- Convergence verdicts come from the registered numeric criterion, computed; every delivered result states its level of
  theory and what was not done.
