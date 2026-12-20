#pragma once
// Windows compatibility sys/mman.h: emulate mmap/munmap by reading the whole
// file through the descriptor. Read-only maps only, which is all the weight
// loader needs.
#include <stdio.h>
#include <stdlib.h>
#include <io.h>

#define PROT_READ  1
#define PROT_WRITE 2
#define PROT_EXEC  4
#define MAP_SHARED  1
#define MAP_PRIVATE 2
#define MAP_FAILED  ((void*)-1)

inline void* mmap(void* /*addr*/, size_t len, int /*prot*/, int /*flags*/, int fd, size_t off) {
    FILE* f = fdopen(_dup(fd), "rb");
    if (!f) return MAP_FAILED;
    if (off && _fseeki64(f, (long long)off, SEEK_SET) != 0) { fclose(f); return MAP_FAILED; }
    void* p = malloc(len);
    if (!p) { fclose(f); return MAP_FAILED; }
    if (fread(p, 1, len, f) != len) { free(p); fclose(f); return MAP_FAILED; }
    fclose(f);
    return p;
}

inline int munmap(void* p, size_t /*len*/) { free(p); return 0; }