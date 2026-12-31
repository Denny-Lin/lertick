/* SPDX-License-Identifier: GPL-2.0 */
#define main all_cases
#include "cw-check.c"
#undef main

int main(void)
{
	case_remote_fail();
	return 0;
}
