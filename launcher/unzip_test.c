/* For tests/test_launcher.py: unpack an archive with unzip.h and print what came out.
 *
 *     unzip_test ARCHIVE [FOLDERS-TO-STRIP]
 *
 * One line per file: its path, its size and the CRC-32 of the unpacked bytes
 * (worked out again here, from what was unpacked). The test compares that with
 * what Python's zipfile reads from the same archive.
 */
#include <stdio.h>
#include <stdlib.h>

#include "unzip.h"

int main(int argc, char **argv) {
    FILE *file;
    long len;
    uint8_t *zip, *out;
    ZipWalk walk;
    ZipEntry entry;
    char path[1024];
    int strip = argc > 2 ? atoi(argv[2]) : 0, found;

    if (argc < 2 || !(file = fopen(argv[1], "rb"))) return 2;
    fseek(file, 0, SEEK_END);
    len = ftell(file);
    fseek(file, 0, SEEK_SET);
    zip = malloc(len ? (size_t)len : 1);
    if (!zip || fread(zip, 1, (size_t)len, file) != (size_t)len) return 2;
    fclose(file);

    if (zip_open(&walk, zip, (size_t)len)) {
        puts("not an archive");
        return 1;
    }
    while ((found = zip_next(&walk, &entry)) == 1) {
        int named = zip_path(&entry, strip, path, sizeof path);
        if (named < 0) {
            printf("refused: %.*s\n", (int)entry.name_len, entry.name);
            return 1;
        }
        if (named == 0) continue;
        out = malloc(entry.size ? entry.size : 1);
        if (!out || zip_read(zip, (size_t)len, &entry, out)) {
            printf("damaged: %s\n", path);
            return 1;
        }
        printf("%s %u %08x\n", path, (unsigned)entry.size, (unsigned)zip_crc32(out, entry.size));
        free(out);
    }
    if (found < 0) {
        puts("damaged archive");
        return 1;
    }
    return 0;
}
