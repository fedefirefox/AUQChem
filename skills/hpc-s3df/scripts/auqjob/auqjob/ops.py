# SPDX-License-Identifier: Apache-2.0
"""finalize, retire, resume, snapshot, wait/watch, doctor.

finalize <unit dir>: DONE.json (file count, bytes, sha256 of key files), _archive/<unit>_<tag>.tar.gz (never
overwritten), chmod a-w (generalized from a production storage tool). retire <stage> <version> "<decision>": the
manifest's `retired` list; the audit then emits guarded cancels of live jobs of that version (F17).
resume [stage]: resubmits units that were PREEMPTED, TIMEOUT with restart=resume|rerun, or ended with exit 75; never
exit 4 (deterministic); refuses without a scheduler view; rewires DEP-DEAD dependents (F3, F7).
snapshot: read-only squeue -r / sacct / guard status into logs/slurm_snapshot/ (relay mode reads the newest).
wait <cond> --max 270 (capped at POLL_MAX_S: no agent sleep outlives the prompt cache, F15); watch <cond> for a
background task. doctor: Python, mode, site.conf, guard health, manifest; --require-slurm for commandNOW preambles.
"""
import fnmatch
import hashlib
import os
import sys
import tarfile
import time

from . import cmdnow as cmdnow_mod
from . import guard as guard_mod
from . import ledger as ledger_mod
from . import manifest as manifest_mod
from . import siteconf, status as status_mod, submit as submit_mod, util
from .slurm import FMT, SACCT_FIELDS, SchedUnknown, Shim


# ------------------------------------------------------------------------------------------------ finalize
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def finalize(unit_dir, tag=None, keys=("*.json", "*.h5", "*.txt", "*.dat"), max_mb=50.0, again=False,
             unprotect=False, log=None):
    unit_dir = os.path.abspath(unit_dir)
    if not os.path.isdir(unit_dir):
        raise util.AuqError("no directory %s" % unit_dir, 3)
    done = os.path.join(unit_dir, "DONE.json")
    if unprotect:
        util.unprotect(unit_dir)
        if log:
            log("WARN", "override", what="unprotect", dir=unit_dir)
        return {"unprotected": unit_dir}
    if os.path.exists(done) and not again:
        raise util.AuqError("%s is already finalized (DONE.json). --again makes a new archive (never overwrites); "
                            "--unprotect makes it writable again" % unit_dir)
    files, total, key_sums, small = 0, 0, {}, []
    for d, dirs, fs in os.walk(unit_dir):
        dirs[:] = [x for x in dirs if x != "_archive"]
        for f in fs:
            p = os.path.join(d, f)
            if os.path.islink(p):
                continue
            files += 1
            sz = os.path.getsize(p)
            total += sz
            rel = os.path.relpath(p, unit_dir)
            if sz <= max_mb * 1e6:
                small.append(rel)
            if any(fnmatch.fnmatch(f, k) for k in keys) and sz <= 2e9:
                key_sums[rel] = sha256(p)
    tag = tag or util.stamp()
    arch_dir = util.ensure_dir(os.path.join(os.path.dirname(unit_dir), "_archive"))
    arch = util.archive_name(os.path.join(arch_dir, "%s_%s.tar.gz" % (os.path.basename(unit_dir), tag)))
    info = {"unit": os.path.basename(unit_dir), "finalized": util.iso(), "host": util.hostname(), "files": files,
            "bytes": total, "sha256": key_sums, "archive": arch, "archived_files": len(small),
            "max_mb_per_file": max_mb}
    if os.path.exists(done):
        util.unprotect(done)
    if again:
        util.unprotect(unit_dir)
    util.write_json(done, info)
    with tarfile.open(arch + ".part", "w:gz") as t:
        for rel in sorted(small) + (["DONE.json"] if "DONE.json" not in small else []):
            t.add(os.path.join(unit_dir, rel), arcname=os.path.join(os.path.basename(unit_dir), rel))
    os.replace(arch + ".part", arch)
    util.write_protect(arch)
    util.write_protect(unit_dir)
    if log:
        log("INFO", "FINALIZE", dir=unit_dir, files=files, archive=arch)
    return info


# ------------------------------------------------------------------------------------------------ retire
def retire(project_dir, stage, version, decision):
    man = manifest_mod.Manifest(project_dir)
    man.stage(stage)
    manifest_mod.retire(man.path, stage, version, decision)
    submit_mod.project_log(project_dir)("INFO", "RETIRE", stage=stage, version=version, decision=decision)
    return ("retired %s %s (%s). The audit now flags its live jobs SUPERSEDED with guarded cancels: "
            "`auqjob audit --to-cmdnow`, then `auqjob cmdnow finalize`" % (stage, version, decision))


# ------------------------------------------------------------------------------------------------ resume
def resume(project_dir, stage=None, site=None, shim=None, dry_run=False, trust_ledger=False, to_cmdnow=False,
           rewire=True):
    site = site or siteconf.load()
    log = submit_mod.project_log(project_dir, dry=dry_run)
    shim = shim or Shim(site, project_dir, dry_run=dry_run, to_cmdnow=to_cmdnow, log=log)
    if shim.mode == "relay" and not to_cmdnow and not dry_run:
        to_cmdnow = True
        shim.to_cmdnow = True
    rep = status_mod.collect(project_dir, site, shim if shim.mode != "relay" else Shim(site, project_dir, mode="relay"))
    if rep["sched_source"] == "unknown" and not trust_ledger:
        raise util.AuqError("resume refuses without a scheduler view (it would guess and double-submit). Run it on a "
                            "login node, after `auqjob snapshot`, or --trust-ledger (logged)")
    if rep["sched_source"] == "snapshot" and (rep.get("sched_age_s") or 0) > site.float("STALE_SNAPSHOT_H", 6) * 3600 \
            and not trust_ledger:
        raise util.AuqError("the newest snapshot is %.1f h old: refresh it (`auqjob snapshot`) or --trust-ledger"
                            % (rep["sched_age_s"] / 3600))
    if trust_ledger:
        log("WARN", "override", what="trust-ledger", stage=stage)
    man = manifest_mod.Manifest(project_dir)
    todo = {}
    skipped = []
    for f in rep["flags"]:
        if stage and f["stage"] != stage:
            continue
        if f["flag"] in ("PREEMPTED-NOT-RESUBMITTED", "RESUMABLE"):
            row = next((r for r in rep["rows"] if r["job"] == f["job"]), None)
            if row and (row.get("end") or {}).get("rc") == 4:
                skipped.append("%s/%s: exit 4 (deterministic), not retried" % (f["stage"], f["unit"]))
                continue
            if row and not row.get("current"):
                skipped.append("%s/%s: old version %s, not resumed" % (f["stage"], f["unit"], row["version"]))
                continue
            todo.setdefault(f["stage"], []).append(f["unit"])
    for r in rep["rows"]:
        if (stage and r["stage"] != stage) or not r.get("current"):
            continue
        if r["sched"] == "TIMEOUT" and r.get("restart") == "none" and not r.get("done"):
            skipped.append("%s/%s: TIMEOUT with restart=none: raise est_h or split the stage, then "
                           "`auqjob submit %s %s --rerun-done`" % (r["stage"], r["unit"], r["stage"], r["unit"]))
    for s in skipped:
        print("skip " + s)
    out = []
    order = [s for s in man.order if s in todo]
    for s in order:
        units = sorted(set(todo[s]), key=todo[s].index)
        print("resume %s: %s" % (s, " ".join(units)))
        out += submit_mod.submit(project_dir, s, units, submit_mod.Options(dry_run=dry_run, to_cmdnow=to_cmdnow,
                                                                           force_dup=False, reason="resume"),
                                 site=site, shim=shim)
    if rewire and order:
        for f in rep["flags"]:
            if f["flag"] != "DEP-DEAD":
                continue
            row = next((r for r in rep["rows"] if r["job"] == f["job"]), None)
            deps = [d for d in (row and ledger_dep_stages(project_dir, row)) or []]
            if not set(deps) & set(order):
                continue
            print("rewire %s/%s (%s): cancel and resubmit after the new %s" % (f["stage"], f["unit"], f["job"],
                                                                               ",".join(deps)))
            shim.cancel(f["job"], row["name"], states=("PENDING",), why="DEP-DEAD rewire")
            out += submit_mod.submit(project_dir, f["stage"], [f["unit"]], submit_mod.Options(
                dry_run=dry_run, to_cmdnow=to_cmdnow, force_dup=not dry_run and not to_cmdnow, reason="rewire"),
                site=site, shim=shim)
    if not order:
        print("nothing to resume%s" % (" in %s" % stage if stage else ""))
    return out


def ledger_dep_stages(project_dir, row):
    for r in ledger_mod.Ledger(project_dir).records():
        if r.get("job_id") and row["job"].split("_")[0] == str(r["job_id"]):
            return r.get("dep_stages") or []
    return []


# ------------------------------------------------------------------------------------------------ snapshot
def snapshot(project_dir=None, site=None, shim=None, quiet=False):
    site = site or siteconf.load()
    shim = shim or Shim(site, project_dir)
    if shim.mode == "relay":
        raise util.AuqError("snapshot needs a Slurm client: the user runs `auqjob snapshot` on a login node "
                            "(every commandNOW ends with one)")
    base = project_dir or util.auq_home()
    d = util.ensure_dir(os.path.join(base, "logs", "slurm_snapshot"))
    t = util.stamp()
    rc, out, err = shim.ro("squeue", ["-h", "-r", "-u", os.environ.get("USER", ""), "-o", FMT])
    if rc != 0:
        raise util.AuqError("squeue failed: %s" % err.strip())
    head = "# auqjob snapshot %s host=%s mode=%s fields=%s\n" % (util.iso(), util.hostname(), shim.mode, FMT)
    qp = os.path.join(d, "%s.squeue.tsv" % t)
    util.atomic_write(qp, head + out)
    rc2, out2, _ = shim.ro("sacct", ["-n", "-P", "-X", "-S", "now-7days", "-o", SACCT_FIELDS])
    sp = os.path.join(d, "%s.sacct.tsv" % t)
    util.atomic_write(sp, head + (out2 if rc2 == 0 else ""))
    gs = os.path.join(guard_mod.guard_dir(), "status.json")
    if os.path.isfile(gs):
        util.write_json(os.path.join(d, "%s.guard.json" % t), util.read_json(gs, {}))
    n = len([ln for ln in out.splitlines() if ln.strip()])
    if not quiet:
        print("snapshot %s: %d queue line(s), sacct %s" % (qp, n, "ok" if rc2 == 0 else "failed"))
    return qp


# ------------------------------------------------------------------------------------------------ wait / watch
# sacct states of a job that is not finished yet (it can have left squeue a moment before sacct shows the end)
NOT_FINAL = ("PENDING", "RUNNING", "REQUEUED", "REQUEUE_HOLD", "REQUEUE_FED", "RESIZING", "SUSPENDED", "COMPLETING",
             "CONFIGURING", "SIGNALING", "STAGE_OUT", "STOPPED")


def final_states(shim, jid):
    """sacct states of a job that left the queue: the job itself, or every task of an array ([] = no record)."""
    return [d["State"] for k, d in shim.sacct(jobs=[jid]).items() if k == jid or k.startswith(jid + "_")]


def condition(cond, project_dir, site, shim):
    """(met?, text); met = None when the condition can no longer be met (a job ended in another state)."""
    kind, _, rest = cond.partition(":")
    if kind == "file":
        path, _, text = rest.partition(":")
        if not os.path.isfile(path):
            return False, "%s missing" % path
        if text:
            with open(path, errors="ignore") as f:
                ok = text in f.read()
            return ok, "%s %s %r" % (path, "contains" if ok else "lacks", text)
        return True, "%s exists" % path
    if kind == "job":
        jid, _, want = rest.partition(":")
        want = want.upper()
        q = [j for j in shim.squeue(jobs=[jid]) if j["id"] == jid or j["array_id"] == jid]
        if q:
            states = sorted({j["state"] for j in q})
            if want:
                return want in states, "job %s states %s" % (jid, ",".join(states))
            return False, "job %s still %s" % (jid, ",".join(states))
        # not in the queue any more: sacct holds how it ended (a COMPLETED job is never in squeue)
        fin = final_states(shim, jid)
        txt = ",".join(sorted(set(fin)))
        if not fin:
            if not want:
                return True, "job %s left the queue (no sacct record of its end)" % jid
            return False, "job %s left the queue; no sacct record of its end yet" % jid
        if any(s in NOT_FINAL for s in fin):
            return False, "job %s left the queue; sacct still shows %s" % (jid, txt)
        if not want or all(s == want for s in fin):
            return True, "job %s finished: %s" % (jid, txt)
        return None, "job %s finished: %s, not %s" % (jid, txt, want)
    if kind == "stage":
        name, _, want = rest.partition(":")
        rep = status_mod.collect(project_dir, site, shim)
        c = rep["stages"].get(name)
        if c is None:
            raise util.AuqError("no stage %s" % name)
        if (want or "done") == "done":
            return c["done"] >= c["units"] > 0, "%s done %d/%d" % (name, c["done"], c["units"])
        return c["running"] + c["pending"] == 0, "%s running %d pending %d" % (name, c["running"], c["pending"])
    if kind == "guard":
        h = guard_mod.health()
        return h["alive"], "guard %s" % h["why"]
    if kind == "cmdnow":
        v = rest.lstrip("v")
        base = project_dir or util.auq_home()
        ok = os.path.exists(os.path.join(cmdnow_mod.cmd_dir(base), "v%s.done" % v))
        return ok, "commandNOW v%s %s" % (v, "done" if ok else "not run yet")
    raise util.AuqError("unknown condition %r: file:<path>[:<text>] | job:<id>[:<STATE>] | stage:<name>[:done|idle] "
                        "| guard | cmdnow:<vN>" % cond)


def wait(cond, project_dir=None, site=None, shim=None, max_s=270, poll=None, allow_long=False, watch=False, log=None):
    site = site or siteconf.load()
    shim = shim or Shim(site, project_dir)
    cap = site.poll_max()
    if not watch and max_s > cap:
        if allow_long:
            if log:
                log("WARN", "override", what="wait-allow-long", max_s=max_s)
            print("note: --allow-long: waiting %d s (> POLL_MAX_S %d; the agent's prompt cache will expire)" % (max_s, cap))
        else:
            print("note: --max %d capped at POLL_MAX_S=%d s (a longer blocking wait outlives the prompt cache): "
                  "use `auqjob watch` as a background task instead" % (max_s, cap))
            max_s = cap
    poll = poll or (min(30.0, max(1.0, max_s / 9.0)) if not watch else 60.0)
    t0 = time.time()
    while True:
        try:
            ok, text = condition(cond, project_dir, site, shim)
        except SchedUnknown as e:
            ok, text = False, str(e)
        if ok:
            print("met: %s (after %.0f s)" % (text, time.time() - t0))
            return 0
        if ok is None:
            print("cannot be met: %s (after %.0f s)" % (text, time.time() - t0))
            return 2
        if time.time() - t0 + poll > max_s:
            print("not yet: %s (waited %.0f s). %s" % (text, time.time() - t0,
                                                       "Run `auqjob watch %s` in the background, or check again later"
                                                       % cond if not watch else ""))
            return 1
        time.sleep(poll)


# ------------------------------------------------------------------------------------------------ doctor
def doctor(project_dir=None, site=None, require_slurm=False, quiet=False):
    site = site or siteconf.load()
    problems = []
    shim = Shim(site, project_dir)
    if require_slurm:
        ok = shim.mode in ("local", "mock")
        if not ok and not quiet:
            print("no Slurm client here (mode %s: %s)" % (shim.mode, shim.mode_why))
        return 0 if ok else 1
    import auqjob
    L = ["auqjob %s  python %s (%s)" % (auqjob.__version__, sys.version.split()[0], sys.executable)]
    py = site.get("PY")
    if py:
        L.append("site PY = %s (%s)" % (py, "ok" if os.access(py, os.X_OK) else "NOT EXECUTABLE"))
        if not os.access(py, os.X_OK):
            problems.append("site.conf PY=%s is not executable" % py)
    elif sys.executable.startswith("/usr/"):
        problems.append("running on the system Python %s: set PY=<standalone python3.8+> in site.conf and use it "
                        "(sandbox and login-node /usr differ)" % sys.executable)
    L.append("site.conf: %s%s" % (site.path, "" if site.loaded else " (MISSING: defaults in use; copy "
                                                                     "templates/site.conf.example)"))
    if not site.loaded:
        problems.append("no site.conf")
    problems += ["site.conf: %s" % e for e in site.errors]
    L.append("mode: %s (%s)" % (shim.mode, shim.mode_why))
    L.append("AUQ_HOME: %s" % util.auq_home())
    h = guard_mod.health()
    L.append("guard: %s (%s)" % ("ALIVE" if h["alive"] else "DOWN", h["why"]))
    if h["alert"]:
        problems.append("guard ALERT present: caps are not enforced (see %s/guard.log)" % h["dir"])
    leak = [k for k in site.scrub() if k in os.environ]
    if leak:
        L.append("shell exports that submit scrubs (never inherited by jobs): %s" % " ".join(leak))
    if project_dir:
        try:
            man = manifest_mod.Manifest(project_dir)
            L.append("project %s: %d stage(s) %s, managed=%s" % (man.name, len(man.order), " ".join(man.order),
                                                                  "yes" if man.managed else "no"))
            problems += ["manifest: %s" % e for e in man.errors]
            for s in man.order:
                st = man.stages[s]
                if not os.path.isfile(st.path(st.script)):
                    problems.append("stage %s: script %s missing" % (s, st.script))
                if not st.est_h:
                    problems.append("stage %s: no est_h/phases (submit tags it UNBUDGETED)" % s)
                if not st.gate:
                    problems.append("stage %s: no gate (status cannot call a unit done; `gate = none` if the "
                                    "marker is enough)" % s)
            led = ledger_mod.Ledger(project_dir)
            L.append("ledger: %d record(s) in %s" % (len(led.records()), led.path))
            p = cmdnow_mod.pending(project_dir)
            if p:
                L.append("commandNOW v%d is %s (user to run)" % (p[0], p[1]))
        except util.AuqError as e:
            problems.append(str(e))
    if not quiet:
        print("\n".join(L))
        for pr in problems:
            print("WARN " + pr)
        print("doctor: %s" % ("ok" if not problems else "%d warning(s)" % len(problems)))
    return 0
