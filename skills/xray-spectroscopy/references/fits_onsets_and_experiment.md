# Energy shift/broadening fits, onset-delay fits, and handling measured transient-absorption data

Status tags as in kedge_along_trajectories.md.

## Energy axis: fit the computed ground-state spectrum to the measured static (pump-off) spectrum [validated 12–13 Nov 2026]
- **Model:**
  - a free energy shift;
  - a Gaussian width (≤ 1 eV);
  - an edge step (logistic, position constrained to lie above the main lines);
  - an offset.

  Fit with Nelder–Mead for the nonlinear parameters and linear least squares for the amplitudes, over the edge region (~10 eV).
- **Constrain the ranges.** An unconstrained fit put the step on the peak with a 1.7 eV width.
- **Width:** a single geometry is too narrow, so the width hits its bound.
  - Refit the residual width on the Wigner ensemble of ground-state spectra. The ensemble refit also moved the shift by ~0.1 eV; use the ensemble value everywhere.
  - If the width stays at its bound, it stands for spectrometer resolution plus what the calculation misses (e.g. an underestimated line splitting). Say so.
- **Pick the method variant** (relaxed vs CI-only core orbitals, RAS3 size) by this fit (../../openmolcas/references/core_hole_states.md).
- **Data source changes:** a fit made on an older import of the static spectrum can stay, if you check the new spectrum's shape against it (R², peak position) and state it. A refit was not requested.
- **Diffuse functions:** without them, a measured bump a few eV above the main line (Rydberg/σ*_CH) has no computed counterpart.

## Calibration policy: one shift, fixed once [validated 21 Nov 2026, a thio-nucleobase project and a hydrated transition-metal anion project]
- **One shift per edge × probe variant × Hamiltonian**, from the fit above or, when lines are aligned, on the **first pre-edge S₀ line with f ≥ 0.3·max** (not the strongest line; a routine that took the strongest one aligned the second band and moved the edge by eV). Either way the value is then frozen.
- **Never refit it per state, geometry, conformer or time.** Every excited-state and transient spectrum uses the ground-state number.
- **Resonances and ionisation edges are calibrated separately** (static XAS vs ground-state XPS), because the method errors of lines and IPs differ by eV. Ionisation-edge windows and total-electron-yield detection: [ledge_rixs_pfy.md](ledge_rixs_pfy.md) §3–4.
- **Absolute energies without a measured target spectrum:** calibrate on the gas-phase ISEELS/XPS of the parent chromophore (a smaller molecule with the same absorbing group), and state the transfer.
- **Write it into the config once**, with the line it was set on, and print it in METHOD.md and every caption that shows shifted energies.

## Onset delays: compare like with like [validated 13–15 Nov 2026]
- **The experimentalists' slide numbers come from their own fits** (model not always known). Fit both the measured and the computed traces with one explicit model, and compare those.
- **Models** (`scripts/onsets.py`, [scripts_xray.md](scripts_xray.md)), each ⊗ the Gaussian IRF:
  - rise-and-fall window: A[e^{−x/τ_f} − e^{−x/k}];
  - rising windows: A[1 − e^{−x/τ}];
  - bleach: the same with the sign flipped.
- **Computed traces are zero before the pump** (impulsive start), then convolved with the IRF. Cut per-time traces at their last delay *before* the IRF convolution.
- **Read rise times from the fitted curve** (10/50/90 % of its maximum): a rise+fall fit has interchangeable time constants.
- **Report:** the onset t₀ and t₁₀/t₅₀/t₉₀ of the fitted rising edges, the delays between windows (Δt₀ and Δt₅₀), the 10–90 % rise times, and a 68 % bootstrap over trajectories.
- **Validation:**
  - **Synthetic:** a known 12 fs delay was recovered as 12.8 fs.
  - **Measured:** our fit on the measured lineouts reproduced the experimentalists' refined rise times, while the onset delay itself was model-dependent.
- **Definitions matter at the 5–10 fs level.** A window with an instantaneous component changes its onset when that component is modelled. State the definition every time.
- **The computed t₀ of a rise-and-fall window can be an artefact that lies before the pump.** Report t₁₀ delays too.
- **Same fit window for measured and computed traces.** The measured onset delay depended strongly on where its fit window ended. With computed traces ending earlier than the scan, the comparison is not like-for-like.
- **Measured uncertainty:** bootstrap over the sweeps. The fit SEM underestimated the error several-fold, and a 95 % interval can include 0.
- **Spectral-parameter systematics:** onset delays depend strongly on the Gaussian broadening and on the energy shift. Report a band over a realistic range (e.g. broadening 0.3–1.0 eV, shift ±0.3 eV).
- **Pump-shift systematics:** δ from a band fit vs a peak difference can change the initial channel populations a lot. Estimate it from the existing single points.
- **Fit on the native lineouts with their SEM.** Smoothing before a fit biases the errors.
- **Interim subsets:** ensemble numbers from a non-random subset (e.g. the trajectories that paused first) are not yet a test. Leaving one out moved an onset delay by several fs.

## Excited-state absorption vs bleach mismatch: the scale-free excitation-fraction test [validated 19–20 Nov 2026]
- **What happened:** every window's shape was reproduced, but only with its own factor; the computed ESA/bleach ratio was a factor of a few off.
- **The test:** convert each window into the excitation fraction it implies, f_w = ΔOD_w / (K · ΔA_w), with ΔA_w per excited molecule and K (OD per unit computed absorbance) from the production fit of the measured pump-off spectrum (edge step excluded). **A correct theory gives one f for all windows.** Different f values locate the problem without any free scale.
- **Rule out, one by one, with numbers:** photoselection and probe polarization, the probe level (PT2, larger basis + RAS3; kedge_along_trajectories.md "probe-level benchmark"), above-edge offsets under a window, and line-shift what-ifs of the suspect line (shift it by a few tenths of an eV, recompute the windows).
- **Then the measured fluence decides** between the remaining readings (e.g. "ESA too weak" vs "bleach refilled by unmodelled lines or multiphoton products"); say so instead of choosing.

## Analysis heuristics that saved time [validated 18–20 Nov 2026]
- **Find the observable that carries the hypothesis.** A window-to-window onset delay was insensitive to the branching between two product channels (set by the first molecules to arrive), while the **rise time** of one window was sensitive to it. Test a hypothesis on the quantity that moves.
- **If every window is slower in the experiment, look for a common cause first** (a longer effective IRF, a wider spread of initial geometries/energies than the Wigner ensemble) before window-specific explanations.
- **A small coherence part under surface hopping is partly imposed** by the decoherence correction; a wavepacket calculation on a model is the independent test (../../mctdh/SKILL.md).
- **A "revival" in a window:** recompute it with the isotropic probe and with the population part only; if it survives both, it is nuclear (e.g. a vibration of the fragment that moves a line in and out of the window), not rotation or electronic coherence.
- **Fast wiggles of single trajectories** can be zero-point X–H motion modulating line energies; they average out in the ensemble and are not observables.
- **Testing a predicted oscillation in the data:** fix the averaging windows around the predicted extrema **before** looking, compute contrasts per sweep (SEM over sweeps), and quote significance; say which part of a contrast overlaps another decay.

## Recalibrating the measured time zero against the theory, and testing the IRF [validated 17 Nov 2026]
- **Only on request, and only the measured axis.** The computed t = 0 stays the pump centre.
- **Fit:** χ²(dt) of the native measured lineouts (sweep SEM) against the IRF-convolved computed traces over the rise region, with one free factor per window; 68 % range from a bootstrap over sweeps.
- **Report the fit-range dependence.** When the computed rises are faster than the measured ones, the shift lines up the half-rises, not the onsets; aligning the onsets can need a shift of the opposite sign. Report which windows drive the fit: one window alone may prefer no shift.
- **Freeze the agreed value into the single measured-axis setting** (e.g. `experiment.time_zero_shift_fs`), so that every figure, delay window and onset fit uses it. A shift applied in one figure only gives two time axes in one report.
- **Keep a check, not a second shift.** The final figure refits the remaining shift and reports it (≈ 0 when consistent). Define the fit range on delays that move with the axis: a fixed numeric range on the shifted axis selects other delays and fakes a residual shift of ~1–2 fs.
- **Delays and rise times do not depend on the shift; each measured onset moves by exactly the shift.** Check this after every change.
- **Is a rise-time mismatch instrumental?** Convolve the impulsive computed traces with Gaussians of increasing FWHM and read the 10–90 % edges. If only an implausibly long IRF (several times the pump duration) reaches the measured rise, or no IRF does, the difference is in the dynamics or the probe, not the instrument.

## Energy windows (ROIs) of the window traces [validated 18 Nov 2026]
- **One set of ROIs for theory and experiment.** When a ROI moves, move it for both. Don't invent a theory-only window or a theory-only clipping of negative values without asking: the user rejected both.
- **Why a ROI may have to move:** the fitted Gaussian (~1 eV) spreads the computed bleach of a ground-state line into a neighbouring window that is positive in the measurement. The computed trace then cancels or turns negative at late delays (down to −10 % of the bleach depth in one case). A useful diagnostic is the first energy where the computed ensemble ΔA drops below −1 % of the bleach depth at any delay; report it and let the user choose the edge.
- **Measured traces for a new ROI:** cut the pixels from the experimentalists' corrected map, with the same delay/pixel processing as their lineouts. Select by the pixels' own energies or indices; rounded eV edges once dropped edge pixels (see "Re-deriving window traces" below).
  - Check first: on their own pixels, the map cut must reproduce their lineouts to machine precision.
  - Without per-sweep maps, scale the SEM and the sweep spread of their nearest window by √(pixel ratio), and say so in the figure.
  - Their refined timings and their time-axis convention were derived on their ROIs; label them as such.
- **Make it a one-line change:**
  - one config key for the ROIs, plus a figure option (`--roi W=LO,HI`) that redraws in under a minute from cached maps;
  - the trajectory loader recomputes every stored window trace from the maps with the current ROIs, so no figure reads traces assembled with older ones.
- **Optional, off by default: positive part only.** Clip the computed map at 0 inside a window, then average, then apply the IRF. Clipping is not linear, so for an ensemble clip the mean map, and bootstrap by resampling trajectories → mean map → clip.
- **Single trajectories** whose absorption has left the window can be genuinely negative there; report that rather than tuning the window to hide it.

## Measured data: use the experimentalists' processed products [validated 14 Nov 2026]
- **Compare only with their processed products:**
  - corrected (background-subtracted) ΔOD maps;
  - per-sweep pixel-window lineouts with sweep SEM;
  - ON/OFF static spectra;
  - delay-window spectra.

  Don't use raw or intermediate data.
- **Their LATEST analysis folder supersedes earlier imports.** Read the products directly (one loader per product in the project's results layer; pattern, not shipped). Delete the old imported copies, so that no display can fall back to them.
- **Re-deriving window traces from the map with eV windows** silently dropped edge pixels (16–26 % differences in two windows) and underestimated the SEM 1.5× (correlated pixels). Use their pixel-window lineouts.
- **Don't combine measurement days for pump-on spectra** unless the backgrounds agree. One day's pump-on background had a pre-edge offset and its map an offset at negative delays. Combine static spectra only where the days agree.
- **Their processing code may exist only on their laptop.** Their latest code is then the executed notebook or the slides; ask for a newer one if figures must change.
- **Time-axis conventions:**
  - **The measured axis carries the experiment's convention** (e.g. a fitted onset = 0, plus any offset they choose). Apply it in one place: one config key, one function (`results.T_SHIFT`).
  - **The theory is never shifted** (computed t = 0 = pump centre) and never auto-aligned on an onset. Any alignment is opt-in (`--align`) and labelled.
  - **When the data source changes, carry such conventions over explicitly.** One was lost once, and a default onset alignment of the computed axis would have moved the theory.
  - **Onset fits must not depend on the origin:** start values and bounds are relative to each trace's fit window.
- **Data integrity of delivered products** [validated Nov 2026, experimental-analysis projects]:
  - validate derived index columns (bin indices, delay labels) against an independent field: in one product a bin index had been scrambled to chance level and was recovered from the timestamps;
  - narrow matching windows (peak finding, calibration matching) can alias onto a neighbouring peak: match coarse-then-fine, and have an independent agent or script verify the matches;
  - a restricted solve (e.g. only selected states or channels) can hide ground-state depletion; check the total;
  - legacy or forced calibrations are provisional until checked against the current data; label them so;
  - log such problems in the record and report them to the data owners; never "correct" their conventions on your own.
- **Import tool** (pattern, not shipped): an `import_experiment.py --products A.h5 B.h5` writes a sweep-weighted static CSV and one ΔOD npz per run, and sets the config keys. Once the experimentalists have a final analysis folder, prefer direct loaders.

## Extracting figures and data from a presentation (.pptx) [validated]
- **No unzip on the login node:** use Python `zipfile`.
  - Slide text is in `ppt/slides/slideN.xml` (`<a:t>`).
  - Images are in `ppt/media`, located via `ppt/slides/_rels`.
- **Trace a plotted curve:**
  - find the frame (dark rows/columns) and the gridlines (light-gray rows/columns spanning the frame);
  - map pixels to axis values;
  - pick the line colour, excluding the alpha fill and the legend region;
  - take the top cluster per column, and subtract the baseline.

## Published reference data [validated 15–16 Nov 2026]
- **Audit published numbers:** compare tables with figures. A paper's supplementary table can carry an extra, undocumented shift relative to its own figure; digitizing the figure sticks (~0.04 eV pixel resolution) revealed one.
- **Compare relative energies first,** align spectra on the first peak, and print every shift used. Use **one alignment convention across all figures** of a deliverable; a computed substituent shift that is not robust is shown as a bracket, not applied. [validated 22 Nov 2026, Example A]
- **Database spectrum files: check the column semantics** before plotting [validated 23 Nov 2026, Example A]. In one database format the oscillator strength is the *last* column and some files carry extra raw-count columns; reading a fixed column index turned one molecule's "measured" curves into raw counts in several figures before it was found. Assert the column header/units on read, and plot each new reference file once against its source figure.
- **"Show it if you claim it."** A claimed agreement ("reproduces the main feature") was retracted after a direct overlay with the digitised measurement showed a ~eV offset. Never state agreement without the overlay on the same axis.
- **Check what was actually computed and published**, from the paper text, not from a summary.
  - Example: a paper gave only ground→core and core→double-core dipoles, no valence↔core ones.
  - Example: the authors noted that no experimental spectrum existed.
- **Literature access from S3DF:**
  - PMC full text works with WebFetch, but PMC file downloads hit a proof-of-work page.
  - The Europe PMC API `https://www.ebi.ac.uk/europepmc/webservices/rest/PMC<id>/supplementaryFiles` returns a zip with the ESI and all figures.
  - Extract PDF text with PyMuPDF.
  - Publisher PDFs give HTTP 403 from S3DF. arXiv/OSTI manuscripts, Zenodo records and NIST WebBook/CCCBDB worked. [validated 17 Nov 2026]
- **Every final result shows benchmark plots against other codes and published data** (e.g. CVS/REW-TDA, published spectra, experiment), with a statement of how good the agreement is.
