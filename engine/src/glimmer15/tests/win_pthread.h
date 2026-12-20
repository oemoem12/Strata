#pragma once
// Minimal pthread barrier replacement for Windows (used by tests/test_block_de.cu).
// Implements just pthread_barrier_t / init / wait / destroy on top of the C++ standard library.
#include <mutex>
#include <condition_variable>

struct pthread_barrier_t {
    std::mutex m;
    std::condition_variable cv;
    int remaining = 0;
    int generation = 0;
};

inline int pthread_barrier_init(pthread_barrier_t* b, void* /*attr*/, int count) {
    b->remaining = count;
    b->generation = 0;
    return 0;
}

inline int pthread_barrier_wait(pthread_barrier_t* b) {
    std::unique_lock<std::mutex> lk(b->m);
    int gen = b->generation;
    if (--b->remaining == 0) {
        ++b->generation;
        b->cv.notify_all();
        return 0; // last thread out (pthread returns PTHREAD_BARRIER_SERIAL_THREAD here)
    }
    b->cv.wait(lk, [b, gen] { return b->generation != gen; });
    return 1;
}

inline int pthread_barrier_destroy(pthread_barrier_t* /*b*/) {
    return 0;
}