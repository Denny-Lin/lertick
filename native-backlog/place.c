// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
typedef int32_t s32;
typedef uint32_t u32;
typedef uint64_t u64;
#define __noinline __attribute__((noinline))
#define bpf_map_lookup_elem(map,k) (*(k) ? 0 : &sample)
#define bpf_ktime_get_ns() 100ULL
#define PREFERRED_DSQ(cpu) ((2ULL << 32) | (u32)(cpu))
static int q[4], reads;
static s32 scx_bpf_dsq_nr_queued(u64 dsq)
{
	assert(dsq>>32==2 && (u32)dsq<4);
	++reads;
	return q[(u32)dsq];
}
#include "probe.h"

int main(void)
{
	_Static_assert(sizeof(sample)==48*8,"layout");
	const int current[]={1,0,2,1,2,6,3,-1,1,0,1,3,2,1};
	const int task[]={1,3,3,1,1,1,0,0,-1,1,3,1,0,0};
	const int expected[]={0,1,2,3,4,5,6,7,7,2,1,5,6,4};
	for (int kind=0; kind<3; ++kind) {
		for (int i=0; i<14; ++i) {
			q[1]=current[i];
			q[3]=task[i];
			int slot=kind*8+expected[i];
			u64 old=sample.path[slot];
			reads=0;
			note_pressure(kind,1,i==0 ? 1 : 3);
			assert(sample.path[slot]==old+1 && reads==(i ? 2 : 0));
		}
		note_pressure(kind,2,-1);
		assert(sample.path[kind*8+7]==3);
	}
	note_pressure(3,0,1);
	note_pressure(0,4,1);
	for (u32 i=0; i<4; ++i) {
		note_time(i/2,i%2 ? 0 : -1,i+5);
		assert(sample.calls[i]==1 && sample.wall_ns[i]==95-i);
	}
	note_time(2,-1,0);
	assert(sample.invalid==3);
	puts("pressure, missing counts, topology and both search sites checked");
}
