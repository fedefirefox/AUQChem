# SHARC 4.1: bugs found

- **Base:** SHARC 4.1, commit `ec7ae737` (upstream `main`, release 4.1).
- **Details, evidence and checks:** [skills/sharc/references/bugs_and_patched_binary.md](../../skills/sharc/references/bugs_and_patched_binary.md).
- **Patches:** [patches/sharc/](../../patches/sharc/README.md) (GPL-3.0-or-later).

| ID | Component | Title | Status | Upstream | Fix |
|---|---|---|---|---|---|
| SH-001 | `input.F90` | `army_ants` never assigned: any value ≠ 0/1 skips surface hopping entirely (13/20 trajectories made 0 hops) | confirmed (2026-11-13) | not reported | patch 0003 |
| SH-002 | `input.F90` / `qm.f90` | `phase_correction_algo` default set before `calc_overlap` is read, keyword then ignored; value 1 (Zhou) loops without exit: sharc.x hangs at ~95 % CPU | confirmed (2026-11-13) | not reported | patch 0003 (always defined; Zhou loop capped at 100 sweeps) |
| SH-003 | `restart.f90` | a restart restores `calc_dipolegrad` but not `calc_dipole`: no DM after any restart, stale dipoles in `output.dat` | confirmed (2026-11-16) | not reported | patch 0003 (`calc_dipole = 1` after restart) |
| SH-004 | `restart.f90` | LP-ZPE counts and arrays written when LP-ZPE is off (never allocated): crash or unreadable `restart.ctrl` with gfortran | confirmed (2026) | not reported | patch 0001 |
| SH-005 | `wfoverlap/source/write_allocmod.pl` | `foreach $type qw(...)` is a syntax error in Perl ≥ 5.18: wfoverlap does not build | confirmed (2026) | not reported | patch 0002 |
| SH-006 | `SHARC_MOLCAS.py` `_get_overlaps` | expects a `++` line after "OVERLAP MATRIX FOR THE ORIGINAL STATES"; OpenMolcas v26.06 ends the block with `--- Stop Module`: every NACDR request dies (IndexError) | confirmed (2026-11-17) | not reported | `patches/sharc/SHARC_MOLCAS_remedies.py` |
| SH-007 | `integrators.f90` | the velocity-Verlet integrators rewrite `restart.traj` every step and ignore `nowrite_restart_files`: ~20 s of a ~23 s step (76 states x 229 atoms, 837 MB per step) | confirmed (Dec 2026, LVC/MM) | not reported | patch 0004 |
| SH-008 | `electronic.f90`, `nuclear.F90` | a hop between MCH states without a coupling vector (different multiplicity or M_S, reached through SOC) with `ekincorrect >= 2`: a = b = 0 passes the frustration test for any gap and the rescaling is 0/0, so Ekin = NaN and the QM call crashes | confirmed (Dec 2026, LVC/MM) | not reported | patch 0005 (velocity criterion for that hop) |
| SH-009 | `bin/SHARC_LVC.py` `rotate_multipoles(_deriv)` | quadrupole off-diagonals built with 0.5x and returned 2x: correct only at zero rotation (MCH energies off by up to 1.6e-4 Eh for 0.2-2.4 deg solute rotations with `do_kabsch true`) | confirmed (Dec 2026, LVC/MM) | not reported | interface patch `lvc-multipole-rotation.patch` |
| SH-010 | `bin/SHARC_OPENMM.py` `run()` | the energy is requested only with `h` but always read: every SHARC_QMMM + SHARC_OPENMM trajectory crashed at its first hop (gradient-only call) | confirmed (Dec 2026, LVC/MM) | not reported | interface patch `openmm-energy-on-gradient-only-calls.patch` |
| SH-011 | `bin/SHARC_LVC.py` multipole energy | the dipole term uses R = r_atom − r_pc with a +R/R³ prefactor, opposite to the physical (and resp.py) convention: the dipole part of every multipole fit enters H and its gradients with the wrong sign (P1 in bugs_and_patched_binary.md) | confirmed (code reading + single-point test, Dec 2026) | not reported | write the fit dipoles × −1 in the template; the LVC/MM single-point gate checks the sign |
| SH-012 | `bin/SHARC_LVC.py` | SOC is not rotated with the Kabsch matrix, and the `el_quadrupole` rotation uses the unrotated array (P3) | confirmed (code reading) | known upstream (as noted in the reference); not reported by us | none needed for population dynamics (spin axes body-fixed); state it |
