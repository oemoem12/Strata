#pragma once
// Windows compatibility sys/wait.h: waitpid/kill over the spawn.h registry.
#include <spawn.h>

#define WNOHANG    1
#define WUNTRACED  2

#ifndef SIGKILL
#define SIGKILL 9
#endif

#define WIFEXITED(s)   (((s) & 0x7F) == 0)
#define WEXITSTATUS(s) (((s) >> 8) & 0xFF)
#define WIFSIGNALED(s) (((s) & 0x7F) != 0 && ((s) & 0xFF) != 0)
#define WTERMSIG(s)    ((s) & 0x7F)

inline pid_t waitpid(pid_t pid, int* status, int options) {
    auto& reg = wincompat_spawn::registry();
    std::lock_guard<std::mutex> lk(reg.m);
    auto it = reg.children.find(pid);
    if (it == reg.children.end()) return -1;
    DWORD wr = WaitForSingleObject(it->second, (options & WNOHANG) ? 0 : INFINITE);
    if (wr != WAIT_OBJECT_0) return 0; // still running (or timeout)
    DWORD code = 0;
    GetExitCodeProcess(it->second, &code);
    if (status) *status = (int)(code << 8);
    CloseHandle(it->second);
    reg.children.erase(it);
    return pid;
}

inline pid_t wait(int* status) { return waitpid(-1, status, 0); }

inline int kill(pid_t pid, int sig) {
    auto& reg = wincompat_spawn::registry();
    std::lock_guard<std::mutex> lk(reg.m);
    auto it = reg.children.find(pid);
    if (it == reg.children.end()) return -1;
    TerminateProcess(it->second, sig == SIGKILL ? 9 : 1);
    return 0; // left in the registry so waitpid can reap it
}