# SPDX-License-Identifier: Apache-2.0
"""python -m auqjob (with scripts/auqjob on sys.path) = bin/auqjob."""
import sys

from . import check_python

err = check_python()
if err:
    sys.stderr.write(err + "\n")
    sys.exit(2)
from .cli import main  # noqa: E402

sys.exit(main())
