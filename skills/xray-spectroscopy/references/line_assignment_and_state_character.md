# Line assignment (NTOs, transition-dipole direction) and state character

Status tags as in kedge_along_trajectories.md. The project tools named here (`fc_states.py` state character, `kedge_lines.py` NTO assignment, `ct_analysis.py` direction labels, `analyze_common.py` for fixed geometries) are **pattern, not shipped** (Tier 2). Shipped building blocks: `lib/auqlib/molcas_h5.py` (`nto()`, `TransitionDensities`, `state_table(character=...)`) and `xas_bridge.py` (lines t_fk, ω_fk per state).

## Do this before any dynamics [validated 12 Nov 2026]
- At the FC point, compute the character and symmetry label of every valence state, the K-edge spectrum of every state, and the NTO assignment of every strong line. Write the expected physics into the run docs.
- **A measured window with no line from any state at FC must come from nuclear motion** (e.g. bond fission). That is a testable prediction for the trajectories.
- **A generic pattern:** excited-state absorption into the orbital the pump half-filled appears below the ground-state line (eV scale). A pumped state with a valence hole gives new 1s→(hole) lines below the ground-state edge.

## NTO assignment of X-ray lines [validated]
- Run RASSI `TRD1` over the stage-B VAL + CORE JobIphs, one multiplicity at a time.
- SVD each transition density in the Löwdin basis: SVD of S^½ T S^½.
- **One NTO must be the core 1s.** Check its 1s s-character ≈ 1.
- The other is the receiving orbital. Name it by atomic populations (per element), the p orientation on each atom (in or out of the molecular plane) and irrep, e.g. "C 1s → σ*(<irrep>)".
- For fixed-geometry matrices, write every S₀/V → core line with its NTO character (`core_transitions_all.csv`, `nto_vectors.npz`).

## Label lines by transition-dipole direction during bond fission [validated 15 Nov 2026]
- **Why:** the 1s orbital is a sphere on the probed atom, so a dipole transition needs a (partly) empty final orbital with p character on that atom. The transition dipole points along that p component.
- **Rule:** label each core transition k → f of the wavepacket by the direction of t_fk.
  - "along bond B" if |u_B·t|²/|t|² > 0.6, i.e. within ~39° of the bond;
  - "other" otherwise (perpendicular, X–H directions, mixed).
- **No orbital assignment needed.** Near equilibrium the p along the bond is part of σ*. After the split it is the half-filled p of the radical: one orbital, continuously.
  - The line *energy* measures how much the antibonding interaction pushes that orbital up.
  - The line *intensity* measures its vacancies and its alignment with the probe polarization.
- **Check that the labels are unambiguous:** for two labelled directions at an angle θ, a line exactly along one has cos²θ of its weight
  along the other; this must stay well below the 0.6 cut.
- **Validate:** the labelled parts must add up to the full computed spectrum and window traces (< 2 %).
- **At late delays the label must follow the remaining fragment, not the leaving one** [validated 20 Nov 2026].
  - Once the leaving fragment is several Å away, its direction from the probed atom drifts away from the axis of the probed orbital: cos² between the two fell from ~1 while bonded to ~0.3 at late delays.
  - The radical line then fails the cut and lands in "other". Most of the late signal of the radical window was filed as "other", although almost all of those lines lay along the remaining fragment's axis.
  - Fix: label the breaking-bond/radical class by the axis of the remaining fragment (it coincides with the breaking bond while bonded), at least once the fragment has separated.
  - Check per delay bin: the "other" share of each window, its centroid energy, and the fraction of it along the fragment axis. A growing "other" share at the radical-line energy is the symptom.
- **Early "other" lines can be delocalized σ* combinations over several bonds of the probed atom.** Their dipole can
  point between the labelled bonds, so they pass no single-bond cut. Name them in the legend instead of "other transitions".
- **Pitfalls found:**
  - use the calculation-scale ω with the calculation grid; mixing in the shifted ω gave a 4–15 % mismatch;
  - the bleach is the full S₀ spectrum at t = 0, not the S₀ amplitude left in the wavepacket.
- **Probe bandwidth limits assignment:** with an eV-wide probe, lines a few tenths of an eV apart are one window. Say which state populations each window tracks, and test whether a window rise is geometric (line motion) before reading it as population transfer (ledge_rixs_pfy.md §4). [validated 22 Nov 2026, a thio-nucleobase project]
- **Bond-length effect check:** compute S₀ at the same geometries. If S₀ shows the same line shift, the shift is a bond-length effect (the bonding/antibonding splitting collapsing), not an excited-state effect.

## State character [validated]
- **Hole/particle orbitals** from ΔP = P_k − P_S₀ (AO densities), with Mulliken populations per element and p orientation per atom.
- **Irreps of the molecule's point group (C₂ᵥ shown as an example) from reflection operators built on the AO basis:** an atom permutation times a real-harmonic parity.
  - Under y → −y: +1 for m ≥ 0, −1 for m < 0.
  - Under x → −x: (−1)^m for m > 0, +1 for m = 0, −(−1)^|m| for m < 0.
  - Molcas real harmonics: m > 0 cos-type, m < 0 sin-type.
- **State symmetry** = Γ_hole ⊗ Γ_particle. Label XMS states by their dominant CAS′ root through |W|².

## Define target states by CHARACTER, never by energy rank [validated 16 Nov 2026]
- **Why:** labels change identity between calculations (basis, roots, active space).
  - A discrepancy between two groups' dipole matrices ("the 5th excited state has |μ| ≈ 2 a.u." vs "≈ 0.01 a.u.") was a different state in that slot: a π-only space puts the bright B-band ππ* there, a space with σ* puts a dark πσ* there.
  - Neither matrix was wrong.
- **Character rules used for an aromatic molecule** (ring frame: x = long axis, z = ring normal; `analyze_common.py --select character`):
  - πσ*(X–H) = the lowest root with n(RAS3) > 0.5 and the S₀ NTO on σ*(X–H);
  - the ππ* pool = roots with n(RAS3) < 0.5;
  - Lb = the lowest of the pool;
  - La = the lowest pool root with |μx| > |μy| and f > 0.01;
  - Bb = the brightest remaining pool root **with f ≥ 0.3** (a brightness floor).

- **Leave a slot empty and flagged when no root passes its rule** (NaN, an availability mask, "missing" in every table and in the validation file); never fill it with the next best root. What happened: in a larger basis the root window ended below the bright B band and the "brightest remaining" rule put a nearly dark ππ* root into the Bb slot of a delivered tensor; with the floor the slot is empty and flagged. Likewise a πσ*(X–H) slot stayed empty when the diffuse RAS3 orbitals of a basis gave no σ*(X–H) root. [validated 17 Nov 2026, Example A]
- **The valence window must contain the B band.** ≥ 16 roots sufficed only **without diffuse functions**; in diffuse bases Rydberg/πσ* roots fill the window and ~24 were needed. Check the highest root's energy against the band you need before running the chain. [validated 17 Nov 2026, Example A]
- **Core states:** the lowest roots of each manifold, character = dominant NTO, with n(1s) checked.
- **Plot order:** order rows by label, not energy. Keep the old energy-ordered set for comparison.
- **Match states between calculations by NTO character** (n(σ*), polarization), never by rank.
- **The "representative" line** of an excited state is the strongest *pre-edge* line (below the S₀ edge), not the strongest overall. An above-edge extra root otherwise wins.

## Molecular-frame (xyz-resolved) dipoles [validated 16 Nov 2026]
- **Deliver the signed μx, μy, μz** of every pair, plus the permanent dipoles, in a stated molecular frame (origin, axes).
  - Use a signed-log diverging colour map.
  - Note that the overall sign per pair is a RASSI phase.
- **Split XAS sticks into their x/y/z parts** (2/3) ΔE μ_α², which sum to f_iso.
- **Selection-rule check** (approximate symmetry): ππ* in plane; 1s→π* and pure πσ* out of plane (z); 1s→σ* in plane.
  - A "πσ*" state that is in-plane polarised and bright is borrowing intensity through a near-degeneracy, e.g. a basis artefact (../../openmolcas/references/methods_soc_and_benchmarks.md).
- **Permanent dipoles** of localized core-hole states differ strongly from S₀. A charge-transfer state has a large one.
