#include "capacity.h"
#include <inttypes.h>
#include <stdio.h>
int main(int argc, char **argv) {
    if (argc != 3) return 64;
    Memory mem;
    probe_linux(&mem, argv[1], argv[2]);
    printf("%d %d %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",mem.limits_complete,
           mem.available_known,mem.installed,mem.host_available,mem.effective);
    return 0;
}
