// SPDX-License-Identifier: GPL-2.0-only
#include <stdio.h>

#include "episode.h"

int main(void)
{
	const struct {
		int old, wake, last, running;
		unsigned int moves, remote;
		enum episode_outcome expected;
		const char *name;
	} cases[] = {
		{0, 0, 0, 0, 0, 0, EP_STAY, "same CPU"},
		{0, 1, 1, 1, 0, 0, EP_WAKE, "wake only"},
		{0, 0, 2, 2, 1, 1, EP_DISPATCH, "dispatch only"},
		{0, 1, 0, 0, 1, 1, EP_UNDO, "dispatch returned to old CPU"},
		{0, 1, 2, 2, 1, 1, EP_REPLACE, "dispatch chose a third CPU"},
		{0, 1, 0, 0, 2, 2, EP_MULTI, "two dispatch moves ending at old CPU"},
		{0, 0, 0, 0, 2, 2, EP_MULTI, "two dispatch moves without wake change"},
		{0, 1, 0, 0, 1, 0, EP_OTHER, "non-SCX assignment returned to old CPU"},
		{0, 1, 2, 3, 1, 1, EP_BROKEN, "unrecorded assignment before switch"},
		{0, 1, 2, 2, 0, 1, EP_BROKEN, "missing generic assignment"},
		{0, 1, 1, 1, 1, 1, EP_BROKEN, "same CPU marked remote"},
		{0, 1, 2, 2, 0, 0, EP_BROKEN, "unexpected destination without assignment"},
	};

	for (unsigned int i = 0; i < sizeof(cases) / sizeof(cases[0]); i++) {
		enum episode_outcome got = episode_classify(cases[i].old, cases[i].wake,
							    cases[i].last, cases[i].running,
							    cases[i].moves, cases[i].remote);

		if (got != cases[i].expected) {
			fprintf(stderr, "%s: got %d, expected %d\n", cases[i].name, got,
				cases[i].expected);
			return i + 1;
		}
	}
	puts("activation classifier controls passed");
	return 0;
}
