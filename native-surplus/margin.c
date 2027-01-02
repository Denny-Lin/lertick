// SPDX-License-Identifier: GPL-2.0-only
#define main original_main
#include "cw-check.c"
#undef main

static u64 choose(int cpu, int remote, int local, int other, int dk, int da,
		  int extra, bool partial)
{
	int id=0;
	reset(4);
	for (int c=0; c<4; c++) {
		int size=c==cpu ? local : c==remote ? other : c==(cpu^2) ? extra : 0;
		for (int j=0; j<size; ++j) {
			struct task_struct *t=make(id++,15,c,100);
			u64 key=T0+Q*(4+(c==remote ? dk : 0)+j);
			host_insert(t,PREFERRED_DSQ(c),Q,key);
			t->scx.runnable_at=100+(c==remote ? da : 0);
		}
	}
	if (partial)
		unsure_dsq=PREFERRED_DSQ(remote);
	return earliest_queue(cpu,0,0,partial);
}

int main(void)
{
	int cases=0, changes=0;
	const u64 local=PREFERRED_DSQ(0), next=PREFERRED_DSQ(1);
	CHECK_ID(80,choose(0,1,1,3,0,0,0,false)==(TRIAL ? next : local));
	CHECK_ID(81,choose(0,1,2,3,0,0,0,false)==local);
	CHECK_ID(82,choose(0,1,1,3,0,1,0,false)==local);
	CHECK_ID(83,choose(0,1,1,3,1,0,0,false)==local);
	CHECK_ID(84,choose(0,2,1,3,0,0,0,false)==local);

	/* CPU 0 has already beaten local CPU 2 on key. CPU 3 is tied
	 * with 0. Its length cannot displace a remote winner. */
	reset(4);
	for (int i=0; i<5; ++i) {
		int c=i==0 ? 2 : i==1 ? 0 : 3;
		host_insert(make(i,15,c,100),PREFERRED_DSQ(c),Q,T0+(c==2 ? 2*Q : Q));
	}
	CHECK_ID(85,earliest_queue(2,0,0,false)==PREFERRED_DSQ(0));
	for (int c=0; c<4; ++c) {
		int remote=c^1;
		for (int here=1; here<=4; ++here)
		for (int peer=1; peer<=5; ++peer)
		for (int key=-1; key<=1; ++key)
		for (int age=-1; age<=1; ++age)
		for (int extra=0; extra<=4; ++extra) {
			bool earlier=key<0 || (key==0 && age<0);
			bool help=key==0 && age==0 && peer>=here+2 && TRIAL;
			int best=earlier || help ? remote : c;
			CHECK(choose(c,remote,here,peer,key,age,extra,false)==PREFERRED_DSQ(best));
			CHECK(host_found.raw==T0+Q*(4+(best==remote ? key : 0)));
			CHECK(!host_errors);
			changes+=help;
			cases++;
		}
		CHECK(choose(c,remote,1,4,0,0,0,true)==PREFERRED_DSQ(c));
		reset(4);
		struct task_struct *first=NULL;
		for (int i=0; i<4; ++i) {
			int owner=i ? remote : c;
			struct task_struct *t=make(i,15,owner,100);
			host_insert(t,PREFERRED_DSQ(owner),Q,T0+Q);
			if (i==TRIAL)
				first=t;
		}
		CHECK(!schedule_cpu(c) && curr[c]==first && !host_errors);
	}
	CHECK(cases==3600 && changes==TRIAL*120);
	printf("pairs %d switches %d\n",cases,changes);
	return 0;
}
