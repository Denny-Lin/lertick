/* SPDX-License-Identifier: GPL-2.0-only */
#include <sched.h>

enum { HW_CPUS = 4, HW_UNAVAILABLE = 77 };
static const struct hw_event {
	const char *name;
	uint64_t config;
	bool kernel;
} hw_events[] = {
	{ "user_cycles", PERF_COUNT_HW_CPU_CYCLES, false },
	{ "user_instructions", PERF_COUNT_HW_INSTRUCTIONS, false },
	{ "kernel_cycles", PERF_COUNT_HW_CPU_CYCLES, true },
	{ "kernel_instructions", PERF_COUNT_HW_INSTRUCTIONS, true },
};
enum { HW_EVENTS = sizeof(hw_events) / sizeof(hw_events[0]) };

static bool hw_open(int fds[HW_CPUS][HW_EVENTS])
{
	for (int cpu = 0; cpu < HW_CPUS; cpu++) {
		for (int event = 0; event < HW_EVENTS; event++) {
			const struct hw_event *desc = &hw_events[event];
			struct perf_event_attr attr = {
				.type = PERF_TYPE_HARDWARE,
				.size = sizeof(attr),
				.config = desc->config,
				.disabled = event == 0,
				.exclude_user = desc->kernel,
				.exclude_kernel = !desc->kernel,
				.exclude_hv = 1,
				.read_format = PERF_FORMAT_TOTAL_TIME_ENABLED |
					       PERF_FORMAT_TOTAL_TIME_RUNNING,
			};
			int leader = event ? fds[cpu][0] : -1;
			int fd = syscall(SYS_perf_event_open, &attr, -1, cpu, leader,
					 PERF_FLAG_FD_CLOEXEC);

			if (fd < 0) {
				printf("PMU-OPEN-ERROR %d %s %d\n", cpu, desc->name, errno);
				return false;
			}
			fds[cpu][event] = fd;
		}
	}
	return true;
}

static void hw_toggle(int fds[HW_CPUS][HW_EVENTS], bool enable)
{
	unsigned long action = enable ? PERF_EVENT_IOC_ENABLE : PERF_EVENT_IOC_DISABLE;

	for (int cpu = 0; cpu < HW_CPUS; cpu++)
		if (ioctl(fds[cpu][0], action, PERF_IOC_FLAG_GROUP))
			err(1, "%s hardware group on CPU %d", enable ? "enable" : "disable", cpu);
}

static bool hw_report(int fds[HW_CPUS][HW_EVENTS], uint64_t elapsed, const char *phase)
{
	bool usable = elapsed >= 1000000;

	for (int cpu = 0; cpu < HW_CPUS; cpu++) {
		for (int event = 0; event < HW_EVENTS; event++) {
			struct reading result;

			if (read(fds[cpu][event], &result, sizeof(result)) != (ssize_t)sizeof(result))
				err(1, "read %s on CPU %d", hw_events[event].name, cpu);
			printf("PMU-%s %d %s %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
			       phase, cpu, hw_events[event].name, result.value,
			       result.enabled, result.running);
			if (!result.value || !result.running || result.running > result.enabled ||
			    result.enabled - result.running > result.enabled / 200 ||
			    result.enabled < elapsed - elapsed / 50 || result.enabled > elapsed)
				usable = false;
		}
		for (int event = HW_EVENTS - 1; event >= 0; event--)
			close(fds[cpu][event]);
	}
	printf("PMU-%s-WALL %" PRIu64 "\n", phase, elapsed);
	return usable;
}

static int hw_probe(void)
{
	int fds[HW_CPUS][HW_EVENTS];
	uint64_t begin;
	volatile uint64_t user_work = 1;

	if (!hw_open(fds))
		return HW_UNAVAILABLE;
	begin = now_ns();
	hw_toggle(fds, true);
	for (int cpu = 0; cpu < HW_CPUS; cpu++) {
		cpu_set_t mask;

		CPU_ZERO(&mask);
		CPU_SET(cpu, &mask);
		if (sched_setaffinity(0, sizeof(mask), &mask))
			err(1, "pin PMU preflight to CPU %d", cpu);
		for (unsigned int i = 0; i < 80000; i++) {
			user_work = user_work * 3 + i;
			syscall(SYS_gettid);
		}
	}
	hw_toggle(fds, false);
	return hw_report(fds, now_ns() - begin, "PREFLIGHT") ? 0 : HW_UNAVAILABLE;
}
