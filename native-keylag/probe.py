# SPDX-License-Identifier: GPL-2.0-only
"""Generate a measurement-only copy of F. All original ordering decisions remain."""
from pathlib import Path
from hashlib import sha256

def one(s, old, new):
    if s.count(old) != 1:
        raise ValueError(old)
    return s.replace(old, new)

src=Path('src/bpf/main.bpf.c').read_bytes()
if sha256(src).hexdigest()!='de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890':
    raise ValueError('wrong F')

header=Path('native-keylag/lag.h').read_text()
extra=header+"""
struct {
	__uint(type, BPF_MAP_TYPE_HASH);
	__uint(max_entries, 20);
	__type(key, u32);
	__type(value, struct lag_record);
} fc_posstat SEC(".maps");

static __always_inline struct lag_record *lag_for(struct task_struct *p)
{
	u32 tid = p->pid;
	struct lag_record *r = bpf_map_lookup_elem(&fc_posstat, &tid);

	return r && r->tgid == p->tgid ? r : NULL;
}
"""
s=one(src.decode(), 'UEI_DEFINE(uei);', 'UEI_DEFINE(uei);\n'+extra)
s=one(s,'''u64 r = list_progress(list) - slice_ns;

			if (time_before(tctx->pos, r))
				tctx->pos = r;
			vtime = tctx->pos - tctx->pos % slice_ns;''',
        '''u64 r = list_progress(list) - slice_ns;
			bool clamped = time_before(tctx->pos, r);

			if (clamped)
				tctx->pos = r;
			vtime = tctx->pos - tctx->pos % slice_ns;
			if (list == LIST_ALL) {
				struct lag_record *rec = lag_for(p);
				u64 high = r + slice_ns;

				if (rec)
					note_lag(rec, bpf_ktime_get_ns(), vtime,
						 high - high % slice_ns, clamped);
			}''')
s=one(s,'''if (tctx->state == TASK_FRESH)
		tctx->state = TASK_IN;
}''','''if (tctx->state == TASK_FRESH)
		tctx->state = TASK_IN;
	if (tctx->list == LIST_ALL) {
		struct lag_record *rec = lag_for(p);

		if (rec)
			finish_lag(rec, bpf_ktime_get_ns(), p->scx.dsq_vtime);
	}
}''')
Path('result/lag.bpf.c').write_text(s)
