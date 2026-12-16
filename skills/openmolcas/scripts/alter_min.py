#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Minimal RASSCF ALTEr swap lists that move chosen orbitals into the inactive / active windows (one irrep).

Theory in two lines: ALTEr applies pairwise MO swaps in order; placing k chosen orbitals into a window needs at most
k swaps between misplaced orbitals (as sets) or k swaps (ordered). This OpenMolcas build accepts at most 16 ALTER
pairs (MaxAlter): with more, its own error message crashes with 'Fortran runtime error: End of record'
(rasscf/proc_inp.F90), so the tool REFUSES lists longer than 16 (use a reordered INPORB instead: inporb.py).

Usage
  alter_min.py --nocc 33 --active 23,25,30,31,34 [--irrep 1] [--ordered]
      the source has MOs 1..nocc occupied; the active orbitals (1-based) go to the window right after the inactive
      ones (inactive = the other occupied orbitals); prints the ALTEr block
  alter_min.py --window-start 29 --active 23,25,30,31        (no inactive constraint)
  alter_min.py selftest
  python: from alter_min import place_sets, place_ordered_block, alter_block
Inputs: orbital indices of the source orbital file (1-based on the CLI, 0-based in the functions).
Outputs: the ALTEr block on stdout; exit 1 (REFUSE) above 16 pairs.
Tested 23 Nov 2026: selftest (200 random placements, sets and ordered: every region holds its orbitals after the
swaps are applied in sequence, <= k swaps per region; the 17-pair refusal); the functions are the production ones
of a project that self-asserted them on its inputs.
Provenance: generalised from a project's alter_min.py (functions unchanged, end-state assertion and CLI added).
"""
from __future__ import annotations

import argparse
import sys

MAX_ALTER = 16


def place(nb, regions):
    """regions: list of (start, wanted) with `wanted` an ORDERED list of orbitals for positions start, start+1, ...
    Returns (order, 1-based swap pairs)."""
    order = list(range(nb))
    swaps = []
    for start, wanted in regions:
        for k, w in enumerate(wanted):
            p = start + k
            c = order.index(w)
            if c != p:
                order[p], order[c] = order[c], order[p]
                swaps.append((p + 1, c + 1))
    return order, swaps


def place_sets(nb, blocks, inactive_set=None, ninact=None):
    """blocks: list of (start, set): each block's positions end up holding exactly that set (any order); optionally
    the inactive region [0, ninact) must hold `inactive_set`. Minimal swaps between misplaced orbitals."""
    order = list(range(nb))
    swaps = []
    regs = [(s, s + len(S), set(S)) for s, S in blocks]
    if inactive_set is not None:
        regs = [(0, ninact, set(inactive_set))] + regs
    for lo, hi, S in regs:
        for p in [p for p in range(lo, hi) if order[p] not in S]:
            q = next(q for q in range(nb) if not (lo <= q < hi) and order[q] in S)
            order[p], order[q] = order[q], order[p]
            swaps.append((p + 1, q + 1))
    for lo, hi, S in regs:
        if set(order[lo:hi]) != S:
            raise ValueError("placement failed: regions overlap or the sets do not fit")
    return order, swaps


def place_ordered_block(nb, start, block, inactive_set):
    """Block positions start.. hold `block` IN ORDER; then [0, start) is repaired to hold exactly `inactive_set`."""
    order, swaps = place(nb, [(start, list(block))])
    S = set(inactive_set)
    for p in [p for p in range(start) if order[p] not in S]:
        q = next(q for q in range(start + len(block), nb) if order[q] in S)
        order[p], order[q] = order[q], order[p]
        swaps.append((p + 1, q + 1))
    assert set(order[:start]) == S and order[start:start + len(block)] == list(block)
    return order, swaps


def apply_swaps(nb, swaps):
    order = list(range(nb))
    for a, b in swaps:
        order[a - 1], order[b - 1] = order[b - 1], order[a - 1]
    return order


def check(swaps, what="this placement"):
    if len(swaps) > MAX_ALTER:
        raise SystemExit(f"REFUSE: {what} needs {len(swaps)} ALTER pairs (> {MAX_ALTER}: crashes this OpenMolcas build); "
                         "write a reordered orbital file instead (inporb.py partition)")
    return swaps


def alter_block(swaps, irrep=1) -> str:
    return "ALTEr\n %d\n" % len(swaps) + "".join(f" {irrep} {a} {b}\n" for a, b in swaps) if swaps else ""


def _ints(s):
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part.strip():
            out.append(int(part))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--active", required=True, help="1-based MO indices (comma list, ranges a-b)")
    ap.add_argument("--nocc", type=int, help="MOs 1..nocc are occupied in the source (defines the inactive set)")
    ap.add_argument("--window-start", type=int, help="1-based first position of the active window (no inactive constraint)")
    ap.add_argument("--nb", type=int, default=0, help="number of MOs in the irrep (default: large enough)")
    ap.add_argument("--irrep", type=int, default=1)
    ap.add_argument("--ordered", action="store_true", help="keep the --active order inside the window")
    a = ap.parse_args(argv)
    act = [i - 1 for i in _ints(a.active)]
    nb = max(a.nb, max(act) + 1, (a.nocc or 0) + len(act), (a.window_start or 0) + len(act))
    if a.nocc:
        inact = [i for i in range(a.nocc) if i not in act]
        start = len(inact)
        if a.ordered:
            order, sw = place_ordered_block(nb, start, act, inact)
        else:
            order, sw = place_sets(nb, [(start, act)], inact, start)
        print(f"Inactive = {start}  (active window = positions {start + 1}..{start + len(act)})")
    elif a.window_start:
        start = a.window_start - 1
        order, sw = place(nb, [(start, act)]) if a.ordered else place_sets(nb, [(start, act)])
    else:
        ap.error("give --nocc or --window-start")
    check(sw)
    assert apply_swaps(nb, sw) == order
    sys.stdout.write(alter_block(sw, a.irrep) or "no ALTEr needed\n")


def selftest() -> int:
    import random
    ok = True
    rnd = random.Random(7)
    for trial in range(200):
        nb = rnd.randint(20, 60)
        nocc = rnd.randint(5, nb - 10)
        k = rnd.randint(1, 8)
        act = rnd.sample(range(nb), k)
        inact = [i for i in range(nocc) if i not in act]
        start = len(inact)
        if trial % 2:
            order, sw = place_sets(nb, [(start, act)], inact, start)
            good = set(order[start:start + k]) == set(act) and set(order[:start]) == set(inact)
        else:
            order, sw = place_ordered_block(nb, start, act, inact)
            good = order[start:start + k] == act and set(order[:start]) == set(inact)
        good = good and apply_swaps(nb, sw) == order and len(sw) <= 2 * k
        if not good:
            print(f"FAIL random placement {trial}: nb {nb} nocc {nocc} act {act} swaps {sw}")
            ok = False
    print(("PASS" if ok else "FAIL") + " 200 random placements: regions hold their orbitals, swaps applied in order, <= 2k swaps")
    try:
        check([(i, i + 20) for i in range(1, 18)])
        print("FAIL 17 pairs not refused")
        ok = False
    except SystemExit as e:
        print("PASS 17 pairs refused:", str(e)[:60], "...")
    txt = alter_block([(29, 34), (30, 41)], 1)
    good = txt == "ALTEr\n 2\n 1 29 34\n 1 30 41\n"
    print(("PASS" if good else "FAIL") + " ALTEr block format")
    ok = ok and good
    print("alter_min selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    main()
