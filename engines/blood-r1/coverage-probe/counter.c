/* Test-only probe runtime; NEVER link into a distributed clinical compiler.
 * The harness supplies a unique private path and an exact inventory size.
 * No source/input/output payload is recorded.
 */
#define _POSIX_C_SOURCE 200809L
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>

#ifndef R1COV_EDGES
#error "Specify the exact positive inventory edge count"
#endif
#if R1COV_EDGES <= 0 || R1COV_EDGES > 2000000
#error "Invalid bounded inventory edge count"
#endif

static const unsigned char magic[] = {'R','1','C','O','V','0','1','\n'};
static _Atomic unsigned char seen[R1COV_EDGES];
static int receipt_fd = -1;

static void fail(void) {
    _exit(125); /* Reserved measurement failure, never a clinical diagnostic. */
}

static void full_write_at(const unsigned char *data, size_t size, off_t offset) {
    while (size) {
        ssize_t n = pwrite(receipt_fd, data, size, offset);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) fail();
        size -= (size_t)n;
        offset += n;
        data += n;
    }
}

__attribute__((constructor))
static void start_receipt(void) {
    const char *path = getenv("R1COV_COUNTER_PATH");
    if (!path || path[0] != '/') fail();
    receipt_fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (receipt_fd < 0) fail();
    if (ftruncate(receipt_fd, (off_t)sizeof magic + R1COV_EDGES) != 0) fail();
    full_write_at(magic, sizeof magic, 0);
}

void __clinical_r1_ir_coverage_hit(uint32_t id) {
    if (id >= R1COV_EDGES || receipt_fd < 0) fail();
    if (atomic_exchange_explicit(&seen[id], 1, memory_order_relaxed) == 0) {
        const unsigned char hit = 1;
        full_write_at(&hit, 1, (off_t)sizeof magic + id);
    }
}
