#pragma once
// Windows compatibility sys/mman.h: read-only mappings through the Win32
// file mapping API. The pages stay file-backed (the OS can trim them under
// memory pressure) instead of being copied into the process heap, and
// UnmapViewOfFile releases the view when the weight loader drops it.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <io.h>
#include <stdint.h>
#include <stdlib.h>

#define PROT_READ  1
#define PROT_WRITE 2
#define PROT_EXEC  4
#define MAP_SHARED  1
#define MAP_PRIVATE 2
#define MAP_FAILED  ((void*)-1)

inline void* mmap(void* /*addr*/, size_t len, int /*prot*/, int /*flags*/, int fd, size_t off) {
    if (!len) return MAP_FAILED;
    intptr_t os = _get_osfhandle(fd);
    if (os == -1) return MAP_FAILED;
    HANDLE section = CreateFileMappingW(reinterpret_cast<HANDLE>(os), nullptr,
                                        PAGE_READONLY, 0, 0, nullptr);
    if (!section) return MAP_FAILED;
    const DWORD high = static_cast<DWORD>(static_cast<uint64_t>(off) >> 32);
    const DWORD low = static_cast<DWORD>(static_cast<uint64_t>(off) & 0xffffffffu);
    void* p = MapViewOfFile(section, FILE_MAP_READ, high, low, len);
    CloseHandle(section);
    return p ? p : MAP_FAILED;
}

inline int munmap(void* p, size_t /*len*/) {
    return p && p != MAP_FAILED ? (UnmapViewOfFile(p) ? 0 : -1) : 0;
}
