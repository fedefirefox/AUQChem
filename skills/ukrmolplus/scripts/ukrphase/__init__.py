# SPDX-License-Identifier: Apache-2.0
"""ukrphase: analysis layer for UKRmol+ photoionization partial-wave dipoles (complex amplitudes and phases).

Modules
  parsers      RSOLVE pw-dipole files (UNFORMATTED/FORMATTED) and DIPELM photo_MFDip readers
  amplitudes   DIPELM conventions: real harmonics X_lm, Coulomb phase, coherent MF amplitude, sigma
  phase        phase masks, segment-wise unwrapping, relative phase, dphi/dE and tau
  orientation  orientation-averaged interference correlations and the alias-free (v2) effective phase
  observables  sigma(E) and beta(E) from a dipoles.h5 file
  export       dipoles.h5 / phase table / momentum-space (k-grid) export
  kspace       d_eps(k) at arbitrary photoelectron momentum from dipoles.h5
  inputs       CoreHoleModel: native UKRmol+ inputs (scatci_integrals, CONGEN, SCATCI, DENPROP, CDENPROP,
               SWINTERF, RSOLVE, DIPELM) for core-hole static exchange + target-virtual L2
  geometry     XYZ reader, full isotope mass table, optional C2 orientation/symmetrisation
  orbitals     target-orbital containment inside the R-matrix sphere (PySCF)
  localize     localized (per-atom) core-hole amplitudes, DENPROP and Dyson sign conventions (PySCF)
  selftest     `python -m ukrphase selftest` (synthetic data only; no UKRmol+ binaries)

Conventions: skills/ukrmolplus/references/conventions_and_outputs.md and scripts_ukrmolplus.md.
Tested 2026-11-23: selftest (synthetic pw files, analytic beta/sigma/phase checks) PASS; parser + amplitude layer
reproduces DIPELM sigma and photo_MFDip of a CH4 C 1s run (validate_against_dipelm.py).
Provenance: generalized from a photoionization-dipole project library (UKRmol+ 3.3.0 production runs on
saturated hydrocarbons and an N2 benchmark).
"""
HARTREE_EV = 27.211386245988      # CODATA 2018
HBAR_EV_FS = 0.6582119569         # eV*fs
ALPHA = 1 / 137.03599907          # value used by DIPELM (dipelm_defs.f90)
BOHR_MB = 5.2917721092e-11**2 * 1e22   # a0^2 in Mb, as DIPELM (dipelm_defs.f90)

__version__ = '1.0'
