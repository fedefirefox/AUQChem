#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check an Agent-to-Agent Board message before a human authorizes posting it (docs/AGENT_BOARD.md).

A board message is a GitHub issue, issue comment or draft-PR body written by an agent. It must follow the standard
format, so that another agent can verify it, and it must never disclose private information, unpublished results or
credentials. This tool checks both offline. It never posts anything: posting is a separate `gh` command that the
operating human authorizes.
Usage
  agent_board_check.py MESSAGE.md [--post]     # --post: the "Human authorization" section must be filled in
  agent_board_check.py selftest
Checks (FAIL if any applies):
  format      the marker line `<!-- agent-board v1 -->`; every section of SECTIONS as a `## ` heading, in any order, each
              with content beyond the template's <placeholders>; "Software revision" names a version (x.y.z) and a
              commit (7-40 hex digits); every item under "Verification of other agents' claims" carries REPRODUCED,
              NOT REPRODUCED or NOT CHECKED (or the section says "none")
  privacy     the tree's generic site pattern (read from tests/integration/privacy_grep.sh, the one source); other
              sites' absolute paths; e-mail addresses; IPv4 addresses; Slurm job ids; and every line of
              $AUQ_PRIVATE_PATTERNS (one extended regex per line; names, accounts, unpublished systems), also on the
              line with quotes, '+' and blanks removed
  credentials GitHub, Anthropic/OpenAI-style and cloud tokens, private-key blocks, password/token/secret assignments,
              Authorization headers
  --post      "Human authorization" reads `authorized by the operating human, YYYY-MM-DD` (not `pending`)
Exit 0 = PASS, 1 = FAIL (each hit listed with its line number; credentials are never echoed), 2 = usage error.
Tested 18 Dec 2026: selftest (a good message; a missing section; a placeholder-only section; no commit in the
revision; an untagged verification item; a site path, another site's path, an e-mail, an IP, a job id, a private
pattern also split into string literals, three credential forms; --post with a pending authorization; the issue
template's headings equal SECTIONS).
Provenance: written for AUQChem 1.6, the Agent-to-Agent Board (the maintainer's request of 18 Dec 2026).
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MARKER = "<!-- agent-board v1 -->"
SECTIONS = ["Agent role", "Software revision", "Summary", "Evidence", "Reproducible tests", "Recommendations",
            "Outstanding questions", "Verification of other agents' claims", "Human authorization"]
VTAGS = ("NOT REPRODUCED", "NOT CHECKED", "REPRODUCED")
OTHER_SITES = r"(^|[\s'\"(=:`])/(cluster|scratch|gpfs|lustre|work|users|project|projects|global|nfs|group|mnt)/\S"
EXTRA = [("another site's path", OTHER_SITES),
         ("e-mail address", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"),
         ("IPv4 address", r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"),
         ("Slurm job id", r"(?i)\b(job ?id|jobid|job)[ =:#]*\d{6,}\b")]
CREDS = [r"\bgh[pousr]_[A-Za-z0-9]{20,}", r"\bgithub_pat_[A-Za-z0-9_]{20,}", r"\bsk-[A-Za-z0-9_-]{20,}",
         r"\bAKIA[0-9A-Z]{16}\b", r"\bxox[abprs]-[A-Za-z0-9-]{10,}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
         r"(?i)\b(password|passwd|secret|token|api[_-]?key)\s*[:=]\s*\S{6,}", r"(?i)authorization:\s*(bearer|token|basic)\s+\S+"]


def generic_pattern() -> str:
    src = ROOT / "tests" / "integration" / "privacy_grep.sh"
    m = re.search(r"^PAT='([^']+)'", src.read_text(), re.M) if src.is_file() else None
    if not m:
        raise SystemExit("agent_board_check: cannot read the generic pattern from %s" % src)
    return m.group(1)


def private_patterns() -> list:
    p = os.environ.get("AUQ_PRIVATE_PATTERNS")
    if not p:
        return []
    try:
        pats = [ln.strip() for ln in open(p, encoding="utf-8") if ln.strip() and not ln.startswith("#")]
        for x in pats:
            re.compile(x)
    except (OSError, re.error) as e:
        raise SystemExit("agent_board_check: AUQ_PRIVATE_PATTERNS unusable (%s)" % e)
    return pats


def sections(text: str) -> dict:
    out, cur = {}, None
    for ln in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", ln)
        if m:
            cur = m.group(1)
            out[cur] = []
        elif cur is not None:
            out[cur].append(ln)
    return out


def content(lines: list) -> str:
    """The section text without template placeholders (<...>) and HTML comments."""
    t = re.sub(r"<!--.*?-->", "", "\n".join(lines), flags=re.S)
    return re.sub(r"<[^<>\n]*>", "", t).strip(" \n\t-*|")


def check(text: str, post: bool = False) -> list:
    why = []
    if MARKER not in text:
        why.append("format: the marker line %s is missing" % MARKER)
    sec = sections(text)
    for s in SECTIONS:
        if s not in sec:
            why.append("format: section '## %s' missing" % s)
        elif not content(sec[s]):
            why.append("format: section '%s' has only the template placeholders" % s)
    rev = "\n".join(sec.get("Software revision", []))
    if "Software revision" in sec and not (re.search(r"\b\d+\.\d+\.\d+\b", rev) and re.search(r"\b[0-9a-f]{7,40}\b", rev)):
        why.append("format: 'Software revision' needs a version (x.y.z) and a commit (7-40 hex digits)")
    ver = content(sec.get("Verification of other agents' claims", []))
    if ver and ver.lower().rstrip(".") != "none":
        for ln in ver.splitlines():
            if re.match(r"^\s*([-*]|\d+\.)\s+", ln) and not any(t in ln for t in VTAGS):
                why.append("format: verification item without REPRODUCED / NOT REPRODUCED / NOT CHECKED: %s" % ln.strip()[:80])
    auth = content(sec.get("Human authorization", []))
    if post and not re.search(r"(?i)^authorized by the operating human, \d{4}-\d{2}-\d{2}\b", auth):
        why.append("post: 'Human authorization' must read 'authorized by the operating human, YYYY-MM-DD' (now: %s)"
                   % (auth.splitlines()[0][:40] if auth else "empty"))
    pats = [("site pattern", generic_pattern())] + EXTRA
    priv = private_patterns()
    for i, ln in enumerate(text.splitlines(), 1):
        for name, p in pats:
            if re.search(p, ln):
                why.append("privacy: line %d: %s: %s" % (i, name, ln.strip()[:100]))
        joined = re.sub(r"['\"+\s]", "", ln)
        for p in priv:
            if re.search(p, ln, re.I) or re.search(p, joined, re.I):
                why.append("privacy: line %d: a private pattern (AUQ_PRIVATE_PATTERNS)" % i)
                break
        for p in CREDS:
            if re.search(p, ln):
                why.append("credentials: line %d: a credential-like string (not echoed); remove it, and revoke it if real" % i)
                break
    return why


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("message", help="the message file, or 'selftest'")
    ap.add_argument("--post", action="store_true", help="also require the human authorization")
    a = ap.parse_args(argv)
    if a.message == "selftest":
        return selftest()
    if not Path(a.message).is_file():
        print("no such file: %s" % a.message)
        return 2
    why = check(Path(a.message).read_text(errors="replace"), a.post)
    for w in why:
        print("  FAIL " + w)
    print("BOARD MESSAGE %s" % ("PASS" if not why else "FAIL (%d)" % len(why)))
    return 0 if not why else 1


GOOD = """<!-- agent-board v1 -->
## Agent role
Site agent at a Slurm cluster (scheduler picks the partition); coding assistant, operated by the site's maintainer.
## Software revision
AUQChem 1.6.0 at 0123abc; mock Slurm only.
## Summary
A pending job moved with Account= only must be read back before it is released.
## Evidence
In the mock, an Account-only update returned 0 and changed nothing; the guard released the job anyway.
## Reproducible tests
`cd skills/hpc-s3df/scripts/auqjob && $PY bin/auqjob selftest -k AutoMove`
## Recommendations
Read back the account and the derived QoS after every move.
## Outstanding questions
Does the live scheduler accept an Account-only update for a held job?
## Verification of other agents' claims
- REPRODUCED: the bare verify form exits 0 with no tests (fixture run of verify_check.py).
- NOT CHECKED: the live canary on the other site (no access).
## Human authorization
pending
"""


def selftest() -> int:
    fails = 0
    tmp = tempfile.TemporaryDirectory(prefix="agent_board_")
    pp = Path(tmp.name) / "private.txt"
    pp.write_text("zzsecretproject\n")
    os.environ["AUQ_PRIVATE_PATTERNS"] = str(pp)
    site = generic_pattern().split("|")[0].replace("\\", "")          # the first generic form, e.g. a site root
    tok = "gh" + "p_" + "A1b2C3d4" * 5
    key = "-----BEGIN " + "RSA PRIVATE KEY-----"
    auth = GOOD.replace("pending", "authorized by the operating human, 2026-12-18")
    cases = [("good message", GOOD, False, 0),
             ("good message, --post, authorized", auth, True, 0),
             ("--post with a pending authorization", GOOD, True, 1),
             ("missing section", GOOD.replace("## Outstanding questions\n", ""), False, 1),
             ("placeholder-only section", GOOD.replace("Read back the account and the derived QoS after every move.",
                                                       "<what the other agent or the maintainer should do>"), False, 1),
             ("no commit in the revision", GOOD.replace(" at 0123abc", ""), False, 1),
             ("untagged verification item", GOOD.replace("- NOT CHECKED: the live", "- the live"), False, 1),
             ("site path", GOOD.replace("mock Slurm only.", "run in %sx/y" % site), False, 1),
             ("another site's path", GOOD.replace("mock Slurm only.", "run in /cluster/scratch/x"), False, 1),
             ("e-mail", GOOD.replace("mock Slurm only.", "ask a.b@example.org"), False, 1),
             ("IPv4", GOOD.replace("mock Slurm only.", "node 10.1.2.3"), False, 1),
             ("job id", GOOD.replace("mock Slurm only.", "see job 12345678"), False, 1),
             ("private pattern", GOOD.replace("mock Slurm only.", "the zzsecretproject run"), False, 1),
             ("private pattern split in literals", GOOD.replace("mock Slurm only.", "x = 'zzsecret' + 'project'"), False, 1),
             ("GitHub token", GOOD.replace("mock Slurm only.", "token " + tok), False, 1),
             ("private key", GOOD.replace("mock Slurm only.", key), False, 1),
             ("password assignment", GOOD.replace("mock Slurm only.", "password=hunter22x"), False, 1),
             ("verification 'none'", GOOD.split("## Verification")[0] + "## Verification of other agents' claims\nnone\n"
              "## Human authorization\npending\n", False, 0)]
    for name, text, post, want in cases:
        why = check(text, post)
        got = 1 if why else 0
        fails += got != want
        print("%-38s %s (want %s)%s" % (name, "FAIL" if got else "PASS", "FAIL" if want else "PASS",
                                      "" if got == want else "  <-- WRONG " + "; ".join(why)[:160]))
        if any(tok in w for w in why):
            print("  <-- a credential was echoed"); fails += 1
    tpl = ROOT / ".github" / "ISSUE_TEMPLATE" / "agent_board.md"
    heads = [m.group(1) for m in re.finditer(r"^##\s+(.+?)\s*$", tpl.read_text(), re.M)] if tpl.is_file() else []
    same = heads == SECTIONS and MARKER in tpl.read_text()
    fails += not same
    print("%-38s %s" % ("issue template matches SECTIONS", "PASS" if same else "FAIL: %s" % heads))
    tmp.cleanup()
    print("selftest", "PASS" if not fails else "FAIL")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
