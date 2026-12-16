# Blind and retrospectively blinded predictions with an agent

Use this when an agent predicts an observable whose measured result exists or will exist, and the comparison must
be credible to a reader. It is distilled from Example C (case-studies): a published community prediction challenge
reproduced blind, with XMS-CASPT2 surface hopping, 30 trajectories, a ground-state DFT continuation and a MeV-UED
observable, compared with the experiment and with all published predictions. Tags as in the README.

## 1. Classify honestly, on day one
- **A retrospective study is blind to the documents accessed, not to the language model's training data.** That
  data may contain the published answer. [validated, Example C]
  - Write this into `audit/BLINDING.md` before any work, and say it in the paper.
  - Mitigation: write every choice with a generic, textbook justification *before* the corresponding number exists.
- **The human is usually not blinded:** they supplied the papers. List every human decision that sets the
  prediction (budget, ensemble size, initial conditions, method picks among the agent's options) so readers can
  judge them.

## 2. Seal the answer
- **Storage:** quarantined references go outside the project tree, with directory mode 0500 and files 0400. A
  manifest records each file's SHA256 and size, and only `stat` and `sha256sum` ever touch them.
- **Deny rules:** deny reads in the tool settings for the sealed folder and for every note or skill file that cites
  the result. Find those files by a filename-only grep; never open them to check.
- **Downloads go through a custodian,** a human or a filtered sub-agent. It stores files without showing them and
  returns only the allowed categories, e.g. parameters from the methods text. Log what entered the custodian's own
  context, even when nothing was relayed.
- **Outcome-adjacent "parameters".** Some experimental parameters are fitted to the outcome: an excitation fraction
  fitted from a late-delay signal, a time zero refined from the onset. The custodian withholds the underlying fit
  (or relays only the value with its provenance) and flags every derived row; the study records how each such value
  is used before reading it. [validated 17 Nov 2026, Example C]
- **Literature sub-agents tag provenance:** each value is "literature" (with the source) or "derived here" (with the
  formula), never mixed. Verify a transcribed formula by reproducing a published derived quantity with it (e.g. a
  barrier or a band position) before using it. [validated 17 Nov 2026, Example C]
- **No web search during the blind phase;** fetch software documentation only.
- **Close side channels:**
  - deny the plugin-cache copies of quarantined skill files too;
  - guard every listing with `${VAR:?}` (an empty variable listed another project's figure names);
  - list harness caches that keep text a sub-agent read. [validated 17–18 Nov 2026, Example C]

## 3. Amendments: the human may relax the rule; record it, apply it narrowly
- **Record verbatim:** the human's words, with the time, as a numbered amendment. A typical one allows static
  literature (geometry, vibrations, band positions) and the experiment's *parameters*, but not results or result
  plots.
- **Apply it more conservatively than granted,** and write down how each value will be used before reading it.
  Examples:
  - a literature geometry is a check, never refitted;
  - a measured band sets the pump shift by a band-shape fit, and a shift > 0.5 eV counts as a method failure.
- **The classification then becomes** "blind to the outcome, informed by static spectroscopy and the experimental
  conditions". Say exactly that.

## 4. Preregister decisions, not only settings
- **Every method choice gets a decision rule** (pass criterion → action) before its benchmark runs. Later changes
  are appended as `REVISION <time> (trigger)`; nothing is edited silently.
- **Preregister the trajectory policies that published peers handle differently.** Above all: does an excited-state
  solution switch (a sudden energy jump, e.g. at a ring-opened geometry) stop the trajectory, or is it absorbed?
  Deciding this after the opening forces a post-unblinding change, as happened in Example C. [lesson]
- **Wire the QM-failure remedy ladder into the interface wrapper before production**
  ([../../openmolcas/references/convergence_remedies.md](../../openmolcas/references/convergence_remedies.md)). A
  wrapper that reruns the identical input turns a convergence failure into a lost trajectory. [lesson]

## 5. Freeze, then open
When the human lifts the blinding (e.g. "production is running, you may look, provided nothing biased is done"),
freeze first and open second.
- **Tag and freeze file:** a git tag plus `frozen/FREEZE_<date>.md`. It records:
  - the pipeline: dynamics, ensemble rules (equal weights, none excluded for its outcome, N(t) shown), product
    rule, observable model, normalisation and time zero;
  - hashes of the code and inputs;
  - the rule "theory is never time-shifted, and never rescaled beyond the preregistered factor".
- **Rules for every decision still open:** extensions, resubmissions, guard stops, moving jobs and bug fixes (each
  logged with before and after). They depend on cost and QM criteria only, never on agreement.
- **What presentation may change:** the reference figure's format, and the experiment's own processing applied to
  the prediction, labelled as such.
- **Permissions:** the agent does not change its own permission settings. It prepares the one-line change and the
  human runs it.
- **Log:** the opening time, and everything seen in the first hour.
- **Hash inputs before the runner edits them.** The trajectory runner appended a restart line to its input, so the
  frozen hash no longer matched; hash the pristine inputs at the freeze and record which files the runner rewrites.
  [validated 18 Nov 2026, Example C]
- **Fix the relay rule before a sub-agent reads.** "Format only" means quantity, units, ranges, binning and windows; never values or conclusions. [validated 18 Nov 2026, Example C]

## 6. After the opening: two versions from one dataset
- **`POST_UNBLINDING.md`:** each change with its date, motivation, result before and after, and where the frozen
  result stays.
- **Keep the blind version reproducible from the same data.** [validated, Example C]
  - Before continuing a stopped trajectory, record its frozen stop (`FROZEN_STOP.json` with T_use).
  - Give the loader a switch (`RULE=frozen|final`), so every figure exists in both versions.
  - Report both: F0 = blind; F1 = with the post-unblinding fixes.
- **A fix that follows a published peer's practice is literature-informed.** Say so, even when it is not
  agreement-driven.
- **Do not stop, extend or drop trajectories because the comparison looks good or bad** (optional stopping).
  Unfinished trajectories finish under the frozen rule, and cost alone decides extensions. A satisfied user asking
  "do we still need the rest?" gets this answer. [validated, Example C]
- **Windows the data can never cover.** A late window whose IRF span exceeds the end of the data can never become
  "covered"; use and label the delays whose IRF support lies inside the data, rather than waiting for them.
  [validated 21 Nov 2026, Example C]
- **Labels on request, ledger always.** The user may ask to drop "post-unblinding" labels from the final figures;
  do it, and keep the ledger and both versions. [validated 21 Nov 2026, Example C]
- **Representative trajectory chosen objectively:** the one closest to the ensemble mean in units of the spread over
  several quantities, fixed before the comparison, never by agreement with the measured onset; prefer one identical
  in the frozen and final versions. [validated 22 Nov 2026, Example C; also 18 Nov 2026]
- **If the user still ends runs early** (e.g. for delivery), that is their scope decision. Log it with its reason
  and its effect on the observable (which trajectories, how far, what they would have added). Mark each one
  (`ENDED_BY_USER.json`: last time, part, job), keep every computed step, and state the effect as a caveat.

## 7. Rankings and claims
- **A claim like "better than X" needs a score fixed before the data are complete,** applied identically to every
  entry:
  - the same windows, normalisation, reference and time-range rule;
  - bootstrap uncertainty over trajectories;
  - a stated threshold (e.g. better in ≥ 90 % of resamples).

  Evaluate it once, on the final data, and label every earlier evaluation INTERIM.
- **If the score's implementation turns out wrong against the published recipe,** correct it for all entries, keep
  the registered version, and report both, also when the correction hurts.
- **State interim numbers that were visible while the rule was being fixed** as a caveat.
- **Auditing peer predictions:** shares that are multiples of 1/(N−k) reveal undisclosed discards of k trajectories;
  preprint and published versions of a submission can differ, so use the version of record (or the perspective's
  tables). [validated 18 Nov 2026, Example C]
- **For "the best methods" figures, select entries by a rule fixed in advance, or by the published assessment.** In
  Example C the user dropped the agent's own score ("a bit weird"), and the figure followed the published
  perspective's verbal verdict instead. Keep the other entries faint for context, and make no ranking claim without
  a registered rule.

## 8. Comparing with published figures
- **Prefer the published data record.** Otherwise digitise **line plots first; a colour map only with an independent
  check** (e.g. the map integrated over one axis against a separately digitised line plot; this passed in a later
  project). An obscured marker cannot establish a peak. [validated, Example C; colour-map check 22 Nov 2026]
  - Inverting a colour map biases weak signals: near-white reads off zero. In Example C a weak window came out 2.5×
    too small and started below zero before t = 0.
  - Calibrate the axes on many ticks, follow the measured points, overlay the trace on the figure image and inspect
    it. Use [../scripts/digitize_curve.py](../scripts/digitize_curve.py).
- **Follow the caption's normalisation panel by panel** (e.g. max |y| = 1 in one window, max y = 1 in another),
  over the plotted range only.
- **A reference curve that is not at zero before t = 0** is a red flag for the digitisation, not a feature.
- **Use one reference for all entries.**
- **Clip every curve to the plotted range before autoscaling.** An entry that runs ten times longer otherwise
  stretches the axis.

## 9. Interim figures and records
- **Interim ensembles are biased.** They are per-time means over the trajectories computed so far, so they are
  survivorship-biased while slow trajectories lag.
  - Print N(t) in every title, and use a fixed-set average as the check.
  - A user may reject veils over the biased region; N(t) stays.
- **Take event times from git and the transcript.** Agent-written log times can drift by tens of minutes. Correct
  them with an appended note, never by rewriting.
- **Archive the transcript.** The exchanges at the opening and the agent's replies are the evidence a reader needs.
  The publishable form is a condensed record: the human's words (grammar fixed, tone kept), a blind vs
  post-unblinding ledger, and the caveats.
- **One final-pass script** renders all deliverables in both versions plus a manifest, and refuses while anything runs. Rehearse it with `--force`. [validated 21 Nov 2026, Example C]

## 10. Paper checklist
- **The classification sentence:** blind to the time-resolved outcome, informed by static spectroscopy and the
  experimental parameters, with the model prior disclosed.
- **The timeline:** method fixed → production launched → freeze → opening.
- **The ledger:** blind items vs post-unblinding items, each with "could it steer agreement?".
- **Both versions:** F0 and F1; for a score, registered and corrected, if a score is reported at all.
- **The caveats:** model prior, unblinded human, custodian exposure, literature-informed fixes, and interim
  visibility when the score was fixed.
