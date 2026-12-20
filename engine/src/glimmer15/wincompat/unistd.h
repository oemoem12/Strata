#pragma once
// Windows compatibility unistd.h: open/close/usleep over the MSVC CRT.
#include <io.h>
#include <stdlib.h>
#include <time.h>
#include <sys/stat.h>

// open() comes from the CRT (corecrt_io.h declares open(const char*, int, ...)).

inline int close(int fd) { return _close(fd); }

inline void usleep(unsigned ms) { _sleep((ms + 999) / 1000); }

inline unsigned sleep(unsigned s) { _sleep(s * 1000); return 0; }

inline int setenv(const char* name, const char* value, int /*overwrite*/) {
    return _putenv_s(name, value);
}

inline int unsetenv(const char* name) {
    return _putenv_s(name, "");
}