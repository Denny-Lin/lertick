/* SPDX-License-Identifier: GPL-2.0-only */
#include <errno.h>

#ifndef LOOP_REFUSE
#define LOOP_REFUSE 0
#endif

static __attribute__((unused)) long
bpf_loop(u32 n, long (*step)(u64, void *), void *data, u64 flags)
{
	u32 i;

	if (flags)
		return -EINVAL;
	/* The verifier's inline helper can return a zero-extended ALU32 error. */
	if (LOOP_REFUSE == 1)
		return (u32)-E2BIG;
	if (LOOP_REFUSE == 2 || n > (1U << 23))
		return -E2BIG;
	for (i = 0; i < n; i++)
		if (step(i, data))
			return i + 1;
	return n;
}
