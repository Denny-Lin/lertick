#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <time.h>
#include <unistd.h>

int main(int argc, char **argv)
{
	struct timespec now;
	long hz;

	if (argc != 3)
		return 2;
	hz = sysconf(_SC_CLK_TCK);
	if (hz <= 0 || clock_gettime(CLOCK_MONOTONIC, &now)) {
		perror("profile clock");
		return 1;
	}
	printf("PROFILE-CLOCK %s %s %lld%09ld %ld\n",
	       argv[1], argv[2], (long long)now.tv_sec, now.tv_nsec, hz);
	return 0;
}
