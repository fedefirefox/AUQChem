# SPDX-License-Identifier: Apache-2.0
"""auqjob selftest: run the offline regression suite (tests/test_*.py against mock_slurm) in < 2 min.
Exit code 0 only if every test passes."""
import os
import sys
import time
import unittest

from . import util


def run(pattern=None, verbose=False):
    tdir = os.path.join(util.AUQJOB_DIR, "tests")
    sys.path.insert(0, tdir)
    loader = unittest.TestLoader()
    if pattern:
        loader.testNamePatterns = ["*%s*" % pattern]
    suite = loader.discover(tdir, pattern="test_*.py", top_level_dir=tdir)
    t0 = time.time()
    res = unittest.TextTestRunner(verbosity=2 if verbose else 1, stream=sys.stdout).run(suite)
    dt = time.time() - t0
    n = res.testsRun
    bad = len(res.failures) + len(res.errors)
    print("auqjob selftest: %d tests, %d failed, %d skipped in %.1f s -> %s" % (
        n, bad, len(res.skipped), dt, "PASS" if res.wasSuccessful() else "FAIL"))
    return 0 if res.wasSuccessful() else 1
