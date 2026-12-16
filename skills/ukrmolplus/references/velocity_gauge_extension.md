# Velocity-gauge photoionization dipoles: an add-on to UKRmol+ 3.3

UKRmol+ 3.3.0 (GBTOlib 4.0.0, CDENPROP, RSOLVE, DIPELM) gives length-gauge dipoles only: its one-electron property
integrals are multipoles r^l X_lm, and a grep of GBTOlib, UKRmol-in and UKRmol-out finds no gradient (∇) operator.
The velocity gauge was added as a small, separately built extension; the installed UKRmol+ was not modified.
Status: [validated 2026-11-11 on a CH₄ C 1s benchmark and one production system; project files
`velocity_gauge.py` and a separately built Fortran helper (pattern, not shipped; the recipe below is complete)]. It is not part of any UKRmol+ release.

## 1. Model in which both gauges are exact
- Initial state Φ₀ = the HF determinant (as in ePolyScat). Final states Ψ⁻ = the unchanged UKRmol+ N+1 continuum
  states (static exchange + target-virtual L², coupled hole channels).
- Only ⟨hole|O|unoccupied orbital⟩ one-electron integrals enter; all other l = 1 integrals and the ion–ion dipoles are
  set to zero. This gives exactly
  - length: D_L = ⟨Φ₀| Σ (r − ⟨r⟩₀) |Ψ⁻⟩ (origin independent);
  - velocity: D_V = ⟨Φ₀| Σ ∇ |Ψ⁻⟩ / ω (length-equivalent form, ω = I_p + E_scat).
- For exact eigenstates of one Hamiltonian D_V = D_L; the difference measures the model error (frozen-orbital initial
  state vs static-exchange final state). Because the hole orbital is compact, the inner-region integral equals the
  all-space one (no surface term).
- Why not the UKRmol+ default initial state (lowest N+1 eigenstate = Φ_HF + a small 1s → continuum admixture)? Its
  extra length-gauge terms involve continuum–continuum and ion–ion dipoles. CDENPROP stores one value per unordered
  orbital pair and canonicalises pairs in the L²–L² block, so an antisymmetric operator (∇) cannot be represented
  there. Hence both gauges are given for the HF initial state. [validated, source reading]

## 2. Implementation (four steps)
1. **Orbitals on a grid.** A small GBTOlib program (`orbital_values`, same normalisation as `orbitals_to_cube`)
   evaluates every target and continuum orbital of `fort.16` on a PySCF Becke/Treutler molecular grid (level 5,
   pruned where the hole orbitals vanish; ~5e5 points for a medium molecule).
2. **Gradient integrals.** ⟨h|∂_q|a⟩ = −⟨∂_q h|a⟩, with the analytic gradient of each hole orbital h from the Molden
   file (PySCF `eval_ao` with derivatives). ⟨h|q|a⟩ and ⟨h|a⟩ on the same grid are kept for validation.
3. **Patched CDENPROP.** `cdenprop_vel` = the original CDENPROP object linked with a patched
   `ukrmol_interface.f90` (`apply_property_override`): if the environment variable `UKRMOL_PROPERTY_OVERRIDE` names a
   file, the listed property integrals replace GBTOlib's (all l = 1 integrals zeroed first) and the originals are
   logged to `<file>.orig`. Built against the existing build directory with its own module directory, so no original
   object or `.mod` file is touched. GBTOlib property index for l = 1: lmq = l² + l + m + 1 → y = 2, z = 3, x = 4.
4. **Ion properties.** CDENPROP reads `fort.124` = `fort.24` with the ion–ion dipole records zeroed (`lutdip = 124`);
   SWINTERF keeps the original `fort.24` (outer-region multipole potentials). SWINTERF and RSOLVE are the standard
   binaries. Post-processing divides the RSOLVE dipoles by ω when the run is marked `"gauge": "velocity"`; everything
   downstream (localization, k-space, orientation averages, package) is gauge-agnostic.
- New run directories `<run>_hf_velocity` and `<run>_hf_length` (same machinery, length operator) hold symlinks to the
  inner region of `<run>`; no new integrals. Cost ~10 min per variant on 16 threads. [validated]

Build sketch (flags must match the main build):
```bash
FFLAGS="-fdefault-integer-8 -std=f2018 -O3 -fopenmp -Dusempi -Dsplitreduce -Dmpithree -Dblas64bit"
$FC $FFLAGS -I$BUILD/source/gbtolib/mod -J build/mod -c src/ukrmol_interface.f90 -o ukrmol_interface_patched.o
$FC -fopenmp $BUILD/source/cdenprop/CMakeFiles/cdenprop.dir/cdenprop.f90.o ukrmol_interface_patched.o \
    -o bin/cdenprop_vel $BUILD/lib/libcdenprop.a $BUILD/lib/libukplus_utilities.a $BUILD/lib/libukplus_interfaces.a \
    $BUILD/lib/libukplus_utilities.a $BUILD/lib/libGBTO.a $BUILD/lib/libukplus_global.a <MKL ILP64 + ScaLAPACK libs>
```
The patched object must precede `libGBTO.a` on the link line so that it replaces `ukrmol_interface.o`.

## 3. Validation checklist (all passed) [validated 2026-11-11]
| check | criterion |
|---|---|
| GBTOlib hole orbital on the grid vs the Molden orbital | ~1e-13 |
| grid ⟨h\|q\|a⟩ vs GBTOlib's own dipole integrals | ≤ ~1e-6 relative (grid level 5) |
| ⟨h\|h⟩, ⟨h\|a⟩ on the grid | 1 and 0 to ~1e-8 |
| R-matrix (`fort.21`), channel (`fort.10`) and K-matrix (`fort.19`) files, velocity vs length run | byte-identical apart from the run date/time in the header |
| ratio ⟨h\|∂_z\|a⟩ / ⟨h\|z\|a⟩ over significant pairs | not a constant (spread of tens of %; median of order the orbital-energy gap): the velocity result is not a rescaled length result |
| DIPELM on the raw velocity pw files, after undoing 1/ω and the sign convention | reproduces the processed MF amplitudes to ~1e-14 |
| override actually applied | logged in every velocity CDENPROP run |
| external benchmark (CH₄ C 1s vs ePolyScat test34 at 4.35 eV KE) | the velocity form agreed best with ePolyScat's own velocity result |

Lessons:
- On the production system the MF dipole **phases** were far more gauge-robust than the magnitudes; quote the
  velocity–length spread of |d| as part of the model uncertainty and recommend one gauge explicitly. [validated]
- For core ionization the velocity form weights the region near the compact 1s orbital. [general guidance]

## 4. Conversions
- Momentum matrix element ⟨Ψ⁻_k|ε·p|Φ₀⟩ = i ω d_V(k) (p = −i∇, a.u.). Store d_V = ⟨Ψ⁻|p|Φ⟩/(iω) so that both gauges
  have the same units and formulas; the loader's `p()` multiplies back by iω.
- Velocity-form cross section σ_V = 4π² α |⟨∇⟩|²/ω = 4π² α ω |D_V|², the length formula with D_V.
- ω inside these conversions is the model photon energy (model I_p + KE), even if users later shift I_p to experiment.
