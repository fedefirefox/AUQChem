# Example E: a retrospectively blinded agentic prediction of a published community challenge

**The problem:** predict the UV-pumped photochemistry of a small organic molecule (about 10 atoms) and its ultrafast
electron diffraction (UED) signal, as posed by a published community prediction challenge. The example is not
anonymized: the challenge, its perspective and the experiment are published and cited in
[qc-workflow literature.md](../../qc-workflow/references/literature.md). Only this project's methods, decisions and
lessons are here; none of the prediction's results (times, branching, scores, ranks).
- **Timing:** both the community's computational predictions and two experiments were already published, so the
  prediction had to be made blind to them.
- **Who did what:** an agent (Claude Code) did the planning, inputs, checks, analysis and figures; the human PI
  approved the decisions and submitted every job through `commandNOW.sh`.
- **No results here:** this file is methods and lessons only. The protocol it produced is
  [qc-workflow/references/blind_prediction_protocol.md](../../qc-workflow/references/blind_prediction_protocol.md).

## Pipeline
| # | Stage | Method / tool | Gate |
|---|---|---|---|
| 1 | Sealing | references outside the tree, hashes, deny rules, a custodian sub-agent for downloads | deny rules verified; custodian exposure logged |
| 2 | Amendment A1 (user) | static literature and experimental *parameters* allowed, results not | use of each value written before reading it |
| 3 | S0 minimum, Hessian, soft ring mode | MP2/aug-cc-pVDZ; the soft mode sampled from the measured 1D potential (MP2 badly overestimated its barrier) | literature geometry within tolerance |
| 4 | FC benchmark | SA-CASSCF vs XMS-CASPT2 (8,8)/aug-cc-pVDZ vs EOM-CCSD; basis and active-space variants | preregistered: band positions and the Rydberg–valence gap vs measured bands |
| 5 | UV band → pump shift | 200 Wigner samples (295 K), XMS single points, band-shape fit | shift < 0.5 eV |
| 6 | State averaging | SA4 rejected: two CASSCF solutions split the spectrum; SA3 adopted | 200-geometry spectrum + rehearsal trajectories |
| 7 | Rehearsal | 4 trajectories × 60 fs (2 per SA4 class) | found the hot-S0 solution switch → hand-off rule |
| 8 | S0 continuation gate | 9 of 10 planned DFT variants vs the dynamics-level S0 cut and CCSD(T) product asymptotes | none passed both; the user chose the one that reproduces the surface; its asymptote bias stated |
| 9 | Production | 30 trajectories × 1 ps, SHARC 4.1 + OpenMolcas, 16 cores each, two accounts on two node types, normal and preemptable QoS | step 0 = the IC single point, for every trajectory |
| 10 | Freeze → opening | git tag + freeze file (pipeline, hashes, open-decision rules) | written before anything sealed was opened |
| 11 | Challenge-format observable | the challenge's own IAM code reproduced | dI/I to 2 × 10⁻⁵, r·ΔPDF to 2 × 10⁻⁵ relative |
| 12 | Post-unblinding fixes (F1) | QM remedy ladder in the wrapper; a guard that absorbs excited-state solution switches; `RULE=frozen\|final` | dry run reproduces every frozen stop time |
| 13 | Score (later dropped by the user) | RMS of the normalised published lineouts, the same rule for every entry, bootstrap over trajectories | fixed before the data were complete; replaced by the published verdict |

## Failures and fixes
| # | What happened | Fix → rule now |
|---|---|---|
| 1 | SA4 averaging had two CASSCF solutions; the test spectrum split and test trajectories jumped within 13 fs | SA3, verified by a 200-geometry spectrum and rehearsals |
| 2 | CASSCF solution switch about 10 fs after S1 → S0, with the ring open and S0 hot | hand-off to broken-symmetry UKS on S0 (S1 − S0 > 1 eV for 10 steps); a QM failure on S0 also hands off |
| 3 | No DFT variant passed both the surface and the asymptote criteria | user decision among stated options, its bias reported with the products |
| 4 | The wrapper reran failed OpenMolcas jobs with the identical input; 3 trajectories stopped (MCLR diverging for a far-away state's gradient; RASSCF oscillating between SA solutions) | remedy ladder in the wrapper (openmolcas convergence_remedies): the first MCLR level (`THREshold` 2e-4) fixed the two MCLR failures; the RASSCF oscillation needed the third level, a restart from its own last iterate, which converged onto another SA solution (a ~0.1 eV step the guard then caught). Stand-in gradient only for an unreachable state > 1 eV away, logged (implemented, never triggered). Wire the ladder in before production, and check energy continuity at every remedied step. |
| 5 | Excited-state solution switches after ring opening (single steps of 0.1–0.5 eV) stopped 7 trajectories under the 0.2 eV guard (5 by the first dry run, 2 later); published peers kept such trajectories | post-unblinding guard F1: identical to the frozen one until it trips, then single steps > 50 meV are absorbed and the limit applies to the rest; frozen stops recorded, both versions reported. Preregister this policy. |
| 6 | Older job scripts capped the S0 continuation at the old end time after it was raised | a repeatable extension step: handed-off, finished below the target, not queued |
| 7 | Interim maps beyond about 100 fs averaged only the few trajectories that relaxed first | N(t) in every title, fixed-set check; the user rejected veils, plain data kept |
| 8 | The experimental reference was read off a colour map: an offset before t = 0, a weak window 2.5× too small, and one window normalised the wrong way | digitise the published line plot, follow the caption's per-panel normalisation, rescore every entry, keep the registered version |
| 9 | The interim ranking moved substantially across the two corrections in 8 | registered and corrected scores both reported; the final evaluation runs once |
| 10 | The safety classifier blocked edits to shared files (a core guard, the trajectory runner) | give the user the exact edit at once; the user approves; the agent never changes permissions |
| 11 | Benchmarks run in series before the launch cost about half a day | tier 1 only before the launch (qc-workflow rule 2) |
| 12 | Agent-written log times drifted by up to tens of minutes | git and the transcript are authoritative; corrections appended |
| 13 | A satisfied user asked whether the remaining trajectories were still needed, then chose to end them for delivery | the agent stated the rule (stopping on agreement is optional stopping); the user's scope decision was logged with its effect, each trajectory marked `ENDED_BY_USER.json`, every computed step kept |
| 14 | The agent's own ranking score looked "a bit weird" to the user and was dropped | the comparison figure follows the published perspective's verdict; no ranking claim |

## What worked
- **Interfaces:** `commandNOW.sh` as the only interface for user actions, repeatable and idempotent, archived per
  version; a short status table plus one figure per trajectory, refreshed at every check-in.
- **Discipline:** preregistered decision rules; freeze before opening; reproducing the challenge's own observable
  code before any comparison.
- **Reporting:** two versions from one dataset; a condensed conversation record with a blind vs post-unblinding
  ledger for the paper.

## Cost (non-identifying)
- **XMS-CASPT2 SA3(8,8)/aug-cc-pVDZ, three gradients per step:** production medians 135–335 s per 0.5 fs step on 16
  cores (135–185 s on the faster node type, 250–390 s on the other; test 153 vs 268 s); 32 cores were slower than 16.
- **The DFT S0 continuation:** 3–15 s per 0.5 fs step (median 7 s), about 20× cheaper.
- **Wall time:** about 3.5–6 days to 1 ps for trajectories that stay excited.
