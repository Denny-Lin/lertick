// SPDX-License-Identifier: GPL-2.0
#define _GNU_SOURCE
#include <err.h>
#include <errno.h>
#include <inttypes.h>
#include <linux/perf_event.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define CPUS 8

static const char *const names[] = {
	"sched_waking", "sched_wakeup", "sched_wakeup_new", "sched_switch",
	"sched_migrate_task", "migrate_same_cpu", "migrate_changed_cpu",
#ifdef DELAY_LAB
	"fair_enqueue_delayed", "fair_enqueue_wakeup",
#endif
};
enum { EVENTS = sizeof(names) / sizeof(names[0]) };
enum { MIGRATE = 4, SAME_CPU, CHANGED_CPU, FAIR_DELAYED, FAIR_WAKEUP };

struct reading {
	uint64_t value;
	uint64_t enabled;
	uint64_t running;
};

static uint64_t tracepoint_id(const char *name)
{
	char path[128];
	const char *group = "sched";
	uint64_t id;
	FILE *file;

#ifdef DELAY_LAB
	if (!strcmp(name, names[FAIR_DELAYED]) || !strcmp(name, names[FAIR_WAKEUP])) {
		group = "lertick_delay";
		name = "fair_enqueue";
	}
#endif
	snprintf(path, sizeof(path), "/sys/kernel/tracing/events/%s/%s/id", group, name);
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

static void set_observer(const char *value)
{
	const char *path = "/sys/kernel/debug/sched_origin/period";
	FILE *file = fopen(path, "w");
	unsigned int observed;

	if (!file)
		err(1, "open scheduler observer");
	if (fprintf(file, "%s\n", value) < 0)
		err(1, "set scheduler observer period");
	if (fclose(file))
		err(1, "close scheduler observer control");
	file = fopen(path, "r");
	if (!file)
		err(1, "read scheduler observer control");
	if (fscanf(file, "%u", &observed) != 1 || observed != strtoul(value, NULL, 10))
		errx(1, "scheduler observer period did not match");
	if (fclose(file))
		err(1, "close scheduler observer readback");
}

static void migration_filter(char *filter, size_t size, bool same_cpu)
{
	size_t used = 0;

	for (int cpu = 0; cpu < CPUS; cpu++) {
		int n = snprintf(filter + used, size - used,
				 "%s(orig_cpu == %d && dest_cpu %s %d)", cpu ? " || " : "",
				 cpu, same_cpu ? "==" : "!=", cpu);

		if (n < 0 || (size_t)n >= size - used)
			errx(1, "migration filter length");
		used += n;
	}
}

static void open_counters(int fds[CPUS][EVENTS])
{
	for (size_t i = 0; i < EVENTS; i++) {
		bool split = i == SAME_CPU || i == CHANGED_CPU;
		char filter[512];
		const char *filter_text = NULL;
		struct perf_event_attr attr = {
			.type = PERF_TYPE_TRACEPOINT,
			.size = sizeof(attr),
			.config = tracepoint_id(names[split ? MIGRATE : i]),
			.disabled = !split,
			.read_format = PERF_FORMAT_TOTAL_TIME_ENABLED |
				       PERF_FORMAT_TOTAL_TIME_RUNNING,
		};

		if (split) {
			migration_filter(filter, sizeof(filter), i == SAME_CPU);
			filter_text = filter;
		}
#ifdef DELAY_LAB
		if (i == FAIR_DELAYED)
			filter_text = "enqueue_flags & 32";
		else if (i == FAIR_WAKEUP)
			filter_text = "enqueue_flags & 1";
#endif
		for (int cpu = 0; cpu < CPUS; cpu++) {
			int leader = split ? fds[cpu][MIGRATE] : -1;
			int fd = syscall(SYS_perf_event_open, &attr, -1, cpu, leader,
					 PERF_FLAG_FD_CLOEXEC);

			if (fd < 0)
				err(1, "open %s on CPU %d", names[i], cpu);
			if (filter_text && ioctl(fd, PERF_EVENT_IOC_SET_FILTER, filter_text))
				err(1, "filter %s on CPU %d", names[i], cpu);
			fds[cpu][i] = fd;
		}
		if (filter_text)
			printf("FILTER %s %s\n", names[i], filter_text);
	}
}

static void toggle(int fds[CPUS][EVENTS], bool enable)
{
	unsigned long action = enable ? PERF_EVENT_IOC_ENABLE : PERF_EVENT_IOC_DISABLE;

	for (int cpu = 0; cpu < CPUS; cpu++) {
		for (size_t i = 0; i < EVENTS; i++) {
			if (i == SAME_CPU || i == CHANGED_CPU)
				continue;
			if (ioctl(fds[cpu][i], action, i == MIGRATE ? PERF_IOC_FLAG_GROUP : 0))
				err(1, "%s %s on CPU %d", enable ? "enable" : "disable",
				    names[i], cpu);
		}
	}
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
		}
		for (size_t i = EVENTS; i > 0; i--)
			close(fds[cpu][i - 1]);
	}
}

int main(int argc, char **argv)
{
	int fds[CPUS][EVENTS];
	uint64_t begin = 0, end, ctxt0 = 0, ctxt1;
	pid_t child, waited;
	const char *observer = getenv("SCHED_ORIGIN_PERIOD");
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
	if (observer && (!counted || (strcmp(observer, "127") && strcmp(observer, "131"))))
		errx(2, "invalid observer mode");
	if (counted) {
		open_counters(fds);
		begin = now_ns();
		toggle(fds, true);
		ctxt0 = context_switches();
	}
	if (observer)
		set_observer(observer);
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
	if (observer)
		set_observer("0");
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
