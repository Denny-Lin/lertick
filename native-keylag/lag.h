/* SPDX-License-Identifier: GPL-2.0-only */
/* Four bins by the wake key versus floor(progress / Q) * Q.
 * 0: clamped behind, 1: behind without clamp, 2: level, 3: ahead. */
struct lag_bin {
	unsigned long long wakes, runs, ns, ge100, peak;
};

struct lag_record {
	unsigned long long begin, end, at, key, bin, errors, tgid;
	struct lag_bin bins[4];
};

static inline __attribute__((always_inline)) void
note_lag(struct lag_record *r, unsigned long long now, unsigned long long key,
	 unsigned long long floor_key, int clamped)
{
	unsigned int b = key < floor_key ? (clamped ? 0 : 1) :
					  (key == floor_key ? 2 : 3);

	if (now < r->begin || now >= r->end)
		return;
	if (r->at || (clamped && b)) {
		r->errors++;
		return;
	}
	r->at = now;
	r->key = key;
	r->bin = b;
	r->bins[b].wakes++;
}

static inline __attribute__((always_inline)) void
finish_lag(struct lag_record *r, unsigned long long now, unsigned long long key)
{
	unsigned long long dt, b;
	struct lag_bin *bin;

	if (!r->at || now >= r->end)
		return;
	b = r->bin;
	if (b >= 4 || now < r->at || key != r->key) {
		r->errors++;
		return;
	}
	bin = &r->bins[b];
	dt = now - r->at;
	r->at = 0;
	bin->runs++;
	bin->ns += dt;
	if (dt >= 100000)
		bin->ge100++;
	if (dt > bin->peak)
		bin->peak = dt;
}
