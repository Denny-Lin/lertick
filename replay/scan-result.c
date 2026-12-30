/* SPDX-License-Identifier: GPL-2.0 */
#define main original_main
#include "cw-check.c"
#undef main

static void looks(u32 expected)
{
	if (host_found_lookups != expected) {
		fprintf(stderr, "found lookup count: %u, expected %u\n",
			host_found_lookups, expected);
		exit(45);
	}
}

int main(void)
{
	struct task_struct *t;
	struct world x;

	/* One lookup in the caller, no result update on an empty scan. */
	reset(2);
	host_found.raw = 77;
	schedule_cpu(0);
	looks(LOOKUPS == 0 ? 0 : 1);
	CHECK(curr[0] == NULL && host_found.raw == 77);

	/* The raw key returned by the scan bounds the selected task. */
	reset(2);
	t = make(0, 1, 0, 100);
	lertick_enqueue(t, 0);
	schedule_cpu(0);
	CHECK(curr[0] == t);
	looks(LOOKUPS);

	/* Four scans make results available, and the last chooses T. */
	build(&x);
	wake_t(&x, false);
	tick(0x3);
	host_found_lookups = 0;
	schedule_cpu(1);
	CHECK(curr[1] == x.t && tries_1112());
	looks(LOOKUPS == 2 ? 5 : LOOKUPS);
	puts("scan-result lookups and choices checked");
	return 0;
}
