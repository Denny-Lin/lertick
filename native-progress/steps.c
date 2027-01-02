// SPDX-License-Identifier: GPL-2.0-only
#define main original_main
#include "walk-check.c"
#undef main

static u32 cases;

static u64 observe(u32 list)
{
	u64 v;

	iterators=recorded=host_state_lookups=0;
	host_stats[LERTICK_STAT_PROGRESS_READS]=0;
	recording=true;
	v=list_progress(list);
	recording=false;
	CHECK(host_stats[LERTICK_STAT_PROGRESS_READS]==1 && !host_errors);
	++cases;
	return v;
}

static void controls(void)
{
	reset(4);
	observe(LIST_ALL);
	CHECK_ID(80,iterators==(TRIAL ? 0U : 1U));
	host_cs[2].z[LIST_ALL]=3*Q;
	CHECK_ID(81,observe(LIST_ALL)==T0+3*Q);
	CHECK_ID(82,recorded==4 && order_log[0]==0 && order_log[3]==3);
	reset(9);
	host_cs[8].h+=Q;
	CHECK_ID(83,observe(LIST_ALL)==T0+Q && recorded==9 && iterators==1);
	reset(4);
	host_cs[1].visible[0]=2;
	host_cs[1].h+=Q;
	host_cs[2].h+=5*Q;
	CHECK_ID(84,observe(1)==T0+Q && iterators==1);
}

/* Make every CPU uniquely furthest once, including across wrap.
 * All deltas are much smaller than the signed comparison half-range. */
static void check(u32 n)
{
	reset(n);
	for (int wrap=0; wrap<2; ++wrap) {
		u64 start=wrap ? ~0ULL-5*Q : T0;

		for (u32 leader=0; leader<n; ++leader) {
			for (u32 i=0; i<n; ++i) {
				host_cs[i].h=start+(i%4)*Q;
				host_cs[i].z[LIST_ALL]=i==leader ? 7*Q : 0;
			}
			CHECK(observe(LIST_ALL)==start+(leader%4+7)*Q);
			CHECK(recorded==n && host_state_lookups==n);
			CHECK(iterators==((TRIAL && n<=8) ? 0U : 1U));
			for (u32 i=0; i<n; ++i)
				CHECK(order_log[i]==i);
		}
	}
	CHECK(observe(LIST_ONE+n-1)==host_cs[n-1].h);
	CHECK(iterators==0 && recorded==1 && order_log[0]==n-1);
	host_no_state=true;
	CHECK(!observe(LIST_ALL) && recorded==n);
}

int main(void)
{
	controls();
	for (u32 n=1; n<=17; ++n)
		check(n);
	u32 extra[]={31,32,63,64,65,256,1024};
	for (unsigned i=0; i<sizeof(extra)/sizeof(extra[0]); ++i)
		check(extra[i]);
	CHECK(cases==3428);
	printf("progress cases %u fast %d\n",cases,TRIAL);
	return 0;
}
