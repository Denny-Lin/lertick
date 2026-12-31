// SPDX-License-Identifier: GPL-2.0
#define _GNU_SOURCE
#include <err.h>
#include <errno.h>
#include <inttypes.h>
#include <linux/perf_event.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define CPUS 8

static const char *const names[] = {
	"sched_waking", "sched_wakeup", "sched_wakeup_new", "sched_switch",
	"sched_migrate_task",
};
enum { EVENTS = sizeof(names) / sizeof(names[0]) };

struct reading {
	uint64_t value;
	uint64_t enabled;
	uint64_t running;
};

static uint64_t tracepoint_id(const char *name)
{
	char path[128];
	uint64_t id;
	FILE *file;

	snprintf(path, sizeof(path), "/sys/kernel/tracing/events/sched/%s/id", name);
	file = fopen(path, "r");
	if (!file)
		err(1, "%s", path);
	if (fscanf(file, "%" SCNu64, &id) != 1 || !id)
		errx(1, "invalid tracepoint ID at %s", path);
	if (fclose(file))
		err(1, "%s", path);
	return id;
}

static uint64_t context_switches(void)
{
	FILE *file = fopen("/proc/stat", "r");
	char line[2048];
	uint64_t count;

	if (!file)
		err(1, "/proc/stat");
	while (fgets(line, sizeof(line), file)) {
		if (sscanf(line, "ctxt %" SCNu64, &count) == 1) {
			if (fclose(file))
				err(1, "/proc/stat");
			return count;
		}
	}
	errx(1, "missing context-switch counter");
}

static uint64_t now_ns(void)
{
	struct timespec now;

	if (clock_gettime(CLOCK_MONOTONIC, &now))
		err(1, "monotonic clock");
	return (uint64_t)now.tv_sec * 1000000000 + now.tv_nsec;
}

static void open_counters(int fds[CPUS][EVENTS])
{
	for (size_t i = 0; i < EVENTS; i++) {
		struct perf_event_attr attr = {
			.type = PERF_TYPE_TRACEPOINT,
			.size = sizeof(attr),
			.config = tracepoint_id(names[i]),
			.disabled = 1,
			.read_format = PERF_FORMAT_TOTAL_TIME_ENABLED |
				       PERF_FORMAT_TOTAL_TIME_RUNNING,
		};

		for (int cpu = 0; cpu < CPUS; cpu++) {
			int fd = syscall(SYS_perf_event_open, &attr, -1, cpu, -1,
					 PERF_FLAG_FD_CLOEXEC);

			if (fd < 0)
				err(1, "open %s on CPU %d", names[i], cpu);
			fds[cpu][i] = fd;
		}
	}
}

static void toggle(int fds[CPUS][EVENTS], bool enable)
{
	unsigned long action = enable ? PERF_EVENT_IOC_ENABLE : PERF_EVENT_IOC_DISABLE;

	for (int cpu = 0; cpu < CPUS; cpu++)
		for (size_t i = 0; i < EVENTS; i++)
			if (ioctl(fds[cpu][i], action, 0))
				err(1, "%s %s on CPU %d", enable ? "enable" : "disable",
				    names[i], cpu);
}

static void report(int fds[CPUS][EVENTS])
{
	for (int cpu = 0; cpu < CPUS; cpu++) {
		for (size_t i = 0; i < EVENTS; i++) {
			struct reading r;

			if (read(fds[cpu][i], &r, sizeof(r)) != (ssize_t)sizeof(r))
				errx(1, "incomplete count for %s on CPU %d", names[i], cpu);
			printf("COUNT %d %s %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
			       cpu, names[i], r.value, r.enabled, r.running);
			close(fds[cpu][i]);
		}
	}
}

int main(int argc, char **argv)
{
	int fds[CPUS][EVENTS];
	uint64_t begin = 0, end, ctxt0 = 0, ctxt1;
	pid_t child, waited;
	bool counted;
	int status;

	if (argc == 2 && !strcmp(argv[1], "--hz")) {
		long hz = sysconf(_SC_CLK_TCK);

		if (hz <= 0)
			errx(1, "invalid clock tick rate");
		return printf("%ld\n", hz) < 0;
	}
	if (argc == 2 && !strcmp(argv[1], "--clock"))
		return printf("%" PRIu64 "\n", now_ns()) < 0;
	if (argc < 3 || (strcmp(argv[1], "clean") && strcmp(argv[1], "counted")))
		errx(2, "usage: sched-count --hz|--clock | clean|counted command [argument ...]");
	counted = !strcmp(argv[1], "counted");
	if (counted) {
		open_counters(fds);
		begin = now_ns();
		toggle(fds, true);
		ctxt0 = context_switches();
	}
	child = fork();
	if (child < 0)
		err(1, "fork workload");
	if (child == 0) {
		execvp(argv[2], argv + 2);
		err(127, "exec %s", argv[2]);
	}
	do {
		waited = waitpid(child, &status, 0);
	} while (waited < 0 && errno == EINTR);
	if (waited < 0)
		err(1, "wait for workload");
	if (counted) {
		ctxt1 = context_switches();
		toggle(fds, false);
		end = now_ns();
		report(fds);
		printf("COUNT-INNER %" PRIu64 " %" PRIu64 "\n", ctxt0, ctxt1);
		printf("COUNT-WALL %" PRIu64 "\n", end - begin);
		if (fflush(stdout))
			err(1, "write counts");
	}
	if (WIFSIGNALED(status))
		errx(1, "workload received signal %d", WTERMSIG(status));
	if (!WIFEXITED(status) || WEXITSTATUS(status))
		errx(1, "workload failed with wait status %d", status);
	return 0;
}
