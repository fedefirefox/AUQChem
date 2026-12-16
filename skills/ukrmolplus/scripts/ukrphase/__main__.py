# SPDX-License-Identifier: Apache-2.0
"""`python -m ukrphase selftest` (run from skills/ukrmolplus/scripts). Tested 2026-11-23: PASS.
Provenance: written for the AUQChem release."""
import sys

if __name__ == '__main__':
    if sys.argv[1:] != ['selftest']:
        print('usage: python -m ukrphase selftest'); sys.exit(2)
    from .selftest import main
    sys.exit(main())
