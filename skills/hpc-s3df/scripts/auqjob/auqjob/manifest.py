# SPDX-License-Identifier: Apache-2.0
"""Project manifest config/stages.ini: one section per stage (replaces per-project case blocks and name rules).

[project] name, prefix (job names <prefix>-<stage>[-<unit>]), managed (yes: the guard holds/releases the jobs),
          assoc (default associations, first = submit target), time_factor.
[<stage>] script, args, cpus, mem, est_h | phases (name:hours ...), time_factor, time (explicit override), restart
          (none|resume|rerun), prio (guard release class, lower first), array (task list file: units = first token
          of each line) | units (space list), marker (<path>[:<text>], {unit} expands), progress (glob), stall_min,
          grace_min, retries, gate (command, {unit} expands; 'none' = marker suffices), after (<stage>:ok|any ...),
          version, retired (versions whose live jobs the audit cancels), assoc, throttle, export (KEY=VAL ...),
          begin, sbatch (extra sbatch options, verbatim).
"""
import configparser
import os
import re

from . import util

RESTART = ("none", "resume", "rerun")
STAGE_KEYS = {"script", "args", "cpus", "mem", "est_h", "phases", "time_factor", "time", "restart", "prio", "array",
              "units", "marker", "progress", "stall_min", "grace_min", "retries", "gate", "after", "version",
              "retired", "assoc", "throttle", "export", "begin", "sbatch", "description", "check"}
PROJECT_KEYS = {"name", "prefix", "managed", "assoc", "time_factor", "description", "claims"}


class Stage(object):
    def __init__(self, name, sec, project):
        self.name = name
        self.raw = dict(sec)
        self.project = project
        g = self.raw.get
        self.script = g("script", "")
        self.args = g("args", "")
        self.cpus = int(g("cpus", "1"))
        self.mem = g("mem", "")
        self.est_h = util.parse_hours(g("est_h")) if g("est_h") else None
        self.phases = []
        for tok in g("phases", "").split():
            n, _, h = tok.partition(":")
            self.phases.append((n, float(h)))
        if self.est_h is None and self.phases:
            self.est_h = sum(h for _, h in self.phases)
        self.time_factor = float(g("time_factor") or project.time_factor or 0) or None   # None: site TIME_FACTOR
        self.time = g("time", "")
        self.restart = g("restart", "none").lower()
        self.prio = int(g("prio", "5"))
        self.array = g("array", "")
        self.units_list = g("units", "").split()
        self.marker = g("marker", "")
        self.progress = g("progress", "")
        self.stall_min = float(g("stall_min", "0") or 0)
        self.grace_min = float(g("grace_min", "10") or 10)
        self.retries = int(g("retries", "1"))
        self.gate = g("gate", "")
        self.after = []
        for tok in g("after", "").split():
            st, _, kind = tok.partition(":")
            self.after.append((st, (kind or "ok").lower()))
        self.version = g("version", "v1")
        self.retired = g("retired", "").split()
        self.assoc = g("assoc", "").split() or project.assoc
        self.throttle = g("throttle", "")
        self.export = g("export", "").split()
        self.begin = g("begin", "")
        self.sbatch = g("sbatch", "")
        self.check = g("check", "")

    def path(self, rel):
        return rel if os.path.isabs(rel) else os.path.join(self.project.root, rel)

    def all_units(self):
        """Units in manifest order: array task list (first token per line), else `units`, else ['main']."""
        if self.array:
            p = self.path(self.array)
            if not os.path.isfile(p):
                raise util.AuqError("stage %s: task list %s does not exist" % (self.name, p), 3)
            out = []
            with open(p) as f:
                for ln in f:
                    ln = ln.strip()
                    if ln and not ln.startswith("#"):
                        out.append(ln.split()[0])
            return out
        return list(self.units_list) or ["main"]

    def is_array(self):
        return bool(self.array)

    def marker_parts(self, unit):
        """(absolute path, text or '') of the completion marker for a unit, or None."""
        if not self.marker:
            return None
        m = self.marker.replace("{unit}", unit)
        path, sep, text = m.partition(":")
        return self.path(path), text

    def marker_present(self, unit):
        mp = self.marker_parts(unit)
        if not mp:
            return False
        path, text = mp
        if not os.path.isfile(path):
            return False
        if not text:
            return True
        try:
            with open(path, errors="ignore") as f:
                return text in f.read()
        except OSError:
            return False

    def gate_cmd(self, unit):
        if not self.gate or self.gate.lower() == "none":
            return None
        return self.gate.replace("{unit}", unit)

    def job_name(self, unit=None):
        n = "%s-%s" % (self.project.prefix, self.name) if self.project.prefix else self.name
        return n if (unit in (None, "main") or self.is_array()) else "%s-%s" % (n, unit)


class Manifest(object):
    def __init__(self, root, path=None):
        self.root = os.path.abspath(root)
        self.path = path or os.path.join(self.root, "config", "stages.ini")
        if not os.path.isfile(self.path):
            raise util.AuqError("no manifest %s (copy templates/stages.ini.example to config/stages.ini)" % self.path, 3)
        cp = configparser.ConfigParser(inline_comment_prefixes=(";", "#"), interpolation=None)
        cp.optionxform = str
        cp.read(self.path)
        self.cp = cp
        p = cp["project"] if cp.has_section("project") else {}
        self.name = p.get("name", os.path.basename(self.root))
        self.prefix = p.get("prefix", self.name)
        self.managed = p.get("managed", "yes").lower() in ("yes", "true", "1", "on")
        self.assoc = p.get("assoc", "").split()
        self.time_factor = p.get("time_factor", "")
        self.claims = p.get("claims", "PROGRESS.md STATUS.md").split()
        self.project_raw = dict(p)
        self.stages = {}
        self.order = []
        self.errors = []
        for s in cp.sections():
            if s == "project":
                continue
            try:
                st = Stage(s, cp[s], self)
            except (ValueError, TypeError) as e:
                self.errors.append("stage %s: %s" % (s, e))
                continue
            self.stages[s] = st
            self.order.append(s)
        self.validate()

    def validate(self):
        for k in self.project_raw:
            if k not in PROJECT_KEYS:
                self.errors.append("[project] unknown key %r" % k)
        for s in self.order:
            st = self.stages[s]
            for k in st.raw:
                if k not in STAGE_KEYS:
                    self.errors.append("[%s] unknown key %r" % (s, k))
            if st.restart not in RESTART:
                self.errors.append("[%s] restart=%s: use none|resume|rerun" % (s, st.restart))
            if not st.script:
                self.errors.append("[%s] script is missing" % s)
            for dep, kind in st.after:
                if dep not in self.stages:
                    self.errors.append("[%s] after=%s: no such stage" % (s, dep))
                if kind not in ("ok", "any"):
                    self.errors.append("[%s] after=%s:%s: use ok|any" % (s, dep, kind))
            if st.version in st.retired:
                self.errors.append("[%s] version %s is also listed in retired" % (s, st.version))
        return self.errors

    def stage(self, name):
        if name not in self.stages:
            raise util.AuqError("no stage %r in %s (stages: %s)" % (name, self.path, " ".join(self.order)))
        return self.stages[name]


def retire(path, stage, version, decision):
    """Add `version` to `retired` of [stage] by a line edit that keeps comments; atomic write. Returns new text."""
    with open(path) as f:
        lines = f.read().splitlines()
    out, in_sec, done, sec_end = [], False, False, None
    for i, ln in enumerate(lines):
        m = re.match(r"^\s*\[([^\]]+)\]", ln)
        if m:
            if in_sec and not done:
                sec_end = len(out)
            in_sec = m.group(1).strip() == stage
        if in_sec and not done and re.match(r"^\s*retired\s*=", ln):
            body, sep, comment = ln.partition(";")
            k, _, v = body.partition("=")
            vals = v.split()
            if version not in vals:
                vals.append(version)
            ln = "%s= %s   ; %s %s%s" % (k.rstrip() + " ", " ".join(vals), util.iso()[:10], decision,
                                         (" |" + comment) if comment.strip() else "")
            done = True
        out.append(ln)
    if not done:
        if in_sec:
            sec_end = len(out)
        if sec_end is None:
            raise util.AuqError("no stage [%s] in %s" % (stage, path))
        out.insert(sec_end, "retired = %s   ; %s %s" % (version, util.iso()[:10], decision))
    text = "\n".join(out) + "\n"
    util.atomic_write(path, text)
    return text
