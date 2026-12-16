#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Licence and attribution checks of the AUQChem tree, for every release and the first public one (stdlib only, < 1 s).

Apache-2.0 lets anyone reuse AUQChem but requires attribution: a redistribution must carry LICENSE, keep the copyright
and SPDX notices and reproduce the NOTICE file (Apache-2.0 section 4). Third-party derivatives keep their own licence
and ship its full text. The checks:
  1 LICENSE is the verbatim Apache-2.0 text (with or without the "how to apply" appendix), checked by SHA-256;
  2 NOTICE exists, names the Apache License 2.0 and has a Copyright line; .claude-plugin/plugin.json says
    "license": "Apache-2.0"; README.md names Apache-2.0;
  3 every code file (.py .sh .bash .slurm .patch, *.example, or a file starting with "#!") has an
    SPDX-License-Identifier in its first 15 lines, with a licence its folder allows (FOLDER_LICENCES: Apache-2.0
    everywhere, GPL-3.0-or-later also in patches/sharc, LGPL-2.1-only also in patches/openmolcas);
  4 every folder holding a non-Apache file has a COPYING (or LICENSE) file with the verbatim text of that licence;
  5 every data table (.csv .tsv .dat) under skills/, docs/ or examples/ names its source in a '#' header line
    (a citation "et al.", a "(YYYY)", a DOI/arXiv id, or "computed"/"generated" for AUQChem's own numbers).
  --public adds the gates of the first public (GitHub) release (maintainer guide section 5.1):
  6 NOTICE carries no "[Before public release" placeholder (the copyright holder and notice wording are final);
  7 CITATION.cff exists (scholarly credit; the Apache attribution itself is NOTICE) and its version is the one of
    .claude-plugin/plugin.json;
  8 README.md has no "<github-org>" install placeholder and repeats NOTICE's copyright sentence word for word.

  python3 licence_check.py [--root DIR] [--public]      exit 0 clean, 1 problems (listed)
  python3 licence_check.py selftest

Tested 14 Dec 2026: selftest (one planted defect per check is caught, the fixed tree passes); the 1.3.0 tree: FAIL,
  2 problems (an OpenMolcas patch without an SPDX tag, no GPL text in patches/sharc); with both fixed: PASS (Apache-2.0
  113, GPL-3.0-or-later 10, LGPL-2.1-only 1); --public: FAIL on 6-8 only, then PASS on the 1.4.0 tree (copyright
  line, CITATION.cff and install line in place). Version and copyright consistency (review H-708): selftest cases.
Provenance: written for the AUQChem GitHub-release preparation (Dec 2026).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path

# SHA-256 of the verbatim licence texts. Apache: apache.org LICENSE-2.0.txt, and the same cut after "END OF TERMS AND
# CONDITIONS". GPL-3.0 and LGPL-2.1: two revisions of the same terms each. The FSF-distributed files that most projects
# ship as COPYING are the 2007 GPL with http URLs and the LGPL with the FSF postal address. The current gnu.org
# gpl-3.0.txt and old-licenses/lgpl-2.1.txt (checked 14 Dec 2026) differ only in URLs, the address and the example
# signature.
APACHE_FULL = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
APACHE_TERMS = "0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594"
GPL3 = {"8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903",    # FSF 2007 COPYING (http)
        "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986"}    # gnu.org, Dec 2026 (https)
LGPL21 = {"dc626520dcd53a22f727af3ee42c770e56c97a64fe3adb063799d8ab032fe551",  # FSF COPYING.LIB (postal address)
          "20e50fe7aae3e56378ebf0417d9de904f55a0e61e4df315333e632a4d3555d95"}  # gnu.org, Dec 2026
CANON = {
    "Apache-2.0": {APACHE_FULL, APACHE_TERMS},
    "GPL-3.0-or-later": GPL3, "GPL-3.0-only": GPL3,
    "LGPL-2.1-only": LGPL21, "LGPL-2.1-or-later": LGPL21,
}
OWN = "Apache-2.0"
FOLDER_LICENCES = {"patches/sharc/": {"GPL-3.0-or-later", OWN}, "patches/openmolcas/": {"LGPL-2.1-only", OWN}}
CODE_SUFFIXES = {".py", ".sh", ".bash", ".slurm", ".patch"}
DATA_SUFFIXES = {".csv", ".tsv", ".dat"}
DATA_DIRS = ("skills/", "docs/", "examples/")
LICENCE_FILES = ("COPYING", "LICENSE")
SPDX = re.compile(r"SPDX-License-Identifier:\s*([A-Za-z0-9.+-]+)")
SOURCE = re.compile(r"et al\.|\(\d{4}\)|doi|arxiv|computed|generated", re.I)
IGNORED_DIRS = {".git", ".ipynb_checkpoints", "__pycache__"}   # a directory install copies everything else


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tree_files(root: Path):
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if p.is_file() and not p.is_symlink() and not IGNORED_DIRS.intersection(rel.parts):
            yield p, rel.as_posix()


def is_code(p: Path) -> bool:
    if p.name in LICENCE_FILES or p.name == "NOTICE":
        return False
    if p.suffix in CODE_SUFFIXES or p.name.endswith(".example"):
        return True
    with open(p, "rb") as fh:
        return fh.read(2) == b"#!"


def head(p: Path, n: int = 15) -> list[str]:
    with open(p, errors="replace") as fh:
        return [ln for _, ln in zip(range(n), fh)]


def check_top(root: Path, canon: dict) -> list[str]:
    bad = []
    lic = root / "LICENSE"
    if not lic.is_file():
        bad.append("LICENSE: missing")
    elif sha256(lic) not in canon[OWN]:
        bad.append("LICENSE: not the verbatim Apache-2.0 text (restore it; never edit the licence)")
    notice = root / "NOTICE"
    if not notice.is_file():
        bad.append("NOTICE: missing (Apache-2.0 section 4(d): the attribution notices live there)")
    else:
        t = notice.read_text(errors="replace")
        if "Apache License, Version 2.0" not in t:
            bad.append("NOTICE: does not name the Apache License, Version 2.0")
        if not re.search(r"^Copyright\b", t, re.M):
            bad.append("NOTICE: no 'Copyright ...' line")
    pj = root / ".claude-plugin/plugin.json"
    if pj.is_file():
        try:
            lic_field = json.loads(pj.read_text()).get("license")
        except ValueError:
            lic_field = None
        if lic_field != OWN:
            bad.append(f'.claude-plugin/plugin.json: "license" is {lic_field!r}, expected "{OWN}"')
    readme = root / "README.md"
    if readme.is_file() and OWN not in readme.read_text(errors="replace"):
        bad.append(f"README.md: does not name {OWN}")
    return bad


def allowed(rel: str) -> set:
    for prefix, lics in FOLDER_LICENCES.items():
        if rel.startswith(prefix):
            return lics
    return {OWN}


def check_files(root: Path, canon: dict) -> tuple[list[str], dict]:
    bad, counts, foreign = [], {}, {}
    for p, rel in tree_files(root):
        if p.suffix in DATA_SUFFIXES and rel.startswith(DATA_DIRS):
            hdr = [ln for ln in head(p) if ln.startswith("#")]
            if not any(SOURCE.search(ln) for ln in hdr):
                bad.append(f"{rel}: data table without its source in a '#' header line (citation, or 'computed')")
            continue
        if not is_code(p):
            continue
        m = next((SPDX.search(ln) for ln in head(p) if SPDX.search(ln)), None)
        if not m:
            bad.append(f"{rel}: no SPDX-License-Identifier in the first 15 lines")
            continue
        lic = m.group(1)
        counts[lic] = counts.get(lic, 0) + 1
        if lic not in allowed(rel):
            bad.append(f"{rel}: SPDX {lic} not allowed here (allowed: {', '.join(sorted(allowed(rel)))})")
        elif lic != OWN:
            foreign.setdefault((p.parent, lic), rel)
    for (folder, lic), rel in sorted(foreign.items(), key=lambda kv: str(kv[0][0])):
        texts = [folder / n for n in LICENCE_FILES if (folder / n).is_file()]
        if lic not in canon:
            bad.append(f"{rel}: no reference text known for {lic} (add its SHA-256 to CANON)")
        elif not any(sha256(t) in canon[lic] for t in texts):
            bad.append(f"{folder.relative_to(root).as_posix()}/: holds {lic} files ({rel}) but no COPYING with the "
                       f"verbatim {lic} text")
    return bad, counts


def copyright_statement(notice_text: str) -> str:
    """NOTICE's copyright statement: from the 'Copyright' line to the first line ending with a period, one line."""
    out = []
    for ln in notice_text.splitlines():
        if out or re.match(r"^Copyright\b", ln):
            out.append(ln.strip())
            if ln.rstrip().endswith("."):
                break
    return " ".join(" ".join(out).split())


def check_public(root: Path) -> list[str]:
    bad = []
    notice = root / "NOTICE"
    notice_text = notice.read_text(errors="replace") if notice.is_file() else ""
    if "[Before public release" in notice_text:
        bad.append("NOTICE: '[Before public release ...]' placeholder still there (fix the copyright holder and "
                   "notice wording first)")
    cff = root / "CITATION.cff"
    cff_text = cff.read_text(errors="replace") if cff.is_file() else ""
    if "cff-version" not in cff_text:
        bad.append("CITATION.cff: missing (or no cff-version line)")
    else:
        pj = root / ".claude-plugin/plugin.json"
        try:
            pv = json.loads(pj.read_text()).get("version") if pj.is_file() else None
        except ValueError:
            pv = None
        m = re.search(r"^version:\s*['\"]?([^'\"\s]+)", cff_text, re.M)
        if pv and (m.group(1) if m else None) != pv:
            bad.append(f"CITATION.cff: version {m.group(1) if m else None!r} differs from plugin.json {pv!r}")
    readme = root / "README.md"
    readme_text = readme.read_text(errors="replace") if readme.is_file() else ""
    if "<github-org>" in readme_text:
        bad.append("README.md: '<github-org>/<repo>' install placeholder not filled in")
    stmt = copyright_statement(notice_text)
    if stmt and stmt not in " ".join(readme_text.split()):
        bad.append("README.md: does not repeat NOTICE's copyright statement word for word")
    return bad


def run(root: Path, public: bool, canon: dict = CANON) -> int:
    file_bad, counts = check_files(root, canon)
    problems = check_top(root, canon) + file_bad + (check_public(root) if public else [])
    for p in problems:
        print(p)
    print("SPDX tags:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "none")
    mode = "public release" if public else "release"
    print(f"licence_check ({mode}): {'PASS' if not problems else 'FAIL'} ({len(problems)} problem(s))")
    return 0 if not problems else 1


def selftest() -> int:
    apache, gpl = "fake apache terms\n", "fake gpl text\n"
    canon = {OWN: {hashlib.sha256(apache.encode()).hexdigest()},
             "GPL-3.0-or-later": {hashlib.sha256(gpl.encode()).hexdigest()}}
    with tempfile.TemporaryDirectory() as td:
        r = Path(td)
        (r / ".claude-plugin").mkdir()
        (r / "skills/a/scripts").mkdir(parents=True)
        (r / "skills/a/references").mkdir()
        (r / "patches/sharc").mkdir(parents=True)
        (r / "LICENSE").write_text(apache)
        (r / "NOTICE").write_text("X\nCopyright 2026 Someone.\nLicensed under the Apache License, Version 2.0\n"
                                  "[Before public release: review]\n")
        (r / "README.md").write_text("Apache-2.0. Install: <github-org>/<repo>\n")
        (r / ".claude-plugin/plugin.json").write_text('{"license": "Apache-2.0"}')
        (r / "skills/a/scripts/good.py").write_text("#!/usr/bin/env python3\n# SPDX-License-Identifier: Apache-2.0\n")
        (r / "skills/a/scripts/untagged.sh").write_text("#!/bin/bash\necho hi\n")
        (r / "skills/a/scripts/runner").write_text("#!/bin/bash\n# no tag, no suffix\n")
        (r / "skills/a/scripts/foreign.py").write_text("# SPDX-License-Identifier: GPL-3.0-or-later\n")
        (r / "skills/a/references/cited.csv").write_text("# lines from Doe et al., J. Test 1, 2 (2001)\na,b\n")
        (r / "skills/a/references/bare.csv").write_text("a,b\n1,2\n")
        (r / "skills/a/notes.md").write_text("prose is not code\n")
        (r / "patches/sharc/0001.patch").write_text("SPDX-License-Identifier: GPL-3.0-or-later\n--- a/x\n")
        out_clean_gpl = check_files(r, canon)[0]
        (r / "patches/sharc/COPYING").write_text(gpl)
        file_bad, counts = check_files(r, canon)
        out = check_top(r, canon) + file_bad
        pub = check_public(r)
        (r / "NOTICE").write_text("X\nCopyright 2026 Someone.\nLicensed under the Apache License, Version 2.0\n")
        (r / "README.md").write_text("Apache-2.0. Copyright 2026\nSomeone. Install: me/repo\n")
        (r / "CITATION.cff").write_text("cff-version: 1.2.0\nversion: 9.9\n")
        (r / ".claude-plugin/plugin.json").write_text('{"license": "Apache-2.0", "version": "1.0"}')
        pub2 = check_public(r)
        (r / "LICENSE").write_text(apache + "edited\n")
        (r / ".claude-plugin/plugin.json").write_text('{"license": "MIT"}')
        top_bad = check_top(r, canon)
        ok = (any("patches/sharc/: holds GPL-3.0-or-later" in o for o in out_clean_gpl)
              and not any("patches/sharc" in o for o in out)
              and any("untagged.sh: no SPDX" in o for o in out) and any("runner: no SPDX" in o for o in out)
              and any("foreign.py: SPDX GPL-3.0-or-later not allowed" in o for o in out)
              and any("bare.csv" in o for o in out) and not any("cited.csv" in o or "good.py" in o for o in out)
              and not any("notes.md" in o for o in out) and len(out) == 4
              and counts == {OWN: 1, "GPL-3.0-or-later": 2}
              and len(pub) == 4 and any("placeholder" in o for o in pub) and any("CITATION.cff" in o for o in pub)
              and any("copyright statement" in o for o in pub)
              and len(pub2) == 1 and "differs from plugin.json" in pub2[0]
              and any("LICENSE: not the verbatim" in o for o in top_bad) and any("plugin.json" in o for o in top_bad)
              and len(top_bad) == 2)
        print("\n".join(out_clean_gpl + out + pub + pub2 + top_bad))
        print("licence_check selftest:", "PASS" if ok else "FAIL")
        return 0 if ok else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        sys.exit(selftest())
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    ap.add_argument("--public", action="store_true", help="add the gates of the first public (GitHub) release")
    a = ap.parse_args()
    sys.exit(run(Path(a.root), a.public))
