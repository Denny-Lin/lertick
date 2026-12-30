/* SPDX-License-Identifier: GPL-2.0 */
#define main original_main
#include "cw-check.c"
#undef main

static void looks(u32 expected)
{
	if (host_state_lookups != expected) {
		fprintf(stderr, "charge lookup count: %u, expected %u\n",
			host_state_lookups, expected);
		exit(47);
	}
}

int main(void)
{
	struct task_struct *t;
	struct task_ctx *c;
	int missing;

	for (missing = 0; missing <= 1; missing++) {
		reset(4);
		t = make(0, 15, 0, 100);
		c = &t->ctx;
		c->list = LIST_ALL;
		c->pos = T0;
		c->join_prog = T0;
		c->running = true;
		c->charged_ts = host_now;
		t->scx.dsq_vtime = T0 + Q;
		host_cs[0].z[shift_index(LIST_ALL)] = Q / 8;
		host_now += Q / 2;
		t->se.sum_exec_runtime = Q / 2;
		host_no_state = missing;
		host_state_lookups = 0;
		charge(t, c);
		CHECK(c->w == 100 && c->usage == Q / 2 && c->frac == 0);
		CHECK(c->pos == T0 + Q / 2 && c->run_start == Q / 2);
		CHECK(c->charged_ts == host_now);
		CHECK(host_cs[0].h == T0 + (missing ? 0 : 3 * Q / 8));
		looks(CHARGE_LOOKUPS);

		/* Recharging the same observation neither debits nor looks up. */
		host_state_lookups = 0;
		charge(t, c);
		CHECK(c->usage == Q / 2);
		CHECK(host_cs[0].h == T0 + (missing ? 0 : 3 * Q / 8));
		looks(0);
	}
	puts("charge-state lookups and debit checked");
	return 0;
}
