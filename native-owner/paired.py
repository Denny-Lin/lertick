# SPDX-License-Identifier: GPL-2.0-only
"""Apply the existing clean 4 vCPU gate to the direct-consume experiment."""
import json
from pathlib import Path
import sys

import compare_fold as comparison

comparison.TRIAL = 'direct'
comparison.WIDTHS = (1, 2, 3, 4)

if __name__ == '__main__':
    mode, replica = sys.argv[1:]
    if mode == 'selftest':
        comparison.selftest()
    elif mode == 'run':
        comparison.run(int(replica))
    elif mode == 'read':
        print(json.dumps(comparison.read(Path('result'), int(replica)), indent=2))
    else:
        raise ValueError(mode)
