// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <err.h>
#include <errno.h>
#include <inttypes.h>
#include <linux/perf_event.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

static const struct event {
	const char *name;
	uint64_t config;
} events[] = {
	{ "cycles", PERF_COUNT_HW_CPU_CYCLES },
	{ "instructions", PERF_COUNT_HW_INSTRUCTIONS },
	{ "cache-references", PERF_COUNT_HW_CACHE_REFERENCES },
	{ "cache-misses", PERF_COUNT_HW_CACHE_MISSES },
};

static void exercise(volatile uint64_t *memory, size_t lines)
{
	for (unsigned int pass = 0; pass < 4; pass++) {
		for (size_t line = 0; line < lines; line++) {
			/* Odd stride visits each line once in this power-of-two area. */
			size_t index = (line * 4093) & (lines - 1);

			memory[index * 8]++;
			if (!(line & 63))
				syscall(SYS_gettid);
		}
	}
}

static uint64_t now_ns(void)
{
	struct timespec ts;

	if (clock_gettime(CLOCK_MONOTONIC, &ts))
		err(2, "clock_gettime");
	return (uint64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}

static void measure(const struct event *event, unsigned int cpu, int kernel,
		    volatile uint64_t *memory, size_t lines)
{
	struct perf_event_attr attr = {
		.type = PERF_TYPE_HARDWARE,
		.size = sizeof(attr),
		.config = event->config,
		.disabled = 1,
		.exclude_user = kernel,
		.exclude_kernel = !kernel,
		.exclude_hv = 1,
		.read_format = PERF_FORMAT_TOTAL_TIME_ENABLED | PERF_FORMAT_TOTAL_TIME_RUNNING,
	};
	const char *mode = kernel ? "kernel" : "user";
	const char *status = "ok";
	uint64_t value[3];
	uint64_t start, end, elapsed;
	int fd;
	ssize_t bytes;

	fd = syscall(SYS_perf_event_open, &attr, -1, cpu, -1, PERF_FLAG_FD_CLOEXEC);
	if (fd < 0) {
		printf("EVENT %u %s %s open-error %d\n", cpu, mode, event->name, errno);
		return;
	}
	start = now_ns();
	if (ioctl(fd, PERF_EVENT_IOC_ENABLE, 0))
		err(2, "enable %s %s on CPU %u", mode, event->name, cpu);
	exercise(memory, lines);
	if (ioctl(fd, PERF_EVENT_IOC_DISABLE, 0))
		err(2, "disable %s %s on CPU %u", mode, event->name, cpu);
	end = now_ns();
	if (end <= start || end - start > UINT64_C(120000000000))
		errx(2, "invalid event clock on CPU %u", cpu);
	elapsed = end - start;
	bytes = read(fd, value, sizeof(value));
	if (bytes != (ssize_t)sizeof(value))
		errx(2, "incomplete %s %s counter on CPU %u", mode, event->name, cpu);
	if (close(fd))
		err(2, "close event");
	if (!value[0] || !value[1] || !value[2] || value[2] > value[1] ||
	    value[1] - value[2] > value[1] / 200 || elapsed < 1000000 ||
	    value[1] < elapsed - elapsed / 4 || value[1] > elapsed + elapsed / 4)
		status = "unusable";
	printf("EVENT %u %s %s %s %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
	       cpu, mode, event->name, status, value[0], value[1], value[2], elapsed);
}

int main(void)
{
	const size_t lines = 1U << 19;
	volatile uint64_t *memory;
	const unsigned int cpus[] = { 0, 1, 2, 3 };

	memory = calloc(lines, 64);
	if (!memory)
		err(2, "allocate probe area");
	for (size_t i = 0; i < sizeof(cpus) / sizeof(cpus[0]); i++) {
		cpu_set_t mask;
		unsigned int cpu = cpus[i];

		CPU_ZERO(&mask);
		CPU_SET(cpu, &mask);
		if (sched_setaffinity(0, sizeof(mask), &mask))
			err(2, "pin probe on CPU %u", cpu);
		for (size_t j = 0; j < sizeof(events) / sizeof(events[0]); j++) {
			measure(&events[j], cpu, 0, memory, lines);
			measure(&events[j], cpu, 1, memory, lines);
		}
	}
	free((void *)memory);
	puts("PMU-PROBE-DONE");
	return 0;
}
