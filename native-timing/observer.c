/* SPDX-License-Identifier: GPL-2.0-only */
#include <bpf/bpf.h>
#include <bpf/btf.h>
#include <bpf/libbpf.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "trace.h"

static const char *const names[] = {"wake", "activate", "pick"};
static const char *const targets[] = {"try_to_wake_up", "ttwu_do_activate", "pick_next_task"};

static int command(const char *expected)
{
	char line[32];

	return fgets(line, sizeof(line), stdin) && !strcmp(line, expected) ? 0 : -1;
}

static uint64_t now(void)
{
	struct timespec t;

	if (clock_gettime(CLOCK_MONOTONIC, &t))
		return 0;
	return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static int capture(const char *path, unsigned phases, bool *ready)
{
	struct bpf_link *links[NR_PHASES][2] = {};
	struct bpf_program *programs[NR_PHASES][2];
	struct phase_stats stats[4];
	struct bpf_object *object = NULL;
	struct btf *btf = NULL;
	bool enabled[NR_PHASES] = {};
	int gate, totals, rc = 1;
	__u32 key = 0, value;
	uint64_t start, stop;

	if (libbpf_num_possible_cpus() != 4)
		goto done;
	btf = btf__load_vmlinux_btf();
	if (!btf || libbpf_get_error(btf))
		goto done;
	object = bpf_object__open_file(path, NULL);
	if (!object || libbpf_get_error(object))
		goto done;
	for (unsigned i = 0; i < NR_PHASES; i++) {
		char name[32];

		enabled[i] = (phases & (1U << i)) &&
			     btf__find_by_name_kind(btf, targets[i], BTF_KIND_FUNC) > 0;
		for (unsigned side = 0; side < 2; side++) {
			snprintf(name, sizeof(name), "%s_%s", names[i], side ? "in" : "out");
			programs[i][side] = bpf_object__find_program_by_name(object, name);
			if (!programs[i][side] || bpf_program__set_autoload(programs[i][side], enabled[i]))
				goto done;
		}
	}
	if (!enabled[WAKE] || bpf_object__load(object))
		goto done;
	gate = bpf_object__find_map_fd_by_name(object, "timing_gate");
	totals = bpf_object__find_map_fd_by_name(object, "timing_totals");
	if (gate < 0 || totals < 0)
		goto done;
	for (unsigned i = 0; i < NR_PHASES; i++) {
		if (!enabled[i])
			continue;
		for (unsigned side = 0; side < 2; side++) {
			links[i][side] = bpf_program__attach_trace(programs[i][side]);
			if (!links[i][side] || libbpf_get_error(links[i][side]))
				goto done;
		}
	}
	for (unsigned i = 0; i < NR_PHASES; i++)
		printf("phase %s %u\n", names[i], (unsigned)enabled[i]);
	puts("ready");
	fflush(stdout);
	*ready = true;
	if (command("start\n"))
		goto done;
	value = 1;
	start = now();
	if (!start || bpf_map_update_elem(gate, &key, &value, BPF_ANY))
		goto done;
	puts("started");
	fflush(stdout);
	if (command("stop\n"))
		goto done;
	value = 0;
	if (bpf_map_update_elem(gate, &key, &value, BPF_ANY))
		goto done;
	stop = now();
	if (stop <= start)
		goto done;
	usleep(50000); /* let already-sampled calls finish with the gate closed */
	printf("interval_ns %" PRIu64 "\n", stop - start);
	for (__u32 i = 0; i < NR_PHASES; i++) {
		if (bpf_map_lookup_elem(totals, &i, stats))
			goto done;
		for (unsigned cpu = 0; cpu < 4; cpu++) {
			struct phase_stats *s = &stats[cpu];

			printf("row %s %u %llu %llu %llu %llu %llu %llu %llu %llu %llu\n",
			       names[i], cpu, s->entries, s->exits, s->sampled, s->kept, s->elapsed_ns,
			       s->context_switched, s->lost, s->successes, s->nested);
		}
	}
	rc = ferror(stdout) != 0;
done:
	for (unsigned i = 0; i < NR_PHASES; i++)
		for (unsigned side = 0; side < 2; side++)
			if (links[i][side] && !libbpf_get_error(links[i][side]))
				bpf_link__destroy(links[i][side]);
	if (object && !libbpf_get_error(object))
		bpf_object__close(object);
	if (btf && !libbpf_get_error(btf))
		btf__free(btf);
	return rc;
}

int main(int argc, char **argv)
{
	const unsigned wake = 1U << WAKE, activation = 1U << ACTIVATE, pick = 1U << PICK;
	const unsigned attempts[] = {wake | activation | pick, wake | pick, wake | activation, wake};
	bool ready = false;
	int rc;

	if (argc != 2)
		return 2;
	for (unsigned i = 0; i < sizeof(attempts) / sizeof(attempts[0]); i++) {
		rc = capture(argv[1], attempts[i], &ready);
		if (!rc || ready)
			return rc;
		fprintf(stderr, "Could not attach phase mask %u\n", attempts[i]);
	}
	return 1;
}
