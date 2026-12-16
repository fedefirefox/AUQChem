#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Consistency checks of the AUQChem documentation tree (stdlib only, < 1 s).

  1 every relative Markdown link [text](target) in skills/, patches/, docs/, examples/ (**/*.md) and the top-level
    *.md files resolves to an existing file or directory (anchors and http(s)/mailto links are not checked);
  2 every script named in a SKILL.md (`name.py`, `name.sh`, `name.slurm`, `scripts/...`) exists in the tree, unless
    the same line says it is not shipped ("pattern, not shipped" / "not shipped") or it is a third-party program
    (THIRD_PARTY below);
  3 every SKILL.md has a frontmatter with name + description and stays compact (<= MAX_LINES lines);
  4 every SKILL.md of a skill with a scripts/ folder links its references/scripts_*.md;
  5 every file under skills/, patches/, lib/, tests/ and examples/ that starts with "#!" is executable (the docs run them
    directly; 1.0-1.1.0 shipped bin/auqjob and 40 other scripts as 100644).

  python3 check_docs.py [--root DIR] [--max-lines N]       exit 0 clean, 1 problems (listed)
  python3 check_docs.py selftest

Tested 23 Nov 2026: selftest (a broken link, an unshipped script, a long SKILL.md are caught) and the 1.0 tree.
Tested 4 Dec 2026: selftest also catches a non-executable #! script; the 1.1.0 tree gives 41 such problems, 1.1.1 none.
Provenance: written for the AUQChem 1.0 integration pass.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path

MAX_LINES = 165
# programs and scripts of other packages that SKILL.md files name (not AUQChem scripts)
THIRD_PARTY = {
    "pymolcas", "diagnostics.py", "wigner.py", "setup_traj.py", "setup_init.py", "excite.py", "SHARC_MOLCAS.py",
    "SHARC_MOLCAS_remedies.py", "make_fitscript.py", "populations.py", "data_collector.py", "sharc.x",
    "molcas.rte", "Makefile", "setup.py", "conftest.py", "trajana_nma.py", "crossing.py", "orca_util.py",
    "molden2molcas.py", "geomeTRIC.py", "run.sh", "QM.in", "runQM.sh", "pyscf.py", "launch.sh", "status.sh",
    "commandNOW.sh", "site.sh", "_common.sh", "build.sh", "renormalizer.py", "quantics.py",
}
LINK = re.compile(r"(?<!\!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
SCRIPT = re.compile(r"(?<![\w$<>{}-])((?:[\w.-]+/)*[\w-]+\.(?:py|sh|slurm))\b")
NOT_SHIPPED = re.compile(r"not shipped|pattern only|project-side|project tool|upstream", re.I)


IGNORED_DIRS = {".ipynb_checkpoints", "__pycache__"}   # editor/cache copies, git-ignored: never part of the tree


def kept(p: Path) -> bool:
    return not IGNORED_DIRS.intersection(p.parts)


def md_files(root: Path):
    for sub in ("skills", "patches", "docs", "lib", "reported-bugs", "examples"):
        yield from (p for p in sorted((root / sub).rglob("*.md")) if kept(p)) if (root / sub).exists() else []
    yield from sorted(root.glob("*.md"))


def strip_code_blocks(text: str) -> list[tuple[int, str]]:
    out, fence = [], False
    for n, ln in enumerate(text.splitlines(), 1):
        if ln.lstrip().startswith("```"):
            fence = not fence
            continue
        out.append((n, "" if fence else ln))
    return out


def check_links(root: Path) -> list[str]:
    bad = []
    for f in md_files(root):
        if "/audits/" in str(f) or "/release_notes/" in str(f):   # snapshots that quote other files on purpose
            continue
        for n, ln in strip_code_blocks(f.read_text(errors="replace")):
            for m in LINK.finditer(re.sub(r"`[^`]*`", "", ln)):        # links inside `code` are not links
                t = m.group(1)
                if re.match(r"^[a-z]+:", t) or t.startswith("#") or t.startswith("<"):
                    continue
                if "/" not in t and "." not in t:                      # math such as FT[f](k)
                    continue
                path = t.split("#", 1)[0]
                if not path:
                    continue
                if not (f.parent / path).exists():
                    bad.append(f"{f.relative_to(root)}:{n}: broken link -> {t}")
    return bad


def all_names(root: Path) -> tuple[set, set]:
    names, rels = set(), set()
    for d in ("skills", "patches", "lib", "tests"):
        for p in (root / d).rglob("*") if (root / d).exists() else []:
            if p.is_file() and kept(p):
                names.add(p.name)
                rels.add(str(p.relative_to(root)))
    return names, rels


def check_scripts(root: Path) -> list[str]:
    names, rels = all_names(root)
    bad = []
    for sk in sorted((root / "skills").glob("*/SKILL.md")):
        skill = sk.parent
        for n, ln in strip_code_blocks(sk.read_text(errors="replace")):
            if NOT_SHIPPED.search(ln):
                continue
            for m in SCRIPT.finditer(ln):
                tok = m.group(1)
                base = os.path.basename(tok)
                if base in THIRD_PARTY or tok.startswith(("http", "www.")):
                    continue
                if "/" in tok:
                    cands = [skill / tok, root / tok, root / "skills" / tok]
                    if any(c.exists() for c in cands) or any(r.endswith("/" + tok) for r in rels):
                        continue
                elif base in names:
                    continue
                bad.append(f"{sk.relative_to(root)}:{n}: script not in the tree (mark it 'pattern, not shipped'?) -> {tok}")
    return bad


def check_skill_files(root: Path, max_lines: int) -> list[str]:
    bad = []
    for sk in sorted((root / "skills").glob("*/SKILL.md")):
        text = sk.read_text(errors="replace")
        lines = text.splitlines()
        rel = sk.relative_to(root)
        if not (lines and lines[0].strip() == "---" and "---" in [x.strip() for x in lines[1:40]]):
            bad.append(f"{rel}: no YAML frontmatter")
        else:
            fm = "\n".join(lines[1:[x.strip() for x in lines[1:40]].index("---") + 1])
            for key in ("name:", "description:"):
                if key not in fm:
                    bad.append(f"{rel}: frontmatter lacks {key}")
        if len(lines) > max_lines:
            bad.append(f"{rel}: {len(lines)} lines > {max_lines} (move detail to references/)")
        refs = sorted((sk.parent / "references").glob("scripts_*.md"))
        if (sk.parent / "scripts").is_dir() and refs:
            for r in refs:
                if f"references/{r.name}" not in text:
                    bad.append(f"{rel}: does not link references/{r.name}")
    return bad


def check_exec_bits(root: Path) -> list[str]:
    bad = []
    for d in ("skills", "patches", "lib", "tests", "examples"):
        for p in sorted((root / d).rglob("*")) if (root / d).exists() else []:
            if p.is_file() and not p.is_symlink() and kept(p) and not p.stat().st_mode & 0o100:
                with open(p, "rb") as fh:
                    if fh.read(2) == b"#!":
                        bad.append(f"{p.relative_to(root)}: starts with #! but is not executable (chmod +x, commit the mode)")
    return bad


def run(root: Path, max_lines: int) -> int:
    problems = check_links(root) + check_scripts(root) + check_skill_files(root, max_lines) + check_exec_bits(root)
    for p in problems:
        print(p)
    sizes = {sk.parent.name: len(sk.read_text().splitlines()) for sk in sorted((root / "skills").glob("*/SKILL.md"))}
    print("SKILL.md lines:", ", ".join(f"{k} {v}" for k, v in sizes.items()))
    print(f"check_docs: {'PASS' if not problems else 'FAIL'} ({len(problems)} problem(s))")
    return 0 if not problems else 1


def selftest() -> int:
    with tempfile.TemporaryDirectory() as td:
        r = Path(td)
        (r / "skills/a/scripts").mkdir(parents=True)
        (r / "skills/a/references").mkdir()
        (r / "skills/a/scripts/good.py").write_text("")
        (r / "skills/a/references/scripts_a.md").write_text("[back](../SKILL.md)\n")
        body = ["---", "name: a", "description: test", "---", "[ok](references/scripts_a.md) [bad](references/nope.md)",
                "`good.py` and `missing_tool.py`", "`old_tool.py` (pattern, not shipped)"] + ["x"] * 170
        (r / "skills/a/SKILL.md").write_text("\n".join(body) + "\n")
        (r / "skills/a/scripts/run_ok.sh").write_text("#!/bin/bash\n")
        (r / "skills/a/scripts/run_ok.sh").chmod(0o755)
        (r / "skills/a/scripts/run_noexec.sh").write_text("#!/bin/bash\n")
        (r / "skills/a/scripts/run_noexec.sh").chmod(0o644)
        out = check_links(r) + check_scripts(r) + check_skill_files(r, MAX_LINES) + check_exec_bits(r)
        ok = (any("nope.md" in o for o in out) and any("missing_tool.py" in o for o in out)
              and not any("old_tool.py" in o or "good.py" in o for o in out) and any("lines >" in o for o in out)
              and any("run_noexec.sh" in o for o in out) and not any("run_ok.sh" in o for o in out)
              and len(out) == 4)
        print("\n".join(out))
        print("check_docs selftest:", "PASS" if ok else "FAIL")
        return 0 if ok else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        sys.exit(selftest())
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    ap.add_argument("--max-lines", type=int, default=MAX_LINES)
    a = ap.parse_args()
    sys.exit(run(Path(a.root), a.max_lines))
