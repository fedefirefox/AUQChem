# SPDX-License-Identifier: Apache-2.0
"""Ledger logs/jobs.jsonl: append-only, one JSON object per submission, written by `auqjob submit` only.

Fields: ts, project, stage, version, units (list), job_id, array ('0-23' or ''), index_map (file), offset, name,
assoc, partition, qos, cpus, time, est_h, budget (ok|UNBUDGETED), restart, prio, deps (job ids), dep_stages,
mode, host, cmdnow, argv, reason, overrides (list of escape hatches used), held.
A unit's job key is '<job_id>_<index>' for array tasks, else '<job_id>' (the form of `squeue -r %i`).
"""
import hashlib
import json
import os

from . import util


class Ledger(object):
    def __init__(self, project_dir):
        self.path = os.path.join(project_dir, "logs", "jobs.jsonl")

    def append(self, rec):
        util.ensure_dir(os.path.dirname(self.path))
        line = json.dumps(rec, sort_keys=True)
        with util.flocked(self.path + ".lock", what="ledger lock"):
            with open(self.path, "a") as f:
                f.write(line + "\n")

    def records(self):
        out = []
        if not os.path.isfile(self.path):
            return out
        with open(self.path) as f:
            for n, ln in enumerate(f, 1):
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    out.append({"_bad_line": n})
        return out

    def digest(self):
        if not os.path.isfile(self.path):
            return "empty"
        with open(self.path, "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()[:12]

    def unit_jobs(self, stage=None, version=None):
        """[(record, unit, job_key)] in submission order."""
        out = []
        for r in self.records():
            if "_bad_line" in r or not r.get("job_id"):
                continue
            if stage and r.get("stage") != stage:
                continue
            if version and r.get("version") != version:
                continue
            for i, u in enumerate(r.get("units", [])):
                out.append((r, u, job_key(r, i)))
        return out

    def latest_by_unit(self, stage=None, version=None):
        """{(stage, version, unit): [(record, job_key), ...] oldest first}."""
        d = {}
        for r, u, k in self.unit_jobs(stage, version):
            d.setdefault((r["stage"], r.get("version", ""), u), []).append((r, k))
        return d


def job_key(rec, i):
    if rec.get("array"):
        return "%s_%d" % (rec["job_id"], i)
    return str(rec["job_id"])
