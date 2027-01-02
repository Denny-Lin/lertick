/* SPDX-License-Identifier: GPL-2.0-only */
#define _GNU_SOURCE
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <errno.h>
#include <sched.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "lag.h"

static __u64 now(void)
{
	struct timespec t;
	if (clock_gettime(CLOCK_MONOTONIC, &t))
		return 0;
	return t.tv_sec * 1000000000ULL + t.tv_nsec;
}

/* Open only the unique observer map of this trial. */
static int locate(__u32 *id)
{
	int fd = -1;
	__u32 k = 0;

	while (!bpf_map_get_next_id(k, &k)) {
		struct bpf_map_info m = {};
		__u32 len = sizeof(m);
		int f = bpf_map_get_fd_by_id(k);

		if (f < 0) {
			if (errno == ENOENT)
				continue;
			return -1;
		}
		if (bpf_map_get_info_by_fd(f, &m, &len))
			return -1;
		if (!strcmp(m.name, "fc_posstat")) {
			if (fd != -1 || m.type != BPF_MAP_TYPE_HASH ||
			    m.max_entries != 20 || m.key_size != 4 ||
			    m.value_size != sizeof(struct lag_record))
				return -1;
			fd = f;
			*id = m.id;
		} else {
			close(f);
		}
	}
	return errno == ENOENT ? fd : -1;
}

/* Cross each CPU after the time gate to finish preemption-disabled
 * callbacks that may already have sampled a timestamp before it. */
static int drain(void)
{
	cpu_set_t one;

	for (int cpu = 0; cpu < 4; cpu++) {
		CPU_ZERO(&one);
		CPU_SET(cpu, &one);
		if (sched_setaffinity(0, sizeof(one), &one) || sched_getcpu() != cpu)
			return -1;
	}
	return 0;
}

int main(int argc, char **argv)
{
	struct lag_record r = {};
	__u32 tid[20], tgid[20], id = 0;
	__u64 start, end, t;
	struct timespec until;
	int fd, rc;

	if (argc != 21 || libbpf_num_possible_cpus() != 4 ||
	    (fd = locate(&id)) < 0 || !id)
		return 2;
	start = now();
	if (!start)
		return 3;
	start += 50000000;
	end = start + 8000000000ULL;
	r.begin = start;
	r.end = end;
	for (int i = 0; i < 20; i++) {
		char extra;

		if (strspn(argv[i+1], "0123456789:") != strlen(argv[i+1]) ||
		    sscanf(argv[i+1], "%7u:%7u%c", &tid[i], &tgid[i], &extra) != 2 ||
		    !tid[i] || !tgid[i])
			return 4;
		r.tgid = tgid[i];
		if (bpf_map_update_elem(fd, &tid[i], &r, BPF_NOEXIST))
			return 5;
	}
	t = now();
	if (!t || t >= start)
		return 6;
	until.tv_sec = end/1000000000ULL;
	until.tv_nsec = end%1000000000ULL;
	do {
		rc = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &until, NULL);
	} while (rc == EINTR);
	if (rc || now() < end || drain())
		return 7;
	printf("{\"start\":%llu,\"stop\":%llu,\"id\":%u,\"tasks\":[", start,end,id);
	for (int i = 0; i < 20; i++) {
		if (bpf_map_lookup_elem(fd, &tid[i], &r) || r.tgid != tgid[i] ||
		    r.begin != start || r.end != end)
			return 8;
		printf("%s{\"tid\":%u,\"tgid\":%u,\"errors\":%llu,\"pending\":%llu,"
		       "\"index\":%llu,\"bins\":[", i ? "," : "", tid[i],tgid[i],
		       r.errors,r.at,r.bin);
		for (int b = 0; b < 4; b++) {
			const struct lag_bin *v = &r.bins[b];

			printf("%s[%llu,%llu,%llu,%llu,%llu]", b ? "," : "",
			       v->wakes,v->runs,v->ns,v->ge100,v->peak);
		}
		printf("]}");
	}
	puts("]}");
	close(fd);
	return 0;
}
