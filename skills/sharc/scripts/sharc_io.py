# SPDX-License-Identifier: Apache-2.0
"""Compatibility shim: the SHARC I/O library is lib/auqlib/sharc_io.py (merged in AUQChem 1.0).

Kept because run_trajectory.slurm and older project scripts import `sharc_io` from a SHARC_TOOLS folder. New code:
    sys.path.insert(0, <plugin root>/lib)   (or AUQ_LIB);   from auqlib import sharc_io
The library is found at ../../../lib from this file, or at $AUQ_LIB (set it when the tools are copied elsewhere).

  python3 sharc_io.py selftest        runs the library self-test
Tested 23 Nov 2026: selftest through the shim. Provenance: AUQChem 1.0 merge of the W2/W3 modules.
"""
import os
import sys

sys.path.insert(0, os.environ.get("AUQ_LIB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
from auqlib.sharc_io import *  # noqa: E402,F401,F403
from auqlib.sharc_io import _complex_rows, _fake_outdat, _fmt_complex, _ms_list, selftest  # noqa: E402,F401

if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        sys.exit(selftest())
    print(__doc__)
    sys.exit(2)
