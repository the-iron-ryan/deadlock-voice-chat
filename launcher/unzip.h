/* Reading a ZIP archive that is in memory: enough for uv's download and GitHub's copy of the code.
 *
 * DeadlockVoiceChatSetup.exe unpacks both itself, because it runs before
 * anything else is on the PC. Stored and deflated entries are read; every
 * entry's CRC-32 is checked, so a wrong byte is an error and never a file.
 * Archives over 4 GB (ZIP64) and encrypted ones are refused.
 *
 * No system calls in here, so tests/test_launcher.py builds it on any system
 * (launcher/unzip_test.c) and compares it with Python's zipfile.
 */
#ifndef DLV_UNZIP_H
#define DLV_UNZIP_H

#include <stddef.h>
#include <stdint.h>
#include <string.h>

typedef struct {
    const char *name; /* not ended by a zero: name_len bytes, UTF-8, with forward slashes */
    uint16_t name_len;
    uint16_t method; /* 0 stored, 8 deflated */
    uint32_t crc, packed, size, offset;
} ZipEntry;

typedef struct {
    const uint8_t *zip;
    size_t len, at;
    unsigned left;
} ZipWalk;

static uint32_t zip_u16(const uint8_t *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8; }
static uint32_t zip_u32(const uint8_t *p) { return zip_u16(p) | zip_u16(p + 2) << 16; }

/* Start going through the archive's entries. 0, or -1 if this is no ZIP that can be read here. */
static int zip_open(ZipWalk *walk, const uint8_t *zip, size_t len) {
    size_t end, lowest;
    if (len < 22) return -1;
    lowest = len > 22 + 65535 ? len - 22 - 65535 : 0; /* the record at the end may be followed by a comment */
    for (end = len - 22;; end--) {
        if (zip_u32(zip + end) == 0x06054b50) break;
        if (end == lowest) return -1;
    }
    walk->zip = zip;
    walk->len = len;
    walk->left = zip_u16(zip + end + 10);
    walk->at = zip_u32(zip + end + 16);
    if (walk->left == 0xFFFF || walk->at == 0xFFFFFFFF) return -1; /* ZIP64 */
    return walk->at <= len ? 0 : -1;
}

/* The next entry: 1, or 0 after the last, or -1 if the archive is damaged. */
static int zip_next(ZipWalk *walk, ZipEntry *entry) {
    const uint8_t *p = walk->zip + walk->at;
    size_t rest = walk->len - walk->at, whole;
    if (walk->left == 0) return 0;
    if (rest < 46 || zip_u32(p) != 0x02014b50) return -1;
    entry->name_len = (uint16_t)zip_u16(p + 28);
    whole = 46 + (size_t)entry->name_len + zip_u16(p + 30) + zip_u16(p + 32);
    if (rest < whole) return -1;
    if (zip_u16(p + 8) & 1) return -1; /* encrypted */
    entry->method = (uint16_t)zip_u16(p + 10);
    entry->crc = zip_u32(p + 16);
    entry->packed = zip_u32(p + 20);
    entry->size = zip_u32(p + 24);
    entry->offset = zip_u32(p + 42);
    entry->name = (const char *)p + 46;
    if (entry->packed == 0xFFFFFFFF || entry->size == 0xFFFFFFFF || entry->offset == 0xFFFFFFFF) return -1;
    walk->at += whole;
    walk->left--;
    return 1;
}

static uint32_t zip_crc32(const uint8_t *data, size_t len) {
    static uint32_t table[256];
    uint32_t crc = 0xFFFFFFFF;
    size_t i;
    if (!table[1]) {
        uint32_t n, k, c;
        for (n = 0; n < 256; n++) {
            for (c = n, k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >> 1) : c >> 1;
            table[n] = c;
        }
    }
    for (i = 0; i < len; i++) crc = table[(crc ^ data[i]) & 0xFF] ^ (crc >> 8);
    return crc ^ 0xFFFFFFFF;
}

/* ---- inflate (RFC 1951) ---- */

typedef struct {
    const uint8_t *in;
    size_t in_len, in_at;
    uint32_t bits;
    int bit_count;
    uint8_t *out;
    size_t out_len, out_at;
} Inflate;

typedef struct {
    uint16_t count[16];   /* how many codes of each length */
    uint16_t symbol[288]; /* the symbols, in the order of their codes */
} Huffman;

static int inflate_bits(Inflate *s, int need) { /* need <= 16; -1 at the end of the input */
    uint32_t value = s->bits;
    while (s->bit_count < need) {
        if (s->in_at == s->in_len) return -1;
        value |= (uint32_t)s->in[s->in_at++] << s->bit_count;
        s->bit_count += 8;
    }
    s->bits = value >> need;
    s->bit_count -= need;
    return (int)(value & ((1u << need) - 1));
}

static int huffman_build(Huffman *h, const uint8_t *lengths, int n) { /* -1 if the lengths make no code */
    int offsets[16], i, left = 1;
    memset(h->count, 0, sizeof h->count);
    for (i = 0; i < n; i++) h->count[lengths[i]]++;
    if (h->count[0] == n) return 0;
    for (i = 1; i < 16; i++) {
        left = (left << 1) - h->count[i];
        if (left < 0) return -1;
    }
    offsets[1] = 0;
    for (i = 1; i < 15; i++) offsets[i + 1] = offsets[i] + h->count[i];
    for (i = 0; i < n; i++)
        if (lengths[i]) h->symbol[offsets[lengths[i]]++] = (uint16_t)i;
    return 0;
}

static int huffman_decode(Inflate *s, const Huffman *h) {
    int code = 0, first = 0, index = 0, len;
    for (len = 1; len < 16; len++) {
        int bit = inflate_bits(s, 1), count = h->count[len];
        if (bit < 0) return -1;
        code |= bit;
        if (code - count < first) return h->symbol[index + (code - first)];
        index += count;
        first = (first + count) << 1;
        code <<= 1;
    }
    return -1;
}

static int inflate_codes(Inflate *s, const Huffman *lengths, const Huffman *distances) {
    static const uint16_t len_base[29] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31,
                                          35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258};
    static const uint8_t len_extra[29] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2,
                                          3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
    static const uint16_t dist_base[30] = {1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385,
                                           513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577};
    static const uint8_t dist_extra[30] = {0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7,
                                           8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13};
    for (;;) {
        int symbol = huffman_decode(s, lengths), extra, code;
        size_t len, distance;
        if (symbol < 0) return -1;
        if (symbol < 256) {
            if (s->out_at == s->out_len) return -1;
            s->out[s->out_at++] = (uint8_t)symbol;
            continue;
        }
        if (symbol == 256) return 0;
        symbol -= 257;
        if (symbol >= 29) return -1;
        if ((extra = inflate_bits(s, len_extra[symbol])) < 0) return -1;
        len = (size_t)len_base[symbol] + (size_t)extra;
        code = huffman_decode(s, distances);
        if (code < 0 || code >= 30) return -1;
        if ((extra = inflate_bits(s, dist_extra[code])) < 0) return -1;
        distance = (size_t)dist_base[code] + (size_t)extra;
        if (distance > s->out_at || len > s->out_len - s->out_at) return -1;
        for (; len; len--, s->out_at++) s->out[s->out_at] = s->out[s->out_at - distance];
    }
}

static int inflate_dynamic(Inflate *s) {
    static const uint8_t order[19] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};
    uint8_t lengths[320];
    Huffman codes, distances;
    int n_len, n_dist, n_code, i, value;
    if ((n_len = inflate_bits(s, 5)) < 0 || (n_dist = inflate_bits(s, 5)) < 0 || (n_code = inflate_bits(s, 4)) < 0)
        return -1;
    n_len += 257, n_dist += 1, n_code += 4;
    if (n_len > 286 || n_dist > 30) return -1;
    memset(lengths, 0, 19);
    for (i = 0; i < n_code; i++) {
        if ((value = inflate_bits(s, 3)) < 0) return -1;
        lengths[order[i]] = (uint8_t)value;
    }
    if (huffman_build(&codes, lengths, 19) < 0) return -1;
    for (i = 0; i < n_len + n_dist;) {
        int symbol = huffman_decode(s, &codes), repeat;
        uint8_t length = 0;
        if (symbol < 0) return -1;
        if (symbol < 16) {
            lengths[i++] = (uint8_t)symbol;
            continue;
        }
        if (symbol == 16) {
            if (i == 0) return -1;
            length = lengths[i - 1];
            if ((repeat = inflate_bits(s, 2)) < 0) return -1;
            repeat += 3;
        } else if (symbol == 17) {
            if ((repeat = inflate_bits(s, 3)) < 0) return -1;
            repeat += 3;
        } else {
            if ((repeat = inflate_bits(s, 7)) < 0) return -1;
            repeat += 11;
        }
        if (i + repeat > n_len + n_dist) return -1;
        while (repeat--) lengths[i++] = length;
    }
    if (lengths[256] == 0) return -1; /* a block has to be able to end */
    if (huffman_build(&codes, lengths, n_len) < 0 || huffman_build(&distances, lengths + n_len, n_dist) < 0)
        return -1;
    return inflate_codes(s, &codes, &distances);
}

static int inflate_fixed(Inflate *s) {
    uint8_t lengths[288 + 30];
    Huffman codes, distances;
    int i;
    for (i = 0; i < 144; i++) lengths[i] = 8;
    for (; i < 256; i++) lengths[i] = 9;
    for (; i < 280; i++) lengths[i] = 7;
    for (; i < 288; i++) lengths[i] = 8;
    for (; i < 288 + 30; i++) lengths[i] = 5;
    huffman_build(&codes, lengths, 288);
    huffman_build(&distances, lengths + 288, 30);
    return inflate_codes(s, &codes, &distances);
}

static int inflate_stored(Inflate *s) {
    uint32_t len;
    s->bits = 0, s->bit_count = 0; /* a stored block starts on a whole byte */
    if (s->in_len - s->in_at < 4) return -1;
    len = zip_u16(s->in + s->in_at);
    if (len != (zip_u16(s->in + s->in_at + 2) ^ 0xFFFF)) return -1;
    s->in_at += 4;
    if (len > s->in_len - s->in_at || len > s->out_len - s->out_at) return -1;
    memcpy(s->out + s->out_at, s->in + s->in_at, len);
    s->in_at += len, s->out_at += len;
    return 0;
}

/* Unpack deflated data into `out`, which has to come out exactly `out_len` long. 0, or -1. */
static int zip_inflate(const uint8_t *in, size_t in_len, uint8_t *out, size_t out_len) {
    Inflate s = {in, in_len, 0, 0, 0, out, out_len, 0};
    int last, kind, bad;
    do {
        if ((last = inflate_bits(&s, 1)) < 0 || (kind = inflate_bits(&s, 2)) < 0) return -1;
        bad = kind == 0 ? inflate_stored(&s) : kind == 1 ? inflate_fixed(&s) : kind == 2 ? inflate_dynamic(&s) : -1;
        if (bad) return -1;
    } while (!last);
    return s.out_at == out_len ? 0 : -1;
}

/* An entry's contents into `out` (entry->size bytes). 0, or -1 if the archive is damaged. */
static int zip_read(const uint8_t *zip, size_t len, const ZipEntry *entry, uint8_t *out) {
    const uint8_t *p = zip + entry->offset;
    size_t start;
    if (entry->offset > len || len - entry->offset < 30 || zip_u32(p) != 0x04034b50) return -1;
    start = (size_t)entry->offset + 30 + zip_u16(p + 26) + zip_u16(p + 28);
    if (start > len || entry->packed > len - start) return -1;
    if (entry->method == 0) {
        if (entry->packed != entry->size) return -1;
        memcpy(out, zip + start, entry->size);
    } else if (entry->method != 8 || zip_inflate(zip + start, entry->packed, out, entry->size)) {
        return -1;
    }
    return zip_crc32(out, entry->size) == entry->crc ? 0 : -1;
}

/* The entry's name as a path under a folder, into `path`, without the first `strip` folders of it.
 * 1, or 0 for an entry to pass over (a folder, or nothing left after stripping), or -1 for a name
 * that would land outside the folder. */
static int zip_path(const ZipEntry *entry, int strip, char *path, size_t room) {
    const char *name = entry->name;
    size_t len = entry->name_len, i, part = 0;
    while (strip-- > 0) {
        for (i = 0; i < len && name[i] != '/'; i++) {}
        if (i == len) return 0;
        name += i + 1, len -= i + 1;
    }
    if (len == 0 || name[len - 1] == '/') return 0;
    if (len >= room || name[0] == '/') return -1;
    for (i = 0; i <= len; i++) {
        char c = i < len ? name[i] : '/';
        if (c == '\\' || c == ':' || c == '\0') return -1;
        if (c == '/') {
            if (i - part == 0 || (i - part == 2 && name[part] == '.' && name[part + 1] == '.')) return -1;
            part = i + 1;
        }
    }
    memcpy(path, name, len);
    path[len] = '\0';
    return 1;
}

#endif
