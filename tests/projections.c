#include <stdio.h>
#include "../upstream/colibri/c/ggml_quants.h"
/* Only the five dispatch fields of QW consumed by the grouped implementation. */
typedef struct { uint8_t *gq; int gq_type, hd, gq_gone; float gs; } QW;
#include "../upstream/colibri/c/cacheperch_projection.h"

int main(void) {
    enum { I = 96, O = 48, RB = I / 32 * 18 };
    uint8_t weights[RB * O + 1];
    uint8_t *unaligned = weights + 1;
    float x[I], ref[O], out[O], second[O];
    unsigned rng = 13;
    /* Non-32-byte-aligned blocks, signed half scales, zero and extreme nibbles. */
    const uint16_t scales[] = {0x0000, 0x3800, 0xbbff, 0x0400, 0x3c01};
    for (int b = 0; b < O * I / 32; ++b) {
        uint8_t *block = unaligned + b * 18;
        uint16_t scale = scales[b % 5];
        block[0] = (uint8_t)scale; block[1] = (uint8_t)(scale >> 8);
        for (int j = 2; j < 18; ++j) {
            rng = rng * 1664525u + 1013904223u;
            block[j] = b % 7 ? (uint8_t)(rng >> 24) : 0xf0;
        }
    }
    QW w = {.gq=unaligned, .gq_type=GQ_Q4_0, .gs=1.f};
    CpProjection p[] = {{&w, out, O, 0}, {&w, second, 16, 0}};
    cp_resident_projections = 1;
    for (int trial = 0; trial < 31; ++trial) {
        for (int j = 0; j < I; ++j) {
            rng = rng * 1664525u + 1013904223u;
            x[j] = trial ? (float)((int)(rng >> 16) - 32768) / 31.f : 0.f;
        }
        if (gq_matmul(ref, x, unaligned, GQ_Q4_0, 1, I, O) ||
            !cp_project(p, 2, x, 1, I) || memcmp(out, ref, sizeof ref) ||
            memcmp(second, ref, 16 * sizeof(float))) return 1;
    }
    out[0] = 12345.f;
    p[1].device_handle = 1;
    if (cp_project(p, 2, x, 1, I)) return 2;
    p[1].device_handle = 0;
    p[1].width = 15;
    if (cp_project(p, 2, x, 1, I)) return 3;
    p[1].width = 16;
    w.hd = 1;
    if (cp_project(p, 2, x, 1, I)) return 4;
    w.hd = 0; w.gq_gone = 1;
    if (cp_project(p, 2, x, 1, I)) return 5;
    w.gq_gone = 0; w.gs = 0.5f;
    if (cp_project(p, 2, x, 1, I)) return 6;
    w.gs = 1.f;
    if (cp_project(p, 2, x, 2, I) || cp_project(p, 2, x, INT_MAX, I) ||
        cp_project(p, 2, x, 1, I - 1) || out[0] != 12345.f) return 7;
    puts("31 numerical trials and projection fallback checks passed.");
    return 0;
}
