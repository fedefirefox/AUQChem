# SPDX-License-Identifier: Apache-2.0
"""auqjob status / audit: three separate states per ledger unit, flags with the exact action, one Next: line.

sched  = squeue/sacct through the shim (snapshot in relay mode, with its age)
run    = heartbeat age, progress i/n, end record (rc, reason) of the job wrapper (run/<key>.*)
result = completion marker + science gate (PASS / FAIL / none-needed / no-gate / not-run)
"Done" needs the marker AND a gate PASS (or `gate = none` in the manifest). Counts are written as
"exited 0 = N, gate PASS = M, gate FAIL = F, gate not needed = G, no gate = K" (audit F16); every unit with a marker is
in exactly one of the four gate counts.
Flags: HUNG-AFTER-DONE, STALLED, HEARTBEAT-LOST, DUPLICATE, PREEMPTED-NOT-RESUBMITTED, RESUMABLE, FAILED, DEP-DEAD,
SUPERSEDED, OLD-VERSION-LIVE, UNBUDGETED, WILL-TIMEOUT, GUARD-DOWN, CMDNOW-PENDING, CLAIM-MISMATCH, UNTRACKED.
"""
import glob
import json
import os
import re
import subprocess

from . import cmdnow as cmdnow_mod
from . import guard as guard_mod
from . import ledger as ledger_mod
from . import manifest as manifest_mod
from . import siteconf, util
from .slurm import LIVE, RUNNING, SchedUnknown, Shim

DEAD_STATES = ("FAILED", "CANCELLED", "TIMEOUT", "PREEMPTED", "OUT_OF_MEMORY", "NODE_FAIL", "BOOT_FAIL", "DEADLINE")
SEVERITY = ["HUNG-AFTER-DONE", "DUPLICATE", "SUPERSEDED", "DEP-DEAD", "STALLED", "PREEMPTED-NOT-RESUBMITTED",
            "RESUMABLE", "WILL-TIMEOUT", "HEARTBEAT-LOST", "FAILED", "GUARD-DOWN", "CMDNOW-PENDING",
            "CLAIM-MISMATCH", "OLD-VERSION-LIVE", "UNBUDGETED", "UNTRACKED"]


def run_files(project_dir, key):
    d = os.path.join(project_dir, "run")
    out = {"json": util.read_json(os.path.join(d, key + ".json")), "end": util.read_json(os.path.join(d, key + ".end.json"))}
    for k in ("hb", "progress", "timelimit", "deadline"):
        p = os.path.join(d, "%s.%s" % (key, k))
        out[k + "_age"] = util.file_age(p) if os.path.exists(p) else None
        out[k] = None
        if k in ("progress", "deadline") and os.path.exists(p):
            try:
                with open(p) as f:
                    out[k] = f.read().strip()
            except OSError:
                pass
    return out


def newest_mtime(pattern):
    ts = []
    for f in glob.glob(pattern):
        try:
            ts.append(os.stat(f).st_mtime)
        except OSError:
            pass
    return max(ts) if ts else None


def gate_result(project_dir, st, unit, cache, run_gates):
    if not st.gate:
        return "no-gate"
    if st.gate.lower() == "none":
        return "none-needed"
    mp = st.marker_parts(unit)
    mt = os.stat(mp[0]).st_mtime if (mp and os.path.isfile(mp[0])) else 0
    ck = "%s|%s|%s" % (st.name, st.version, unit)
    hit = cache.get(ck)
    if hit and hit.get("marker_mtime") == mt:
        return hit["result"]
    if not run_gates:
        return "not-run"
    cmd = st.gate_cmd(unit)
    try:
        p = subprocess.run(cmd, shell=True, cwd=project_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, timeout=180)
        res = "PASS" if p.returncode == 0 else "FAIL"
        detail = p.stdout.strip().splitlines()[-1:] if p.stdout.strip() else []
    except subprocess.TimeoutExpired:
        res, detail = "FAIL", ["gate timed out (180 s)"]
    cache[ck] = {"result": res, "marker_mtime": mt, "ts": util.iso(), "detail": detail, "cmd": cmd}
    return res


def collect(project_dir, site=None, shim=None, run_gates=True, write_cache=True):
    site = site or siteconf.load()
    man = manifest_mod.Manifest(project_dir)
    led = ledger_mod.Ledger(project_dir)
    shim = shim or Shim(site, project_dir)
    rep = {"project": man.name, "dir": project_dir, "ts": util.iso(), "mode": shim.mode, "rows": [], "flags": [],
           "stages": {}, "manifest_errors": man.errors}
    try:
        live_list = shim.squeue()
        live = {j["id"]: j for j in live_list}
        rep["sched_source"] = "snapshot" if shim.sched_age is not None else "live"
        rep["sched_age_s"] = shim.sched_age
        sched_known = True
    except SchedUnknown as e:
        live_list, live, sched_known = [], {}, False
        rep["sched_source"], rep["sched_age_s"] = "unknown", None
        rep["sched_error"] = str(e)
    latest = led.latest_by_unit()
    ids = sorted({str(r["job_id"]) for recs in latest.values() for r, k in recs if k not in live})
    acct = shim.sacct(jobs=ids) if (ids and sched_known) else {}
    cache_p = os.path.join(project_dir, "logs", "auqjob", "gates.json")
    cache = util.read_json(cache_p, {}) or {}
    now = util.now()
    ledger_keys = set()

    def sched_of(key):
        if key in live:
            return live[key]["state"]
        if key in acct:
            return acct[key]["State"]
        return "UNKNOWN" if sched_known else "unknown"

    def flag(row, f, action, detail=""):
        row["flags"].append(f)
        rep["flags"].append({"flag": f, "stage": row["stage"], "unit": row["unit"], "job": row["job"],
                             "action": action, "detail": detail})

    for (stage, version, unit), recs in sorted(latest.items()):
        st = man.stages.get(stage)
        rec, key = recs[-1]
        for _, k in recs:
            ledger_keys.add(k)
        sched = sched_of(key)
        lj = live.get(key)
        rf = run_files(project_dir, key)
        row = {"stage": stage, "version": version, "unit": unit, "job": key, "name": rec.get("name"), "sched": sched,
               "reason": lj["reason"] if lj else (acct.get(key, {}).get("State") if key in acct else ""),
               "elapsed": lj["elapsed"] if lj else (acct.get(key, {}).get("Elapsed", "")),
               "time_limit": rec.get("time"), "budget": rec.get("budget"), "restart": rec.get("restart"),
               "flags": [], "hb_age_s": rf["hb_age"], "progress": rf["progress"], "end": rf["end"],
               "exit": acct.get(key, {}).get("ExitCode") if key in acct else None}
        if st is None:
            row.update(marker=False, gate="no-stage", done=False, current=False)
            rep["rows"].append(row)
            continue
        current = version == st.version
        row["current"] = current
        marker = st.marker_present(unit) if st.marker else None
        row["marker"] = marker
        g = gate_result(project_dir, st, unit, cache, run_gates) if marker else ("-" if st.marker else "no-marker")
        row["gate"] = g
        row["done"] = bool(marker) and g in ("PASS", "none-needed")
        end = rf["end"] or {}
        row["exited0"] = (sched == "COMPLETED" and (row["exit"] in (None, "0:0"))) or end.get("rc") == 0
        # ---- flags
        live_keys = [k for _, k in recs if k in live]
        if len(live_keys) > 1:
            flag(row, "DUPLICATE", "auqjob cancel %s --name %s" % (live_keys[-1], live[live_keys[-1]]["name"]),
                 "live: %s" % ",".join(live_keys))
        if version in st.retired and sched in LIVE:
            flag(row, "SUPERSEDED", "auqjob cancel %s --name %s --states PD,R" % (key, rec.get("name")),
                 "version %s is retired" % version)
        elif not current and sched in LIVE:
            flag(row, "OLD-VERSION-LIVE", "auqjob retire %s %s \"<decision>\" (then audit cancels it)" % (stage, version),
                 "manifest is at %s" % st.version)
        if sched in RUNNING:
            mp = st.marker_parts(unit)
            if marker and not rf["end"] and mp:
                age = util.file_age(mp[0]) or 0
                if age > st.grace_min * 60:
                    flag(row, "HUNG-AFTER-DONE", "auqjob cancel %s --name %s --states R" % (key, rec.get("name")),
                         "marker present %.0f min, job still RUNNING" % (age / 60))
            src = []
            if st.progress:
                m = newest_mtime(st.path(st.progress.replace("{unit}", unit)))
                if m:
                    src.append(m)
            if rf["progress_age"] is not None:
                src.append(now - rf["progress_age"])
            stall = st.stall_min or (60 if src else 0)
            if src and stall and not marker and now - max(src) > stall * 60:
                flag(row, "STALLED", "auqjob cancel %s --name %s --states R; then auqjob resume %s" % (
                    key, rec.get("name"), stage), "no progress for %.0f min (stall_min %g)" % ((now - max(src)) / 60, stall))
            if rf["hb_age"] is not None and rf["hb_age"] > 600 and not rf["end"]:
                flag(row, "HEARTBEAT-LOST", "check the node / job log; status from sacct", "heartbeat %.0f min old" % (
                    rf["hb_age"] / 60))
            if rf["progress"]:
                m = re.match(r"^(\d+)\s+(\d+)", rf["progress"])
                el = util.elapsed_seconds(row["elapsed"])
                lim = util.slurm_seconds(rec.get("time") or "")
                if m and int(m.group(1)) > 0 and lim:
                    i, n = int(m.group(1)), int(m.group(2))
                    est = el / float(i) * n
                    if est > lim:
                        flag(row, "WILL-TIMEOUT", "split the stage or make it restart=resume; resume after TIMEOUT",
                             "progress %d/%d after %s -> about %s needed > limit %s" % (
                                 i, n, util.fmt_slurm_time(el), util.fmt_slurm_time(est), rec.get("time")))
        if sched == "PREEMPTED":
            flag(row, "PREEMPTED-NOT-RESUBMITTED", "auqjob resume %s" % stage, "sacct State PREEMPTED (not a time limit)")
        elif (sched == "TIMEOUT" and rec.get("restart") in ("resume", "rerun")) or end.get("rc") == 75:
            if not row["done"]:
                flag(row, "RESUMABLE", "auqjob resume %s" % stage, "sched %s, end reason %s" % (sched, end.get("reason")))
        elif sched in ("FAILED", "OUT_OF_MEMORY", "NODE_FAIL") or end.get("rc") == 4:
            if not row["done"]:
                flag(row, "FAILED", "read logs/slurm/%s*.out; fix; then auqjob submit %s %s --rerun-done" % (
                    rec.get("name"), stage, unit), "sched %s, end %s (exit 4 = deterministic: resume never retries)" % (
                    sched, end.get("reason")))
        if sched == "PENDING" and lj is not None and ("failed" in lj["deps"] or lj["reason"] == "DependencyNeverSatisfied"):
            flag(row, "DEP-DEAD", "auqjob cancel %s --name %s --states PD; then auqjob resume %s" % (
                key, rec.get("name"), " ".join(rec.get("dep_stages") or [stage])), "deps %s" % lj["deps"])
        elif sched == "PENDING" and rec.get("deps") and sched_known:
            dead = []
            for d in rec["deps"]:
                jid = d.split(":", 1)[-1]
                s2 = acct.get(jid, {}).get("State") or (live[jid]["state"] if jid in live else None)
                if s2 is None:
                    s2 = shim.sacct(jobs=[jid]).get(jid, {}).get("State")
                if s2 in DEAD_STATES and d.startswith("afterok"):
                    dead.append("%s=%s" % (jid, s2))
            if dead:
                flag(row, "DEP-DEAD", "auqjob cancel %s --name %s --states PD; then auqjob resume %s" % (
                    key, rec.get("name"), " ".join(rec.get("dep_stages") or [stage])), "afterok on %s" % ", ".join(dead))
        if rec.get("budget") == "UNBUDGETED" and sched in LIVE:
            flag(row, "UNBUDGETED", "measure the cost and set est_h/phases for %s" % stage,
                 "submitted with --time %s and no estimate" % rec.get("time"))
        rep["rows"].append(row)
    if write_cache:
        util.ensure_dir(os.path.dirname(cache_p))
        util.write_json(cache_p, cache)
    # untracked live jobs of this project
    for j in live_list:
        if j["tag"].get("p") == man.name and j["id"] not in ledger_keys and j["array_id"] not in {
                k.split("_")[0] for k in ledger_keys}:
            rep["flags"].append({"flag": "UNTRACKED", "stage": j["tag"].get("s", "?"), "unit": j["tag"].get("u", "?"),
                                 "job": j["id"], "action": "submitted outside the ledger: check it",
                                 "detail": j["name"]})
    # per stage counts
    for s in man.order:
        st = man.stages[s]
        rows = [r for r in rep["rows"] if r["stage"] == s and r.get("current")]
        units = st.all_units() if (not st.array or os.path.isfile(st.path(st.array))) else []
        c = {"units": len(units), "submitted": len({r["unit"] for r in rows}),
             "running": sum(1 for r in rows if r["sched"] in RUNNING),
             "pending": sum(1 for r in rows if r["sched"] in ("PENDING", "REQUEUE_HOLD")),
             "exited0": sum(1 for r in rows if r.get("exited0")),
             "marker": sum(1 for r in rows if r.get("marker")),
             "gate_pass": sum(1 for r in rows if r.get("gate") == "PASS"),
             "gate_fail": sum(1 for r in rows if r.get("gate") == "FAIL"),
             "gate_none": sum(1 for r in rows if r.get("marker") and r.get("gate") == "none-needed"),
             "no_gate": sum(1 for r in rows if r.get("marker") and r.get("gate") in ("no-gate", "not-run")),
             "done": sum(1 for r in rows if r.get("done"))}
        submitted = {r["unit"] for r in rows}
        c["missing"] = [u for u in units if u not in submitted and not (st.marker and st.marker_present(u))][:50]
        c["gate"] = st.gate or "(no gate: add one, or gate = none)"
        rep["stages"][s] = c
    # project-level
    h = guard_mod.health()
    rep["guard"] = h
    held = [j for j in live_list if j["tag"].get("p") == man.name and j.held]
    if man.managed and held and not h["alive"]:
        rep["flags"].append({"flag": "GUARD-DOWN", "stage": "-", "unit": "-", "job": "%d held" % len(held),
                             "action": "start the guard on a login node (commandNOW: auqjob guard run) or "
                                       "auqjob release <id>", "detail": h["why"]})
    pend = cmdnow_mod.pending(project_dir)
    if pend:
        v, stt, meta = pend
        rep["flags"].append({"flag": "CMDNOW-PENDING", "stage": "-", "unit": "-", "job": "v%d" % v,
                             "action": "the user runs ./commandNOW.sh (v%d, %s)" % (v, stt),
                             "detail": "%s; expires %s" % (meta.get("why", ""), meta.get("expires_iso", "?"))})
    rep["cmdnow"] = {"pending": pend[0] if pend else None}
    rep["flags"].sort(key=lambda f: SEVERITY.index(f["flag"]) if f["flag"] in SEVERITY else 99)
    rep["next"] = next_line(rep)
    return rep


def check_claims(project_dir, man, rep):
    """CLAIM-MISMATCH: the last 'N of M done' claim per stage in PROGRESS.md/STATUS.md vs gate-valid done counts."""
    out = []
    for fn in man.claims:
        p = os.path.join(project_dir, fn)
        if not os.path.isfile(p):
            continue
        with open(p, errors="ignore") as f:
            text = f.read()
        for s, c in rep["stages"].items():
            pat = re.compile(r"(?i)\b%s\b[^\n]{0,60}?(\d+)\s*(?:/|of)\s*(\d+)[^\n]{0,24}?\b(done|finished|complete|completed)\b"
                             % re.escape(s))
            ms = list(pat.finditer(text))
            if not ms:
                continue
            n = int(ms[-1].group(1))
            if n > c["done"]:
                out.append({"flag": "CLAIM-MISMATCH", "stage": s, "unit": "-", "job": fn,
                            "action": "correct %s: %s done (gate-valid) = %d, claimed %d" % (fn, s, c["done"], n),
                            "detail": ms[-1].group(0)[:120]})
    return out


def next_line(rep):
    acts = [f for f in rep["flags"] if f["flag"] not in ("UNBUDGETED", "UNTRACKED", "OLD-VERSION-LIVE")]
    if rep.get("sched_source") == "unknown":
        return "Next: no scheduler view here: the user runs `auqjob snapshot` on a login node (or any commandNOW)"
    if acts:
        f = acts[0]
        more = len(acts) - 1
        return "Next: %s  [%s %s/%s]%s" % (f["action"], f["flag"], f["stage"], f["unit"],
                                           (" (+%d more: auqjob audit --to-cmdnow)" % more) if more else "")
    missing = [(s, c) for s, c in rep["stages"].items() if c["missing"]]
    if missing:
        s, c = missing[0]
        return "Next: auqjob submit %s   (%d unit(s) never submitted)" % (s, len(c["missing"]))
    notrun = [(s, c) for s, c in rep["stages"].items() if c["no_gate"]]
    if notrun:
        s, c = notrun[0]
        return "Next: add or run the gate of %s (%d unit(s) exited with a marker but no gate evidence)" % (s, c["no_gate"])
    if any(c["running"] or c["pending"] for c in rep["stages"].values()):
        return "Next: nothing to do; wait (`auqjob wait stage:<name>:done --max 270` or `auqjob watch ...` in the background)"
    return "Next: all submitted units are done with gate evidence; finalize (`auqjob finalize <unit dir>`)"


def format_text(rep, all_units=False):
    L = []
    src = rep.get("sched_source")
    if src == "snapshot":
        src = "snapshot %.0f min old" % ((rep.get("sched_age_s") or 0) / 60)
    L.append("project %s   sched: %s (mode %s)   guard: %s" % (rep["project"], src, rep["mode"],
                                                              "ALIVE" if rep["guard"]["alive"] else "DOWN (%s)" % rep["guard"]["why"]))
    for e in rep.get("manifest_errors", []):
        L.append("  manifest: %s" % e)
    for s, c in rep["stages"].items():
        L.append("stage %-14s %3d units | running %d, pending %d | exited 0 = %d, marker = %d, gate PASS = %d, "
                 "gate FAIL = %d, gate not needed = %d, no gate = %d | DONE %d/%d%s" % (
                     s, c["units"], c["running"], c["pending"], c["exited0"], c["marker"], c["gate_pass"],
                     c["gate_fail"], c["gate_none"], c["no_gate"], c["done"], c["units"],
                     ("  | never submitted: %d" % len(c["missing"])) if c["missing"] else ""))
    rows = rep["rows"] if all_units or len(rep["rows"]) <= 40 else [r for r in rep["rows"] if r["flags"]]
    if rows:
        L.append("  %-12s %-10s %-14s %-11s %-30s %-22s %s" % ("stage", "unit", "job", "sched", "run", "result", "flags"))
        for r in rows:
            run = []
            if r.get("hb_age_s") is not None:
                run.append("hb %.0fs" % r["hb_age_s"])
            if r.get("progress"):
                run.append("prog " + " ".join(r["progress"].split()[:2]).replace(" ", "/"))
            if r.get("end"):
                run.append("end rc=%s %s" % (r["end"].get("rc"), r["end"].get("reason", "")))
            res = "marker:%s gate:%s" % ("yes" if r.get("marker") else ("no" if r.get("marker") is False else "-"),
                                         r.get("gate"))
            L.append("  %-12s %-10s %-14s %-11s %-30s %-22s %s" % (r["stage"], r["unit"][:10], r["job"], r["sched"][:11],
                                                                   ", ".join(run)[:30] or "-", res[:22],
                                                                   ",".join(r["flags"]) or "-"))
    if rep["flags"]:
        L.append("Problems / actions:")
        for f in rep["flags"]:
            L.append("  %-26s %s/%s %s: %s  -> %s" % (f["flag"], f["stage"], f["unit"], f["job"], f["detail"], f["action"]))
    L.append(rep["next"])
    return "\n".join(L)


def audit(projects, site=None, to_cmdnow=False, run_gates=True, mode=None):
    out = []
    for p in projects:
        try:
            shim = Shim(site or siteconf.load(), p, mode=mode)
            rep = collect(p, site, shim, run_gates=run_gates)
            man = manifest_mod.Manifest(p)
            rep["flags"] += check_claims(p, man, rep)
            rep["next"] = next_line(rep)
        except util.AuqError as e:
            rep = {"project": os.path.basename(p), "dir": p, "error": str(e), "flags": [], "next": "Next: fix %s" % e}
        out.append(rep)
        if to_cmdnow:
            dr = cmdnow_mod.Draft(p)
            for f in rep["flags"]:
                a = f["action"]
                for part in a.split(";"):
                    part = part.strip()
                    if part.startswith("then "):
                        part = part[5:]
                    if part.startswith("auqjob cancel") or part.startswith("auqjob resume"):
                        dr.add(part, why="%s %s/%s" % (f["flag"], f["stage"], f["unit"]))
    return out


def dumps(obj):
    return json.dumps(obj, indent=1, sort_keys=True, default=str)
