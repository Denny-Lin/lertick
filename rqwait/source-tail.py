# SPDX-License-Identifier: GPL-2.0
"""Add a tail sensitivity counter after each valid sample's timing stops."""
import sys
from pathlib import Path

source = Path("remote/move.bt").read_text()
marker = "\t\t@source_rq[cpu, $ok] += (int64)(@away[cpu]);"
extra = """
		$tail_calls = (int64)0;
		$tail_ns = (int64)0;
		if (@away[cpu] > 16000) {
			$tail_calls = 1;
			$tail_ns = (int64)@away[cpu];
		}
		@source_over_16_count[cpu, $ok] += $tail_calls;
		@source_over_16_ns[cpu, $ok] += $tail_ns;"""
if source.count(marker) != 1:
    raise ValueError("expected one remote wait accumulator")
Path(sys.argv[1]).write_text(source.replace(marker, marker + extra))
