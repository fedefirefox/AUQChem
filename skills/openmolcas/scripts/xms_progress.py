#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Project when running OpenMolcas XMS-CASPT2 runs will finish, from their `.status` line and log timestamps.

  xms_progress.py DIR [DIR ...] --limit-h 48 [--warn 0.9]     one line per run; exit 1 if any run is projected to overrun
  xms_progress.py selftest

A run directory holds <name>.log and <name>.status (OpenMolcas writes the status line live, while the log is buffered).
XMS-CASPT2 solves ket J, then couples it with bras I = 1..N; the status line reads
"MCCTL: Multistate coupling between state I and J out of N", so progress = (J - 1 + I/N) / N. While a ket is being solved
("Solve CASPT2 eqs. for state k") progress = (k - 1) / N, with N from "Number of CI roots used" in the log.
Projection: CASPT2 elapsed / progress (uniform per-ket cost; the first minutes include set-up, so wait for > 2 %).
Job elapsed = now - the first "Start Module" of the log (earlier modules such as RASSCF included); flagged WILL-TIMEOUT
when that plus the projected remaining CASPT2 time exceeds warn x limit. Run it 1-2 h after the start and then every few
hours: a run that cannot finish is cancelled, not left to a timeout that restarts it from scratch.
Why (27 Nov 2026, a hydrated transition-metal anion project): five 4x-root core blocks ran 42.7 h of 48 h before anyone projected them; at 30-90 s per coupling
pair (MKL threads spinning) they needed 120-170+ h. Tested 27 Nov 2026 (selftest + the live runs).

RASSI runs (status "RASSI: Trans. dens. matrices for states A and B") are projected too: the status of every RASSI
directory is read twice, --rassi-sample seconds apart (default 90), and the rate in state pairs per second is applied
to all remaining pairs. Loop order (seen in production 27 Nov 2026): JobIph blocks JOB1 = 1..N, JOB2 = 1..JOB1; inside a
block the state of the LOWER JobIph is the slow (outer) index. States per JobIph come from each source's own log
("Number of CI roots used") or its input (CIRoot) and must add up to the log's "Nr of states". Pairs zero by symmetry
are counted as work (conservative), and the cost per pair differs between blocks (valence pairs are cheaper): the
rate of the current block is reported with its JobIph pair. Use --limit-h = the SMALLER of the wall limit and any
wrapper timeout (MOLCAS_TIMEOUT). Why (27 Nov 2026): a 4x-root RASSI ran 6.6x slower per pair than the 2x one, for 1.5 h
nobody projected it, and an 11 h MOLCAS_TIMEOUT would have killed it and restarted it from scratch.
"""
import re
import sys
import time
from datetime import datetime
from pathlib import Path

START = re.compile(r"--- Start Module: (\w+) at (\w{3} \w{3} +\d+ \d\d:\d\d:\d\d \d{4}) ---")
MCCTL = re.compile(r"between state\s+(\d+)\s+and\s+(\d+)\s+out of\s+(\d+)")
SOLVE = re.compile(r"Solve CASPT2 eqs\. for state\s+(\d+)")
NROOT = re.compile(r"Number of CI roots used\s+(\d+)")
TDM = re.compile(r"Trans\. dens\. matrices for states\s+(\d+)\s+and\s+(\d+)")
COPYJ = re.compile(r"^>>> *COPY +(\S+\.Job(?:Mix|Iph)) +\$WorkDir/JOB(\d+)", re.M)
NSTATES = re.compile(r"Nr of states:\s+(\d+)")


def rassi_counts(inp_text, log_text):
    """States per JobIph in RASSI input order; None unless they add up to the log's "Nr of states"."""
    counts = []
    for src, _ in sorted(COPYJ.findall(inp_text), key=lambda x: int(x[1])):
        stem = Path(re.sub(r"\.Job(Mix|Iph)$", "", src)); n = None
        lg = stem.parent / (stem.name + ".log")
        if lg.exists():
            r = NROOT.findall(lg.read_text(errors="replace")); n = int(r[-1]) if r else None
        if n is None:
            for f in sorted(stem.parent.glob(stem.name + ".input*")):
                m = re.search(r"CIRoot\s*=?\s*(\d+)", f.read_text(errors="replace"), re.I)
                if m:
                    n = int(m.group(1)); break
        counts.append(n)
    tot = NSTATES.search(log_text)
    if not counts or None in counts or not tot or sum(counts) != int(tot.group(1)):
        return None
    return counts


def _block(c, k, l):
    return c[k] * c[l] if l < k else c[k] * (c[k] + 1) // 2


def pair_index(a, b, c):
    """-> (pairs done before the state pair (a, b), total pairs); a, b = 1-based global RASSI states."""
    off = [0]
    for x in c:
        off.append(off[-1] + x)
    job = lambda s: next(k for k in range(len(c)) if off[k] < s <= off[k + 1])
    j1, j2 = job(a), job(b)
    if j2 > j1:
        j1, j2, a, b = j2, j1, b, a
    done = sum(_block(c, k, l) for k in range(j1) for l in range(k + 1)) + sum(c[j1] * c[l] for l in range(j2))
    ia, ib = a - off[j1], b - off[j2]
    if j1 == j2:                       # order inside a diagonal block not verified: triangle up to the larger index
        lo, hi = min(ia, ib), max(ia, ib); done += (hi - 1) * hi // 2 + lo
    else:
        done += (ib - 1) * c[j1] + ia
    return done, sum(_block(c, k, l) for k in range(len(c)) for l in range(k + 1)), (j1 + 1, j2 + 1)


def rassi_project(log_text, counts, st1, t1, st2, t2, limit_s, warn=0.9):
    """Two status samples -> dict(progress, rate_pairs_s, block, job_elapsed_s, job_end_s, flag) or None."""
    m1, m2 = TDM.search(st1), TDM.search(st2)
    starts = START.findall(log_text)
    if not (m1 and m2 and starts and counts):
        return None
    d1, tot, _ = pair_index(int(m1.group(1)), int(m1.group(2)), counts)
    d2, tot, blk = pair_index(int(m2.group(1)), int(m2.group(2)), counts)
    el = t2 - parse_time(starts[0][1])
    rate = (d2 - d1) / max(t2 - t1, 1e-9)
    if rate <= 0:
        return dict(progress=d2 / tot, rate_pairs_s=rate, block=blk, job_elapsed_s=el, job_end_s=None, flag="NO-RATE")
    end = el + (tot - d2) / rate
    flag = "WILL-TIMEOUT" if limit_s and end > warn * limit_s else "OK"
    return dict(progress=d2 / tot, rate_pairs_s=rate, block=blk, job_elapsed_s=el, job_end_s=end, flag=flag)


def parse_time(s):
    return datetime.strptime(re.sub(" +", " ", s), "%a %b %d %H:%M:%S %Y").timestamp()


def project(log_text, status, now, limit_s, warn=0.9):
    """-> dict(progress, pt2_elapsed_s, pt2_total_s, job_elapsed_s, job_end_s, flag) or None if not in CASPT2."""
    starts = START.findall(log_text)
    if not starts:
        return None
    t_first = parse_time(starts[0][1])
    pt2 = [parse_time(t) for m, t in starts if m == "caspt2"]
    if not pt2:
        return None
    n = None
    m = MCCTL.search(status)
    if m:
        i, j, n = int(m.group(1)), int(m.group(2)), int(m.group(3))
        prog = (j - 1 + i / n) / n
    else:
        s = SOLVE.search(status); r = NROOT.findall(log_text)
        if not (s and r):
            return dict(progress=0.0, pt2_elapsed_s=now - pt2[-1], pt2_total_s=None, job_elapsed_s=now - t_first,
                        job_end_s=None, flag="EARLY")
        n = int(r[-1]); prog = (int(s.group(1)) - 1) / n
        # status "state k" counts states of the whole CI root list in some builds; clamp to [0, 1)
        prog = min(max(prog, 0.0), 0.999)
    el_pt2 = now - pt2[-1]
    if prog < 0.02:
        return dict(progress=prog, pt2_elapsed_s=el_pt2, pt2_total_s=None, job_elapsed_s=now - t_first, job_end_s=None,
                    flag="EARLY")
    total = el_pt2 / prog
    job_end = (now - t_first) + (total - el_pt2)
    flag = "WILL-TIMEOUT" if limit_s and job_end > warn * limit_s else "OK"
    return dict(progress=prog, pt2_elapsed_s=el_pt2, pt2_total_s=total, job_elapsed_s=now - t_first, job_end_s=job_end,
                flag=flag)


def h(s):
    return "?" if s is None else "%.1f h" % (s / 3600.0)


def main(argv):
    if argv[:1] == ["selftest"]:
        return selftest()
    limit_h, warn, dirs, sample = None, 0.9, [], 90.0
    it = iter(argv)
    for a in it:
        if a == "--limit-h":
            limit_h = float(next(it))
        elif a == "--warn":
            warn = float(next(it))
        elif a == "--rassi-sample":
            sample = float(next(it))
        else:
            dirs.append(Path(a))
    if not dirs:
        print(__doc__); return 2
    bad = 0; now = time.time(); rassi = []
    for d in dirs:
        logs = sorted(d.glob("*.log")); sts = sorted(d.glob("*.status"))
        if not logs or not sts:
            print(f"{d}: no log/status"); continue
        if TDM.search(sts[0].read_text(errors="replace")):
            rassi.append((d, logs[0], sts[0], sts[0].read_text(errors="replace"), time.time())); continue
        r = project(logs[0].read_text(errors="replace"), sts[0].read_text(errors="replace"), now,
                    limit_h * 3600 if limit_h else None, warn)
        if r is None:
            print(f"{d.name}: not in CASPT2 yet ({sts[0].read_text().strip()})"); continue
        bad += r["flag"] == "WILL-TIMEOUT"
        print(f"{d.name}: {r['flag']:12s} progress {100 * r['progress']:5.1f} %  CASPT2 {h(r['pt2_elapsed_s'])} of ~{h(r['pt2_total_s'])}"
              f"  job {h(r['job_elapsed_s'])} -> end ~{h(r['job_end_s'])}" + (f" (limit {limit_h:g} h)" if limit_h else ""))
    if rassi:
        time.sleep(sample)
    for d, lg, st, s1, t1 in rassi:
        txt = lg.read_text(errors="replace"); inp = sorted(d.glob("*.input"))
        c = rassi_counts(inp[0].read_text(errors="replace"), txt) if inp else None
        if c is None:
            print(f"{d.name}: RASSI, states per JobIph unknown (sources' logs/inputs do not add up to 'Nr of states')"); continue
        r = rassi_project(txt, c, s1, t1, st.read_text(errors="replace"), time.time(), limit_h * 3600 if limit_h else None, warn)
        if r is None:
            print(f"{d.name}: RASSI, left the TDM loop during the sample"); continue
        bad += r["flag"] == "WILL-TIMEOUT"
        print(f"{d.name}: {r['flag']:12s} RASSI pairs {100 * r['progress']:5.1f} %  {r['rate_pairs_s']:.2f} pairs/s in JobIph block "
              f"{r['block']}  job {h(r['job_elapsed_s'])} -> end ~{h(r['job_end_s'])}" + (f" (limit {limit_h:g} h)" if limit_h else "")
              + "  [current block's rate for all remaining pairs]")
    return 1 if bad else 0


def selftest():
    log = ("--- Start Module: gateway at Mon Nov 23 10:00:00 2026 ---\n      Number of CI roots used                   96\n"
           "--- Start Module: caspt2 at Mon Nov 23 12:00:00 2026 ---\n")
    now = parse_time("Mon Nov 23 22:00:00 2026")                      # 10 h of CASPT2, 12 h of job
    r = project(log, "CASPT2: MCCTL: Multistate coupling between state 48 and 25 out of 96", now, 40 * 3600)
    exp = (24 + 0.5) / 96                    # 10 h at 25.5 % -> ~39 h of CASPT2 -> job ends at ~41 h > 0.9 x 40 h
    assert abs(r["progress"] - exp) < 1e-12 and r["flag"] == "WILL-TIMEOUT", r
    assert abs(r["job_end_s"] - (12 * 3600 + 10 * 3600 / exp - 10 * 3600)) < 1
    r = project(log, "CASPT2: MCCTL: Multistate coupling between state 1 and 90 out of 96", now, 48 * 3600)
    assert r["flag"] == "OK", r
    r = project(log, "CASPT2: Solve CASPT2 eqs. for state 1", now, 48 * 3600)
    assert r["flag"] == "EARLY", r
    assert project("--- Start Module: rasscf at Mon Nov 23 10:00:00 2026 ---\n", "RASSCF: Iteration 3", now, 1) is None
    # RASSI: JobIphs of 2, 3, 4 states; blocks (1,1)=3 (2,1)=6 (2,2)=6 (3,1)=8 (3,2)=12 (3,3)=10 -> 45 pairs
    c = [2, 3, 4]
    d, tot, blk = pair_index(7, 2, c)              # block (3,1): outer = state 2 of JobIph 1, inner = state 2 of JobIph 3
    assert tot == 45 and blk == (3, 1) and d == 3 + 6 + 6 + (2 - 1) * 4 + 2, (d, tot, blk)
    assert pair_index(2, 7, c)[0] == d             # argument order does not matter
    rlog = "--- Start Module: rassi at Mon Nov 23 10:00:00 2026 ---\n"
    t0 = parse_time("Mon Nov 23 11:00:00 2026")    # 1 h in; pair 16 -> 21 in 20 s = 0.25 pairs/s; 24 pairs left = 96 s
    r = rassi_project(rlog, c, "RASSI: Trans. dens. matrices for states 6 and 1", t0,
                      "RASSI: Trans. dens. matrices for states 7 and 2", t0 + 20, 2 * 3600)
    assert abs(r["rate_pairs_s"] - 0.25) < 1e-12 and abs(r["job_end_s"] - (3620 + 96)) < 1e-6 and r["flag"] == "OK", r
    r = rassi_project(rlog, c, "RASSI: Trans. dens. matrices for states 6 and 1", t0,
                      "RASSI: Trans. dens. matrices for states 7 and 2", t0 + 20, 3600)
    assert r["flag"] == "WILL-TIMEOUT", r
    print("xms_progress selftest: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
