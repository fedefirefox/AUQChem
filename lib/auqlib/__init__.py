# SPDX-License-Identifier: Apache-2.0
"""auqlib: shared Python of the AUQChem plugin (stdlib + numpy; h5py/scipy only where a module needs them).

Modules
  molcas_h5   one reader for OpenMolcas RASSI/RASSCF HDF5 files (SF/SO states, signed/complex dipoles, quirks)
  molcas_orb  OpenMolcas INPORB/RasOrb files (read/write, #INDEX type labels, partitions), any symmetry
  sharc_io    the one SHARC I/O library: SHARC <-> OpenMolcas ordering, QM.in/QM.out/output.dat/output.lis readers and
              writers, stale-DM detection, sign recovery from pair edges (used by the sharc and xray tools)
  gto         contracted Gaussian basis of an OpenMolcas .h5 on grids (AO overlap self-check)
  xas_math    oscillator strengths, impulsive-probe absorption (population + coherence), broadening, photoselection

Scripts import it with
    import os, sys
    sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
    from auqlib import molcas_h5
Every module has a `selftest` (python -m auqlib.<module> selftest, or python <module>.py selftest).
"""
__version__ = "1.6.4"
HARTREE_EV = 27.211386245988
BOHR_ANG = 0.529177210903
AU_TIME_FS = 0.02418884326585747
