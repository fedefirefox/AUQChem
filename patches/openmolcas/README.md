# OpenMolcas patches

Patch files only. No OpenMolcas sources or binaries are shipped. OpenMolcas is LGPL-2.1, and each patch here is a
derivative of the file it modifies, under the same licence (LGPL-2.1-only). Each patch file states this in its header.

| Patch | Fixes | Written against | Status |
|---|---|---|---|
| `crpr_mkproj_nish.patch` | `CRPR` (RASSCF core projector) silently does nothing when NFRO+NISH > 0: `MKPROJ` used the first (inactive) MO columns instead of the active ones | v26.06, git `b65003763` | validated 15 Nov 2026 on a two-edge common-RAS1 production run |
| `xchemqc_expcsf_lex_init.patch` | `EXPCSF` drops determinants from printed CSF expansions (it reads `LEX` entries that `INIT_LEX` never sets), so XCHEM's `&rdm` stops with "Transformation from CSF … is not unitary" ([OM-005](../../reported-bugs/openmolcas/OM-005-expcsf-unset-lex.md)) | the XCHEM fork, branch `xchemqc`, commit `faf92af3` (not v26.06: the same code there is `expcsf.F90`, untested) | validated 21 Dec 2026: water CAS(8,6)/cc-pVDZ inputs from `&rdm` through `&dta` and `&plot`; the `hydrogen_tiny` gate still passes |

## Check before applying
Run `bash check_patch.sh <OpenMolcas source root>`. It dry-runs every patch on a **copy** of the touched files and
reports one of four results:
- applies cleanly;
- already applied;
- conflicts: upstream changed the routine, so check whether it is already fixed there;
- skipped: the tree lacks the patched file. Either the patch is written for another tree (the table above), or
  upstream moved or renamed the file, so check the table before trusting a skip. A tree that no patch matches fails.

`bash check_patch.sh selftest` needs no sources. It rebuilds each hunk's pre-image from the patch and checks that the
post-image comes out.

## Apply and build
Option A, your own build tree:
```bash
cd <OpenMolcas source root>
patch -p1 --dry-run < <plugin>/patches/openmolcas/crpr_mkproj_nish.patch && patch -p1 < <plugin>/patches/openmolcas/crpr_mkproj_nish.patch
cmake --build <build dir> -j 8        # incremental: only the rasscf module recompiles and relinks
```

Option B, an overlay next to a shared build that must stay untouched. This is how the fix ran in production.
Put `<overlay>` under the software root as its own variant, e.g. `<software-root>/openmolcas/<version>-<variant>-crpr`,
and register it (hpc-s3df software_root.md); never inside a project folder.
1. Compile the patched `src/rasscf/mkproj.F90` with the build's own flags and module directory. For an MKL ILP64 build
   these include `-cpp -fdefault-integer-8 -fopenmp -O2`. Take the exact command from the build's
   `CMakeFiles/rasscf*.dir/flags.make`.
2. Replace the object in a copy of the module's static library (`ar r librasscf.a mkproj.F90.o`).
3. Relink `rasscf.exe` with the link line from the build's `link.txt` into `<overlay>/bin/`.
4. Make every other entry of the overlay a symlink to the shared build (`bin/*`, `lib`, `data`, `basis_library`,
   `.molcashome`, ...). Copy `pymolcas` itself: it resolves its own real path.
5. Point `MOLCAS=<overlay>` at it (`run_molcas.sh` takes `MOLCAS` from the environment).

Verify the CRPR overlay:
- `test/standard/000` still lands.
- A two-site RAS1 input with inactive orbitals and `CRPR` now removes the second site's no-hole configurations: the
  RAS1 occupation per root is 1.000 on the intended site.
- The core-hole gate passes on every core block (`skills/openmolcas/scripts/core_hole_gate.py`).

For the EXPCSF patch on the XCHEM fork the same steps differ in three places:
- the fork builds one static library, so the patched `expcsf.f.o` replaces the member of a copy of `lib/libmolcas.a`;
- the flags come from `CMakeFiles/molcas_ci_util_obj.dir/flags.make`, with `-module` pointed at the overlay's own
  object directory so that the shared build's `.mod` files stay untouched;
- every executable that contains `EXPCSF` is relinked, not only one: `nm` finds it in `rasscf`, `caspt2`, `casvb`,
  `last_energy`, `loprop`, `mcpdft` and `numerical_gradient` (7 of the fork's 40). XCHEM reaches it through `rasscf`
  (`&rdm`), and the other six would otherwise keep the bug.

Point the XCHEM environment's `MOLCAS` at the overlay (xchem skill, `install_and_test.md` §4). Verify the EXPCSF
overlay [validated 21 Dec 2026]:
- an input whose CI has a four-open-shell singlet prints all 6 determinants of the `uudd` CSF with `PRSD` (norm 1);
  without the patch the neutral water CAS(8,6) CI (XCHEM's source state) printed 5 for CSF `2uu2dd`;
- the fork's `test/standard/000` and `003` pass with `MOLCAS_TEST=CHECK`;
- the xchem skill's `hydrogen_tiny` gate passes 4/4 (`xchem_gate.py`).

## Licence notice
OpenMolcas is free software, distributed under the GNU Lesser General Public License, version 2.1
(<https://gitlab.com/Molcas/OpenMolcas>, file `LICENSE`). These patches are distributed under the same terms, without
any warranty. The full licence text is [COPYING](COPYING): the FSF-distributed LGPL-2.1 file with the postal
address; gnu.org's current copy differs only in the address and the example signature. Each patch starts with
`SPDX-License-Identifier: LGPL-2.1-only`. The plugin's own code (Apache-2.0, including `check_patch.sh`) only calls
OpenMolcas as an external program.
