/* SPDX-License-Identifier: GPL-2.0 */
#define main replay_original
#include "cw-check.c"
#undef main

static void mask_case(unsigned n, u64 mask)
{
	reset(n);
	host_this = __builtin_ctzll(mask);
	struct task_struct *t = make(0,mask,host_this,100);
	unsigned list = list_find(t, 1);

	CHECK(list && list < LIST_ALL);
	for (int pass=0; pass<2; pass++) {
		u64 expected = 0;
		for (unsigned c=0; c<n; c++) {
			u64 h = T0 + Q * (pass ? n-c : c);
			u64 z = (n-c)*37;
			host_cs[c].h=h;
			host_cs[c].z[list]=z;
			if ((mask & (1ULL<<c)) && h+z > expected)
				expected = h+z;
		}
		CHECK(list_progress(list)==expected);
	}
	/* The readers must observe a later progress update. */
	host_cs[host_this].h+=100*Q;
	CHECK(list_progress(list)==host_cs[host_this].h+host_cs[host_this].z[list]);
}
int main(void)
{
	unsigned cases=0;
	for (unsigned n=1; n<=8; n++) {
		for (u64 m=1; m<(1ULL<<n)-1; m++) {
			if (__builtin_popcountll(m)<2)
				continue;
			mask_case(n,m);
			cases++;
		}
	}
	CHECK(cases==459);
	mask_case(32, (1ULL<<31)|1);
	mask_case(33, (1ULL<<32)|1);
	mask_case(64, (1ULL<<63)|(1ULL<<37)|1);
	puts("progress: 459 partial masks + 32, 33 and 64 CPU boundaries");
}
