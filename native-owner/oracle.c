/* SPDX-License-Identifier: GPL-2.0-only */
/* A separate order oracle. Encode the tuple in one integer, with no
 * calls to the scheduler's comparison or scanning functions. */
#define main original_main
#include "cw-check.c"
#undef main

int main(void)
{
	unsigned cases = 0;

	for (int c = 0; c < 4; c++)
		for (int word = 0; word < 625; word++) {
			int n = word, lowest = 10000, winner = -1;

			reset(4);
			for (int q = 0; q < 4; q++, n /= 5) {
				int v = n % 5 - 1;
				struct task_struct *p;
				int score;

				if (v < 0)
					continue;
				/* Two keys, two jiffies and the local tie break. */
				score = 8 * v + (q == c ? 0 : q + 1);
				if (score < lowest) {
					lowest = score;
					winner = q;
				}
				p = make(q, 15, q, 100);
				host_insert(p, PREFERRED_DSQ(q), Q, T0 + (2 + v/2) * Q);
				p->scx.runnable_at = 1 + v%2;
			}
			schedule_cpu(c);
			CHECK_ID(46, curr[c] == (winner < 0 ? NULL : &tasks[winner]));
			cases++;
		}
	printf("checked %u independent dispatch winners\n", cases);
	return 0;
}
