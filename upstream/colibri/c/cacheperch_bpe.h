/* An indexed heap contains one entry per live, mergeable adjacent pair.
 * Original left positions remain stable through a merge and break rank ties. */
#ifndef CACHEPERCH_BPE_H
#define CACHEPERCH_BPE_H
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    size_t offset, bytes;
    int previous, next, rank, heap_index;
} CpSymbol;

typedef struct {
    CpSymbol *symbols;
    int *heap;
    int count;
} CpMergeQueue;

static int cp_before(const CpMergeQueue *q, int a, int b) {
    int ra = q->symbols[a].rank, rb = q->symbols[b].rank;
    return ra < rb || (ra == rb && a < b);
}

static void cp_place(CpMergeQueue *q, int pos, int symbol) {
    q->heap[pos] = symbol;
    q->symbols[symbol].heap_index = pos;
}

static void cp_repair(CpMergeQueue *q, int pos, int symbol) {
    while (pos && cp_before(q, symbol, q->heap[(pos - 1) / 2])) {
        int parent = (pos - 1) / 2;
        cp_place(q, pos, q->heap[parent]);
        pos = parent;
    }
    while (pos < q->count / 2) {
        int child = pos * 2 + 1;
        if (child + 1 < q->count && cp_before(q, q->heap[child + 1], q->heap[child])) ++child;
        if (!cp_before(q, q->heap[child], symbol)) break;
        cp_place(q, pos, q->heap[child]);
        pos = child;
    }
    cp_place(q, pos, symbol);
}

static void cp_remove(CpMergeQueue *q, int symbol) {
    if (symbol < 0) return;
    int pos = q->symbols[symbol].heap_index;
    if (pos < 0) return;
    q->symbols[symbol].heap_index = -1;
    int last = --q->count;
    if (pos != last) cp_repair(q, pos, q->heap[last]);
}

typedef int (*CpLookup)(const char *, void *);
typedef void (*CpEmit)(int, void *);

static void cp_offer(CpMergeQueue *q, int i, const char *text, char *key,
                     size_t max_pair, CpLookup lookup, void *context) {
    if (i < 0) return;
    CpSymbol *left = &q->symbols[i];
    if (left->next < 0) return;
    const CpSymbol *right = &q->symbols[left->next];
    size_t size = left->bytes + 1 + right->bytes;
    if (size > max_pair) return;
    memcpy(key, text + left->offset, left->bytes);
    key[left->bytes] = 0x1f;
    memcpy(key + left->bytes + 1, text + right->offset, right->bytes);
    key[size] = 0;
    left->rank = lookup(key, context);
    if (left->rank >= 0) {
        int pos = q->count++;
        cp_repair(q, pos, i);
    }
}

/* map[b] is the engine's existing UTF-8 spelling of byte b. max_pair is the
 * longest installed merge key including its delimiter. Allocation failure
 * returns before the caller's output has changed. All state is request-local. */
static int cp_heap_encode(const char *piece, int len, char map[256][8], size_t max_pair,
                          CpLookup rank, CpLookup token, CpEmit emit, void *context) {
    if (len <= 0 || (size_t)len > SIZE_MAX / sizeof(CpSymbol) ||
        (size_t)len > (SIZE_MAX - 2) / 8) return 0;
    size_t capacity = (size_t)len * 8 + 2;
    CpMergeQueue q = {malloc((size_t)len * sizeof(CpSymbol)), malloc((size_t)len * sizeof(int)), 0};
    char *text = malloc(capacity);
    size_t key_cap = max_pair < capacity - 1 ? max_pair + 1 : capacity;
    char *key = malloc(key_cap);
    int ok = q.symbols && q.heap && text && key;
    if (ok) {
        size_t offset = 0;
        for (int i = 0; i < len; ++i) {
            const char *s = map[(unsigned char)piece[i]];
            size_t bytes = strlen(s);
            q.symbols[i] = (CpSymbol){offset, bytes, i - 1, i + 1 < len ? i + 1 : -1, -1, -1};
            memcpy(text + offset, s, bytes);
            offset += bytes;
        }
        text[offset] = 0;
        for (int i = 0; i < len - 1; ++i)
            cp_offer(&q, i, text, key, max_pair, rank, context);
        while (q.count) {
            int left = q.heap[0], right = q.symbols[left].next;
            int prev = q.symbols[left].previous, next = q.symbols[right].next;
            cp_remove(&q, left);
            cp_remove(&q, prev);
            cp_remove(&q, right);
            q.symbols[left].bytes += q.symbols[right].bytes;
            q.symbols[left].next = next;
            if (next >= 0) q.symbols[next].previous = left;
            cp_offer(&q, prev, text, key, max_pair, rank, context);
            cp_offer(&q, left, text, key, max_pair, rank, context);
        }
        for (int i = 0; i >= 0; i = q.symbols[i].next) {
            char *s = text + q.symbols[i].offset;
            size_t bytes = q.symbols[i].bytes;
            char end = s[bytes];
            s[bytes] = 0;
            int id = token(s, context);
            s[bytes] = end;
            emit(id >= 0 ? id : 0, context);
        }
    }
    free(key); free(text); free(q.heap); free(q.symbols);
    return ok;
}
#endif
