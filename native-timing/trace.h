/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef NATIVE_TIMING_TRACE_H
#define NATIVE_TIMING_TRACE_H

#include <linux/types.h>

enum { WAKE, ACTIVATE, PICK, NR_PHASES };

struct phase_stats {
	__u64 entries, exits, sampled, kept, elapsed_ns;
	__u64 context_switched, lost, successes, nested;
};

#endif
