/* SPDX-License-Identifier: GPL-2.0-only */
#define _GNU_SOURCE
#include <sched.h>
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <stdio.h>
#include <time.h>
#include <errno.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include "wait.h"

static __u64 now(void)
{
	struct timespec t;
	if (clock_gettime(CLOCK_MONOTONIC, &t))
		return 0;
	return t.tv_sec * 1000000000ULL + t.tv_nsec;
}

static int drain(void)
{
	cpu_set_t saved, one;
	int rc = 0;

	if (sched_getaffinity(0, sizeof(saved), &saved))
		return -1;
	/* All three probes run with preemption disabled. Run here once
	 * on each CPU after closing the gate before reading the maps. */
	for (int cpu = 0; cpu < 4; cpu++) {
		CPU_ZERO(&one);
		CPU_SET(cpu, &one);
		if (!CPU_ISSET(cpu, &saved) ||
		    sched_setaffinity(0, sizeof(one), &one) || sched_getcpu() != cpu) {
			rc = -1;
			break;
		}
	}
	return sched_setaffinity(0, sizeof(saved), &saved) ? -1 : rc;
}

static void emit(const struct distribution *d)
{
	printf("[%llu,%llu,%llu", d->count, d->ns, d->max_ns);
	for (int i = 0; i < NBUCKETS; i++)
		printf(",%u", d->bin[i]);
	printf("]");
}

int main(int argc, char **argv)
{
	const char *names[] = {"start_wake", "ready_task", "switch_tasks"};
	struct bpf_link *links[3] = {};
	struct bpf_object *obj;
	struct record r;
	__u32 ids[20], zero = 0, flag = 1, client = 0;
	__u64 start, stop;
	int fd, gatefd, rc = 1;

	if (argc != 21 || libbpf_num_possible_cpus() != 4)
		return 2;
	obj = bpf_object__open_file("wait.bpf.o", NULL);
	if (!obj || libbpf_get_error(obj))
		return 3;
	if (bpf_object__load(obj))
		goto out;
	fd = bpf_object__find_map_fd_by_name(obj, "times");
	gatefd = bpf_object__find_map_fd_by_name(obj, "gate");
	if (fd < 0 || gatefd < 0)
		goto out;
	for (int i = 0; i < 20; i++) {
		char extra;
		memset(&r, 0, sizeof(r));
		if (strspn(argv[i+1], "0123456789:") != strlen(argv[i+1]) ||
		    sscanf(argv[i+1], "%7u:%7u%c", &ids[i], &r.tgid, &extra) != 2 ||
		    !ids[i] || !r.tgid)
			goto out;
		if (!i)
			client = r.tgid;
		r.client = client;
		if ((i < 4) != (r.tgid == client) || bpf_map_update_elem(fd, &ids[i], &r, BPF_NOEXIST))
			goto out;
	}
	for (int i = 0; i < 3; i++) {
		struct bpf_program *p = bpf_object__find_program_by_name(obj, names[i]);

		if (!p)
			goto out;
		links[i] = bpf_program__attach(p);
		if (!links[i] || libbpf_get_error(links[i]))
			goto out;
	}
	start = now();
	if (!start || bpf_map_update_elem(gatefd, &zero, &flag, BPF_ANY))
		goto out;
	struct timespec left = {8, 0};
	while (nanosleep(&left, &left))
		if (errno != EINTR)
			goto out;
	if (bpf_map_update_elem(gatefd, &zero, &zero, BPF_ANY))
		goto out;
	stop = now();
	if (!stop || stop <= start)
		goto out;
	if (drain())
		goto out;
	printf("{\"start\":%llu,\"stop\":%llu,\"tasks\":[", start, stop);
	for (int i = 0; i < 20; i++) {
		if (bpf_map_lookup_elem(fd, &ids[i], &r))
			goto out;
		printf("%s{\"tid\":%u,\"tgid\":%u", i ? "," : "", ids[i], r.tgid);
#define FIELD(f) printf(",\"" #f "\":%llu", r.f)
		FIELD(starts); FIELD(wakes); FIELD(running); FIELD(boundary);
		FIELD(ins); FIELD(outs); FIELD(misses); FIELD(bad);
		FIELD(waking); FIELD(ready); FIELD(target_change); FIELD(run_change);
		FIELD(net_change); FIELD(known_cpu);
		FIELD(unknown_run); FIELD(unknown_late);
#undef FIELD
		printf(",\"client\":%u,\"route\":[", r.client);
		for (int j = 0; j < 64; j++)
			printf("%s%llu", j ? "," : "", r.route[j]);
		printf("],\"late\":[");
		for (int j = 0; j < 64; j++)
			printf("%s%llu", j ? "," : "", r.late[j]);
		printf("]");
		printf(",\"activate\":"); emit(&r.activate);
		printf(",\"wait\":"); emit(&r.wait);
		printf(",\"total\":"); emit(&r.total);
		printf("}");
	}
	puts("]}");
	rc = fflush(stdout) || ferror(stdout);
out:
	for (int i = 2; i >= 0; i--)
		if (links[i] && !libbpf_get_error(links[i]))
			bpf_link__destroy(links[i]);
	bpf_object__close(obj);
	return rc;
}
