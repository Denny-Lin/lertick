// SPDX-License-Identifier: GPL-2.0
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <stdlib.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>

/* Only the two per-CPU arrays of this benchmark. Reject ambiguous names. */
static int emit(const char *name, unsigned rows, unsigned words)
{
	int fd = -1, cpus = libbpf_num_possible_cpus();
	__u32 id = 0, found = 0;
	if (cpus <= 0 || cpus > 128)
		return 1;
	for (;;) {
		struct bpf_map_info m = {};
		__u32 len = sizeof(m);
		if (bpf_map_get_next_id(id, &id))
			break;
		int f = bpf_map_get_fd_by_id(id);
		if (f < 0) {
			if (errno == ENOENT)
				continue;
			return 2;
		}
		if (bpf_map_get_info_by_fd(f, &m, &len))
			return 3;
		if (strcmp(m.name, name)) {
			close(f);
			continue;
		}
		if (fd != -1 || m.type != BPF_MAP_TYPE_PERCPU_ARRAY ||
		    m.max_entries != rows || m.value_size != words*8 || m.key_size != 4)
			return 4;
		fd = f;
		found = m.id;
	}
	if (errno != ENOENT || fd == -1)
		return 5;
	printf("\"%s\":{\"id\":%u,\"data\":[", name, found);
	unsigned long long buf[128 * 48];
	for (__u32 row = 0; row < rows; row++) {
		if (bpf_map_lookup_elem(fd, &row, buf))
			return 6;
		for (int i = 0; i < cpus; i++) {
			printf("%s[", i || row ? "," : "");
			for (unsigned j = 0; j < words; j++)
				printf("%s%llu", j ? "," : "", buf[i*words+j]);
			printf("]");
		}
	}
	printf("]}");
	close(fd);
	return 0;
}

int main(int argc, char **argv)
{
	int r;
	printf("{");
	if ((r = emit("stats", 9, 1)))
		return r;
	if (argc > 1 && !strcmp(argv[1], "diag")) {
		printf(",");
		if ((r = emit("fc_cost", 1, 48)))
			return 10 + r;
	}
	puts("}");
	return 0;
}
