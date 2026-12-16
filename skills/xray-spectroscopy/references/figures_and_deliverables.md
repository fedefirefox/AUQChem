# Figures, notebooks and deliverables for theory-vs-experiment X-ray work

Status tags as in kedge_along_trajectories.md. Template: a production project's `analysis/` layout (a notebook builder → results notebook, `figures/`). Collaborators judged this layout very useful, so reuse it for a new system and extend it in place rather than redesigning.
Shipped: the figure style `scripts/figstyle.py` (palette, widths, units, the measured reference always drawn, `require_measured=True`, PNG + PDF + `_data.npz`; [scripts_xray.md](scripts_xray.md)) and the maps/traces of `scripts/assemble_xas.py`. The notebook builder, the per-trajectory, ensemble and final figure scripts, the results layer and the movie maker named below (`build_notebook.py`, `traj_figure.py`, `ensemble_figure.py`, `final_figure.py`, `results.py`, `movie3d.py`) are **pattern, not shipped**: rebuild them from this file.

## The presentation defines the look of measured data [validated 14 Nov 2026]
- **Draw measured maps and lineouts exactly as on the experimentalists' latest slides**, not with their analysis notebook's interactive defaults.
  - Switching to those defaults (a different diverging colormap, wider colour limits, other smoothing) was rejected immediately: it no longer looked like their results.
- **How:** extract the slide images (pptx `ppt/media` via the slide rels; fits_onsets_and_experiment.md), and read the captions. Copy:
  - the processing named there: corrected map, delay binning, Gaussian display σ for maps and lineouts, ±1 sweep SEM bands;
  - the colormap and symmetric limits, the energy range;
  - the axis labels, line colours and styles (ON solid / OFF dashed);
  - the annotations (e.g. a literature ionization potential).
- **Reproduce that from their processed data. Never add your own smoothing.**
  - Plots may use their smoothed lineouts; fits use the native ones.
- **Computed maps shown next to measured ones use the same colormap**, with their own stated scale.
- **When one figure is flagged as wrong, fix that figure first and deliver it.** Mention wider implications in one line. Re-importing data, refitting benchmarks or changing other figures is fine when it clearly serves the goal and the original versions are kept; decisions on the measured data stay with the experimentalists.

## Always on the same axes [validated]
- Show computed vs measured on the same axes. State:
  - the scale factor;
  - the energy shift;
  - the t₀ convention (computed t = 0 at the pump centre; the measured axis as the experiment defines it).
- **Default every figure to the experiment's polarization geometry.** Keep the other scenarios for a separate, clearly labelled section (orientation_and_polarization.md).
- **Theory figures emulate the literature figures the community knows,** e.g. energies along the dissociation coordinate coloured by asymptotic channel group, plus group populations vs time.
- **Keep the same window colours and names** as the experimentalists' slides, and put the windows on every map.

## Benchmark figures: the measured reference is enforced in code [validated 21–22 Nov 2026, two projects]
- **What happened:** the rule "every benchmark shows its measured reference on the same axis" was written down after a user correction and was still broken three more times in the next project (a UV-vis, an L-edge and a RIXS figure without the measured curve, the last one after the rule existed); each was caught only by the user.
- **The rule:** every benchmark/figure script takes the reference as an input and **refuses to draw** without it, or draws the stamp **"NO MEASURED REFERENCE"** (plus the reason) into the panel. The figure audit (consistency pass before delivery) checks for the stamp and lists every stamped figure in the report. A reference energy drawn as a line is not a reference curve.
- **Compare like for like:** show the best set-up (or the published/literature one) and, next to it, the simplest theory (e.g. TDA/TDDFT) and the measurement, in one panel with the same broadening and alignment; never only the worst variant. A figure that showed only the weakest theory was rejected.
- **Graphical energy shifts:** at most **one** global shift per figure, labelled with its value and the named bands it was fitted on; the unshifted curve is always shown (thin or dashed) or one click away; different shifts per panel or per curve are not allowed without a label each. A shifted model is never used for the pump, the initial conditions or the dynamics, which run on the unshifted energies (only the measured-axis time-zero convention is a separate, labelled setting). [validated 22 Nov 2026, user corrections of inconsistent shifts]
- **Self-normalised curves hide absolute differences.** Normalising each curve to its own maximum removes a factor-of-several difference in absolute yield; state it in the caption or report the ratio of the absolute values. [validated Nov 2026, the published Example D case]
- **Delay axes:** plot reference vs theory on the raw delay axis; fitted offsets (time zero, best delay) go into the validation notes, not into the main figure, unless the owner of the data asks for them (then labelled).

## One comparison convention for every trace plot [validated 17 Nov 2026]
- **One shared helper draws every computed-vs-measured window trace** (summary, ensemble, scenario, combined and final figures), so that no figure keeps an older rule:
  - the computed trace convolved with the instrument response (zero before the pump; state the IRF as FWHM in intensity);
  - one least-squares factor **per window**, weighted by the measured sweep SEM, on the native lineouts, only where both curves exist;
  - the measured traces as measured: ΔOD, the experiment's time axis, the factors in the legend.
- **A factor never flips a sign.** For a single trajectory a window can be anti-correlated with the measurement, and its own least-squares factor comes out negative. Use the positive all-window factor there and print it.
- **Why per window:** when the computed bleach/absorption intensity ratio is off by a factor of a few, one global factor fits one kind of window and misses the others. Maps and delay-window spectra keep one factor and a stated colour limit, because a spectrum cannot be scaled per window.
- **"Normalize it so it looks better"** from an experimentalist usually means a display setting: the colour limit of a map, or the multiplication factor of a lineout. Offer that first, before building fit objectives. A variant some prefer: each measured trace × the factor that puts its extremum on the computed one (display only, factors printed).
- **Comparing with a coarse long scan** (e.g. 8 fs steps to several hundred fs, next to a fine short scan) [validated 20 Nov 2026]:
  - **Give the theory the display's delay smoothing** on top of the IRF (here the mean of two native delays, then a Gaussian of 0.75 bins). Otherwise a sharp computed peak is compared with a smoothed measured one.
  - **Normalize the measured lineout** by the inverse of the least-squares factor of the drawn computed trace on the native lineouts (sweep-SEM weighted, where both exist). The theory then stays identical to the short-scan figure.
  - **The extremum variant failed here.** On a slowly rising window it put the late measured maximum on the early computed one, and with a running-mean extremum single noisy points overshot.
  - **Quote the agreement as a scale-free shape correlation** (Pearson r of computed vs native measured, from 0 to the end of the theory). An R² against the computed variance came out strongly negative from noise alone, most of all for a flat bleach.
- **Signs as measured.** Fitting a bleach with a rise model on −y is fine, but draw it back negative. A display flip made a bleach look like an absorption in several figures.
- **Never put measured and computed traces on twin y-axes.** Independently autoscaled zeros hid the signs.
- **Scale fits only where the measurement exists.** `np.interp(t_calc, t_meas, y_meas)` holds the last measured value flat beyond the scan and biased a factor by ~20 %. Pass `left=right=NaN` and drop NaN in the fit.
- **Unnamed data columns:** when processed products list the windows only by position, assert their energy ranges against the configured windows when reading them.
- **Display settings live in the project config,** so pipeline reruns keep them; every figure is fast to recreate from cached inputs plus its own `<figure>_data.npz` (qc-workflow rule 10).

## Per-trajectory summary figure [validated on a pseudo-trajectory and real trajectories]
`traj_figure.py`, notebook §3f, one PNG per trajectory:
- **Image rows** at selected delays (e.g. 0/5/10/15/20/30 fs), in the molecular plane: ELF, Δρ (hole/electron), coherence part.
- **Panels:**
  - (a) group populations + singlet character;
  - (b) key distances and angles;
  - (c) top: bond ELF; bottom: Δq per fragment (q(wavepacket) − q(S₀, same geometry), Becke cells, full vs no coherences). Reserve headroom above the curves for the legend: twin axes with 7+ lines were unreadable;
  - (d) ELF along the breaking bond vs t;
  - (e) computed K-edge ΔA map with the windows;
  - (f) window traces vs measured, one factor per window (the positive all-window factor where a window's own factor would flip the sign), printed in the legend.
- **A compact dynamics-only version** is used until a trajectory's spectra exist.

## Ensemble figure and movie [validated 13–14 Nov 2026]
- **The same layout for the ensemble mean** (`ensemble_figure.py`, §4e):
  - body frame, with the leaving fragment always on the same side (../../sharc/references/pes_and_plotting_conventions.md);
  - bootstrap bands;
  - a mean-ELF row labelled **descriptive**, the bond ELFs, and the ELF along the leaving bond.
- **Ensemble movie** (§4f, one frame per fs):
  - mean ELF and mean Δρ with the mean nuclei (bonds dashed beyond 1.25 × the covalent radii);
  - every trajectory's nuclei as small dots (the spread of the nuclear wavepacket);
  - next to it, the mean K-edge at that delay vs the measured spectrum.
- **Overview of all trajectories** (§4g), and **N(t) in every per-time panel**.
- **Pitfall:** a helper that adds the K-edge only when *all* members have spectra silently drops the K-edge panels when the dynamics set is larger than the spectra set. Build from the subset with spectra, and say so in the label.

## Final figure [validated]
`final_figure.py`, §6:
- measured ΔOD vs computed ΔA (production broadening and a narrower 0.3 eV Gaussian to show the line motion);
- window traces with error bands;
- spectra at selected delays and the experimentalists' delay-window spectra (with SEM), against the computed spectra averaged over the same windows;
- an onset table; the per-window factors of the traces and the single factor of the map and spectra, all printed.

Alignment of the time axes is opt-in only. A window whose ESA and bleach cancel has no onset (n/a).

## Folder and notebook layout [validated 14 Nov 2026]
- **Figures:** `analysis/figures/` holds only global results (experiment, benchmarks, ensemble, final). Each trajectory has its own `analysis/figures/trajectories/<name>/`, published there by the assembly stage.
- **Notebook:** `build_notebook.py` writes the notebook, and `--run` executes every cell headless against real data plus mock trajectories (environment variables for the trajectory root and the figure dir).
  - Sections activate as data appear.
  - The notebook only plots; the analysis layer (`results.py`, numpy only; pattern, not shipped) does the work: experiment loaders and display processing, benchmark loaders, `load_traj`, `diagnostics`, `normal_mode_projection`, `ensemble`, `write_movie`.
- **Rebuilds:** a per-trajectory assembly job can queue a notebook rebuild ~30 min later.
- **Mapping:** document the figure ↔ notebook section ↔ tool mapping in the QUICKSTART ("Where the figures appear").
- **Physics:** put the interpretation in `analysis/figures/physics.md`. Give the short answer first, then the method of each figure, then caveats (subset size, descriptive quantities, partition dependence).

## Deliverables checklist [validated 16 Nov 2026]
- A rerunnable notebook, METHOD.md (exact level of theory, every shift, every approximation), and physics.md.
- **Benchmark plots against other codes and published data,** with a statement of how good the agreement is; each with its measured reference or the "NO MEASURED REFERENCE" stamp (above).
- **For a paper:** the publication package (below); for collaborators: the theory package (below).
- **The full μx, μy, μz in the molecular frame**, not only |μ| or f, including the core ↔ valence blocks.
- **A physical interpretation of every result:** what each state is, what each X-ray line is (which orbital the core electron goes to), and how they map onto the measured windows. Propose interpretations the trajectories can test.
- **Use established methods and cite them:** NTOs, SHARC ensemble practice, normal-mode projections, bootstrap errors, importance sampling, ELF/TDELF, Becke partitioning, Head-Gordon index.
- **Mark descriptive quantities** (mean ELF, basins) and **subset caveats** on the figures themselves.
- **At the end, deliver 3D GIFs** of the electronic rearrangement (TDELF + Δρ), aligned on the remaining fragment (`movie3d.py`).
  - An ensemble-averaged 3D movie rebuilt from kept densities. [pending]

## Representative trajectory [validated 18 Nov 2026; 22 Nov 2026, Example E]
- **Choose it objectively:** the trajectory closest to the ensemble mean in units of the ensemble spread, over several quantities at once (e.g. populations, key bond lengths, window traces). Save the choice figure (distance of every trajectory) next to the movie.
- **Never choose it by agreement with the measured onset or any other comparison quantity**; that turns a movie into evidence it is not.
- In a blinded project prefer a trajectory that is identical in the frozen and the final version (../../qc-workflow/references/blind_prediction_protocol.md).

## Theory package for collaborators [validated Nov 2026]
- One zip with: the figures (PNG + PDF), the plotted data (CSV/NPZ), METHOD.md, physics.md, a README that maps every figure to its data file, and a **standalone replot script** that reads only the shipped data (no project code, no cluster).
- Test the replot script from the unzipped folder in a clean environment before sending.

## Publication package [validated 22 Nov 2026, Example E; Nov 2026, the published Example D case]
- **Per figure:** a one-page PDF at journal column/page width (e.g. 179 mm; fonts embedded), an SVG with live text (each panel its own group), a 300 dpi PNG, and a raster of the PDF at print size for a readability check.
- **Plotted values** next to each figure (CSV + NPZ with every curve, map, N(t) and fitted number shown) and one `CAPTIONS.md` that defines every symbol, normalisation, window, broadening, shift and N.
- **A MANIFEST/VALIDATION per figure:** the input files with SHA256, the regeneration command (about a minute from cached data), and an **independent reconstruction of the headline number** (a second script or agent recomputes it from the inputs).
- **A restyle never changes a number:** compare the plotted-value files with a pre-restyle backup; any difference is a bug until explained.
- **Citation labels** in figures and captions are checked against the .bib (key, year, first author).
