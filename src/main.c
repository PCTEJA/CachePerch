#include "capacity.h"
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

static void usage(void) {
    fputs("cacheperch-preflight --weights-mib N --kv-mib N --scratch-mib N "
          "--gateway-mib N --reserve-mib N\n"
          "All five budgets are required. Use 0 for the gateway with a direct engine.\n"
          "Exit: 0 estimated fit, 2 insufficient, 3 uncertain, 64 invalid input.\n", stderr);
}

static void number_or_null(bool known, uint64_t n) {
    if (known) printf("%" PRIu64, n);
    else fputs("null", stdout);
}

int main(int argc, char **argv) {
    Budget b = {0};
    const char *names[] = {"--weights-mib","--kv-mib","--scratch-mib","--gateway-mib","--reserve-mib"};
    uint64_t *fields[] = {&b.weights,&b.kv,&b.scratch,&b.gateway,&b.reserve};
    bool seen[5] = {false};
    if (argc == 2 && !strcmp(argv[1],"--help")) { usage(); return 0; }
    if (argc != 11) { usage(); return 64; }
    for (int i=1; i<argc; i+=2) {
        int j=0;
        while (j<5 && strcmp(argv[i],names[j])) ++j;
        uint64_t mib;
        if (j==5 || seen[j] || !parse_bytes(argv[i+1],&mib) || mib>UINT64_MAX/1048576) {
            usage(); return 64;
        }
        seen[j]=true;
        *fields[j]=mib*1048576;
    }
    if (!b.weights || !b.reserve) { fputs("Weights and OS reserve must be positive.\n",stderr); return 64; }
    Memory mem;
    probe_host(&mem);
    uint64_t required = 0;
    Fit fit = evaluate_fit(&mem,&b,&required);
    if (fit==FIT_OVERFLOW) { fputs("Budget sum overflows uint64_t.\n",stderr); return 64; }
    const char *label = fit==FIT_LOW ? "insufficient" : fit==FIT_UNKNOWN ? "uncertain" : "estimated_fit";
    printf("{\"status\":\"%s\",\"required_bytes\":%" PRIu64 ",\"os_total_physical_bytes\":",label,required);
    number_or_null(mem.installed_known,mem.installed);
    fputs(",\"host_available_bytes\":",stdout); number_or_null(mem.available_known,mem.host_available);
    fputs(",\"effective_available_upper_bound_bytes\":",stdout); number_or_null(mem.effective_known,mem.effective);
    printf(",\"limits_complete\":%s}\n",mem.limits_complete ? "true" : "false");
    return fit==FIT_LOW ? 2 : fit==FIT_UNKNOWN ? 3 : 0;
}
