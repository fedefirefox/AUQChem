# Electronic wavefunction on grids: density, ELF/TDELF, basins, unpaired electrons, real-space charges

Status tags as in kedge_along_trajectories.md.

**Code:**
- bundled: `lib/auqlib/gto.py` (basis on grids with gradients, analytic AO overlap, contraction renormalisation) and `scripts/wavefunction_grid.py` (`check` AO-overlap self-check, `charges` Mulliken/Löwdin/Becke + Tr(PS), `plane` ρ/ELF/TDELF); usage in [scripts_xray.md](scripts_xray.md);
- pattern, not shipped (rebuild from this file): ELF basins and unpaired electrons (`elf_basins.py`, `radical.py`), profiles/cubes, isosurfaces, 3-D movies and the per-trajectory figure (`isosurface.py`, `movie3d.py`, `traj_figure.py`).

These run in the per-trajectory charges chain (stage 10r), **before** the storage step write-protects the trajectory.

## Why
Experimentalists want the time-dependent electronic structure next to the nuclear motion and the X-ray observable ("an ELF-type picture"). Provide it, and make clear what each quantity measures.

## Basis functions from OpenMolcas HDF5 (no external package) [validated]
- **What every RASSCF/RASSI `.h5` holds:**
  - `PRIMITIVE_IDS`: (center, l, shell), 1-based;
  - `PRIMITIVES`: exponent and coefficient for a *normalized* primitive (for ANO, every contracted function has its own coefficients over a shared exponent set);
  - `BASIS_FUNCTION_IDS`: (center, shell, l, m) in AO order;
  - `CENTER_COORDINATES` (bohr), `AO_OVERLAP_MATRIX`.
- **Angular part:** real solid harmonics (Helgaker eq. 6.4.47–50).
  - p is ordered (x, y, z) = m (+1, −1, 0).
  - d and f use m = −l…l with the Helgaker sign convention, which matches Molcas for l ≤ 3.
- **Self-check, always:** reproduce `AO_OVERLAP_MATRIX` analytically (Cartesian Gaussian-product overlaps). This verifies ordering, signs and normalization in one go.
  - With an ANO-RCC basis, the max deviation was 1.7·10⁻⁸ (file rounding).
  - With aug-cc-pVDZ the rounding gave 1e-6. Renormalise each contracted function (then 2e-15). [validated 19 Nov 2026, Example C]
  - **Molcas renormalises contracted basis functions; a grid evaluator must do the same,** or this self-check stalls at 1e-6 to 1e-8 and every density inherits the error. `auqlib.gto` does it: 1.1e-15 / 3.9e-15 on two production C1 cases where the earlier evaluator gave 1.1e-6 / 1.7e-8. [validated 23 Nov 2026]
  - Gradients matched finite differences to 10⁻⁹.

## Wavepacket density matrix [validated]
- **Definition:** P(t) = Σ_ab ψ_a* ψ_b D_ab.
  - D_ab are the spin-summed (transition) densities of the CAS′ states (RASSI `TRD1`, upper triangle only).
  - ψ are the SHARC MCH coefficients expressed in CAS′ spin components: ψ = Wc·(p·c_MCH in MOLCAS order), via the XMS rotation W and the snapshot mapping phases.
- **Only pairs with the same S and M_S contribute.**
- **Population vs coherence:** P_pop (a = b only) is the incoherent mixture; ρ_full − ρ_pop is the coherence part (charge migration).
- **S₀ at the same geometry:** the same pipeline with c_MCH = e₁. Then Δρ = ρ_wp − ρ_S₀(R(t)) separates the electronic excitation (hole < 0 < electron) from the nuclear motion.
- **The reference must keep its character.** Near a crossing with the ground state, the lowest adiabatic state can take
  the excited character: in a solvated charge-transfer ensemble, 15 % of the runs after 35 fs had an LMCT-like lowest
  adiabatic state. Δρ, fragment charges and hole measures relative to it then go to ~0 while the excitation is still
  there; a 50 fs localization statistic came out 27 % instead of 47 %.
  - Check the reference's character along every trajectory.
  - Use a reference of fixed character: in a vibronic model, the lowest state of the ground-state diabatic block at the
    same geometry and field.
  - Quote returns to the ground state as diabatic populations, not as the active state's index.
  [validated 5 Dec 2026]
- **Check:** Tr(PS) = number of electrons at every snapshot.
- **Singlets without SOC:** run RASSI (`EJOB` + `TRD1`) on SHARC's own per-step JobIph (the JobMix).
  - The energies must equal SHARC's H diagonal (1e-6 Eₕ).
  - Signs (plus one overall convention) come from SHARC's phase-tracked dipoles in output.dat; flag a residual > 1e-3 a.u. [validated 19 Nov 2026, Example C]
- **Symmetry:** at a symmetric geometry the coherence contributions to atomic charges vanish by symmetry. They appear with asymmetric motion.

## ELF [validated on real snapshots]
- **Formulas:**
  - τ = ½ Σ P_μν ∇φ_μ·∇φ_ν (no natural-orbital diagonalization needed);
  - D = τ − |∇ρ|²/8ρ, D_h = (3/10)(3π²)^{2/3} ρ^{5/3};
  - ELF = 1/(1 + (D/D_h)²).
- **Name and citations:** the spin-summed Becke–Edgecombe (JCP 92, 5397 (1990)) / Savin (Angew. Chem. 31, 187 (1992)) ELF evaluated with the correlated 1-RDM. That is the "natural-orbital ELF" of Feixas, Matito, Duran, Solà, Silvi, JCTC 6, 2736 (2010).
  - It is approximate for multiconfigurational wavefunctions (no pair density). Say so.
- **Display:**
  - mask ρ < 10⁻³ a.u. (ELF → noise in the tails);
  - draw an ELF = 0.8 contour;
  - give Δρ a robust colour limit: the 99th percentile outside 0.35 Å of the nuclei, since core values dominate the maximum.
- **No X–H bond-ELF line.** ELF → 1 near any proton because one orbital dominates the density there. A C–H "bond ELF max" is 1.00 at every delay, in S₀ as well, so it carries no information. For X–H bonds the informative quantity is the V(X,H) basin population.

## Time-dependent ELF (TDELF) and the current term [validated]
- **For coherent wavepackets use TDELF** (Burnus, Marques & Gross, PRA 71, 010501 (2005)): D = τ − |∇ρ|²/8ρ − |j|²/2ρ.
  - j = Σ Im(P)_μν ∇φ_μ φ_ν, from the antisymmetric imaginary part of the 1-RDM.
  - **Check:** a single complex orbital must give ELF = 1 everywhere.
  - For our wavepackets the current term changed the ELF by ≤ 10⁻⁴; ρ and τ dominate.
- **Bug found while adding it:** `(D[j, i].T).reshape(nb, nb)` transposes a flat vector, which does nothing. The lower-triangle transition densities were used untransposed.
  - The real (density) part survived only because it is symmetrized afterwards. The antisymmetric (current) part cancelled exactly.
  - **Always reshape before transposing, and test with random complex amplitudes.**

## ELF is localization, not charge [validated 13 Nov 2026]
- ELF measures pair localization (bonds, lone pairs, bond breaking), not charge.
- For "where did the charge go", show the excitation density Δρ = ρ_wp − ρ_S₀ (hole/electron) next to it, plus real-space fragment charges.
- If a collaborator's definition must match a paper's supplementary, ask for that definition.

## Real-space fragment charges [validated 13 Nov 2026]
- **Orbital-based definitions** (for comparison only): Mulliken q_A = Z_A − Σ_{μ∈A} (PS)_μμ; Löwdin uses S^½PS^½. Report the population-only part (a = b) too; the difference is the coherence-driven charge motion.
- **Don't plot absolute Mulliken/Löwdin fragment charges during bond fission with diffuse ANO-RCC functions.**
  - The schemes disagreed even on the *direction* of a fragment's charge change.
  - Löwdin put more than half an electron on a departing, nearly neutral fragment.
- **Plot Δq = q(wavepacket) − q(S₀ at the same geometry) in real-space Becke cells** (Becke, JCP 88, 2547 (1988)), with the Bragg–Slater size adjustment (each element's radius, tabulated in `wavefunction_grid.py`).
  - This is the Δρ map integrated over each fragment. Its sign and time profile were the same in all three schemes.
  - It is linear in the density, so ensemble-average it directly.
- **Grid:** Becke Gauss–Chebyshev radial (75 / 100 / 150 points for Z ≤ 2 / Z ≤ 18 / Z > 18) × a
  590-point Lebedev sphere.
  - It integrates the electron count within 2·10⁻⁵, and charges agree to 10⁻⁴ e with 1.5× and 2× denser grids.
  - Cost: ~3 s per snapshot for 3 density matrices of a small molecule.
- **`scipy.integrate.lebedev_rule(n)` takes the polynomial degree, not the point count:** 29 → 302, 41 → 590, 53 → 974 points.
- **The conda PySCF 2.13.1 crashed on S3DF milano (AMD EPYC 7713).**
  - The build was `_1400`, for `_x86_64-microarch-level=4`. AVX-512 code in PySCF's own `libcgto.so` raises "Illegal instruction" (SIGILL, rc 132) at the first `mol.intor('int1e_ovlp')`; import and `gto.M` succeed.
  - That is why the grid code here is self-contained numpy.
  - Level-3 (zen3) builds (e.g. pyscf-2.15.0 `_1300`) and the PyPI 2.15.0 wheel work. Check with `conda list | grep microarch` and objdump for zmm instructions ([pyscf](../../pyscf/SKILL.md)).
- **Plot Δq for every fragment, not only the one asked about** (every fragment, including the departing and the remaining ones). The values sum to zero, which is a built-in check.
- **Charge transfer or homolytic?** Follow the Becke charge of the departing fragment in the wavepacket *and* in S₀ at the same geometries.
  - If both go to ~0 together, there is no net charge transfer: what moves is pairing/spin.
  - Look separately for hole localization, e.g. a hole delocalized at t = 0 that localizes later.

## ELF basins (topological analysis) [validated 15 Nov 2026]
- **Method:** steepest-ascent basins of the (TD)ELF on a 3D grid (0.15 Å), named by which atomic cores each basin touches (Silvi & Savin, Nature 371, 683 (1994)).
  - This gives the electron count per chemical unit: bond pairs, lone pairs, a new monosynaptic basin on the radical centre.
- **Grid integration loses heavy-atom cores.** That is fine for the valence shell (~97 % of the valence electrons recovered).
- **Basin assignment flickers near the bond-breaking point.** Use a ~3 fs running mean, and call basins descriptive.

## Unpaired electrons as a radical gauge [validated 15 Nov 2026]
- **Method:** the odd-electron population from the natural orbitals of the wavepacket's 1-RDM: Head-Gordon's u = n²(2−n)², Becke-partitioned onto the atoms. ~3 s per snapshot.
- It is the spin-free generalization of the spin density on a radical centre, and the standard measure of radical/diradical character.
- A singly excited state has ~2 unpaired electrons in total. Track where they sit, and compare with S₀ at the same geometry.
- **Use it to explain a spectral feature:** check whether a window's ΔA grows monotonically with the unpaired electron on the probed atom.
- **Caveat:** the count depends on the index (Head-Gordon is nonlinear) and on the partition.

## Difference maps and frames [validated 15 Nov 2026]
- **For "where does the electron structure change" questions:** ELF(t) − ELF(0) and ρ(t) − ρ(0) of the excited molecule itself (relative to its own t = 0), in the frame of the remaining fragment.
  - Δρ vs S₀ at the same geometry answers a different question (the excitation itself).
  - **Mask the moving cores** (heavy atom 1.1 Å, C 0.35 Å), and take the colour scale from the probed atom's surroundings.
  - **Leave ≥ 3 Å of map margin** around a heavy atom; 1.8 Å clipped a departing fragment's valence shell.
- **Plane:** the instantaneous molecular plane through the key atoms (axes fixed by atoms that keep their bonds; state them in the caption). Out-of-plane atoms are drawn as projections.
- **Bond profiles:** ELF/ρ/Δρ along each bond from the probed atom (−0.6…4.2 Å).
  - The time map of ELF along the stretching bond, with the departing fragment's position overlaid, is the compact bond-breaking picture.
  - The descriptor is the bonding-region ELF maximum (20–60 % of r).
- **Cube files** every 5 fs (ELF, ρ, Δρ; 0.15 Å grid) in a frame Kabsch-aligned to t = 0, so VMD/ChimeraX/VESTA renderings don't drift.
- **Cost:** ~1.5 s per snapshot on one core (22k plane points + the bond lines + 3 density matrices). With cubes every 5 fs, a 31-delay trajectory takes ~1 min and ~60 MB, so it fits inside the existing assembly job (no extra Slurm stage).

## 3D rendering without VTK/skimage [validated]
- **Isosurfaces:** marching tetrahedra in numpy (6 tetrahedra per cube; sphere area error −0.06 %), drawn as a Poly3DCollection with a Lambert shade.
- **Movies:** Pillow GIFs. A 31-frame movie on a 0.22 Å grid takes ~40 s.
- **3D movie panels:**
  - a TDELF isosurface at 0.8 (pair localization);
  - Δρ (red = electron gained, blue = hole), because ELF is not a charge density.
  - Core regions masked; frame aligned on t = 0 or on the remaining fragment.

## Ensemble means of these quantities [validated 14 Nov 2026]
- **Δρ, the coherence part and Δq are linear in ρ,** so their weighted ensemble mean is the ensemble's density change.
- **A mean ELF is descriptive only.** ELF is not linear in ρ, so it is the average localization of the trajectories, not the ELF of the ensemble density. Label it so, or show representative trajectories.
- **Build body-frame means one trajectory at a time** on the 1 fs grid (memory), after relabelling the leaving fragment and mirroring it to a fixed side (../../sharc/references/pes_and_plotting_conventions.md).
- **An ensemble-averaged 3D movie** can be rebuilt from the kept stage-A densities without rerunning anything [pending].

## Fragmenting molecules and DFT ground-state frames [validated 19 Nov 2026, Example C]
- Show S₀ frames until the fragments are > 4 Å apart, plus 200 fs.
- Blank bond ELF/Δq once a bond is past the bond-graph cut.
- For UKS frames, show the spin density and the spin-polarised ELF.
- Take key-moment stills, with a selection that terminates when moments coincide.
- **The map grid must follow the fragments.** [validated 22 Nov 2026, Example C]
  - **What went wrong:** a fixed in-plane box (±3.6 Å around the ring centre, which is fine for the intact
    molecule) lost the fragments 15–80 fs after the hand-off. 77 % of the S₀ frames were clipped, and it was found
    only when the movies were rendered.
  - **The fix:** grow each frame's grid on one fixed lattice (0.08 Å) until every atom fits, with 2.0 Å around heavy
    atoms and 1.5 Å around H. On a common lattice, ensemble sums add each frame at an integer offset.
  - **The check:** before rendering, test per frame that every atom lies inside the grid. Recompute only the
    frames that fail, and write each frame atomically (temporary file, then rename).
- **Keep each DFT frame's density matrices** (α and β, with the geometry and the frame axes). A new grid or view is
  then a cheap re-evaluation, not another SCF. Here it would have saved ~100 core-h and a cluster round-trip.
- **Views:**
  - the per-trajectory movie zooms out with the grids (the running union of their extents) and carries a scale bar;
  - each still shows its own grid;
  - the ensemble view is the region where the shown mean is defined, plus 1 Å, never shrinking. If the view
    follows the atom cloud instead, a few far fragments shrink everything else;
  - all summary columns share one scale.
- **Broken-symmetry UKS single points can land on another solution than the dynamics followed** (1.2 % of frames,
  0.4–19 mEh, ⟨S²⟩ 0.2–0.8, near diradicals). Compare each frame's energy with the trajectory's and flag the
  differences. Don't silently mix solutions.
