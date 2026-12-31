// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <err.h>
#include <errno.h>
#include <sched.h>
#include <stddef.h>
#include <stdio.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { WORKERS = 4, ROUNDS = 64, CPUS = 8 };
static const unsigned int masks[] = { 0x03, 0x0c, 0x40, 0x30, 0xff, 0x03, 0xf0 };

static void run(unsigned int worker)
{
	for (unsigned int round = 0; round < ROUNDS; round++) {
		for (size_t j = 0; j < sizeof(masks) / sizeof(masks[0]); j++) {
			unsigned int bits = (masks[j] << worker) | (masks[j] >> (CPUS - worker));
			struct timespec left = { .tv_nsec = 500000 };
			cpu_set_t want, got;
			int cpu;

			CPU_ZERO(&want);
			for (unsigned int cpu = 0; cpu < CPUS; cpu++) {
				if (bits & (1U << cpu))
					CPU_SET(cpu, &want);
			}
			if (sched_setaffinity(0, sizeof(want), &want))
				err(1, "set affinity worker %u round %u step %zu", worker, round, j);
			while (nanosleep(&left, &left)) {
				if (errno != EINTR)
					err(1, "sleep worker %u round %u step %zu", worker, round, j);
			}
			if (sched_getaffinity(0, sizeof(got), &got))
				err(1, "get affinity worker %u round %u step %zu", worker, round, j);
			cpu = sched_getcpu();
			if (cpu < 0 || cpu >= CPUS || !CPU_EQUAL(&got, &want) || !CPU_ISSET(cpu, &want))
				errx(1, "wrong affinity worker %u round %u step %zu on CPU %d", worker, round, j, cpu);
		}
	}
}

int main(void)
{
	pid_t children[WORKERS];
	for (unsigned int i = 0; i < WORKERS; i++) {
		children[i] = fork();
		if (children[i] < 0)
			err(1, "fork worker %u", i);
		if (!children[i]) {
			run(i);
			_exit(0);
		}
	}
	for (unsigned int i = 0; i < WORKERS; i++) {
		int status;
		pid_t pid;

		do {
			pid = waitpid(children[i], &status, 0);
		} while (pid < 0 && errno == EINTR);
		if (pid != children[i] || !WIFEXITED(status) || WEXITSTATUS(status))
			errx(1, "rebind worker %u did not finish successfully", i);
		printf("REBIND-WORKER %u %zu\n", i, ROUNDS * (sizeof(masks) / sizeof(masks[0])));
	}
	return 0;
}
