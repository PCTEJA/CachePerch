#include "capacity.h"

bool parse_bytes(const char *text, uint64_t *value) {
    uint64_t n = 0;
    if (!text || !*text) return false;
    for (const char *s = text; *s; ++s) {
        if (*s < '0' || *s > '9') return false;
        unsigned digit = (unsigned)(*s - '0');
        if (n > (UINT64_MAX - digit) / 10) return false;
        n = n * 10 + digit;
    }
    *value = n;
    return true;
}

void apply_ceiling(Memory *mem, uint64_t remaining) {
    if (!mem->effective_known || remaining < mem->effective) mem->effective = remaining;
    mem->effective_known = true;
}

Fit evaluate_fit(const Memory *mem, const Budget *budget, uint64_t *required) {
    uint64_t parts[] = { budget->weights, budget->kv, budget->scratch, budget->gateway, budget->reserve };
    uint64_t sum = 0;
    for (size_t i = 0; i < sizeof(parts) / sizeof(*parts); ++i) {
        if (parts[i] > UINT64_MAX - sum) return FIT_OVERFLOW;
        sum += parts[i];
    }
    *required = sum;
    /* A known upper bound can rule out fit even when other limits are hidden. */
    if (mem->effective_known && sum > mem->effective) return FIT_LOW;
    if (!mem->available_known || !mem->limits_complete) return FIT_UNKNOWN;
    return FIT_ESTIMATED;
}
