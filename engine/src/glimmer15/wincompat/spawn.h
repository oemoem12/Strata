#pragma once
// Windows compatibility spawn.h: posix_spawn over CreateProcessA, with a
// process registry so sys/wait.h can reap children.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <sys/types.h>
#include <string>
#include <map>
#include <mutex>

#ifndef GLIMMER_WIN_PID_T_DEFINED
#define GLIMMER_WIN_PID_T_DEFINED
typedef int pid_t;
#endif

namespace wincompat_spawn {
struct Registry {
    std::mutex m;
    std::map<pid_t, HANDLE> children;
};
inline Registry& registry() {
    static Registry r;
    return r;
}
}

// file_actions/attr are unused by this engine; envp is inherited from the parent.
inline int posix_spawn(pid_t* pid, const char* path,
                      const void* /*file_actions*/, const void* /*attr*/,
                      char* const argv[], char* const* /*envp*/) {
    std::string cmd;
    for (int i = 0; argv[i]; ++i) {
        if (i) cmd += ' ';
        cmd += '"';
        cmd += argv[i];
        cmd += '"';
    }
    STARTUPINFOA si = {};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi = {};
    if (!CreateProcessA(path, cmd.data(), nullptr, nullptr, FALSE, 0,
                        nullptr, nullptr, &si, &pi))
        return 1;
    *pid = (pid_t)pi.dwProcessId;
    {
        auto& reg = wincompat_spawn::registry();
        std::lock_guard<std::mutex> lk(reg.m);
        reg.children[*pid] = pi.hProcess;
    }
    CloseHandle(pi.hThread);
    return 0;
}