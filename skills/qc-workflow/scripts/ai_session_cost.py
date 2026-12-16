#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Token, cost and time accounting of AI coding-agent sessions from their local transcripts.

AUQChem qc-workflow skill. Python 3.8+ stdlib only.

What it measures (per session, i.e. one main transcript + its subagent transcripts; or per project / per day):
  - tokens: input, cache write (5 min and 1 h TTL), cache read, output; each API message is counted once
    (de-duplicated by message id: a streamed reply is written as several transcript lines with the same id);
  - cost in USD from a dated, user-editable price file (no prices in this code); unknown models -> "price unknown";
  - agent-active hours: the timeline of user/assistant entries with every idle gap > --active-gap (600 s) dropped;
  - human prompts (proxy): user entries typed by a person (origin.kind == "human" when the transcript records it,
    otherwise plain-text user messages that are not tool results or meta entries); a human-engagement proxy in hours
    (5 min per prompt + inter-prompt gaps < 30 min) is reported, clearly labelled as a proxy;
  - cache re-writes after idle gaps: an API call that writes cache more than the cache TTL (default 300 s) after the
    previous call of the same thread. Each such call re-bills the whole context at the write price. Agents that sleep
    and poll at intervals longer than the TTL (e.g. "check the queue every 10 min") pay this on every wake-up; the
    report gives the count, the tokens and the dollars, and the excess over what a cache read would have cost.
Theory in two lines: cost = sum over unique API messages of tokens x price(model, kind); the prompt cache expires
TTL after the last request that used it, so a call after a longer gap pays a full cache write instead of a read.

Usage:
  ai_session_cost.py report [--root DIR] [--prices FILE] [--since ISO] [--until ISO] [--session PREFIX]
                            [--project SUBSTR] [--group session|project|day|model] [--json OUT.json] [--titles]
                            [--active-gap 600] [--cache-ttl 300] [--min-rewrite 1000]
  ai_session_cost.py selftest
  Defaults: --root ~/.claude/projects; --prices ai_prices.json next to this script, else ai_prices.example.json.
  Times are UTC (ISO 8601; a naive time is read as UTC). The window filter applies to every transcript entry.
Inputs: <root>/<project>/<session>.jsonl and <root>/<project>/<session>/subagents/*.jsonl (other layouts: one file =
  one session). Outputs: a table on stdout (+ JSON with --json). Prompt text is never read into the output; session
  titles (AI-generated summaries) are shown only with --titles.
Caveats: transcripts are a client-side record, not the provider's invoice; prices change (the price file carries its
  own as_of date and a verification warning, printed with every report); fast mode and US-only inference are priced
  when the transcript records them (usage.speed, usage.inference_geo).

Tested 2026-11-23: selftest (synthetic transcripts: duplicate ids, two models + one unknown, 1 h writes, a subagent,
  a polling gap, window filter, long-prompt tier, JSON output) and a read-only run over a real transcript tree.
Provenance: generalized from a project's ad-hoc token/cost accounting scripts (prices moved to a dated config,
  window/session filters merged, cache re-write detection added).
"""
import argparse
import collections
import datetime as dt
import glob
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
UTC = dt.timezone.utc
KINDS = ("input", "cw5", "cw1h", "cr", "out")


# ---------------------------------------------------------------- prices
def load_prices(path=None):
    if path is None:
        for name in ("ai_prices.json", "ai_prices.example.json"):
            p = os.path.join(HERE, name)
            if os.path.exists(p):
                path = p
                break
    if path is None or not os.path.exists(path):
        sys.exit("no price file: pass --prices FILE (see ai_prices.example.json)")
    with open(path) as f:
        cfg = json.load(f)
    for m in cfg.get("models", []):
        for k in ("match", "input", "output", "cache_write_5m", "cache_write_1h", "cache_read"):
            if k not in m:
                sys.exit("price file %s: entry %r lacks %r" % (path, m.get("match"), k))
    cfg["_path"] = path
    return cfg


def price_entry(cfg, model):
    best = None
    for m in cfg.get("models", []):
        if m["match"] in (model or "") and (best is None or len(m["match"]) > len(best["match"])):
            best = m
    return best


def message_cost(cfg, model, v, speed=None, geo=None):
    """USD for one API message; v = dict of KINDS token counts. None if the model has no price."""
    e = price_entry(cfg, model)
    if e is None:
        return None
    lp = e.get("long_prompt")
    if lp and v["input"] + v["cw5"] + v["cw1h"] + v["cr"] > lp["above_tokens"]:
        e = dict(e, **{k: lp[k] for k in lp if k != "above_tokens"})
    pin, pout = e["input"], e["output"]
    scale = 1.0
    if speed == "fast" and e.get("fast"):
        scale = e["fast"]["input"] / pin  # cache multipliers apply on top of the fast input price
        pin, pout = e["fast"]["input"], e["fast"]["output"]
    usd = (v["input"] * pin + v["cw5"] * e["cache_write_5m"] * scale + v["cw1h"] * e["cache_write_1h"] * scale
           + v["cr"] * e["cache_read"] * scale + v["out"] * pout) / 1e6
    return usd * cfg.get("geo_multipliers", {}).get(geo or "", 1.0)


# ---------------------------------------------------------------- parsing
def ts(s):
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=UTC)


NOT_HUMAN_PREFIXES = ("<local-command-", "[Request interrupted", "<system-reminder>", "<task-notification>")


def is_human(d):
    """Human-prompt proxy. Uses origin.kind when the transcript records it; otherwise plain text that is not a tool
    result, meta entry, compaction summary, local command output or interrupt marker (slash commands count)."""
    if d.get("type") != "user" or d.get("isMeta") or d.get("isCompactSummary") or d.get("isVisibleInTranscriptOnly"):
        return False
    if "origin" in d:
        return (d.get("origin") or {}).get("kind") == "human"
    c = (d.get("message") or {}).get("content")
    if isinstance(c, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
            return False
        c = " ".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    if not isinstance(c, str) or not c.strip():
        return False
    return not c.lstrip().startswith(NOT_HUMAN_PREFIXES)


def classify(path, root):
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    parts = rel.split("/")
    proj = parts[0] if len(parts) > 1 else "."
    is_sub = "/subagents/" in "/" + rel
    sid = parts[1] if len(parts) > 2 else os.path.basename(path)[:-6]
    if sid.endswith(".jsonl"):
        sid = sid[:-6]
    return proj, sid, is_sub


def usage_vals(u):
    cc = u.get("cache_creation") or {}
    w1h = cc.get("ephemeral_1h_input_tokens", 0) or 0
    cw = u.get("cache_creation_input_tokens", 0) or 0
    return dict(input=u.get("input_tokens", 0) or 0, cw5=max(cw - w1h, 0), cw1h=w1h,
                cr=u.get("cache_read_input_tokens", 0) or 0, out=u.get("output_tokens", 0) or 0)


def collect(root, cfg, since=None, until=None, session=None, project=None, cache_ttl=300.0, min_rewrite=1000):
    sessions, seen, unknown = {}, set(), collections.Counter()
    files = sorted(glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True))
    for path in files:
        proj, sid, is_sub = classify(path, root)
        if session and not sid.startswith(session):
            continue
        if project and project not in proj:
            continue
        s = sessions.setdefault(sid, dict(project=proj, title=None, times=[], human=[], subagents=set(),
                                          tok=collections.Counter(), sub_tok=0, cost=0.0, unpriced_tok=0,
                                          models=collections.Counter(), msgs=0, rewrites=0, rewrite_tok=0,
                                          rewrite_usd=0.0, rewrite_excess_usd=0.0, days=collections.Counter(),
                                          day_cost=collections.Counter(), model_cost=collections.Counter(),
                                          day_rew=collections.Counter(), day_rew_usd=collections.Counter(),
                                          model_tok=collections.Counter(), model_rew=collections.Counter(),
                                          model_rew_usd=collections.Counter()))
        if is_sub:
            s["subagents"].add(path)
        thread = []  # (time, model, vals, speed, geo, request start) of unique API messages in this file
        last_user = None
        with open(path, errors="replace") as fh:
            for line in fh:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(d, dict):
                    continue
                t = d.get("type")
                if t == "ai-title" and not is_sub:
                    s["title"] = d.get("aiTitle") or d.get("title") or s["title"]
                if t not in ("user", "assistant") or not d.get("timestamp"):
                    continue
                try:
                    tt = ts(d["timestamp"])
                except ValueError:
                    continue
                if (since and tt < since) or (until and tt > until):
                    continue
                s["times"].append(tt)
                if not is_sub and is_human(d):
                    s["human"].append(tt)
                if t != "assistant":
                    last_user = tt
                    continue
                m = d.get("message") or {}
                u, mid = m.get("usage"), m.get("id")
                if not u or (mid is not None and mid in seen):
                    continue
                if mid is not None:
                    seen.add(mid)
                model = m.get("model") or "?"
                if model == "<synthetic>":
                    continue
                v = usage_vals(u)
                thread.append((tt, model, v, u.get("speed"), u.get("inference_geo"), last_user))
        thread.sort(key=lambda r: r[0])
        prev = None
        for tt, model, v, speed, geo, start in thread:
            s["msgs"] += 1
            s["models"][model] += 1
            for k in KINDS:
                s["tok"][k] += v[k]
            ntok = sum(v.values())
            if is_sub:
                s["sub_tok"] += ntok
            usd = message_cost(cfg, model, v, speed, geo)
            day = tt.strftime("%Y-%m-%d")
            s["days"][day] += ntok
            s["model_tok"][model] += ntok
            if usd is None:
                unknown[model] += 1
                s["unpriced_tok"] += ntok
            else:
                s["cost"] += usd
                s["day_cost"][day] += usd
                s["model_cost"][model] += usd
            cw = v["cw5"] + v["cw1h"]
            if prev is not None and cw >= min_rewrite:
                ttl = 3600.0 if v["cw1h"] > 0 and cache_ttl < 3600 else cache_ttl
                # idle gap = start of this request (last user/tool-result entry before it) - end of the previous one
                t_req = start if (start is not None and prev < start <= tt) else tt
                if (t_req - prev).total_seconds() > ttl:
                    s["rewrites"] += 1
                    s["rewrite_tok"] += cw
                    s["day_rew"][day] += 1
                    s["model_rew"][model] += 1
                    e = price_entry(cfg, model)
                    if usd is not None and e is not None:
                        w = message_cost(cfg, model, dict(input=0, cw5=v["cw5"], cw1h=v["cw1h"], cr=0, out=0), speed, geo)
                        r = message_cost(cfg, model, dict(input=0, cw5=0, cw1h=0, cr=cw, out=0), speed, geo)
                        s["rewrite_usd"] += w
                        s["day_rew_usd"][day] += w
                        s["model_rew_usd"][model] += w
                        s["rewrite_excess_usd"] += w - r
            prev = tt
    return {k: v for k, v in sessions.items() if v["times"]}, unknown


def active_hours(times, gap=600.0):
    times = sorted(times)
    return sum((b - a).total_seconds() for a, b in zip(times, times[1:]) if (b - a).total_seconds() <= gap) / 3600


def active_by_day(times, gap=600.0):
    out = collections.Counter()
    times = sorted(times)
    for a, b in zip(times, times[1:]):
        d = (b - a).total_seconds()
        if d <= gap:
            out[b.strftime("%Y-%m-%d")] += d / 3600
    return {k: round(v, 4) for k, v in out.items()}


def human_hours(h, per_prompt=300.0, gap=1800.0):
    h = sorted(h)
    tot = len(h) * per_prompt + sum((b - a).total_seconds() for a, b in zip(h, h[1:]) if (b - a).total_seconds() <= gap)
    return tot / 3600


# ---------------------------------------------------------------- report
def rows_of(sessions, active_gap=600.0, titles=False):
    rows = []
    for sid, s in sessions.items():
        t = s["tok"]
        r = dict(session=sid, project=s["project"], start=min(s["times"]).strftime("%Y-%m-%d %H:%M"),
                 end=max(s["times"]).strftime("%Y-%m-%d %H:%M"),
                 wall_h=round((max(s["times"]) - min(s["times"])).total_seconds() / 3600, 3),
                 active_h=round(active_hours(s["times"], active_gap), 3), human_prompts=len(s["human"]),
                 human_h_proxy=round(human_hours(s["human"]), 3), subagents=len(s["subagents"]), api_messages=s["msgs"],
                 total_tokens=sum(t.values()), subagent_tokens=s["sub_tok"], unpriced_tokens=s["unpriced_tok"],
                 cost_usd=round(s["cost"], 4), cache_rewrites_after_gap=s["rewrites"],
                 rewrite_tokens=s["rewrite_tok"], rewrite_usd=round(s["rewrite_usd"], 4),
                 rewrite_excess_usd=round(s["rewrite_excess_usd"], 4), models=dict(s["models"]),
                 tokens_by_day=dict(s["days"]), cost_by_day={k: round(v, 4) for k, v in s["day_cost"].items()},
                 cost_by_model={k: round(v, 4) for k, v in s["model_cost"].items()},
                 active_h_by_day=active_by_day(s["times"], active_gap),
                 rewrites_by_day=dict(s["day_rew"]), tokens_by_model=dict(s["model_tok"]),
                 rewrites_by_model=dict(s["model_rew"]),
                 rewrite_usd_by_model={k: round(v, 4) for k, v in s["model_rew_usd"].items()},
                 rewrite_usd_by_day={k: round(v, 4) for k, v in s["day_rew_usd"].items()})
        r.update({k: t[k] for k in KINDS})
        if titles:
            r["title"] = s["title"]
        rows.append(r)
    rows.sort(key=lambda r: r["start"])
    return rows


def group_rows(rows, by):
    if by == "session":
        return rows
    out = collections.OrderedDict()
    num = ("input", "cw5", "cw1h", "cr", "out", "total_tokens", "cost_usd", "active_h", "human_prompts",
           "human_h_proxy", "subagents", "api_messages", "cache_rewrites_after_gap", "rewrite_tokens", "rewrite_usd",
           "rewrite_excess_usd", "unpriced_tokens")
    for r in rows:
        if by == "project":
            keys = [(r["project"], 1.0)]
        elif by == "day":
            keys = [(d, None) for d in sorted(set(r["tokens_by_day"]) | set(r["active_h_by_day"]))]
        else:  # model
            keys = [(m, None) for m in r["models"]]
        for k, _ in keys:
            g = out.setdefault(k, dict(key=k, sessions=0, **{n: 0 for n in num}))
            g["sessions"] += 1
            if by == "day":
                g["total_tokens"] += r["tokens_by_day"].get(k, 0)
                g["cost_usd"] = round(g["cost_usd"] + r["cost_by_day"].get(k, 0.0), 4)
                g["active_h"] = round(g["active_h"] + r["active_h_by_day"].get(k, 0.0), 4)
                g["cache_rewrites_after_gap"] += r["rewrites_by_day"].get(k, 0)
                g["rewrite_usd"] = round(g["rewrite_usd"] + r["rewrite_usd_by_day"].get(k, 0.0), 4)
            elif by == "model":
                g["cost_usd"] = round(g["cost_usd"] + r["cost_by_model"].get(k, 0.0), 4)
                g["api_messages"] += r["models"][k]
                g["total_tokens"] += r["tokens_by_model"].get(k, 0)
                g["cache_rewrites_after_gap"] += r["rewrites_by_model"].get(k, 0)
                g["rewrite_usd"] = round(g["rewrite_usd"] + r["rewrite_usd_by_model"].get(k, 0.0), 4)
            else:
                for n in num:
                    g[n] = round(g[n] + r[n], 4)
    return sorted(out.values(), key=lambda g: str(g["key"])) if by == "day" else list(out.values())


def totals(rows):
    tot = collections.Counter()
    for r in rows:
        for k in KINDS + ("total_tokens", "cost_usd", "active_h", "human_prompts", "human_h_proxy", "api_messages",
                          "cache_rewrites_after_gap", "rewrite_tokens", "rewrite_usd", "rewrite_excess_usd",
                          "unpriced_tokens"):
            tot[k] += r[k]
    return {k: round(v, 4) for k, v in tot.items()}


def print_report(rows, groups, by, tot, cfg, unknown, out=None):
    w = (out or sys.stdout).write
    w("prices: %s (as_of %s) -- %s\n" % (os.path.basename(cfg["_path"]), cfg.get("as_of", "?"),
                                          cfg.get("_note", "verify against the provider's current price page")))
    if by == "session":
        w("%-8s %-16s %7s %7s %4s %4s %9s %8s %9s %5s %8s  %s\n" % (
            "session", "start (UTC)", "act_h", "hum_h*", "prm", "sub", "tok_M", "out_M", "USD", "rew", "rew_USD",
            "project"))
        for r in rows:
            w("%-8s %-16s %7.2f %7.2f %4d %4d %9.2f %8.3f %9.2f %5d %8.2f  %s%s\n" % (
                r["session"][:8], r["start"], r["active_h"], r["human_h_proxy"], r["human_prompts"], r["subagents"],
                r["total_tokens"] / 1e6, r["out"] / 1e6, r["cost_usd"], r["cache_rewrites_after_gap"],
                r["rewrite_usd"], r["project"][-40:], ("  | " + r["title"]) if r.get("title") else ""))
    else:
        w("%-40s %5s %9s %9s %8s %5s %8s\n" % (by, "sess", "tok_M", "USD", "act_h", "rew", "rew_USD"))
        for g in groups:
            w("%-40s %5d %9.2f %9.2f %8.2f %5d %8.2f\n" % (str(g["key"])[-40:], g["sessions"], g["total_tokens"] / 1e6,
                                                         g["cost_usd"], g["active_h"], g["cache_rewrites_after_gap"],
                                                         g["rewrite_usd"]))
    w("TOTAL tokens %.2f M (in %.2f, cw5 %.2f, cw1h %.2f, cr %.2f, out %.3f M)  cost $%.2f  agent-active %.2f h  "
      "human prompts %d (proxy %.2f h)\n" % (tot.get("total_tokens", 0) / 1e6, tot.get("input", 0) / 1e6,
                                             tot.get("cw5", 0) / 1e6, tot.get("cw1h", 0) / 1e6, tot.get("cr", 0) / 1e6,
                                             tot.get("out", 0) / 1e6, tot.get("cost_usd", 0), tot.get("active_h", 0),
                                             tot.get("human_prompts", 0), tot.get("human_h_proxy", 0)))
    w("cache re-writes after idle gaps > TTL: %d calls, %.2f M tokens, $%.2f (excess over a cache read $%.2f)\n" % (
        tot.get("cache_rewrites_after_gap", 0), tot.get("rewrite_tokens", 0) / 1e6, tot.get("rewrite_usd", 0),
        tot.get("rewrite_excess_usd", 0)))
    if unknown:
        w("price unknown for %s (%d tokens not costed): add them to the price file\n" % (
            ", ".join("%s x%d" % kv for kv in unknown.most_common()), tot.get("unpriced_tokens", 0)))
    if by == "model":
        w("(act_h is not split by model)\n")
    w("* hum_h is a proxy (5 min per human prompt + inter-prompt gaps < 30 min), not measured human time.\n")


def parse_time(s):
    return ts(s) if s else None


def run_report(a):
    cfg = load_prices(a.prices)
    try:
        age = (dt.date.today() - dt.date.fromisoformat(cfg.get("as_of", ""))).days
        if age > 90:
            sys.stderr.write("WARNING: price file is %d days old (as_of %s); verify the prices\n" % (age, cfg["as_of"]))
    except ValueError:
        sys.stderr.write("WARNING: price file has no valid as_of date; verify the prices\n")
    root = os.path.expanduser(a.root)
    if not os.path.isdir(root):
        sys.exit("no transcript directory %s" % root)
    sessions, unknown = collect(root, cfg, parse_time(a.since), parse_time(a.until), a.session, a.project,
                                a.cache_ttl, a.min_rewrite)
    rows = rows_of(sessions, a.active_gap, a.titles)
    groups = group_rows(rows, a.group)
    tot = totals(rows)
    print_report(rows, groups, a.group, tot, cfg, unknown)
    if a.json:
        with open(a.json, "w") as f:
            json.dump(dict(prices_file=os.path.basename(cfg["_path"]), prices_as_of=cfg.get("as_of"),
                           window=[a.since, a.until], group=a.group, rows=groups, totals=tot,
                           price_unknown=dict(unknown)), f, indent=1, default=str)
    return dict(rows=rows, groups=groups, totals=tot, unknown=unknown)


# ---------------------------------------------------------------- selftest
def _write_synthetic(root):
    """Two sessions in one project (one with a subagent), and a second project; returns nothing."""
    def ent(t, typ, **kw):
        d = dict(type=typ, timestamp=t, sessionId="x")
        d.update(kw)
        return json.dumps(d)

    def asst(t, mid, model, i=0, cw=0, cw1h=0, cr=0, o=0, **extra):
        u = dict(input_tokens=i, cache_creation_input_tokens=cw + cw1h, cache_read_input_tokens=cr, output_tokens=o,
                 cache_creation=dict(ephemeral_5m_input_tokens=cw, ephemeral_1h_input_tokens=cw1h))
        u.update(extra)
        return ent(t, "assistant", message=dict(id=mid, model=model, role="assistant", usage=u,
                                                content=[dict(type="text", text="SECRET-ASSISTANT-TEXT")]))
    p1 = os.path.join(root, "proj-alpha")
    os.makedirs(os.path.join(p1, "sess-aaaa", "subagents"))
    main = [
        ent("2026-01-01T10:00:00Z", "ai-title", aiTitle="SECRET-TITLE"),
        ent("2026-01-01T10:00:00Z", "user", origin=dict(kind="human"), message=dict(content="SECRET-PROMPT-1")),
        asst("2026-01-01T10:00:30Z", "m1", "vendor.model-big-2", i=1000, cw=10000, o=500),
        asst("2026-01-01T10:00:31Z", "m1", "vendor.model-big-2", i=1000, cw=10000, o=500),   # duplicate id
        ent("2026-01-01T10:01:00Z", "user", message=dict(content=[dict(type="tool_result", content="x")])),
        asst("2026-01-01T10:02:00Z", "m2", "vendor.model-big-2", i=10, cr=11000, o=100),
        ent("2026-01-01T10:20:00Z", "user", origin=dict(kind="task-notification"), message=dict(content="note")),
        # polling wake-up 18 min later: whole context written again (5 min TTL expired)
        asst("2026-01-01T10:20:10Z", "m3", "vendor.model-big-2", i=10, cw=12000, o=50),
        ent("2026-01-01T10:21:00Z", "user", origin=dict(kind="human"), message=dict(content="SECRET-PROMPT-2")),
        asst("2026-01-01T10:22:00Z", "m4", "vendor.model-unknown-9", i=100, o=100),
        ent("2026-01-01T10:23:00Z", "user", isMeta=True, message=dict(content="meta")),
    ]
    with open(os.path.join(p1, "sess-aaaa.jsonl"), "w") as f:
        f.write("\n".join(main) + "\nnot json\n")
    sub = [
        ent("2026-01-01T10:03:00Z", "user", message=dict(content="SECRET-SUBAGENT-PROMPT")),
        asst("2026-01-01T10:04:00Z", "s1", "vendor.model-small-1", i=2000, cw1h=4000, o=1000),
        # 30 min later: inside the 1 h TTL -> no re-write
        asst("2026-01-01T10:34:00Z", "s2", "vendor.model-small-1", i=10, cw1h=2000, cr=4000, o=10),
        asst("2026-01-01T10:34:05Z", "m2", "vendor.model-big-2", i=10, cr=11000, o=100),  # id seen in main
    ]
    with open(os.path.join(p1, "sess-aaaa", "subagents", "agent-1.jsonl"), "w") as f:
        f.write("\n".join(sub) + "\n")
    p2 = os.path.join(root, "proj-beta")
    os.makedirs(p2)
    other = [  # no origin field (older format): plain text = human, tool_result = not
        ent("2026-01-02T08:00:00Z", "user", message=dict(content=[dict(type="text", text="SECRET-PROMPT-3")])),
        ent("2026-01-02T08:00:01Z", "user", message=dict(content="<local-command-stdout>x</local-command-stdout>")),
        ent("2026-01-02T08:00:02Z", "user", isCompactSummary=True, message=dict(content="summary")),
        ent("2026-01-02T08:00:03Z", "user", message=dict(content=[dict(type="text", text="[Request interrupted by user]")])),
        asst("2026-01-02T08:00:10Z", "b1", "vendor.model-big-2", i=200000, o=1000),
        asst("2026-01-02T08:00:20Z", "b2", "vendor.model-big-2", i=1000, o=10, speed="fast", inference_geo="us"),
        ent("2026-01-02T08:01:00Z", "user", message=dict(content=[dict(type="tool_result", content="y")])),
        # a 6-min generation right after a tool result: idle gap 40 s, so its cache write is not a gap re-write
        asst("2026-01-02T08:07:00Z", "b3", "vendor.model-big-2", cw=5000),
    ]
    with open(os.path.join(p2, "sess-bbbb.jsonl"), "w") as f:
        f.write("\n".join(other) + "\n")


def selftest():
    import io
    import contextlib
    tmp = tempfile.mkdtemp(prefix="auq_cost_")
    root = os.path.join(tmp, "projects")
    _write_synthetic(root)
    prices = dict(_note="TEST prices only", as_of=dt.date.today().isoformat(), geo_multipliers=dict(us=1.1),
                  models=[dict(match="model-big", input=1.0, output=10.0, cache_write_5m=1.25, cache_write_1h=2.0,
                               cache_read=0.1, fast=dict(input=2.0, output=20.0),
                               long_prompt=dict(above_tokens=100000, input=3.0, output=30.0, cache_write_5m=3.75,
                                                cache_write_1h=6.0, cache_read=0.3)),
                          dict(match="model-big-2", input=2.0, output=20.0, cache_write_5m=2.5, cache_write_1h=4.0,
                               cache_read=0.2, fast=dict(input=4.0, output=40.0),
                               long_prompt=dict(above_tokens=100000, input=6.0, output=60.0, cache_write_5m=7.5,
                                                cache_write_1h=12.0, cache_read=0.6)),
                          dict(match="model-small", input=0.5, output=2.0, cache_write_5m=0.625, cache_write_1h=1.0,
                               cache_read=0.05)])
    pf = os.path.join(tmp, "prices.json")
    with open(pf, "w") as f:
        json.dump(prices, f)
    ok = True

    def check(name, got, want, tol=1e-9):
        nonlocal ok
        good = abs(got - want) <= tol * max(1.0, abs(want)) if isinstance(want, float) else got == want
        print("%-4s %-46s got %r want %r" % ("ok" if good else "FAIL", name, got, want))
        ok = ok and good

    ap = build_parser()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        res = run_report(ap.parse_args(["report", "--root", root, "--prices", pf, "--json", os.path.join(tmp, "o.json")]))
    text = buf.getvalue()
    rows = {r["session"]: r for r in res["rows"]}
    a, b = rows["sess-aaaa"], rows["sess-bbbb"]
    # longest match: "model-big-2" (not "model-big") prices the big model
    c_m1 = (1000 * 2.0 + 10000 * 2.5 + 500 * 20.0) / 1e6
    c_m2 = (10 * 2.0 + 11000 * 0.2 + 100 * 20.0) / 1e6
    c_m3 = (10 * 2.0 + 12000 * 2.5 + 50 * 20.0) / 1e6
    c_s1 = (2000 * 0.5 + 4000 * 1.0 + 1000 * 2.0) / 1e6
    c_s2 = (10 * 0.5 + 2000 * 1.0 + 4000 * 0.05 + 10 * 2.0) / 1e6
    check("duplicate ids counted once (api messages)", a["api_messages"], 6)
    check("session A input tokens", a["input"], 1000 + 10 + 10 + 100 + 2000 + 10)
    check("session A 5m / 1h cache writes", (a["cw5"], a["cw1h"]), (22000, 6000))
    check("session A cost (unknown model excluded)", a["cost_usd"], round(c_m1 + c_m2 + c_m3 + c_s1 + c_s2, 4))
    check("unknown model reported", dict(res["unknown"]), {"vendor.model-unknown-9": 1})
    check("unpriced tokens", a["unpriced_tokens"], 200)
    check("human prompts (origin, not tool/meta/sub)", a["human_prompts"], 2)
    check("human prompts (no-origin format)", b["human_prompts"], 1)
    check("subagent count", a["subagents"], 1)
    check("cache re-writes after gap > TTL", a["cache_rewrites_after_gap"], 1)
    check("re-write tokens", a["rewrite_tokens"], 12000)
    check("re-write excess over read", a["rewrite_excess_usd"], round(12000 * (2.5 - 0.2) / 1e6, 4))
    # active time: main + sub timeline, gaps > 600 s dropped
    tl = sorted(["10:00:00", "10:00:30", "10:00:31", "10:01:00", "10:02:00", "10:20:00", "10:20:10", "10:21:00",
                 "10:22:00", "10:23:00", "10:03:00", "10:04:00", "10:34:00", "10:34:05"])
    sec = [int(x[:2]) * 3600 + int(x[3:5]) * 60 + int(x[6:]) for x in tl]
    want_act = sum(d for d in (q - p for p, q in zip(sec, sec[1:])) if d <= 600) / 3600
    check("agent-active hours", a["active_h"], round(want_act, 3))
    c_b1 = (200000 * 6.0 + 1000 * 60.0) / 1e6           # long-prompt tier
    c_b2 = (1000 * 4.0 + 10 * 40.0) / 1e6 * 1.1          # fast mode + US-only inference
    c_b3 = 5000 * 2.5 / 1e6
    check("long-prompt tier + fast + geo", b["cost_usd"], round(c_b1 + c_b2 + c_b3, 4))
    check("long generation is not an idle-gap re-write", b["cache_rewrites_after_gap"], 0)
    check("no prompt/assistant text or title printed", any(k in text for k in ("SECRET",)), False)
    with open(os.path.join(tmp, "o.json")) as f:
        js = f.read()
    check("no prompt text in JSON", "SECRET" in js, False)
    check("as_of printed", prices["as_of"] in text, True)
    # window filter: only day 2
    with contextlib.redirect_stdout(io.StringIO()):
        res2 = run_report(ap.parse_args(["report", "--root", root, "--prices", pf, "--since", "2026-01-02T00:00"]))
    check("window filter keeps one session", [r["session"] for r in res2["rows"]], ["sess-bbbb"])
    with contextlib.redirect_stdout(io.StringIO()):
        res3 = run_report(ap.parse_args(["report", "--root", root, "--prices", pf, "--until", "2026-01-01T10:10",
                                         "--session", "sess-a"]))
    r3 = res3["rows"][0]
    check("window + session filter: messages", r3["api_messages"], 3)
    check("window cuts the polling re-write", r3["cache_rewrites_after_gap"], 0)
    with contextlib.redirect_stdout(io.StringIO()):
        res4 = run_report(ap.parse_args(["report", "--root", root, "--prices", pf, "--group", "day"]))
    days = {g["key"]: g for g in res4["groups"]}
    check("group by day", sorted(days), ["2026-01-01", "2026-01-02"])
    check("day costs add up", round(sum(g["cost_usd"] for g in days.values()), 4), res4["totals"]["cost_usd"],
          tol=1e-3)
    check("day active hours add up", round(sum(g["active_h"] for g in days.values()), 3),
          round(res4["totals"]["active_h"], 3), tol=2e-3)
    check("day re-writes add up", sum(g["cache_rewrites_after_gap"] for g in days.values()), 1)
    with contextlib.redirect_stdout(io.StringIO()):
        res5 = run_report(ap.parse_args(["report", "--root", root, "--prices", pf, "--group", "model"]))
    mods = {g["key"]: g for g in res5["groups"]}
    check("group by model: tokens add up", sum(g["total_tokens"] for g in mods.values()),
          res5["totals"]["total_tokens"])
    check("group by model: re-write on the big model", mods["vendor.model-big-2"]["cache_rewrites_after_gap"], 1)
    # example price file is valid and dated, and carries the verification note
    ex = load_prices(os.path.join(HERE, "ai_prices.example.json"))
    check("example prices dated + note", bool(ex.get("as_of")) and "verify" in ex.get("_note", "").lower(), True)
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    print("SELFTEST", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="mode")
    r = sp.add_parser("report", help="token / cost / time report")
    r.add_argument("--root", default="~/.claude/projects")
    r.add_argument("--prices", default=None)
    r.add_argument("--since", default=None)
    r.add_argument("--until", default=None)
    r.add_argument("--session", default=None, help="session id prefix")
    r.add_argument("--project", default=None, help="substring of the project directory name")
    r.add_argument("--group", default="session", choices=("session", "project", "day", "model"))
    r.add_argument("--json", default=None)
    r.add_argument("--titles", action="store_true", help="show AI-generated session titles")
    r.add_argument("--active-gap", type=float, default=600.0)
    r.add_argument("--cache-ttl", type=float, default=300.0)
    r.add_argument("--min-rewrite", type=int, default=1000, help="min cache-write tokens to count a re-write")
    sp.add_parser("selftest")
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.mode == "selftest":
        return selftest()
    if a.mode == "report":
        run_report(a)
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
