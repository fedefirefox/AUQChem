# Potential-energy plots of trajectories, rigid scans, movies, and the equivalent-fragment convention

Status tags as in bugs_and_patched_binary.md. Tools: the project's `pes_scan.py` (rigid-scan array + report stage) and `traj_movie.py`: pattern, not shipped (Tier 2).

## Plotting a trajectory on potential surfaces [validated 14 Nov 2026]
- **Plot a trajectory against its own state energies.** SHARC stores all states at every step, so the active state lies exactly on one of its surfaces.
- **A rigid 1D cut is only comparable along the coordinate it scans with the others fixed.**
  - Example: a rigid cut at fixed bond length, plotted against a spectator distance, is not the surface of a trajectory whose bond is breaking.
  - A collaborator saw exactly this: "the trajectories do not follow the PES". During the fission that spectator distance barely changes, so the energy falls almost vertically against it.
- **Draw a 2D rigid scan in its own coordinates** (moved bond × angle), with derived distance contours, not in sheared coordinates. Report the median rigid-scan vs own-energy difference to show its limits.
- **Never plot a mean energy against a mean coordinate.** It lies on no surface.

## Rigid scans with the dynamics' electronic structure [code-path tested on a pseudo-trajectory; 2D array validated]
- **1D:** all SO states along one bond from the S₀ minimum, with the same setup as the dynamics, as one job walking outward.
  - Each point starts from the previous point's `MOLCAS.{1,3}.JobIph.0`, copied to `MOLCAS.{1,3}.JobIph.init`. SHARC_MOLCAS prefers it over `RasOrb.init` at step 0.
- **2D:** an array over angles × bond distances (e.g. 7 × 12 points), with all states and the other atoms fixed at the S₀ minimum.
- **Expect a few failed points** (e.g. 2 of 84); the report must tolerate them.
- **Optional stage:** status treats it as optional.

## Trajectory figure and movie [code-path tested]
- **Figure:** the curves, plus the trajectory's own energies against the stretching bond.
  - The active state is a time-coloured line, and hops are crosses.
  - The pump spectrum is drawn at the left edge at computed energies (E_exp + δ).
- **Movie:** a Pillow GIF (or an MP4, see the showcase movie below), one frame per 2 steps (~4 MB for 76 frames, a few seconds to make). Panels:
  - the molecular frame in the instantaneous molecular plane over the nearest ELF map, with group populations;
  - the point on the curves;
  - the computed observable at that delay (×scale) against the measured one.
- **Showcase movie** [validated 21 Nov 2026, Example E]:
  - molecule in the centre-of-mass frame, in the first frame's orientation; limits from the largest projected extent over all frames;
  - time, active state and fragments as figure text outside that panel, so leaving fragments never cross them;
  - state energies drawn faint in full, the past drawn over them, the active state as a dot;
  - events (hops, bond breaking, hand-off) appear when reached; measured vs computed reference times with their labels on opposite sides; stills at the key moments;
  - MP4 with an existing ffmpeg (check shared facility conda envs), then a GIF from the MP4 via `palettegen`/`paletteuse` at the same playback speed.
- **Choose the representative (showcase) trajectory objectively, never by agreement with the measurement.** Default: the trajectory closest to the ensemble mean over several quantities (event times, channel, key distances, observable traces), each in units of the ensemble spread; among near ties prefer clean energy conservation and identical data in the frozen and final versions. Print the criterion on the figure (and keep the choice figure). Picking it by "its event time next to the measured onset" makes the movie look like a confirmation. [validated 17–22 Nov 2026; corrected rule]

## Motion analysis [validated]
- Distances and angles of the key coordinates.
- **Normal-mode projections** after mass-weighted Kabsch alignment, as in SHARC's `trajana_nma.py` (`results.normal_mode_projection`).
- Weighted ensemble means with bootstrap intervals, and multi-frame xyz movies (`results.write_movie`).
- **Products by bond graph:** bonded if r < 1.3 × the sum of covalent radii; a channel counts once it persists 50 fs. Preregister it, and use one rule for figures, movies and the observable. [validated 19 Nov 2026, Example E]

## Symmetry-equivalent leaving groups [convention adopted 14 Nov 2026]
- **If symmetry-equivalent groups can leave, label each trajectory by fate, decided at its end:** the group that leaves (the longer bond at the end) and the one(s) that remain.
- **Relabel per trajectory before averaging** bond lengths, charges or body-frame maps. Averaging by atom number, or by the instantaneous longer bond, washes out the fission.
- **Draw the leaving group on the same side (left) in every image, movie and body-frame average.**
  - Mirror u → −u in 2D, or turn 180° about y in 3D (a proper rotation).
  - An earlier ensemble figure put the leaving group on the other side. Check older figure code for this.
- **Body frame:** define it from atoms that keep their bonds, and state the axes in the caption.
