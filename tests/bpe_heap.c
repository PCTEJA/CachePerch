#include <stdio.h>
#include "../upstream/colibri/c/cacheperch_bpe.h"

enum { N = 128 };
typedef struct { unsigned seed; int count, ids[N]; } Sample;
static int vocab(const char *s, void *context) {
    (void)context;
    int v = 1;
    for (; *s; ++s) v = 2 * v + (*s == 'b');
    return v;
}
static int rank(const char *s, void *context) {
    Sample *sample = context;
    unsigned h = sample->seed;
    if (strlen(s) > 9) return -1;
    for (; *s; ++s) h = h * 31u + (unsigned char)*s;
    return h % 5 == 0 ? -1 : (int)(h % 7);
}
static void emit(int id, void *context) {
    Sample *sample = context;
    sample->ids[sample->count++] = id;
}
/* Independent reference: find the minimum rank by scanning left to right.
 * Small rank range deliberately creates overlapping ties and stale edges. */
static void reference(const char *text, int n, Sample *sample) {
    char sym[N][10] = {{0}};
    for (int i = 0; i < n; ++i) sym[i][0] = text[i];
    while (n > 1) {
        int best = -1, pos = -1;
        for (int i = 0; i + 1 < n; ++i) {
            char key[22];
            snprintf(key, sizeof key, "%s%c%s", sym[i], 31, sym[i + 1]);
            int r = rank(key, sample);
            if (r >= 0 && (best < 0 || r < best)) { best = r; pos = i; }
        }
        if (pos < 0) break;
        size_t bytes = strlen(sym[pos + 1]) + 1;
        memcpy(sym[pos] + strlen(sym[pos]), sym[pos + 1], bytes);
        memmove(sym + pos + 1, sym + pos + 2, (size_t)(n - pos - 2) * sizeof sym[0]);
        --n;
    }
    for (int i = 0; i < n; ++i) emit(vocab(sym[i], sample), sample);
}
int main(void) {
    char map[256][8] = {{0}}, text[N];
    map['a'][0] = 'a'; map['b'][0] = 'b';
    unsigned state = 17;
    for (int i = 0; i < 1000; ++i) {
        int n = i % N + 1;
        Sample want = {.seed = (unsigned)i}, got = {.seed = (unsigned)i};
        for (int j = 0; j < n; ++j) {
            state = state * 1664525u + 1013904223u;
            text[j] = (i % 3 && (state >> 31)) ? 'b' : 'a';
        }
        reference(text, n, &want);
        if (!cp_heap_encode(text, n, map, 9, rank, vocab, emit, &got) ||
            want.count != got.count || memcmp(want.ids, got.ids, want.count * sizeof(int))) {
            fprintf(stderr, "BPE mismatch on case %d\n", i);
            return 1;
        }
    }
    puts("1000 deterministic differential cases passed.");
    return 0;
}
