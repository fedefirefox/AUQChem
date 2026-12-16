# OM-002: RASSCF `CRPR` core projector does nothing when NFRO + NISH > 0
- **Program / version:** OpenMolcas v26.06 (git `b65003763`), RASSCF, routine `MKPROJ`.
- **Found:** 2026-11-15, a two-edge common-RAS1 production run (openmolcas golden rule 6).
- **Status:** confirmed. Upstream: not reported.
- **Symptom:** a second core site handled with `CRPR` is not projected; the core-hole states collapse without any
  error.
- **Cause:** `MKPROJ` used the first (inactive) MO columns instead of the active ones whenever inactive or frozen
  orbitals exist.
- **Workaround / patch:** [patches/openmolcas/crpr_mkproj_nish.patch](../../patches/openmolcas/README.md)
  (LGPL-2.1), checked by `patches/openmolcas/check_patch.sh`.
- **Check:** openmolcas `core_hole_gate.py` on the core blocks: RAS1 energies and the gap fail without the patch.
