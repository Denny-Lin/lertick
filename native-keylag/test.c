/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include "lag.h"

int main(void)
{
	struct lag_record r = { .begin=100, .end=900000 };
	const unsigned long long key[] = { 30,30,40,50 };
	const unsigned long long delay[] = { 99999,100000,100001,80000 };

	note_lag(&r, 99, 30, 40, 1);
	finish_lag(&r, 100, 30);
	assert(!r.at && !r.bins[0].wakes && !r.errors);
	for (int i = 0; i < 4; i++) {
		const struct lag_bin *b = &r.bins[i];
		unsigned long long t = 100 + 110000*i;

		note_lag(&r, t, key[i], 40, !i);
		assert(r.at == t && r.bin == (unsigned)i && b->wakes == 1 && !b->runs);
		finish_lag(&r, t + delay[i], key[i]);
		finish_lag(&r, t + delay[i] + 1, key[i]);
		assert(!r.at && !r.errors && b->runs == 1 && b->peak == delay[i]);
		assert(b->ns == delay[i] && b->ge100 == (i == 1 || i == 2));
	}
	note_lag(&r, 500000, 40, 40, 0);
	finish_lag(&r, 500003, 40);
	assert(r.bins[2].runs == 2 && r.bins[2].ns == 100004 && r.bins[2].peak == 100001);
	note_lag(&r, 600000, 40, 40, 1);
	assert(r.errors == 1 && !r.at);
	note_lag(&r, 700000, 50, 40, 0);
	note_lag(&r, 700001, 40, 40, 0);
	assert(r.errors == 2 && r.at == 700000 && r.key == 50);
	finish_lag(&r, 699999, 50);
	assert(r.errors == 3);
	finish_lag(&r, 700100, 40);
	assert(r.errors == 4);
	finish_lag(&r, 900000, 50);
	note_lag(&r, 900000, 40, 40, 0);
	assert(r.errors == 4 && r.at == 700000 && r.bins[3].runs == 1);
	return 0;
}
