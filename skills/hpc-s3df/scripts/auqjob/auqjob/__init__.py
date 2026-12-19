# SPDX-License-Identifier: Apache-2.0
"""auqjob: the AUQChem job layer (submit / guard / job wrapper / status / commandNOW) for Slurm clusters.

Components (one module each): siteconf (site facts), manifest (config/stages.ini), ledger (logs/jobs.jsonl),
slurm (scheduler shim: local | ssh | relay | mock), submit, guard, status (status/audit), cmdnow (commandNOW
generator), ops (finalize, retire, resume, snapshot, wait, watch, doctor). The job-side wrapper is auqjob_job.sh.
Python >= 3.8, standard library only. Generalized from the per-project launchers, core guard and status tools of
several production campaigns (Nov 2026). Tested 2026-11-23: unittest suite against mock_slurm (auqjob selftest).
"""
import sys

__version__ = "1.6.1"
MIN_PY = (3, 8)


def check_python(info=None):
    """Return an error text if the interpreter is too old, else None."""
    info = info or sys.version_info
    if tuple(info[:2]) < MIN_PY:
        return ("auqjob needs Python >= %d.%d, this is %d.%d (%s). Use the standalone Python from site.conf "
                "(PY=...), e.g. AUQ_PY=<python3.8+> auqjob ..., never the system /usr/bin/python3 of an old login node."
                % (MIN_PY[0], MIN_PY[1], info[0], info[1], sys.executable))
    return None
