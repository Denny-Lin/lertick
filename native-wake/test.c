/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <string.h>
#include "wait.h"

int main(void)
{
	struct record r = {};

	out_event(&r, 20, 2, 1);
	waking_event(&r, 500);
	wake_event(&r, 4500, 20, 3, 0);
	in_event(&r, 9500, 20, 2);
	assert(!r.bad && !r.misses && r.total.bin[9] == 1);
	assert(r.activate.ns == 4000 && r.wait.ns == 5000 && r.wait.bin[5] == 1);
	assert(r.target_change == 1 && r.run_change == 1 && !r.net_change);
	out_event(&r, 21, 2, 0);
	in_event(&r, 10000, 21, 1);
	waking_event(&r, 11000);
	wake_event(&r, 11500, 21, 1, 1);
	assert(!r.ready && !r.waking && r.running == 1 && r.wait.count == 1);
	out_event(&r, 22, 1, 1);
	waking_event(&r, 12000);
	wake_event(&r, 13000, 22, 1, 0);
	in_event(&r, 14300, 23, 0);
	/* Both the last switch-out and the wake stamp disagree. */
	assert(r.bad == 2 && r.wait.count == 1);
	memset(&r, 0, sizeof(r));
	out_event(&r, 15, 1, 1);
	in_event(&r, 900, 15, 2);
	assert(r.misses == 1 && !r.wait.count);
	out_event(&r, 17, 2, 0);
	assert(r.bad == 1);
	memset(&r, 0, sizeof(r));
	wake_event(&r, 40, 2, 1, 0);
	in_event(&r, 200, 2, 1);
	assert(r.boundary == 1 && !r.bad && !r.total.count);
	waking_event(&r, 310);
	waking_event(&r, 340);
	assert(r.bad == 1);
	memset(&r, 0, sizeof(r));
	observe(&r.wait, 1023999); observe(&r.wait, 1024000);
	observe(&r.wait, 1039999); observe(&r.wait, 1040000);
	observe(&r.wait, 5103999); observe(&r.wait, 5104000);
	observe(&r.wait, 96000000);
	assert(r.wait.bin[1023] == 1 && r.wait.bin[1024] == 2 &&
	       r.wait.bin[1025] == 1 && r.wait.bin[1278] == 1 &&
	       r.wait.bin[1279] == 2);
	memset(&r, 0, sizeof(r));
	waking_event(&r, 100);
	wake_event(&r, 140, 11, 3, 0);
	in_event(&r, 160, 11, 1);
	assert(!r.known_cpu && r.run_change == 1 && r.wait.count == 1);
	waking_event(&r, 170);
	out_event(&r, 12, 1, 1);
	wake_event(&r, 180, 12, 1, 0);
	in_event(&r, 190, 12, 1);
	out_event(&r, 13, 1, 0);
	in_event(&r, 210, 13, 2);
	assert(!r.bad && !r.misses && r.wait.count == 2 && r.known_cpu == 1);
	waking_event(&r, 220);
	wake_event(&r, 230, 13, 1, 0);
	wake_event(&r, 240, 13, 1, 0);
	assert(r.bad == 1);
	memset(&r, 0, sizeof(r));
	waking_event(&r, 200);
	wake_event(&r, 190, 1, 1, 0);
	assert(r.bad == 1);
	return 0;
}
