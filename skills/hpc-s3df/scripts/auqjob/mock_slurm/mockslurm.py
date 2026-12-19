#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Mock Slurm for offline tests of auqjob: squeue, sbatch, scontrol, scancel, sacct, srun, sacctmgr over one JSON
state file ($AUQ_MOCK_STATE) with a clock you advance by hand. Python >= 3.8, stdlib only.

It models what the job layer has to get right (audit F1-F21): hold/release (held = priority 0); arrays with %N ->
JobArrayTaskLimit; MaxArraySize (index > max_array_size-1 is rejected); --begin -> BeginTime; afterok/afterany with
--kill-on-invalid-dep; per-association core limits (AssocGrpCpuLimit) and preempt modes cancel|requeue; a PARTIAL
`scontrol update` of the association (Account without Partition+QOS) that returns 0 and changes nothing; a stale
memory node tag after a partition move -> BadConstraints; --comment (%k), %Z workdir, `-r` expansion; permission
denials per command (config "deny"); exported environment recorded per job (to test the env scrub).

Control:  mockslurm.py ctl init [config.json] | advance <s> | preempt <id> | set <id> k=v ... | dump | now
          | finish <id> [exit] | start <id>
State:    {"now", "next_id", "user", "config": {"assocs": {"<acct>@<part>": {"cpus", "qos": [...], "preempt"}},
          "max_array_size", "features": {"<part>": "<mem tag>"}, "max_time": {"<part>": s}, "deny": [cmd...],
          "ignore_updates": [id...], "default_runtime", "autostart", "update_mode": "share" (Euler-like updates)}, "jobs": {"<id>[_<idx>]": {...}}}
Tested 2026-11-23: through auqjob/tests (selftest).
"""
import fcntl
import json
import os
import re
import shlex
import subprocess
import sys
import time

TERMINAL = ("COMPLETED", "FAILED", "CANCELLED", "TIMEOUT", "PREEMPTED", "OUT_OF_MEMORY", "NODE_FAIL", "BOOT_FAIL",
            "DEADLINE")
LIVE = ("PENDING", "RUNNING", "REQUEUE_HOLD", "CONFIGURING", "COMPLETING", "SUSPENDED")
SHORT = {"PENDING": "PD", "RUNNING": "R", "COMPLETED": "CD", "FAILED": "F", "CANCELLED": "CA", "TIMEOUT": "TO",
         "PREEMPTED": "PR", "COMPLETING": "CG", "CONFIGURING": "CF", "SUSPENDED": "S", "REQUEUE_HOLD": "RH",
         "OUT_OF_MEMORY": "OOM"}
ENV_KEEP = re.compile(r"^(AUQ_|MOLCAS|OMP_|MKL_|OPENBLAS|PYTHON|LD_PRELOAD|VIRTUAL_ENV|CONDA_PREFIX)")

DEFAULT_CONFIG = {
    "assocs": {
        "acctA@partA": {"cpus": 240, "qos": ["normal"], "preempt": "off"},
        "acctA@partB": {"cpus": 960, "qos": ["normal"], "preempt": "off"},
        "acctP@partA": {"cpus": 320, "qos": ["preemptable"], "preempt": "cancel"},
        "acctP@partB": {"cpus": 3200, "qos": ["preemptable"], "preempt": "cancel"},
    },
    "max_array_size": 100,
    "features": {"partA": "MEM_SIZE:720GB", "partB": "MEM_SZE:480GB"},
    "max_time": {"partA": 4 * 86400, "partB": 4 * 86400},
    "deny": [],
    "ignore_updates": [],
    "default_runtime": 600,
    "autostart": True,
}


# ------------------------------------------------------------------------------------------------ state
def state_path():
    p = os.environ.get("AUQ_MOCK_STATE")
    if not p:
        sys.exit("mock slurm: set AUQ_MOCK_STATE=<state.json> (create it with: mockslurm.py ctl init)")
    return p


class State(object):
    def __enter__(self):
        self.path = state_path()
        self.lockfd = os.open(self.path + ".lock", os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(self.lockfd, fcntl.LOCK_EX)
        if os.path.exists(self.path):
            with open(self.path) as f:
                self.s = json.load(f)
        else:
            self.s = new_state()
        self.s.setdefault("calls", [])
        return self.s

    def __exit__(self, *a):
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.s, f, indent=1, sort_keys=True)
        os.replace(tmp, self.path)
        fcntl.flock(self.lockfd, fcntl.LOCK_UN)
        os.close(self.lockfd)


def new_state(cfg=None):
    c = json.loads(json.dumps(DEFAULT_CONFIG))
    if cfg:
        c.update(cfg)
    return {"now": int(time.time()), "next_id": 1000, "user": os.environ.get("USER", "user"), "config": c,
            "jobs": {}, "calls": []}


def record_call(s, argv):
    s["calls"].append([s["now"]] + list(argv))
    if len(s["calls"]) > 2000:
        del s["calls"][:1000]


def denied(s, cmd):
    if cmd in s["config"].get("deny", []):
        sys.stderr.write("%s: error: Access/permission denied (mock deny list)\n" % cmd)
        return True
    return False


# ------------------------------------------------------------------------------------------------ helpers
def tsecs(t):
    t = (t or "").strip()
    if not t or t.upper() == "UNLIMITED":
        return None
    if "-" in t:
        d, r = t.split("-", 1)
        p = [int(x) for x in r.split(":")] + [0, 0]
        return int(d) * 86400 + p[0] * 3600 + p[1] * 60 + p[2]
    p = [int(x) for x in t.split(":")]
    if len(p) == 1:
        return p[0] * 60
    if len(p) == 2:
        return p[0] * 60 + p[1]
    return p[0] * 3600 + p[1] * 60 + p[2]


def fmt(sec):
    if sec is None:
        return "UNLIMITED"
    sec = int(max(0, sec))
    d, r = divmod(sec, 86400)
    h, r = divmod(r, 3600)
    m, s_ = divmod(r, 60)
    if d:
        return "%d-%02d:%02d:%02d" % (d, h, m, s_)
    return "%d:%02d:%02d" % (h, m, s_) if h else "%d:%02d" % (m, s_)


def ftime(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t)) if t else "N/A"


def parse_array(spec):
    """'0-23%4', '1,3,5-7', '1-10:2' -> (indices, throttle or None)."""
    thr = None
    if "%" in spec:
        spec, t = spec.split("%", 1)
        thr = int(t)
    idx = []
    for part in spec.split(","):
        step = 1
        if ":" in part:
            part, st = part.split(":", 1)
            step = int(st)
        if "-" in part:
            a, b = part.split("-", 1)
            idx.extend(range(int(a), int(b) + 1, step))
        else:
            idx.append(int(part))
    return sorted(set(idx)), thr


def parse_time_arg(v, now):
    """--begin: 'now+60', 'now+1hour', epoch-ish ISO 'YYYY-MM-DDTHH:MM[:SS]'."""
    m = re.match(r"now\+(\d+)(seconds|minutes|hours|days|s|m|h|d|hour|minute|day)?$", v)
    if m:
        n = int(m.group(1))
        u = (m.group(2) or "s")[0]
        return now + n * {"s": 1, "m": 60, "h": 3600, "d": 86400}[u]
    for f in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return int(time.mktime(time.strptime(v, f)))
        except ValueError:
            pass
    return now


def tasks_of(s, ref):
    """job ref '123' (all tasks) or '123_4' -> list of keys."""
    ref = str(ref)
    if ref in s["jobs"]:
        j = s["jobs"][ref]
        if j.get("task") is None or "_" in ref:
            return [ref]
    return [k for k, j in s["jobs"].items() if str(j["job_id"]) == ref.split("_")[0] and
            ("_" not in ref or k == ref)]


def dep_status(s, j):
    """('ok'|'wait'|'dead', display string) for a job's dependency list."""
    deps = j.get("deps") or []
    if not deps:
        return "ok", "(null)"
    shown, status = [], "ok"
    for typ, ref in deps:
        ks = tasks_of(s, ref)
        states = [s["jobs"][k]["state"] for k in ks]
        codes = [s["jobs"][k].get("exit_code", 0) for k in ks]
        if not ks:
            d = "dead"
        elif typ == "afterok":
            if any(st in TERMINAL and (st != "COMPLETED" or c != 0) for st, c in zip(states, codes)):
                d = "dead"
            elif all(st == "COMPLETED" for st in states):
                d = "ok"
            else:
                d = "wait"
        elif typ == "afternotok":
            if all(st == "COMPLETED" and c == 0 for st, c in zip(states, codes)):
                d = "dead"
            elif all(st in TERMINAL for st in states):
                d = "ok"
            else:
                d = "wait"
        else:                                    # afterany / after
            d = "ok" if all(st in TERMINAL for st in states) else "wait"
        if d == "dead":
            status = "dead"
            shown.append("%s:%s(failed)" % (typ, ref))
        elif d == "wait":
            if status != "dead":
                status = "wait"
            shown.append("%s:%s(unfulfilled)" % (typ, ref))
    return status, (",".join(shown) if shown else "(null)")


def mem_tag_ok(s, j):
    feats = j.get("features") or ""
    tags = re.findall(r"MEM_SI?ZE:\w+", feats)
    want = s["config"].get("features", {}).get(j["partition"], "")
    return all(t == want for t in tags)


def run_cpus(s, account):
    return sum(j["cpus"] for j in s["jobs"].values() if j["state"] == "RUNNING" and j["account"] == account)


def schedule(s):
    """One scheduling pass at s['now']: finish, then start/annotate pending jobs."""
    now = s["now"]
    cfg = s["config"]
    for k, j in sorted(s["jobs"].items(), key=lambda kv: key_order(kv[0])):
        if j["state"] != "RUNNING":
            continue
        lim = j.get("time_limit")
        rt = j.get("runtime")
        if rt is None:
            rt = cfg.get("default_runtime", 600)
        if rt >= 0 and now >= j["start"] + rt and (lim is None or rt <= lim):
            j.update(state="COMPLETED" if j.get("exit_code", 0) == 0 else "FAILED", end=j["start"] + rt, reason="None")
        elif lim is not None and now >= j["start"] + lim:
            j.update(state="TIMEOUT", end=j["start"] + lim, reason="TimeLimit")
    for k, j in sorted(s["jobs"].items(), key=lambda kv: key_order(kv[0])):
        if j["state"] != "PENDING":
            continue
        if j.get("prio", 1) == 0:
            if j.get("reason") not in ("job_requeued_in_held_state", "JobHeldAdmin"):
                j["reason"] = "JobHeldUser"
            continue
        if j.get("begin") and j["begin"] > now:
            j["reason"] = "BeginTime"
            continue
        ds, _ = dep_status(s, j)
        if ds == "dead":
            if j.get("kill_invalid"):
                j.update(state="CANCELLED", reason="DependencyNeverSatisfied", end=now)
            else:
                j["reason"] = "DependencyNeverSatisfied"
            continue
        if ds == "wait":
            j["reason"] = "Dependency"
            continue
        if not mem_tag_ok(s, j):
            j["reason"] = "BadConstraints"
            continue
        if j.get("task") is not None and j.get("throttle"):
            nrun = sum(1 for x in s["jobs"].values() if x["job_id"] == j["job_id"] and x["state"] == "RUNNING")
            if nrun >= j["throttle"]:
                j["reason"] = "JobArrayTaskLimit"
                continue
        a = cfg["assocs"].get(j["account"], {})
        if run_cpus(s, j["account"]) + j["cpus"] > a.get("cpus", 0):
            j["reason"] = "AssocGrpCpuLimit"
            continue
        if j.get("hold_pending") or not cfg.get("autostart", True):
            j["reason"] = j.get("force_reason") or "Resources"
            continue
        j.update(state="RUNNING", start=now, reason="None")


def key_order(k):
    a, _, b = k.partition("_")
    return (int(a), int(b) if b else -1)


# ------------------------------------------------------------------------------------------------ squeue
FIELD = {
    "i": lambda s, j: j["key"], "A": lambda s, j: str(j["job_id"]),
    "K": lambda s, j: "N/A" if j.get("task") is None else str(j["task"]),
    "j": lambda s, j: j["name"], "a": lambda s, j: j["account"], "P": lambda s, j: j["partition"],
    "q": lambda s, j: j["qos"], "T": lambda s, j: j["state"], "t": lambda s, j: SHORT.get(j["state"], j["state"]),
    "r": lambda s, j: j.get("reason") or "None",
    "R": lambda s, j: (j.get("node") or "mocknode01") if j["state"] == "RUNNING" else "(%s)" % (j.get("reason") or "None"),
    "C": lambda s, j: str(j["cpus"]), "E": lambda s, j: dep_status(s, j)[1], "Z": lambda s, j: j.get("workdir", ""),
    "f": lambda s, j: j.get("features") or "(null)", "M": lambda s, j: fmt(s["now"] - j["start"]) if j.get("start") and j["state"] == "RUNNING" else "0:00",
    "m": lambda s, j: j.get("mem") or "0", "l": lambda s, j: fmt(j.get("time_limit")),
    "Q": lambda s, j: str(j.get("prio", 1)), "k": lambda s, j: j.get("comment") or "(null)",
    "S": lambda s, j: ftime(j.get("start") or j.get("begin")), "V": lambda s, j: ftime(j.get("submit")),
    "N": lambda s, j: (j.get("node") or "mocknode01") if j["state"] == "RUNNING" else "",
    "u": lambda s, j: s["user"], "D": lambda s, j: "1",
    "L": lambda s, j: fmt(j["start"] + j["time_limit"] - s["now"]) if j.get("start") and j.get("time_limit") else "UNLIMITED",
}


def render(s, j, f):
    out = []
    i = 0
    while i < len(f):
        c = f[i]
        if c == "%":
            m = re.match(r"%(\.?-?\d*)([a-zA-Z])", f[i:])
            if m:
                fn = FIELD.get(m.group(2))
                out.append(fn(s, j) if fn else "")
                i += len(m.group(0))
                continue
        out.append(c)
        i += 1
    return "".join(out)


def cmd_squeue(argv):
    opts = {"-o": "%.18i %.9P %.8j %.8u %.2t %.10M %.6D %R", "-j": None, "-u": None, "-t": None, "-n": None}
    expand = header = True
    expand = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--noheader"):
            header = False
        elif a in ("-r", "--array"):
            expand = True
        elif a == "--me":
            pass
        elif a in ("-o", "-j", "-u", "-t", "-n", "-O", "--format", "--jobs", "--user", "--states", "--name", "-p",
                   "-A"):
            key = {"--format": "-o", "--jobs": "-j", "--user": "-u", "--states": "-t", "--name": "-n"}.get(a, a)
            opts[key] = argv[i + 1]
            i += 1
        elif a.startswith("--format="):
            opts["-o"] = a.split("=", 1)[1]
        elif a.startswith("--jobs="):
            opts["-j"] = a.split("=", 1)[1]
        elif a.startswith("--states="):
            opts["-t"] = a.split("=", 1)[1]
        i += 1
    with State() as s:
        record_call(s, ["squeue"] + argv)
        if denied(s, "squeue"):
            return 1
        sel = []
        for k, j in sorted(s["jobs"].items(), key=lambda kv: key_order(kv[0])):
            if j["state"] not in LIVE:
                continue
            j = dict(j, key=k)
            if opts["-j"]:
                refs = opts["-j"].split(",")
                if not any(k == r or str(j["job_id"]) == r for r in refs):
                    continue
            if opts["-n"] and j["name"] not in opts["-n"].split(","):
                continue
            if opts["-t"]:
                want = {x.upper() for x in opts["-t"].split(",")}
                if j["state"] not in want and SHORT.get(j["state"]) not in want:
                    continue
            sel.append(j)
        if not expand:                           # pending array tasks collapse into one line per job
            out, seen = [], {}
            for j in sel:
                if j.get("task") is not None and j["state"] == "PENDING":
                    g = seen.get(j["job_id"])
                    if g is None:
                        g = dict(j, _tasks=[])
                        seen[j["job_id"]] = g
                        out.append(g)
                    g["_tasks"].append(j["task"])
                else:
                    out.append(j)
            for g in out:
                if "_tasks" in g:
                    g["key"] = "%s_[%s]" % (g["job_id"], ",".join(str(t) for t in g["_tasks"]))
            sel = out
        f = opts["-o"]
        if header:
            print(re.sub(r"%\.?-?\d*([a-zA-Z])", lambda m: m.group(1).upper(), f))
        for j in sel:
            print(render(s, j, f))
    return 0


# ------------------------------------------------------------------------------------------------ sbatch
VALUE_OPTS = {"-J": "job-name", "-A": "account", "-p": "partition", "-q": "qos", "-c": "cpus-per-task",
              "-n": "ntasks", "-N": "nodes", "-t": "time", "-o": "output", "-e": "error", "-D": "chdir",
              "-d": "dependency", "-a": "array", "-x": "exclude", "-C": "constraint", "-w": "nodelist"}
FLAG_OPTS = {"--parsable", "--hold", "--requeue", "--no-requeue", "--test-only", "-H", "--wait", "--exclusive",
             "--overlap", "--no-kill"}


def parse_sbatch(argv):
    o, rest = {}, []
    i = 0
    while i < len(argv):
        a = argv[i]
        if rest:
            rest.append(a)
        elif a in FLAG_OPTS:
            o[{"-H": "hold"}.get(a, a.lstrip("-"))] = True
        elif a.startswith("--") and "=" in a:
            k, v = a[2:].split("=", 1)
            o[k] = v
        elif a.startswith("--"):
            k = a[2:]
            if i + 1 < len(argv) and not argv[i + 1].startswith("-"):
                o[k] = argv[i + 1]
                i += 1
            else:
                o[k] = True
        elif a in VALUE_OPTS:
            o[VALUE_OPTS[a]] = argv[i + 1]
            i += 1
        elif re.match(r"^-[A-Za-z].+", a) and a[:2] in VALUE_OPTS:
            o[VALUE_OPTS[a[:2]]] = a[2:]
        else:
            rest.append(a)
        i += 1
    return o, rest


def script_directives(path):
    o = {}
    try:
        with open(path) as f:
            for ln in f:
                if ln.startswith("#SBATCH"):
                    toks = shlex.split(ln[7:].split(" #")[0])
                    d, _ = parse_sbatch(toks)
                    o.update(d)
                elif ln.strip() and not ln.startswith("#"):
                    break
    except OSError:
        pass
    return o


def cmd_sbatch(argv):
    o, rest = parse_sbatch(argv)
    script = rest[0] if rest else None
    if script and not o.get("wrap"):
        d = script_directives(script)
        d.update(o)
        o = d
    with State() as s:
        record_call(s, ["sbatch"] + argv)
        if denied(s, "sbatch"):
            return 1
        cfg = s["config"]
        part = o.get("partition") or "partA"
        acct = o.get("account") or "acctA"
        assoc = acct if "@" in acct else "%s@%s" % (acct, part)
        qos = o.get("qos") or "normal"
        a = cfg["assocs"].get(assoc)
        if a is None:
            sys.stderr.write("sbatch: error: Batch job submission failed: Invalid account or account/partition "
                             "combination specified\n")
            return 1
        if qos not in a.get("qos", ["normal"]):
            if not (qos == "normal" and a.get("qos")):
                sys.stderr.write("sbatch: error: Batch job submission failed: Invalid qos specification\n")
                return 1
            qos = a["qos"][0]
        tl = tsecs(o["time"]) if o.get("time") else 3600
        mx = cfg.get("max_time", {}).get(part)
        if mx and tl and tl > mx:
            sys.stderr.write("sbatch: error: Batch job submission failed: Requested time limit is invalid (missing or "
                             "exceeds some limit)\n")
            return 1
        tasks, thr = ([None], None)
        if o.get("array"):
            try:
                tasks, thr = parse_array(o["array"])
            except ValueError:
                sys.stderr.write("sbatch: error: Invalid job array specification\n")
                return 1
            if max(tasks) > cfg.get("max_array_size", 1001) - 1:
                sys.stderr.write("sbatch: error: Batch job submission failed: Invalid job array specification\n")
                return 1
        deps = []
        if o.get("dependency"):
            for part_ in re.split(r"[,?]", o["dependency"]):
                typ, _, ids = part_.partition(":")
                for ref in ids.split(":"):
                    if ref:
                        if not tasks_of(s, ref):
                            sys.stderr.write("sbatch: error: Batch job submission failed: Job dependency problem\n")
                            return 1
                        deps.append([typ, ref])
        if o.get("test-only"):
            sys.stderr.write("sbatch: Job %d to start at %s using %s processors\n" % (s["next_id"], ftime(s["now"]),
                                                                                   o.get("cpus-per-task", 1)))
            return 0
        env = {}
        exp = o.get("export", "ALL")
        if exp.split(",")[0] == "ALL":
            env.update({k: v for k, v in os.environ.items() if ENV_KEEP.match(k)})
        for kv in exp.split(","):
            if "=" in kv:
                k, v = kv.split("=", 1)
                env[k] = v
        jid = s["next_id"]
        s["next_id"] += 1
        feat = cfg.get("features", {}).get(part, "")
        if o.get("constraint"):
            feat = o["constraint"] + ("&" + feat if feat else "")
        rt = env.get("AUQ_MOCK_RUNTIME") or os.environ.get("AUQ_MOCK_RUNTIME")
        ec = env.get("AUQ_MOCK_EXIT") or os.environ.get("AUQ_MOCK_EXIT")
        base = dict(job_id=jid, name=o.get("job-name") or (os.path.basename(script) if script else "wrap"),
                    account=assoc, partition=part, qos=qos, state="PENDING", reason="None",
                    prio=0 if o.get("hold") else 1000, cpus=int(o.get("cpus-per-task", 1)) * int(o.get("ntasks", 1)),
                    time_limit=tl, submit=s["now"], start=None, end=None, deps=deps,
                    workdir=os.path.abspath(o.get("chdir") or os.getcwd()), comment=o.get("comment", ""),
                    features=feat, begin=parse_time_arg(o["begin"], s["now"]) if o.get("begin") else None,
                    throttle=thr, requeue=bool(o.get("requeue")) and not o.get("no-requeue"),
                    kill_invalid=str(o.get("kill-on-invalid-dep", "no")).lower() in ("yes", "true"),
                    exit_code=int(ec) if ec else 0, runtime=int(rt) if rt else None, env=env, restarts=0,
                    script=script, args=rest[1:], mem=o.get("mem", ""), signal=o.get("signal", ""),
                    open_mode=o.get("open-mode", ""))
        if o.get("hold"):
            base["reason"] = "JobHeldUser"
        for t in tasks:
            j = dict(base, task=t)
            s["jobs"][str(jid) if t is None else "%d_%d" % (jid, t)] = j
        print(str(jid) if o.get("parsable") else "Submitted batch job %d" % jid)
    return 0


# ------------------------------------------------------------------------------------------------ scontrol
def ids_arg(s, arg):
    ks = []
    for r in arg.split(","):
        ks.extend(tasks_of(s, r.strip()))
    return ks


def cmd_scontrol(argv):
    if not argv:
        return 1
    with State() as s:
        record_call(s, ["scontrol"] + argv)
        if denied(s, "scontrol"):
            return 1
        sub = argv[0]
        if sub == "show":
            return scontrol_show(s, argv[1:])
        if sub in ("hold", "uhold", "release", "requeuehold", "requeue"):
            if len(argv) < 2:
                return 1
            ks = ids_arg(s, argv[1])
            if not ks:
                sys.stderr.write("Invalid job id specified\n")
                return 1
            rc = 0
            for k in ks:
                j = s["jobs"][k]
                if sub in ("hold", "uhold"):
                    if j["state"] != "PENDING":
                        sys.stderr.write("Job %s: Job is no longer pending execution\n" % k)
                        rc = 1
                        continue
                    j.update(prio=0, reason="JobHeldUser")
                elif sub == "release":
                    if j["state"] == "PENDING" and j.get("prio") == 0:
                        j.update(prio=1000, reason="None")
                else:
                    if j["state"] != "RUNNING":
                        sys.stderr.write("Job %s: Job is pending execution\n" % k)
                        rc = 1
                        continue
                    if not j.get("requeue"):
                        sys.stderr.write("Job %s: Requested operation is presently disabled\n" % k)
                        rc = 1
                        continue
                    j.update(state="PENDING", start=None, restarts=j.get("restarts", 0) + 1)
                    if sub == "requeuehold":
                        j.update(prio=0, reason="job_requeued_in_held_state")
                    else:
                        j.update(reason="BeginTime", begin=s["now"] + 120)
            return rc
        if sub == "update":
            return scontrol_update(s, argv[1:])
        sys.stderr.write("mock scontrol: unsupported %s\n" % sub)
        return 1


def scontrol_show(s, argv):
    if argv and argv[0] == "job":
        ks = ids_arg(s, argv[1]) if len(argv) > 1 else sorted(s["jobs"], key=key_order)
        for k in ks:
            j = s["jobs"][k]
            print("JobId=%s ArrayJobId=%s ArrayTaskId=%s JobName=%s JobState=%s Reason=%s Priority=%s Account=%s "
                  "Partition=%s QOS=%s Features=%s Comment=%s NumCPUs=%d TimeLimit=%s WorkDir=%s Requeue=%d Restarts=%d"
                  % (k, j["job_id"], "N/A" if j.get("task") is None else j["task"], j["name"], j["state"],
                     j.get("reason"), j.get("prio"), j["account"], j["partition"], j["qos"], j.get("features") or "(null)",
                     j.get("comment") or "(null)", j["cpus"], fmt(j.get("time_limit")), j.get("workdir"),
                     1 if j.get("requeue") else 0, j.get("restarts", 0)))
        return 0
    if argv and argv[0] == "assoc_mgr":
        want = None
        for a in argv[1:]:
            if a.startswith("accounts="):
                want = a.split("=", 1)[1]
        for name, a in s["config"]["assocs"].items():
            if want and name != want:
                continue
            print("ClusterName=mock Account=%s UserName= Partition= Priority=0 ID=1" % name)
            print("    GrpTRES=cpu=%d(%d)" % (a.get("cpus", 0), run_cpus(s, name)))
        return 0
    sys.stderr.write("mock scontrol show: unsupported\n")
    return 1


def scontrol_update(s, argv):
    kv = {}
    for a in argv:
        if "=" in a:
            k, v = a.split("=", 1)
            kv[k] = v
    jid = kv.pop("JobId", None) or kv.pop("jobid", None)
    if not jid:
        sys.stderr.write("No job id given\n")
        return 1
    ks = ids_arg(s, jid)
    if not ks:
        sys.stderr.write("Invalid job id specified\n")
        return 1
    for k in ks:
        j = s["jobs"][k]
        if k in s["config"].get("ignore_updates", []) or j["job_id"] in s["config"].get("ignore_updates", []):
            continue                                  # an update that "did not take effect", rc 0
        assoc_keys = {"Partition", "Account", "QOS"} & set(kv)
        if assoc_keys and s["config"].get("update_mode") == "share":
            # share-accounting site (ETH Euler-like, config update_mode=share): the partition follows the wall time and
            # Slurm derives the QoS from the account: Account alone is a complete update, a QOS= update is refused
            if "QOS" in kv:
                sys.stderr.write("Invalid qos specification: the QOS follows the account on this site\n")
                return 1
            if j["state"] != "PENDING":
                sys.stderr.write("Job %s: Job is no longer pending execution\n" % k)
                return 1
            if "Account" in kv:
                cls = j["account"].split("/")[0] if "/" in j["account"] else "normal"
                share = kv["Account"].rsplit("/", 1)[-1]
                j.update(account="%s/%s" % (cls, share), qos="%s/%s/4" % (share, cls))
            if "Partition" in kv:
                j["partition"] = kv["Partition"]
            assoc_keys = set()
        if assoc_keys and assoc_keys != {"Partition", "Account", "QOS"}:
            # S3DF-like: an association change needs Partition + Account + QOS together; a partial one returns 0
            # and changes nothing (audit F9)
            continue
        if assoc_keys:
            if j["state"] != "PENDING":
                sys.stderr.write("Job %s: Job is no longer pending execution\n" % k)
                return 1
            part, acct, qos = kv["Partition"], kv["Account"], kv["QOS"]
            assoc = acct if "@" in acct else "%s@%s" % (acct, part)
            a = s["config"]["assocs"].get(assoc)
            if a is None or not assoc.endswith("@" + part):
                sys.stderr.write("Invalid account or account/partition combination specified\n")
                return 1
            if qos not in a.get("qos", ["normal"]):
                sys.stderr.write("Invalid qos specification\n")
                return 1
            j.update(account=assoc, partition=part, qos=qos)
        if "Features" in kv:
            j["features"] = kv["Features"]
        if "Requeue" in kv:
            j["requeue"] = kv["Requeue"] in ("1", "yes")
        if "TimeLimit" in kv:
            j["time_limit"] = tsecs(kv["TimeLimit"])
        if "JobName" in kv:
            j["name"] = kv["JobName"]
        if "Comment" in kv:
            j["comment"] = kv["Comment"]
        if "Dependency" in kv:
            j["deps"] = [list(x.split(":", 1)) for x in kv["Dependency"].split(",") if ":" in x]
        if "Priority" in kv:
            j["prio"] = int(kv["Priority"])
    return 0


# ------------------------------------------------------------------------------------------------ scancel/sacct/...
def cmd_scancel(argv):
    with State() as s:
        record_call(s, ["scancel"] + argv)
        if denied(s, "scancel"):
            return 1
        name = None
        refs = []
        i = 0
        while i < len(argv):
            if argv[i] in ("-n", "--name"):
                name = argv[i + 1]
                i += 1
            elif not argv[i].startswith("-"):
                refs.append(argv[i])
            i += 1
        for r in refs:
            for k in tasks_of(s, r):
                j = s["jobs"][k]
                if name and j["name"] != name:
                    continue
                if j["state"] in LIVE:
                    j.update(state="CANCELLED", end=s["now"], reason="None")
    return 0


SACCT = {"JobID": lambda s, k, j: k, "JobIDRaw": lambda s, k, j: k, "JobName": lambda s, k, j: j["name"],
         "State": lambda s, k, j: j["state"] + (" by 0" if j["state"] == "CANCELLED" else ""),
         "ExitCode": lambda s, k, j: "%d:0" % j.get("exit_code", 0) if j["state"] in ("COMPLETED", "FAILED") else "0:0",
         "AllocCPUS": lambda s, k, j: str(j["cpus"] if j.get("start") else 0),
         "Elapsed": lambda s, k, j: fmt(((j.get("end") or s["now"]) - j["start"]) if j.get("start") else 0),
         "Start": lambda s, k, j: ftime(j.get("start")) if j.get("start") else "Unknown",
         "End": lambda s, k, j: ftime(j.get("end")) if j.get("end") else "Unknown",
         "Account": lambda s, k, j: j["account"], "Partition": lambda s, k, j: j["partition"],
         "QOS": lambda s, k, j: j["qos"], "WorkDir": lambda s, k, j: j.get("workdir", ""),
         "Comment": lambda s, k, j: j.get("comment", ""), "Timelimit": lambda s, k, j: fmt(j.get("time_limit")),
         "Reason": lambda s, k, j: j.get("reason") or "None", "Submit": lambda s, k, j: ftime(j.get("submit"))}


def cmd_sacct(argv):
    fields = "JobID,JobName,State,ExitCode,AllocCPUS,Elapsed,Start,End,Account,Partition,WorkDir"
    jobs = None
    parsable = header = True
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-o", "--format"):
            fields = argv[i + 1]
            i += 1
        elif a.startswith("--format="):
            fields = a.split("=", 1)[1]
        elif a in ("-j", "--jobs"):
            jobs = argv[i + 1].split(",")
            i += 1
        elif a in ("-n", "--noheader"):
            header = False
        elif a in ("-S", "-E", "-u", "-s", "--starttime", "--endtime", "--user", "--state"):
            i += 1
        i += 1
    fl = [re.sub(r"%\d+$", "", f) for f in fields.split(",")]
    with State() as s:
        record_call(s, ["sacct"] + argv)
        if denied(s, "sacct"):
            return 1
        if header:
            print("|".join(fl))
        for k, j in sorted(s["jobs"].items(), key=lambda kv: key_order(kv[0])):
            if jobs and not any(k == r or str(j["job_id"]) == r for r in jobs):
                continue
            print("|".join(SACCT.get(f, lambda *x: "")(s, k, j) for f in fl))
    return 0


def cmd_srun(argv):
    cmd = [a for a in argv if not a.startswith("-")]
    with State() as s:
        record_call(s, ["srun"] + argv)
    if not cmd:
        return 0
    return subprocess.call(cmd[1:] if cmd and cmd[0].isdigit() else cmd)


def cmd_sacctmgr(argv):
    with State() as s:
        record_call(s, ["sacctmgr"] + argv)
        args = [a for a in argv if not a.startswith("-")]
        if len(args) >= 2 and args[0] == "show" and args[1] == "qos":
            names = [a for a in args[2:] if "=" not in a]
            modes = {}
            for a in s["config"]["assocs"].values():
                for q in a.get("qos", []):
                    modes[q] = a.get("preempt", "off") if q != "normal" else "cluster"
            for q, m in sorted(modes.items()):
                if names and q not in names:
                    continue
                print("%s|%s" % (q, m.upper() if m != "off" else "OFF"))
            return 0
        if len(args) >= 2 and args[0] == "show" and args[1] in ("assoc", "association", "associations"):
            want = None
            for a in args[2:]:
                if a.startswith("account="):
                    want = a.split("=", 1)[1]
            for name, a in sorted(s["config"]["assocs"].items()):
                if want and name != want:
                    continue
                print("%s|%s" % (name, ",".join(a.get("qos", ["normal"]))) if not want else ",".join(a.get("qos", [])))
            return 0
    return 0


# ------------------------------------------------------------------------------------------------ control
def cmd_ctl(argv):
    if not argv:
        print(__doc__)
        return 2
    sub = argv[0]
    if sub == "init":
        cfg = None
        if len(argv) > 1:
            with open(argv[1]) as f:
                cfg = json.load(f)
        st = new_state(cfg)
        p = state_path()
        with open(p, "w") as f:
            json.dump(st, f, indent=1, sort_keys=True)
        print(p)
        return 0
    with State() as s:
        if sub == "now":
            print(s["now"])
        elif sub == "dump":
            print(json.dumps(s, indent=1, sort_keys=True))
        elif sub == "advance":
            dt = int(float(argv[1])) if len(argv) > 1 else 0
            end = s["now"] + dt
            schedule(s)
            while s["now"] < end:
                s["now"] = min(end, s["now"] + 30)
                schedule(s)
        elif sub == "schedule":
            schedule(s)
        elif sub == "preempt":
            for k in ids_arg(s, argv[1]):
                j = s["jobs"][k]
                if j["state"] != "RUNNING":
                    continue
                mode = s["config"]["assocs"].get(j["account"], {}).get("preempt", "off")
                if mode == "requeue" and j.get("requeue"):
                    j.update(state="PENDING", start=None, reason="BeginTime", begin=s["now"] + 120,
                             restarts=j.get("restarts", 0) + 1)
                else:
                    j.update(state="PREEMPTED", end=s["now"], reason="None")
        elif sub == "start":
            for k in ids_arg(s, argv[1]):
                s["jobs"][k].update(state="RUNNING", start=s["now"], reason="None", prio=max(1, s["jobs"][k].get("prio", 1)))
        elif sub == "finish":
            ec = int(argv[2]) if len(argv) > 2 else 0
            for k in ids_arg(s, argv[1]):
                j = s["jobs"][k]
                j.update(state="COMPLETED" if ec == 0 else "FAILED", end=s["now"], exit_code=ec, reason="None")
                if not j.get("start"):
                    j["start"] = s["now"]
        elif sub == "set":
            for k in ids_arg(s, argv[1]):
                for kv in argv[2:]:
                    key, _, v = kv.partition("=")
                    try:
                        v = json.loads(v)
                    except ValueError:
                        pass
                    s["jobs"][k][key] = v
        elif sub == "config":
            for kv in argv[1:]:
                key, _, v = kv.partition("=")
                s["config"][key] = json.loads(v)
        else:
            sys.stderr.write("unknown ctl %s\n" % sub)
            return 2
    return 0


COMMANDS = {"squeue": cmd_squeue, "sbatch": cmd_sbatch, "scontrol": cmd_scontrol, "scancel": cmd_scancel,
            "sacct": cmd_sacct, "srun": cmd_srun, "sacctmgr": cmd_sacctmgr, "ctl": cmd_ctl}


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    name = os.path.basename(argv[0])
    if name in ("mockslurm.py", "mockslurm"):
        if len(argv) < 2:
            print(__doc__)
            return 2
        name, args = argv[1], argv[2:]
    else:
        args = argv[1:]
    fn = COMMANDS.get(name)
    if fn is None:
        sys.stderr.write("mock slurm: unknown command %s\n" % name)
        return 2
    return fn(args)


if __name__ == "__main__":
    sys.exit(main())
