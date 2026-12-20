# Environment, storage and testing on S3DF (including when an AI agent drives the work)

Status tags as in slurm_accounts_and_moves.md. Placeholders: `<group-storage>` = the group's project tree (e.g.
`/<site-group-root>/<facility>/<group>`), `<site-software>` = the site's shared software tree, `<login-node>`.

## The agent's shell is not the user's node [validated 15 Nov 2026]
- **The agent may run in a sandbox with its own `/usr` on the same host name.** There `/usr/bin/python3` was 3.12; on
  the real login node it is 3.6, and compute nodes differ again. A `uv venv --python /usr/bin/python3` built by the
  agent linked to the sandbox interpreter: the user's status script crashed (a `tuple[str, str]` TypeError under 3.6).
- **Fix: a standalone CPython under the software root** ([software_root.md](software_root.md)), then `PY=` in site.conf:

  ```
  UV_PYTHON_INSTALL_DIR=<software-root>/python UV_CACHE_DIR=<software-root>/cache/uv uv python install 3.12
  uv venv --python <software-root>/python/cpython-3.12*/bin/python3.12 <software-root>/envs/<name>
  ```

  Delete the `~/.local/bin/python3.12` link that uv drops into the home. The same interpreter then works on login and
  compute nodes; pin packages in a lock file. `auqjob` refuses Python < 3.8 with a clear message.
- **Only use interpreters and libraries under group storage or the site software tree** in anything the user or Slurm
  runs. Conda envs in group storage are fine. NWChem 7.3.1 from conda-forge works the same way (unset
  `CONDA_ENVS_PATH`/`CONDA_ENVS_DIRS`, `CONDA_PKGS_DIRS=<software-root>/cache/conda-pkgs conda create -p
  <software-root>/envs/nwchem -c conda-forge nwchem`, `NWCHEM_BASIS_LIBRARY=$env/share/nwchem/libraries/`).
- **Do not inherit the user's `PYTHONPATH`** or other shell values: `auqjob submit` scrubs `EXPORT_SCRUB`, and the job
  wrapper clears the same names again at job start, because some sites set thread counts in every job (it logs what
  it cleared). Stage scripts set `PYTHONPATH=$PROJ/scripts PYTHONNOUSERSITE=1` and their own thread and memory
  values.
- **Test a tool the way the user runs it:** `env -i HOME=$HOME PATH=/usr/bin:/bin $PY bin/auqjob status` (the self-test
  does this); also check that `readlink -f $PY` points into group storage.
- **Users run on the login nodes,** often inside a conda `(base)`. The project Python is `$PY`.

## Three ways to reach Slurm, and the relay [validated 15-21 Nov 2026]
- **local:** the user's shell (or a commandNOW) on a login node with the Slurm client.
- **ssh:** from a node without a client, `ssh -o BatchMode=yes <login-node> '<read-only command>'` often works; use it
  for squeue/sacct instead of asking the user to paste output. `auqjob` detects it (`LOGIN_NODES` in site.conf).
- **relay:** neither works (or the action needs a human): `auqjob` reads the newest snapshot and writes actions into
  the commandNOW draft. **Minimise the relay:** one commandNOW per check-in with every action, ending with a snapshot;
  never one prompt per action.

## Agent operations that go through the human [validated 13-21 Nov 2026]
- **Login-node runs started from the chat die with the chat.** Give the user a commandNOW that starts the same drivers
  detached (`auqjob guard start` for the guard; `setsid nohup` + lock + heartbeat for others).
- **The agent's automated safety check blocks some actions:** cancelling jobs (workload interference), editing a live
  guard config, moving another project's jobs, deleting data. Put them in the commandNOW (`--to-cmdnow`), ask once
  with the exact command or old -> new line, and never route around the block (not through ssh, another mode, another
  agent, or a different command that does the same). A /permissions grant is one retry, not a loop.
- **Never `pkill -f <pattern>` from the agent's shell when the pattern is in the same command line** (it kills the
  shell itself, exit 144). Kill explicit PIDs.
- **Never delete user data.** Retire it (`_retired/`); deletions are a reviewed command for the owner.
- **A partly blocked multi-file edit leaves broken code** (one part applied -> NameError). Revert it at once, ask,
  then redo the whole change. [validated 20 Nov 2026]
- **Re-verify an edit before regenerating figures from it** (an Edit refused after a `sed` left figures redrawn
  without the change). An open Jupyter tab overwrites on-disk notebook edits: close it or edit a copy.
- **Verify a user's "done" from files** (`commandNOW.d/vN.done`, the ledger, the snapshot). Twice the commandNOW had
  not run, or an older one had. [validated 19-21 Nov 2026]
- **No waits longer than ~4.5 min.** Every wait past the ~5-min prompt-cache lifetime re-reads the whole context
  (dozens of 10-min sleeps cost hundreds of dollars in one project, and it recurred in each new project). Use
  `auqjob wait <cond> --max 270`, or `auqjob watch <cond>` as a background task and end the turn; never block on a
  task output for minutes. Scheduled check-ins die with the session: keep a RESUME CHECKLIST in PROGRESS.md.
- **Stage explicit paths; never `git add -A`** in a project with untracked files (it committed licensed sources and
  the user's figures). [validated 17-21 Nov 2026]

## Compiled packages on AMD EPYC [validated 15 Nov 2026]
- **conda builds for `_x86_64-microarch-level=4` contain AVX-512, which the AMD EPYC 7713 lacks** (milano and the
  interactive nodes): PySCF's `libcgto.so` raised SIGILL (rc 132) at the first `mol.intor('int1e_ovlp')`, while import
  and `gto.M` succeeded. Level-3 builds and the PyPI wheel work. Check `conda list | grep microarch` and
  `objdump -d <lib>.so | grep -c zmm`. Details: [pyscf](../../pyscf/SKILL.md).
- **Test every compiled package with a real compute call on the target node**, not just an import.
- **ffmpeg** is not on the default path, but shared facility conda envs may have one (read-only); otherwise Pillow
  GIFs. **No unzip / pdftotext on the login node:** use Python `zipfile`, PyMuPDF or zlib. [validated 21 Nov 2026]
- **Notebooks:** `nbconvert --execute` buffers all output (it looks like a hang): export to a script and run
  `python -u`; verify a notebook on a temporary copy in the right environment; node-local `/tmp` is lost when a job
  moves to another node.

## Storage [validated 15-16 Nov 2026]
- **Home is 30 GB.** Never put OpenMolcas WorkDirs or job work there: three parallel runs filled it and died (rc 250).
- **Scratch:** node-local `/lscratch/$USER`, one directory per task variant.
- **Group storage is ONE quota for the whole group** (TB scale). Check the group's usage before large runs; ours was
  ~90 % full.
- **Per-trajectory budget (SO-XMS-CASPT2 dynamics with K-edge snapshots):** the SHARC JobIph is ~5.5 MB per step:
  prune during the run (keep the last 3 steps + observable steps until copied); prune each snapshot after its analysis
  (81 -> 12 MB); check free space before launching (~3 GB per running trajectory).
- **Check the quota of the filesystem the run writes to, at the project path, before every big array** [validated 3 Dec
  2026, a trajectory campaign]. The group space was full; 300 concurrent LVC trajectories then filled a 100 GB user scratch
  quota at ~70 GB of their own (other data counted too): 48 lost, 1 hung in a write, 6 truncated outputs. Peak =
  N_concurrent × per-trajectory footprint (measure one short run: 76-state SHARC output.dat ~1.6 MB per record,
  restart.traj ~58 MB, QM.log ~0.5 MB per step); compress in the job after success; for large campaigns use the
  project's data space.
- **Pausing jobs with `scancel --signal=STOP` keeps their cores allocated** (~200 core-h burnt while the disk was
  cleared). Cancel and resubmit the affected tasks instead.
- **Moving a project between filesystems** [validated 3–4 Dec 2026, ~1 TB, no jobs lost]: rsync from a node that has it
  (not every login node does) while jobs run; final rsync with no jobs running; a `--checksum --dry-run` that must list
  nothing; rename the old copy, leave a symlink at the old path (Slurm scripts, task lists and other projects keep working);
  rewrite absolute paths in configs; test through both paths; delete the old copy only then (with the user's permission).
  Installs (compiled code, envs) need the extra RPATH / ldd checks of [software_root.md](software_root.md).
- **A node that runs one stage 20× slower than its siblings** (an integral step > 4.5 h vs ~15 min): cancel, rerun on
  another pool, and pin that stage with a guard preference rule.
- **Cleanup scripts are a dry run by default** (`--apply` to act). Large regenerable files (R-matrix integral files,
  hundreds of GB per campaign) may be deleted only after the final results are saved and validated, with the owner's
  approval. Keep environments and builds still in use.

## Testing without the cluster [validated / mock]
- **The job layer:** `$PY bin/auqjob selftest` (unittest suite against `mock_slurm/`: hold/release, arrays with `%N`,
  MaxArraySize, `--begin`, afterok/afterany with kill-on-invalid-dep, preempt cancel|requeue, a partial `scontrol
  update` that returns 0 and changes nothing, BadConstraints after a move, `--comment`, `-r`; plus fake programs for
  the job wrapper). Use `mock_slurm/` (`AUQ_SLURM_MODE=mock AUQ_MOCK_STATE=<file>`) for project tests too.
- **Mock programs:** a fake `sharc.x` and fake check scripts exercise the bash control flow (restart, rephase,
  watchdog, energy guard).
- **Sandbox project:** tools that resolve PROJ from their own path need *copies* of `tools/`, `slurm/` and `config/`,
  never symlinks, or the test writes into the real `work/`.
- **Real OpenMolcas on the login node** for small inputs (H2O; RASSI-only runs take ~1-20 min). Keep login-node tests
  at seconds to minutes; pick toy molecules that frozen cores leave something to correlate. [validated 18 Nov 2026]
- **Notebook:** a `--run` mode that executes every cell headless against real data plus mock trajectories.
