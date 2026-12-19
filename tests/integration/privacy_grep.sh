#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Privacy grep (maintainer guide §4) over the whole plugin tree, or over everything a git push publishes.
#   bash tests/integration/privacy_grep.sh [ROOT]              exit 0 clean, 1 hits (listed), 2 bad ROOT or pattern file
#                                                              (missing, unreadable, empty, or an invalid regex)
#   bash tests/integration/privacy_grep.sh --history [ROOT]    every line added in any commit on any branch (merge
#                                                              diffs included), every file name, commit message, author
#                                                              and committer identity, branch and tag name, tagger and
#                                                              tag message (§5.1); hits as ./<path>:<commit>: <line>
#   bash tests/integration/privacy_grep.sh selftest            a throw-away repository with one planted hit per kind
# The generic pattern below catches site paths, hosts, facility account forms and Slurm job-id file names. Names of
# people, user names, group accounts and unpublished systems must NOT be written in the tree: keep them in a file
# outside it (one extended regex per line) and point AUQ_PRIVATE_PATTERNS at it; without that file only the generic
# pattern runs (a note says so); a set but unreadable file is an error. The private patterns are also matched on each
# line with quotes, '+' and blanks removed ("[joined]" hits), so a name split into string literals ("ab" + "cd") is
# found; a split across lines is not. Every file is read byte-wise (LC_ALL=C; binary files included, in the history
# too with git log --text), and file names are scanned.
# Exempt from the generic pattern only (never from the private patterns): placeholder lines (<...>) of
# skills/hpc-s3df/scripts/auqjob/templates/site.conf.example, the maintainer guide's own grep command line, this file.
# Tested 23 Nov 2026 on the 1.0 tree. Tested 14 Dec 2026: --history on the 1.3.0 repository (94 commits, 8 refs)
#   lists 14 site-fact lines of one 1.0-era commit, removed from the tree by the 1.1 cleanup, and one commit message
#   that names a private project (private patterns). With -m (review H-502): a 4-commit test repository whose merge
#   resolution adds a site path passes without -m (missed) and fails with it (1 hit, the merge commit). [joined] pass,
#   identities and tags (H-601, H-603): the 1.3.0 tree has private tokens split into string literals in one auqjob
#   test, invisible to the plain pass. Exemptions, exit 2, file names, binary/Latin-1 files and job ids (H-701,
#   H-703), invalid, empty, blank-only, warning or CRLF pattern files and binary history (H-801, H-901, H-902):
#   selftest; the hit counts of
#   this repository at the 1.4.0 release are in docs/RELEASE_1.4.md.
# Provenance: written for the AUQChem 1.0 integration pass; --history, [joined] and selftest for the 1.4.0 release.
set -uo pipefail
export LC_ALL=C                     # every byte is a character: a file with one non-UTF-8 byte is scanned, not skipped
PAT='/sdf/|/home/|sdfiana|lcls:|@slac\.stanford|(slurm|bench|job)[-_.][0-9]{6,}'
SITE=skills/hpc-s3df/scripts/auqjob/templates/site.conf.example
SELF=tests/integration/privacy_grep.sh

selftest() {   # plant one hit of each kind in a throw-away repository; a clean repository must pass
  local T R C PP M N B I out_t out_h rc_t rc_h rc ok=1
  T=$(mktemp -d "${TMPDIR:-/tmp}/privacy_selftest.XXXXXX"); R=$T/repo; C=$T/clean; PP=$T/private.txt
  echo "zzsecretname" > "$PP"
  g() { git -C "$R" -c user.name=t -c user.email=t@example.invalid "$@"; }
  git init -q "$R" && g checkout -q -b main
  echo clean > "$R/a.txt"; g add a.txt; g commit -q -m base
  g checkout -q -b side; echo side > "$R/a.txt"; g commit -q -am side
  g checkout -q main; echo main > "$R/a.txt"; g commit -q -am main
  g merge -q side >/dev/null 2>&1                                   # conflict, resolved below
  echo "resolved at /sdf/x" > "$R/a.txt"; g add a.txt; g commit -q -m "merge side"
  echo "x = 'zzsecret' + 'name'" > "$R/b.py"; g add b.py; g commit -q -m "note: see /home/x"
  printf 'x\000y /sdf/binhist\n' > "$R/hist.bin"; g add hist.bin; g commit -q -m "binary"
  echo c > "$R/c.txt"; g add c.txt
  git -C "$R" -c user.name=t -c user.email=t@slac.stanford.edu commit -q -m identity
  g tag -a v0 -m "built on sdfiana001"; g branch sdfiana-notes
  M=$(g rev-parse --short HEAD~3); N=$(g rev-parse --short HEAD~2); B=$(g rev-parse --short HEAD~1)
  I=$(g rev-parse --short HEAD)
  mkdir -p "$R/$(dirname "$SITE")"                                  # tree-only plants (untracked files)
  printf 'root = /sdf/<group>\nhost = <login-node> zzsecretname\n' > "$R/$SITE"
  : > "$R/zzsecretname.dat"
  printf 'caf\351 /home/latin\n' > "$R/latin.txt"
  printf 'a\000b /sdf/bin\n' > "$R/blob.bin"
  echo "see slurm-12345678.out" > "$R/job.txt"
  out_t=$(AUQ_PRIVATE_PATTERNS=$PP bash "$0" "$R"); rc_t=$?
  out_h=$(AUQ_PRIVATE_PATTERNS=$PP bash "$0" --history "$R"); rc_h=$?
  for want in "./a.txt:1:resolved at /sdf/x" "[joined] ./b.py:1:" "./$SITE:2:host = <login-node> zzsecretname" \
              "./<file name>:-: ./zzsecretname.dat" "./latin.txt:1:" "./blob.bin:1:" "./job.txt:1:see slurm-12345678"; do
    [[ $out_t == *"$want"* ]] || { echo "selftest: tree mode misses $want"; ok=0; }
  done
  [[ $out_t == *"/sdf/<group>"* ]] && { echo "selftest: a placeholder line was not exempted"; ok=0; }
  for want in "./a.txt:$M: resolved at /sdf/x" "./<commit message>:$N: note: see /home/x" "./<identity>:$I: " \
              "./<tag>:v0: built on sdfiana001" "./<ref>:-: refs/heads/sdfiana-notes" "[joined] ./b.py:$N: " \
              "./hist.bin:$B: "; do
    [[ $out_h == *"$want"* ]] || { echo "selftest: --history misses $want"; ok=0; }
  done
  (( rc_t == 1 && rc_h == 1 )) || { echo "selftest: exit codes $rc_t/$rc_h, expected 1/1"; ok=0; }
  git init -q "$C" && echo fine > "$C/f.txt" && git -C "$C" add f.txt \
    && git -C "$C" -c user.name=t -c user.email=t@example.invalid commit -q -m clean
  AUQ_PRIVATE_PATTERNS=$PP bash "$0" "$C" >/dev/null || { echo "selftest: clean tree flagged"; ok=0; }
  AUQ_PRIVATE_PATTERNS=$PP bash "$0" --history "$C" >/dev/null || { echo "selftest: clean history flagged"; ok=0; }
  bash "$0" "$T/no-such-dir" >/dev/null; rc=$?
  (( rc == 2 )) || { echo "selftest: a missing ROOT gave rc $rc, expected 2"; ok=0; }
  AUQ_PRIVATE_PATTERNS=$T/no-such-file bash "$0" "$C" >/dev/null; rc=$?
  (( rc == 2 )) || { echo "selftest: an unreadable pattern file gave rc $rc, expected 2"; ok=0; }
  printf 'zzsecretname\nzzbad(\n' > "$T/invalid.txt"; : > "$T/empty.txt"; printf '\n  \n\t\n' > "$T/blank.txt"
  printf '(?i)zzsecretname\n' > "$T/warn.txt"
  for f in invalid empty blank warn; do
    AUQ_PRIVATE_PATTERNS=$T/$f.txt bash "$0" "$R" >/dev/null 2>&1; rc=$?
    (( rc == 2 )) || { echo "selftest: the $f pattern file gave rc $rc, expected 2"; ok=0; }
  done
  printf 'zzsecretname\r\n' > "$T/crlf.txt"
  out_t=$(AUQ_PRIVATE_PATTERNS=$T/crlf.txt bash "$0" "$R")
  [[ $out_t == *"[joined] ./b.py:1:"* ]] || { echo "selftest: a CRLF pattern file disabled its pattern"; ok=0; }
  rm -rf "$T"
  if (( ok )); then echo "privacy grep selftest: PASS"; return 0; fi
  echo "privacy grep selftest: FAIL"; return 1
}
if [[ ${1:-} == selftest ]]; then selftest; exit $?; fi

HISTORY=0
if [[ ${1:-} == --history ]]; then HISTORY=1; shift; fi
ROOT=${1:-${AUQ_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}}
[[ -d $ROOT ]] || { echo "privacy grep: $ROOT is not a directory"; exit 2; }
if (( HISTORY )); then
  git -C "$ROOT" rev-parse --git-dir >/dev/null 2>&1 || { echo "privacy grep: $ROOT is not a git repository"; exit 2; }
fi
tmp=$(mktemp "${TMPDIR:-/tmp}/privacy_grep.XXXXXX"); PP=""
trap 'rm -f "$tmp" ${PP:+"$PP"}' EXIT
if [[ -n ${AUQ_PRIVATE_PATTERNS:-} ]]; then
  [[ -f $AUQ_PRIVATE_PATTERNS && -r $AUQ_PRIVATE_PATTERNS ]] \
    || { echo "privacy grep: AUQ_PRIVATE_PATTERNS=$AUQ_PRIVATE_PATTERNS is not a readable file"; exit 2; }
  PP=$(mktemp "${TMPDIR:-/tmp}/privacy_pp.XXXXXX")
  tr -d '\r' < "$AUQ_PRIVATE_PATTERNS" | grep -v '^[[:space:]]*$' > "$PP"   # CRLF; a blank line would match all
  [[ -s $PP ]] || { echo "privacy grep: AUQ_PRIVATE_PATTERNS has no pattern lines"; exit 2; }
  err=$(grep -E -f "$PP" /dev/null 2>&1 >/dev/null); rc=$?           # 1 = valid (no match); 2 = invalid
  # PCRE-only syntax such as (?i) matches nothing in ERE; GNU grep >= 3.8 warns about it, older greps (3.7 on
  # Ubuntu 22.04 clusters) and ugrep accept it silently, so check for it here instead of relying on the warning
  if [[ -z $err ]] && grep -q '(?' "$PP"; then err="PCRE-only group '(?' (not extended regex)"; fi
  if (( rc >= 2 )) || [[ -n $err ]]; then                           # a warning means a line that matches nothing
    echo "privacy grep: AUQ_PRIVATE_PATTERNS has an invalid or ineffective extended regex: ${err:-grep exit $rc}"
    exit 2
  fi
fi
history_lines() {   # added lines as ./<path>:<commit>: <text>. -m: merge commits get their diff against each parent
                    # (plain -p prints none, so a line introduced by a merge resolution would go unseen); --text: the
                    # diffs of binary files too. File names as ./<file name>:<commit>: <path>; messages as
                    # ./<commit message>:<commit>: <text>;
                    # ./<identity>:<commit>: author / committer; ./<ref>:-: <name>; ./<tag>:<tag>: tagger, message
  (cd "$ROOT" && git log --all -p -m --text --no-color --no-ext-diff --format='@@C %h' \
     | awk '/^@@C /{c=$2; next}
            /^diff --git /{f=$NF; sub(/^b\//, "", f); hdr=1; next}
            /^@@ /{hdr=0; next}
            hdr{next}
            /^\+/{print "./" f ":" c ": " substr($0, 2)}'
   git log --all -m --name-only --no-color --format='@@C %h' | awk '/^@@C /{c=$2; next} NF{print "./<file name>:" c ": " $0}'
   git log --all --no-color --format='@@C %h%n%B' | awk '/^@@C /{c=$2; next} {print "./<commit message>:" c ": " $0}'
   git log --all --no-color --format='./<identity>:%h: %an <%ae> / %cn <%ce>'
   git for-each-ref --format='./<ref>:-: %(refname)'
   git for-each-ref refs/tags --format='@@T %(refname:short)%0a%(taggername) %(taggeremail)%0a%(contents)' \
     | awk '/^@@T /{t=$2; next} {print "./<tag>:" t ": " $0}')
}
material() {   # everything to scan, one record per line: ./<where>:<line or commit>:<text> (NUL bytes made blanks)
  if (( HISTORY )); then
    history_lines
  else
    (cd "$ROOT" && grep -rna '' --exclude-dir=.git --exclude=.git --exclude-dir=__pycache__ . 2>/dev/null
     find . -path ./.git -prune -o -name __pycache__ -prune -o -print | sed 's#^#./<file name>:-: #')
  fi | tr '\000' ' '
}
joined() {   # the text part of each record with quotes, '+' and blanks removed, labelled [joined]
  awk '{ i = index($0, ":"); r = substr($0, i + 1); j = index(r, ":"); s = substr(r, j + 1)
         gsub(/["\047+[:space:]]/, "", s); print "[joined] " substr($0, 1, i + j) " " s }'
}
if (( HISTORY )); then scope="whole history, $(git -C "$ROOT" rev-list --all | wc -l) commits"; else scope="whole tree"; fi
material > "$tmp"
generic=$(grep -v -E "^\./${SELF//./\\.}:" "$tmp" | grep -i -E "$PAT" || true)
private=""
if [[ -n $PP ]]; then
  private=$(grep -i -E -f "$PP" "$tmp" || true)
  private+=$'\n'$( (grep -v -i -E -f "$PP" "$tmp" || true) | joined | (grep -i -E -f "$PP" || true))
  extra="+ private patterns from AUQ_PRIVATE_PATTERNS (also on joined literals)"
else
  extra="(no AUQ_PRIVATE_PATTERNS file: names of people/unpublished systems not checked)"
fi
bad=""
while IFS= read -r h; do                                            # exemptions: generic hits only
  [[ -z $h ]] && continue
  if [[ $h == "./$SITE:"* && $h == *"<"*">"* ]]; then continue; fi
  if [[ $h == ./skills/auqchem/references/maintainer_guide.md:* && $h == *"git diff --cached | grep -n -i -E"* ]]; then
    continue
  fi
  bad+="$h"$'\n'
done <<< "$generic"
while IFS= read -r h; do [[ -n $h ]] && bad+="$h"$'\n'; done <<< "$private"
if [[ -n $bad ]]; then
  printf '%s' "$bad" | sort -u
  if (( HISTORY )); then
    echo "commits with hits: $(printf '%s' "$bad" | sort -u | grep -E '^(\[joined\] )?\./[^:]*:[0-9a-f]+: ' \
      | sed -E 's/^(\[joined\] )?\.\/[^:]*:([0-9a-f]+): .*/\2/' | sort -u | tr '\n' ' ')"
  fi
  echo "privacy grep: FAIL ($(printf '%s' "$bad" | sort -u | grep -c .) hit(s), $scope) $extra"
  exit 1
fi
echo "privacy grep: PASS ($scope) $extra"
