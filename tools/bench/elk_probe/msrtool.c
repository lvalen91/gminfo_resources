/* msrtool.c -- tiny dependency-free MSR reader for the ELK RAM-probe image.
 *
 * Reads one or more MSRs (given as hex args) from /dev/cpu/0/msr and prints
 * each value. Requires CONFIG_X86_MSR=y (native /dev/cpu/N/msr) OR the
 * out-of-tree msr.ko loaded. Build static so it runs on the musl probe rootfs:
 *     gcc -O2 -static -s msrtool.c -o msrtool
 *
 * Used by the Y175 live-silicon posture probe; see
 * platform/live_silicon_security_probe.md.
 */
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdint.h>

int main(int argc, char **argv)
{
	const char *p = "/dev/cpu/0/msr";
	for (int i = 1; i < argc; i++) {
		unsigned long reg = strtoul(argv[i], 0, 16);
		int f = open(p, O_RDONLY);
		uint64_t v = 0;
		if (f < 0) {
			perror("open /dev/cpu/0/msr");
			return 1;
		}
		if (pread(f, &v, 8, reg) == 8)
			printf("MSR 0x%lx = 0x%016llx\n", reg,
			       (unsigned long long)v);
		else
			printf("MSR 0x%lx = <unreadable/GPfault>\n", reg);
		close(f);
	}
	return 0;
}
