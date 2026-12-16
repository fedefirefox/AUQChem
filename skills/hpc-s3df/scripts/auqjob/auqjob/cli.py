# SPDX-License-Identifier: Apache-2.0
"""auqjob command line. `auqjob <command> -h` for the options of one command."""
import argparse
import json
import os
import sys

from . import cmdnow as cmdnow_mod
from . import guard as guard_mod
from . import ops, siteconf, status as status_mod, submit as submit_mod, util
from .slurm import Shim, long_state

USAGE = """auqjob - AUQChem job layer (submit / guard / job wrapper / status / commandNOW)

  submit <stage> [units]   held, tagged, budgeted, duplicate-checked submission (ledger logs/jobs.jsonl)
  status [--json]          sched / run / result per unit, flags, one Next: line
  audit [--all-projects]   status + claim check across projects; --to-cmdnow drafts the guarded actions
  resume [stage]           resubmit PREEMPTED / TIMEOUT(restart=resume|rerun) / exit-75 units; rewire DEP-DEAD
  retire <stage> <ver> "<decision>"    mark a version retired (audit then cancels its live jobs)
  finalize <unit dir>      DONE.json + _archive/*.tar.gz (never overwritten) + chmod a-w
  cmdnow new|add|show|finalize|list    the one live commandNOW.sh per project (versioned, run-once, expiring)
  guard start|run|once|status|explain|stop|clear-avoid|first|keep|check-config   the per-user core guard
  cancel <id> --name N | move <id> <assoc> | release <id> | hold <id>    guarded single actions
  snapshot                 read-only squeue/sacct/guard snapshot into logs/slurm_snapshot/
  wait <cond> --max 270    bounded wait (file:|job:|stage:|guard|cmdnow:); watch <cond> for a background task
  doctor                   Python, mode (local|ssh|relay|mock), site.conf, guard health, manifest
  selftest                 offline regression tests against the mock Slurm (< 2 min)
Global: --project DIR (default: nearest parent with config/stages.ini), --mode local|ssh|relay|mock
"""


def project_or_die(a, required=True):
    p = os.path.abspath(a.project) if a.project else util.find_project()
    if not p and required:
        raise util.AuqError("no project: run inside a project (config/stages.ini) or pass --project DIR")
    return p


def make_shim(a, site, project, log=None, dry=False, to_cmdnow=False):
    return Shim(site, project, mode=a.mode, dry_run=dry, to_cmdnow=to_cmdnow, log=log)


def build():
    ap = argparse.ArgumentParser(prog="auqjob", description=USAGE, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project")
    ap.add_argument("--mode", choices=["local", "ssh", "relay", "mock"])
    sp = ap.add_subparsers(dest="cmd")

    s = sp.add_parser("submit")
    s.add_argument("stage")
    s.add_argument("units", nargs="*")
    s.add_argument("--after", action="append", default=[], help="stage[:ok|any], job id, afterok:<id>, or none")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--no-hold", action="store_true", help="do not submit held (logged)")
    s.add_argument("--force-dup", action="store_true", help="submit even if a live job exists for the unit (logged)")
    s.add_argument("--rerun-done", action="store_true", help="submit units whose marker is present (logged)")
    s.add_argument("--keep-throttle", action="store_true", help="keep %%N under the guard (logged)")
    s.add_argument("--throttle")
    s.add_argument("--time", help="explicit --time (hours or Slurm time), overrides the budget (logged)")
    s.add_argument("--assoc")
    s.add_argument("--allow-preempt", action="store_true", help="restart=none on a preempting association (logged)")
    s.add_argument("--ignore-dead-deps", action="store_true")
    s.add_argument("--begin")
    s.add_argument("--sbatch", action="append", default=[], help="extra sbatch option (verbatim)")
    s.add_argument("--to-cmdnow", action="store_true", help="write the submission into the commandNOW draft")
    s.add_argument("--reason", default="")
    s.add_argument("--force-units", action="store_true")

    s = sp.add_parser("status")
    s.add_argument("--json", action="store_true")
    s.add_argument("--all", action="store_true", help="every unit row")
    s.add_argument("--no-gates", action="store_true", help="do not run gates (cached results only)")
    s.add_argument("--next", action="store_true", help="print only the Next: line")

    s = sp.add_parser("audit")
    s.add_argument("--all-projects", action="store_true")
    s.add_argument("--to-cmdnow", action="store_true")
    s.add_argument("--json", action="store_true")
    s.add_argument("--no-gates", action="store_true")

    s = sp.add_parser("resume")
    s.add_argument("stage", nargs="?")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--trust-ledger", action="store_true")
    s.add_argument("--to-cmdnow", action="store_true")
    s.add_argument("--no-rewire", action="store_true")

    s = sp.add_parser("retire")
    s.add_argument("stage")
    s.add_argument("version")
    s.add_argument("decision")

    s = sp.add_parser("finalize")
    s.add_argument("dir")
    s.add_argument("--tag")
    s.add_argument("--key", action="append", default=None)
    s.add_argument("--max-mb", type=float, default=50.0)
    s.add_argument("--again", action="store_true")
    s.add_argument("--unprotect", action="store_true")

    s = sp.add_parser("cmdnow")
    s.add_argument("sub", choices=["new", "add", "show", "finalize", "list"])
    s.add_argument("rest", nargs=argparse.REMAINDER)

    s = sp.add_parser("guard")
    s.add_argument("sub", choices=["run", "start", "once", "status", "explain", "stop", "clear-avoid", "first",
                                   "keep", "check-config"])
    s.add_argument("args", nargs="*")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--json", action="store_true")
    s.add_argument("--quiet", action="store_true")
    s.add_argument("--max-cycles", type=int)
    s.add_argument("--force", action="store_true")
    s.add_argument("--remove", action="store_true")
    s.add_argument("--cached", action="store_true", help="status from the last status.json, no live cycle")
    s.add_argument("--shadow", action="store_true", help="run/start/stop/status of a shadow guard that acts on "
                                                         "nothing (state and log in <guard dir>/shadow/)")

    s = sp.add_parser("cancel")
    s.add_argument("job")
    s.add_argument("--name", required=True)
    s.add_argument("--states", default="PD,R")
    s.add_argument("--to-cmdnow", action="store_true")
    s.add_argument("--why", default="")
    for name in ("release", "hold", "requeuehold"):
        s = sp.add_parser(name)
        s.add_argument("job")
        s.add_argument("--to-cmdnow", action="store_true")
    s = sp.add_parser("move")
    s.add_argument("job")
    s.add_argument("assoc")
    s.add_argument("--to-cmdnow", action="store_true")

    s = sp.add_parser("snapshot")
    s.add_argument("--quiet", action="store_true")
    s.add_argument("--global", dest="glob", action="store_true")

    for name in ("wait", "watch"):
        s = sp.add_parser(name)
        s.add_argument("cond")
        s.add_argument("--max", type=float, default=270 if name == "wait" else None)
        s.add_argument("--max-h", type=float, default=12.0)
        s.add_argument("--poll", type=float)
        s.add_argument("--allow-long", action="store_true")

    s = sp.add_parser("doctor")
    s.add_argument("--require-slurm", action="store_true")
    s.add_argument("--quiet", action="store_true")

    s = sp.add_parser("selftest")
    s.add_argument("-k", dest="pattern")
    s.add_argument("-v", dest="verbose", action="store_true")
    sp.add_parser("version")
    return ap


def main(argv=None):
    ap = build()
    a = ap.parse_args(argv)
    if not a.cmd:
        print(USAGE)
        return 0
    try:
        return dispatch(a) or 0
    except util.AuqError as e:
        sys.stderr.write("auqjob: %s\n" % e)
        return e.rc
    except KeyboardInterrupt:
        return 130


def dispatch(a):
    site = siteconf.load()
    if a.mode:
        os.environ["AUQ_SLURM_MODE"] = a.mode
    c = a.cmd
    if c == "version":
        import auqjob
        print(auqjob.__version__)
        return 0
    if c == "selftest":
        from . import selftest
        return selftest.run(a.pattern, a.verbose)
    if c == "doctor":
        return ops.doctor(project_or_die(a, False), site, a.require_slurm, a.quiet)
    if c == "submit":
        p = project_or_die(a)
        o = submit_mod.Options(after=a.after, dry_run=a.dry_run, no_hold=a.no_hold, force_dup=a.force_dup,
                               rerun_done=a.rerun_done, keep_throttle=a.keep_throttle, throttle=a.throttle,
                               time=a.time, to_cmdnow=a.to_cmdnow, assoc=a.assoc, allow_preempt=a.allow_preempt,
                               ignore_dead_deps=a.ignore_dead_deps, begin=a.begin, sbatch=a.sbatch, reason=a.reason,
                               force_units=a.force_units)
        submit_mod.submit(p, a.stage, a.units, o, site=site)
        return 0
    if c == "status":
        p = project_or_die(a)
        rep = status_mod.collect(p, site, make_shim(a, site, p), run_gates=not a.no_gates)
        if a.json:
            print(status_mod.dumps(rep))
        elif a.next:
            print(rep["next"])
        else:
            print(status_mod.format_text(rep, a.all))
        return 0
    if c == "audit":
        if a.all_projects:
            reg = os.path.join(util.auq_home(), "projects.txt")
            ps = [ln.strip() for ln in open(reg)] if os.path.isfile(reg) else []
            ps = [x for x in ps if x and os.path.isfile(os.path.join(x, "config", "stages.ini"))]
        else:
            ps = [project_or_die(a)]
        reps = status_mod.audit(ps, site, to_cmdnow=a.to_cmdnow, run_gates=not a.no_gates, mode=a.mode)
        if a.json:
            print(status_mod.dumps(reps))
        else:
            for r in reps:
                if "error" in r:
                    print("project %s: ERROR %s" % (r["project"], r["error"]))
                    continue
                print(status_mod.format_text(r))
                print()
            if a.to_cmdnow:
                print("actions written to the commandNOW draft(s): `auqjob cmdnow show`, then `auqjob cmdnow finalize`")
        return 0
    if c == "resume":
        p = project_or_die(a)
        ops.resume(p, a.stage, site, dry_run=a.dry_run, trust_ledger=a.trust_ledger, to_cmdnow=a.to_cmdnow,
                   rewire=not a.no_rewire)
        return 0
    if c == "retire":
        print(ops.retire(project_or_die(a), a.stage, a.version, a.decision))
        return 0
    if c == "finalize":
        p = project_or_die(a, False)
        log = submit_mod.project_log(p) if p else None
        info = ops.finalize(a.dir, a.tag, tuple(a.key) if a.key else ("*.json", "*.h5", "*.txt", "*.dat"), a.max_mb,
                            a.again, a.unprotect, log)
        print(json.dumps(info, indent=1, sort_keys=True))
        return 0
    if c == "cmdnow":
        return cmdnow_cli(a, site)
    if c == "guard":
        return guard_cli(a, site)
    if c in ("cancel", "release", "hold", "requeuehold", "move"):
        p = project_or_die(a, False)
        log = submit_mod.project_log(p) if p else util.EventLog(os.path.join(util.auq_home(), "logs", "auqjob.log"))
        shim = make_shim(a, site, p, log=log, to_cmdnow=a.to_cmdnow)
        if c == "cancel":
            states = tuple(long_state(s) for s in a.states.split(","))
            r = shim.cancel(a.job, a.name, states=states, why=a.why)
            return 0 if r in ("cancelled", "skip", "relayed") else 1
        if c == "move":
            q = [j for j in shim.squeue(jobs=[a.job]) if j["id"] == a.job] if shim.mode != "relay" and not a.to_cmdnow else []
            if not q and shim.mode != "relay" and not a.to_cmdnow:
                print("skip %s (not in the queue)" % a.job)
                return 0
            job = q[0] if q else {"id": a.job, "partition": "", "features": ""}
            ok = shim.move(job, a.assoc, why="cli")
            print({True: "moved %s to %s (read back)" % (a.job, a.assoc), None: "relayed",
                   False: "MOVE-NOT-APPLIED %s -> %s (see the log)" % (a.job, a.assoc)}[ok])
            return 0 if ok is not False else 1
        r = getattr(shim, c)(a.job, why="cli")
        if not (r.ok or r.relayed):
            print("%s %s failed: %s" % (c, a.job, (r.err or r.out).strip()))
            return 1
        if r.ok:
            log("INFO", "ACT", act=c, id=a.job, why="cli")
            print("%s %s" % (c, a.job))
        return 0
    if c == "snapshot":
        p = None if a.glob else project_or_die(a, False)
        ops.snapshot(p, site, make_shim(a, site, p), a.quiet)
        return 0
    if c in ("wait", "watch"):
        p = project_or_die(a, False)
        log = submit_mod.project_log(p) if p else None
        mx = a.max if a.max is not None else a.max_h * 3600
        return ops.wait(a.cond, p, site, make_shim(a, site, p), mx, a.poll, a.allow_long, watch=(c == "watch"), log=log)
    raise util.AuqError("unknown command %s" % c)


def cmdnow_cli(a, site):
    rest = list(a.rest)
    action = []
    if "--" in rest:                                   # options only before '--'; the action after it, verbatim
        i = rest.index("--")
        rest, action = rest[:i], rest[i + 1:]
    glob_ = "--global" in rest
    rest = [r for r in rest if r != "--global"]
    p = None if glob_ else project_or_die(a, False)
    base = p or util.auq_home()
    dr = cmdnow_mod.Draft(base)

    def opt(name, default=None, flag=False):
        if name in rest:
            i = rest.index(name)
            if flag:
                del rest[i]
                return True
            v = rest[i + 1]
            del rest[i:i + 2]
            return v
        return default
    if a.sub == "new":
        cost = opt("--cost", "")
        eh = opt("--expires-h")
        replace = opt("--replace", flag=True)
        why = " ".join(rest).strip()
        if not why:
            raise util.AuqError('cmdnow new "<why>": say what the user runs and why')
        dr.new(why, cost, float(eh) if eh else None, replace)
        print("draft %s: %s" % (dr.path, why))
        return 0
    if a.sub == "add":
        raw = opt("--raw", flag=True)
        why = opt("--why", "")
        rest = action or rest
        if not rest:
            raise util.AuqError("cmdnow add [--why W] [--raw] -- auqjob <command ...>")
        cmd = rest[0] if len(rest) == 1 else util.shell_join(rest)
        dr.add(cmd, why=why, raw=raw)
        if raw:
            submit_mod.project_log(base)("WARN", "override", what="cmdnow-raw", cmd=cmd)
        print("added: %s" % cmd)
        return 0
    if a.sub == "show":
        print(cmdnow_mod.show(base, site))
        return 0
    if a.sub == "finalize":
        eh = opt("--expires-h")
        mode = Shim(site, p, mode=a.mode).mode
        name = os.path.basename(base)
        if p:
            try:
                from . import manifest as m
                name = m.Manifest(p).name
            except util.AuqError:
                pass
        v, root, meta = cmdnow_mod.finalize(base, site, name, mode, float(eh) if eh else None)
        submit_mod.project_log(base)("INFO", "CMDNOW-FINALIZED", version=v, actions=len(meta["actions"]),
                                     expires=meta["expires_iso"])
        print("commandNOW v%d written: %s (read-only; archived as logs/commandNOW.d/v%d.sh; expires %s)\n"
              "The user runs: %s" % (v, root, v, meta["expires_iso"], site.get("RELAY_HINT")))
        return 0
    if a.sub == "list":
        allp = opt("--all-projects", flag=True)
        bases = [base]
        if allp:
            reg = os.path.join(util.auq_home(), "projects.txt")
            bases = ([ln.strip() for ln in open(reg) if ln.strip()] if os.path.isfile(reg) else []) + [util.auq_home()]
        rows = cmdnow_mod.listing(bases)
        if not rows:
            print("no commandNOW versions in %s" % ", ".join(bases))
        for r in rows:
            print("%-60s v%-5s %-10s created %s expires %s  %d action(s)  %s" % (
                r["base"], r["version"], r["state"], r["created"], r["expires"], r["actions"], r["why"][:60]))
        return 0
    return 2


def guard_cli(a, site):
    gdir = guard_mod.guard_dir()
    sub = a.sub
    if sub == "stop":
        print(guard_mod.stop(os.path.join(gdir, "shadow") if a.shadow else gdir))
        return 0
    if sub == "check-config":
        c, errs, warns, srcs = guard_mod.read_config(gdir)
        for s in srcs:
            print("read %s" % s)
        for w in warns:
            print("WARN %s" % w)
        for e in errs:
            print("ERROR %s" % e)
        print("config %s" % ("OK" if not errs else "REJECTED (the running guard keeps its last good config)"))
        return 0 if not errs else 1
    if sub == "clear-avoid":
        tok = a.args[0] if a.args else "all"
        p = guard_mod.drop_in(gdir, "clear_avoid_%s_%s.conf" % (tok.replace("*", "all"), util.stamp()),
                              "CLEAR_AVOID=%s" % tok)
        print("wrote %s: applied at the next cycle (then renamed .applied)" % p)
        return 0
    if sub == "first":
        if not a.args:
            raise util.AuqError("guard first <job id> [--remove]")
        f = os.path.join(gdir, "overrides.d", "first_%s.conf" % a.args[0])
        if a.remove:
            if os.path.exists(f):
                os.replace(f, util.archive_name(f[:-5] + ".removed"))
            print("removed first %s" % a.args[0])
            return 0
        print("wrote %s (released before every other job while it fits; retired automatically once it runs)"
              % guard_mod.drop_in(gdir, os.path.basename(f), "FIRST=%s" % a.args[0]))
        return 0
    if sub == "keep":
        if not a.args:
            raise util.AuqError("guard keep <job id> [until <file> <text...>] [--remove]")
        f = os.path.join(gdir, "overrides.d", "keep_%s.conf" % a.args[0])
        if a.remove:
            if os.path.exists(f):
                os.replace(f, util.archive_name(f[:-5] + ".removed"))
            print("removed keep %s" % a.args[0])
            return 0
        print("wrote %s" % guard_mod.drop_in(gdir, os.path.basename(f), "KEEP=%s" % " ".join(a.args)))
        return 0
    dry = a.dry_run or sub in ("explain",)
    ctx = guard_mod.Ctx(gdir, site, dry=dry, echo=not a.quiet and sub != "status",
                        shim=Shim(site, None, mode=a.mode, dry_run=dry or a.shadow), shadow=a.shadow)
    if ctx.shim.mode == "relay" and sub in ("run", "start", "once", "explain"):
        raise util.AuqError("the guard needs Slurm (mode relay here: %s). The user starts it on a login node: "
                            "`auqjob guard start` (via a commandNOW)" % ctx.shim.mode_why)
    if sub == "run":
        guard_mod.run_loop(ctx, a.max_cycles, a.force)
        return 0
    if sub == "start":
        print(guard_mod.start(gdir, force=a.force, shadow=a.shadow))
        return 0 if (a.shadow or guard_mod.health(gdir)["alive"]) else 1
    if sub == "once":
        rep = guard_mod.cycle(ctx)
        if not a.quiet:
            print(guard_mod.format_status(rep, guard_mod.health(gdir)))
        return 0
    if sub == "explain":
        if not a.args:
            raise util.AuqError("guard explain <job id>")
        rep = guard_mod.cycle(ctx, explain=a.args[0])
        print(guard_mod.explain_text(rep, a.args[0]))
        return 0
    if sub == "status":
        h = guard_mod.health(gdir)
        rep = None
        if not a.cached and ctx.shim.mode != "relay":
            ctx.dry = True
            ctx.log.dry = True
            ctx.log.echo = False
            ctx.shim.dry_run = True
            try:
                import io
                import contextlib
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rep = guard_mod.cycle(ctx)
            except util.AuqError as e:
                rep = {"ok": False, "error": str(e)}
        if rep is None:
            rep = util.read_json(os.path.join(gdir, "status.json"), {}) or {}
            rep["source"] = "status.json (cached)"
        rep["health"] = h
        rep.pop("trace", None)
        if a.json:
            print(json.dumps(rep, indent=1, sort_keys=True, default=str))
        else:
            print(guard_mod.format_status(rep, h))
        return 0
    return 2
