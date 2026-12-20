#pragma once
// Windows compatibility fcntl.h: MSVC constant values plus O_CLOEXEC/O_NOFOLLOW.
// Extra bits are stripped by the open() shim in unistd.h.
#define O_RDONLY     0
#define O_WRONLY     1
#define O_RDWR       2
#define O_ACCMODE    3
#define O_APPEND     8
#define O_RANDOM     16
#define O_SEQUENTIAL 32
#define O_TEMPORARY  64
#define O_CREAT      256
#define O_TRUNC      512
#define O_EXCL       1024
#define O_TEXT       16384
#define O_BINARY     32768
#define O_CLOEXEC    0x8000
#define O_NOFOLLOW   0x10000