/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <string.h>
#include "wait.h"

static struct record rec;
static void pair(__u32 tid, __u32 group, __u32 in_map, __u32 waker,
                 __u32 old, __u32 target, __u32 run, __u64 wait)
{
        out_event(&rec, rec.outs + 1, old, 1);
        issuer_event(&rec, waker, tid, group, in_map);
        waking_event(&rec, 100);
        wake_event(&rec, 110, rec.outs, target, 0);
        in_event(&rec, 110 + wait, rec.outs, run);
}

int main(void)
{
        rec.tgid = rec.client = 30;
        issuer_event(&rec, 0, 11, 11, 11);
        waking_event(&rec, 1);
        wake_event(&rec, 2, 0, 0, 0);
        in_event(&rec, 100002, 0, 1);
        assert(rec.unknown_run == 1 && rec.unknown_late == 1 && !rec.prior);
        pair(11,11,11, 1,0,1,1, 99999); /* first, kept new target */
        assert(rec.route[29] == 1 && !rec.late[29]);
        issuer_event(&rec, 3, 24, 24, 24);
        waking_event(&rec, 10);
        wake_event(&rec, 11, rec.outs, 3, 1);
        assert(rec.running == 1 && rec.prior == 11);
        pair(11,11,11, 2,1,2,1, 100000); /* same, switch back */
        assert(rec.route[43] == 1 && rec.late[43] == 1);
        pair(23,23,23, 3,1,2,0, 50); /* changed, third CPU */
        assert(rec.route[55] == 1 && !rec.late[55]);
        pair(31,30,30, 2,0,0,3, 1); /* same role */
        assert(rec.route[6] == 1 && !rec.prior);
        pair(23,23,23, 3,3,3,3, 1);
        assert(rec.route[24] == 1 && rec.prior == 23);
        pair(11,11,12, 3,3,3,3, 1); /* TGID mismatch */
        assert(rec.route[8] == 1 && !rec.prior && !rec.bad);
        rec.tgid = 11;
        pair(31,30,30, 0,1,0,0, 110000);
        assert(rec.route[29] == 2 && rec.late[29] == 1 && rec.prior == 31);
        pair(30,30,30, 0,1,0,0, 110000); /* same TGID, changed TID */
        assert(rec.route[61] == 1 && rec.late[61] == 1 && !rec.bad);
        pair(32,30,0, 1,1,1,1, 0);
        assert(rec.route[8] == 2 && !rec.prior && !rec.bad);
        pair(32,30,30, 4,1,1,1, 0);
        assert(rec.bad == 1);
        for (int a=0; a<4; a++)
                for (int b=0; b<4; b++)
                        for (int c=0; c<4; c++)
                                for (int w=0; w<4; w++) {
                                        memset(&rec,0,sizeof(rec));
                                        rec.tgid = rec.client = 30;
                                        pair(11,11,11, w,a,b,c, 100000);
                                        int offset = a == b ? (a == c ? 0 : 6)
                                                     : a == c ? 3 : b == c ? 5 : 7;
                                        int want = 16 + offset + (w == b ? 8 : 0);
                                        for (int i=0; i<64; i++)
                                                assert(rec.route[i] == (i == want) &&
                                                       rec.late[i] == (i == want));
                                        assert(!rec.bad && !rec.misses);
                                }
        return 0;
}
