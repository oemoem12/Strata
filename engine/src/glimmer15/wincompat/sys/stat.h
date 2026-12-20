#pragma once
// Windows compatibility sys/stat.h: 64-bit file size (weights can exceed 4 GB)
// and S_ISREG. Implemented over the Win32 file API.
#include <io.h>
#include <fcntl.h>
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

struct stat {
    int       st_mode;
    long long st_size;
};

#define S_IFMT  0170000
#define S_IFREG 0100000
#define S_IFDIR 0040000
#define S_ISREG(m) (((m) & S_IFMT) == S_IFREG)
#define S_ISDIR(m) (((m) & S_IFMT) == S_IFDIR)

inline int fstat(int fd, struct stat* out) {
    HANDLE h = (HANDLE)_get_osfhandle(fd);
    if (h == INVALID_HANDLE_VALUE) return -1;
    BY_HANDLE_FILE_INFORMATION info = {};
    bool dir = GetFileInformationByHandle(h, &info)
                   && (info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
    out->st_mode = dir ? S_IFDIR : S_IFREG;
    LARGE_INTEGER size = {};
    if (GetFileSizeEx(h, &size)) {
        out->st_size = (long long)size.QuadPart;
    } else if (!dir) {
        return -1;
    } else {
        out->st_size = 0;
    }
    return 0;
}

inline int stat(const char* path, struct stat* out) {
    int fd = _open(path, O_RDONLY);
    if (fd < 0) return -1;
    int rc = fstat(fd, out);
    _close(fd);
    return rc;
}