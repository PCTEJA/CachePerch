#include "capacity.h"
#include <stdio.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"failed line %d: %s\n",__LINE__,#x); return 1; } } while (0)
int main(void) {
    const uint64_t gib = UINT64_C(1)<<30;
    Memory m = {.installed=16*gib,.installed_known=true,.host_available=gib,
                .available_known=true,.limits_complete=true};
    apply_ceiling(&m,gib);
    Budget b = {.weights=gib,.kv=gib/4,.scratch=gib/4,.reserve=gib/2};
    uint64_t n;
    CHECK(evaluate_fit(&m,&b,&n)==FIT_LOW && n==2*gib);
    m.host_available=m.effective=2*gib;
    CHECK(evaluate_fit(&m,&b,&n)==FIT_ESTIMATED);
    m.limits_complete=false;
    CHECK(evaluate_fit(&m,&b,&n)==FIT_UNKNOWN);
    apply_ceiling(&m,0);
    CHECK(evaluate_fit(&m,&b,&n)==FIT_LOW);
    b.weights=UINT64_MAX;
    CHECK(evaluate_fit(&m,&b,&n)==FIT_OVERFLOW);
    CHECK(parse_bytes("18446744073709551615",&n) && n==UINT64_MAX);
    CHECK(!parse_bytes("18446744073709551616",&n));
    CHECK(!parse_bytes("-1",&n) && !parse_bytes("1.5",&n) && !parse_bytes("",&n));
    puts("Capacity arithmetic, uncertainty and low-availability checks passed.");
    return 0;
}
