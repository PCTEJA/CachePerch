#ifndef CACHEPERCH_CAPACITY_H
#define CACHEPERCH_CAPACITY_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* All quantities are bytes. Unknown values are omitted, never guessed. */
typedef struct {
    uint64_t installed, host_available, effective;
    bool installed_known, available_known, effective_known, limits_complete;
} Memory;
typedef struct {
    uint64_t weights, kv, scratch, gateway, reserve;
} Budget;
typedef enum { FIT_ESTIMATED, FIT_LOW, FIT_UNKNOWN, FIT_OVERFLOW } Fit;
bool parse_bytes(const char *text, uint64_t *value);
void apply_ceiling(Memory *mem, uint64_t remaining);
Fit evaluate_fit(const Memory *mem, const Budget *budget, uint64_t *required);
void probe_host(Memory *mem);
void probe_linux(Memory *mem, const char *proc_root, const char *fs_prefix);
#endif
