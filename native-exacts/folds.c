// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>

typedef uint32_t u32;
typedef uint64_t u64;
typedef int32_t s32;
#define __noinline __attribute__((noinline))
#ifndef __always_inline
#define __always_inline inline
#endif
#define bpf_map_lookup_elem(map,key) (*(key) ? 0 : &sample)
#define bpf_for(i,b,e) for ((i)=(b); (i)<(e); ++(i))
#define time_before(a,b) ((int64_t)((a)-(b)) < 0)
#define VTIME_UNSURE 1ULL
#define PREFERRED_DSQ(cpu) ((2ULL << 32) | (u32)(cpu))
static const u64 keys[]={0,1,10,10,11,11,10};
static const u64 ages[]={0,0,7,8,7,8,7};
static u32 heads[4], reads[4];
static u32 expected_owner;

static u64 earliest_allowed(u64 dsq, s32 cpu, u64 *at)
{
	u32 i=(u32)dsq;
	assert(dsq==PREFERRED_DSQ(i) && i<4 && (u32)cpu==expected_owner);
	u32 j=heads[i];
	++reads[i];
	if (j==6 && reads[i]==1)
		return 1;
	*at=ages[j];
	return keys[j];
}

struct scan;
static void weigh_head(struct scan *,u64,u64,u64,u32,s32,bool);
#include "probe.h"
static void weigh_head(struct scan *sc,u64 dsq,u64 raw,u64 at,u32 list,s32 cpu,bool whole)
{
	assert(list==101 && (u32)cpu==expected_owner);
	sc->dsq=dsq;
	sc->raw=raw;
	sc->at=at;
	sc->left_out=!whole;
}

static void check(u32 owner,bool last)
{
	struct scan sc={.last=last};
	expected_owner=owner;
	for (int i=0; i<4; ++i)
		reads[i]=0;
	weigh_all(&sc,101,owner,4);
	u32 order[4]={owner}, n=1, selected=owner;
	for (u32 j=0; j<4; ++j)
		if (j!=owner)
			order[n++]=j;
	u64 min=UINT64_MAX, oldest=UINT64_MAX;
	bool partial=false;
	for (u32 j=0; j<4; ++j) {
		u32 h=heads[order[j]];
		bool unstable=h==1 || h==6;
		assert(reads[order[j]]==(last && unstable ? 2u : 1u));
		if (unstable && !last) {
			assert(sc.raw==1 && sc.dsq==PREFERRED_DSQ(order[j]));
			for (++j; j<4; ++j)
				assert(!reads[order[j]]);
			return;
		}
		if (h==1)
			partial=true;
		if (h<2)
			continue;
		if (keys[h]<min || (keys[h]==min && ages[h]<oldest)) {
			selected=order[j];
			min=keys[h];
			oldest=ages[h];
		}
	}
	assert(sc.left_out==partial);
	if (min==UINT64_MAX) {
		assert(sc.raw==0);
		return;
	}
	assert(sc.dsq==PREFERRED_DSQ(selected) && sc.raw==min && sc.at==oldest);
	u32 equal=0, exact=0;
	for (u32 i=0; i<4; ++i) {
		u32 h=heads[i];
		equal+=keys[h]==min;
		exact+=keys[h]==min && ages[h]==oldest;
	}
	u32 slot=exact>1 ? 2 : equal>1;
	if (selected!=owner) {
		u64 local=keys[heads[owner]];
		slot+=local==0 ? 3 : local>min ? 6 : 9;
	}
	assert(sc.observed==(partial ? 12 : slot));
}
int main(void)
{
	_Static_assert(sizeof(sample)==48*sizeof(u64),"map shape");
	for (u32 p=0; p<2401; p++) {
		u32 a=p;
		for (u32 j=0; j<4; ++j) {
			heads[j]=a%7;
			a/=7;
		}
		for (u32 j=0; j<4; ++j) {
			check(j,false);
			check(j,true);
		}
	}
	assert(tied(UINT64_MAX-10,7,10,7,2)==2);
	assert(tied(10,7,UINT64_MAX-10,7,2)==0);
	assert(tied(10,7,10,UINT64_MAX-10,2)==1);
	for (int i=0; i<14; ++i) {
		for (int j=0; j<=i; ++j) {
			record_attempt(i,4,1);
			record_attempt(i,3,j==0);
		}
		assert(sample.ok[i]==(u64)i+1 && sample.loss[i]==(u64)i+1);
	}
	record_attempt(14,3,0);
	record_attempt(2,5,0);
	for (u32 i=0; i<3; ++i)
		record_attempt(0,i,1);
	assert(sample.exhausted==15 && sample.invalid==2);
	assert(sample.unsure==1 && sample.empty==1 && sample.prev==1);
	puts("19208 preferred folds, wrap checks and receipt slots passed");
}
