# One software root per user for shared builds: install once, register, reuse [validated 4 Dec 2026]

Status tags as in slurm_accounts_and_moves.md. Placeholder: `<software-root>` = the user's one software directory
(set as `AUQ_SW=` in `$AUQ_HOME/site.conf`).

**Scope.** The root holds the *shared* installs: compiled codes and their patched variants (OpenMolcas, SHARC,
UKRmol+, MCTDH, ...) and the runtime env they are linked against. The aim is ONE copy of each build, never one per
project. A project may own its Python env (venv or conda) for its analysis tools; that is good practice. Bulk
long-term data (trajectories, archives) go to the data area, not here.

**Why.** After six projects, every code ran from software installed *inside other projects*:
- the only OpenMolcas build, SHARC and the base conda env sat in one finished project;
- the patched-OpenMolcas overlay and the PySCF venv sat in a second project, UKRmol+ in a third;
- archiving or moving a finished project would have broken all running ones;
- package caches (several GB each) and build trees were scattered, envs were duplicated, and the 30 GB home filled
  with caches.

The binaries had those paths compiled in (RPATH), and about 400 run directories had them frozen in (MOLCAS.resources,
runQM.sh, sharc_binary.txt), so the clean-up needed copies plus symlinks at every old path instead of a simple move.

## The rule (decide it BEFORE the first install)
1. **One root per user, `AUQ_SW`.** Put it on fast group/project storage (e.g. `<group-storage>/<user>/software`;
   shared builds are a few GB). Keep big data on the data area.
   - **Never under `$HOME`** (30 GB quota). `$AUQ_HOME` (default `~/.auqchem`) holds only site.conf and guard state,
     not software.
   - **Never inside a project folder** (a finished project must be archivable without breaking the others).
   - **Not on purgeable scratch.**

   The first time any AUQChem skill is about to install or build something, the agent:
   - reads `AUQ_SW` from site.conf;
   - if it is unset, proposes a fast group/project area the user can write with room for a few GB (`df -h` it; ask
     the site which area is faster), asks the user once, writes
     `AUQ_SW=` into site.conf, and creates the layout below.
2. **Check `<software-root>/REGISTRY.md` before installing.** Reuse a registered build or env if it fits (same code,
   version, variant, CPU target). Install only what is missing.
3. **Fixed layout; versioned folders are never overwritten.** A new version or variant gets a new folder.

   ```text
   <software-root>/
     REGISTRY.md            one row per item: name | version/commit | variant (flags, patches, CPU target) | path |
                            origin (old path, if moved: now a symlink) | built (date, script) | tests passed |
                            used by (projects) | status (current / old); then a "Not here" list of project-owned envs
     openmolcas/<version>-<variant>/        e.g. v26.06-mkl-omp: source + build
     openmolcas/<version>-<variant>-<patch>/  overlay: symlinks into the base build + relinked executables
                                              (recipe: patches/openmolcas/README.md, Option B)
     openmolcas/<patch>-patch/              the patch, its .orig and the link command (provenance of the overlay)
     sharc/<version>/ and sharc/<version>-patched/   BUILD_DIR of patches/sharc/build_sharc_patched.sh
     ukrmolplus/<version>/                  install/, src/ (tarballs + SHA256SUMS), local patches as subfolders
                                            (e.g. velocity/ for a patched CDENPROP); the build tree reduced after tests
     envs/<name>/          SHARED envs only: the runtime env each build is linked against (e.g. qc-base, ukrmol) and
                           any env used by more than one project (e.g. a PySCF env); lock file next to it
     python/               standalone CPython (uv python install) used by the venvs and by site.conf PY=
     kernels/<name>/       Jupyter kernelspecs pointing at envs/; register with `jupyter kernelspec install --user`
     cache/conda-pkgs/  cache/uv/  cache/pip/    every package cache (never ~/.conda/pkgs, never ~/.cache)
     build-logs/           build and test logs (kept)
   ```
4. **Site facts point at the root; projects contain no copies of shared builds.**
   - site.conf stays the only place for site facts. It holds `AUQ_SW=` and, as absolute paths under it, `PY=`,
     `MOLCAS=`, `SHARC=`, `SHARC_X=` (values are read literally: write the full path).
   - A project-specific patch is a variant under the root, registered like any other build.
   - A project's own Python env lives in the project (`<project>/env/` or `<project>/software/venv`): pinned (lock
     file), built from the root's `python/` and caches, and listed in the project's METHOD.md. It uses the root's
     interpreter, never another env's (a venv whose `bin/python` links into a shared runtime env breaks when that env
     moves or is upgraded).
   - **Promote, don't share.** As soon as a second project uses an env as its interpreter (e.g. `QCPY=` pointing into
     another project's venv), move that env to `<software-root>/envs/` (copy, verify, link) and register it.
     Otherwise archiving the first project breaks the second.
   - A project's METHOD.md records which REGISTRY rows it used, so results stay reproducible.
5. **Caches and installs go to the root.** Before installing set:
   - `CONDA_PKGS_DIRS=<software-root>/cache/conda-pkgs`;
   - `UV_CACHE_DIR=<software-root>/cache/uv`, `PIP_CACHE_DIR=<software-root>/cache/pip`;
   - `UV_PYTHON_INSTALL_DIR=<software-root>/python`.

   Unset `CONDA_ENVS_PATH`/`CONDA_ENVS_DIRS` and use `conda create -p <software-root>/envs/<name>`. Delete the
   `~/.local/bin/python3.x` link uv drops into the home.
6. **Test, then register.** An item enters REGISTRY.md only after:
   - its own tests pass (OpenMolcas `test/standard`, the SHARC / UKRmol+ bundled tests);
   - the CPU check passes on the target nodes ([environment_storage_testing.md](environment_storage_testing.md),
     AVX-512 trap);
   - it runs from a clean `env -i` shell.

## Moving software that is already scattered (copy, verify, link) [validated 4 Dec 2026]
The same procedure as "Moving a project between filesystems" in [environment_storage_testing.md](environment_storage_testing.md),
with extra checks for compiled code. Prefixes and RPATHs are baked in, so never `mv` an install that anything uses.
1. **Inventory every reference:**
   - grep project configs, Slurm scripts, run directories (MOLCAS.resources, runQM.sh, sharc_binary.txt), kernel.json
     and the plugin settings for the old path;
   - `readelf -d <bin> | grep RUNPATH`;
   - `find -lname '<old>*'` for absolute symlinks.
2. **Copy while jobs run** (copying does not disturb them). Use rsync where the node has it, `cp -a` otherwise
   (not every login node has rsync). Verify:
   - identical file, symlink and directory counts and total bytes;
   - a byte-compare of a random sample (or `rsync --checksum --dry-run` listing nothing);
   - no *new* broken links (dangling links already in conda `pkgs/` are normal: compare against the original).
3. **Switch only with no job using it:**
   - rename the original (`<name>.ORIGINAL_to_delete`) and leave a symlink at the old path;
   - test ONLY after the rename. A copy tested at its new path still loads the original's libraries (DT_RPATH wins
     over LD_LIBRARY_PATH) and the original's interpreter (shebangs), so it passes while silently using the original.
     Never repoint configs at the bare copy; the old path (now a symlink) is the supported entry point.
   - test through the old path: the env imports; `ldd` shows 0 missing libraries for every executable and nothing
     resolves into `*.ORIGINAL_to_delete`; the kernel starts; one tiny real calculation runs (e.g. an RHF single point,
     OpenMolcas `test/standard/000`);
   - per project, run a read-only checker before the switch (baseline) and after it, and diff the two runs.
     It reports every configured path and its realpath, the `ldd` library directories, the Python imports and the
     frozen run-file paths. The diff must show only the new realpaths.
4. **Delete the renamed original only with the user's explicit permission.** Then point site.conf at the new paths and
   update REGISTRY.md. Keep the old-path symlinks while any frozen run directory still needs them. Links into conda
   envs stay for the env's lifetime: a conda prefix cannot be edited afterwards, only rebuilt.
5. **Coordinate:** tell every agent or person working on an affected project before the switch (no submissions, no
   edits until "switch done"), and after the switch (rerun their checker).

## Where things live (storage placement) [validated 4 Dec 2026]
| What | Where |
|---|---|
| Shared builds and shared envs (a few GB) | `<software-root>` on fast group storage |
| Active projects of moderate size | group storage (project tree) |
| Big, long-term data (trajectory campaigns, archives, finished projects of hundreds of GB) | the data area; moved with copy, verify, link, and a symlink at the old project path |
| Job working files | node-local scratch (WorkDirs), never `$HOME` |
| `$AUQ_HOME` (site.conf, guard state) | home is fine: config only |

A symlink left at an old project path is not a duplicate (a few bytes). Remove it only when no config, env prefix,
kernel or frozen run file uses that path.

## Cleanup that belongs to installs (list it; the user approves each item)
- Package caches, once the envs are built.
- Bulky build-tree test outputs, once a verification run is archived.
- `.bak` copies of patched files, once the patch and `.orig` are kept.
- `__pycache__`.

Never delete the `.orig` of a patched source, or the tarballs with their checksums (provenance).
