/* Resident CPU projections that consume the same activation matrix. Included
 * after QW and the upstream GGUF kernels. The caller owns all output buffers. */
#ifndef CACHEPERCH_PROJECTION_H
#define CACHEPERCH_PROJECTION_H
#include <limits.h>

typedef struct {
    const QW *weight;
    float *out;
    int width;
    int device_handle;
} CpProjection;

static int cp_resident_projections;
static int cp_trace_projections;

#if defined(__SSE2__) && !(defined(__AVX2__) && defined(__FMA__))
#include <emmintrin.h>
/* Sign-extend each byte before pairwise multiply-add. Neither the pair
 * (<= 2048 in magnitude) nor the 16-element sum can overflow int32. */
static inline int cp_dot16(__m128i weights, __m128i input) {
    const __m128i zero = _mm_setzero_si128();
    const __m128i ws = _mm_cmpgt_epi8(zero, weights);
    const __m128i xs = _mm_cmpgt_epi8(zero, input);
    __m128i sums = _mm_add_epi32(
        _mm_madd_epi16(_mm_unpacklo_epi8(weights, ws), _mm_unpacklo_epi8(input, xs)),
        _mm_madd_epi16(_mm_unpackhi_epi8(weights, ws), _mm_unpackhi_epi8(input, xs)));
    sums = _mm_add_epi32(sums, _mm_srli_si128(sums, 8));
    return _mm_cvtsi128_si32(_mm_add_epi32(sums, _mm_srli_si128(sums, 4)));
}

static float cp_q4_decode(const uint8_t *row, const gq_act *act) {
    const __m128i mask = _mm_set1_epi8(15), bias = _mm_set1_epi8(8);
    float sum = 0.0f;
    for (int b = 0; b < act->I / 32; ++b, row += 18) {
        const int8_t *x = act->q + (size_t)b * 32;
        const __m128i packed = _mm_loadu_si128((const __m128i *)(row + 2));
        const __m128i low = _mm_sub_epi8(_mm_and_si128(packed, mask), bias);
        const __m128i high = _mm_sub_epi8(_mm_and_si128(_mm_srli_epi16(packed, 4), mask), bias);
        int s0 = cp_dot16(low, _mm_loadu_si128((const __m128i *)x));
        int s1 = cp_dot16(high, _mm_loadu_si128((const __m128i *)(x + 16)));
        float scale = gq_f16(gq_rd16(row));
        /* Retain the two rounded half-block products of portable gq_dot_i8. */
        sum += act->d[b] * (scale * (float)s0 + scale * (float)s1);
    }
    return sum;
}
#endif

/* Each job owns 16 output columns across all activation rows. Eligibility is
 * checked for the complete group before any output is written. This leaves
 * device dispatch, deferred loads, rotated weights and reference math intact. */
static int cp_project(const CpProjection *p, int count, const float *x, int rows, int input) {
    if (!cp_resident_projections || rows <= 0 || input <= 0 || input % 32 ||
        (int64_t)rows * input > INT_MAX || gq_exact_mode()) return 0;
    int end[3], jobs = 0;
    if (count < 2 || count > 3) return 0;
    for (int k = 0; k < count; ++k) {
        const QW *w = p[k].weight;
        if (p[k].device_handle || __atomic_load_n(&w->gq_gone, __ATOMIC_ACQUIRE) ||
            !w->gq || w->hd || w->gs != 1.f || p[k].width <= 0 || p[k].width % 16 ||
            (w->gq_type != GQ_Q4_0 && w->gq_type != GQ_Q4_0_R16)) return 0;
        /* Plain prefill has architecture-specific stock reduction trees. */
        if (w->gq_type == GQ_Q4_0 && rows > 1) return 0;
        jobs += p[k].width / 16;
        end[k] = jobs;
    }
    gq_act act = {0};
    if (gq_act_set(&act, x, rows, input)) {
        gq_act_free(&act);
        return 0;
    }
    if (cp_trace_projections) {
        static int seen[2][2];
        if (!__atomic_exchange_n(&seen[count - 2][rows > 1], 1, __ATOMIC_RELAXED))
            fprintf(stderr, "[cacheperch] grouped=%d activation_rows=%d input=%d layout=%s\n",
                    count, rows, input, gq_type_name(p[0].weight->gq_type));
    }
    const int64_t stride = (int64_t)(input / 32) * 18;
    #pragma omp parallel for schedule(static)
    for (int job = 0; job < jobs; ++job) {
        int k = job < end[0] ? 0 : (job < end[1] ? 1 : 2);
        int first = 16 * (job - (k ? end[k - 1] : 0));
        const uint8_t *weight = p[k].weight->gq + first * stride;
        float *out = p[k].out + first;
#ifdef GQ_R16_ON
        if (p[k].weight->gq_type == GQ_Q4_0_R16) {
            gq_r16_rows(GQ_Q4_0_R16, out, p[k].width, weight, &act, input);
            continue;
        }
#endif
        for (int r = 0; r < 16; ++r) {
#if defined(__SSE2__) && !(defined(__AVX2__) && defined(__FMA__))
            out[r] = cp_q4_decode(weight + r * stride, &act);
#else
            gq_row_all(out + r, p[k].width, &act, weight + r * stride, GQ_Q4_0, input);
#endif
        }
    }
    gq_act_free(&act);
    return 1;
}
#endif
