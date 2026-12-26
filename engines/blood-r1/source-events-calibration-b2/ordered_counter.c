/* Test-only ordered source-event sink for the exact synthetic B-min fixture.
 * Never distributed or linked into clinical output. No patient/input bytes.
 * One single-threaded fixture process, fresh private trace, bounded exact IDs.
 */
#define _POSIX_C_SOURCE 200809L
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>

#define SOURCE_PROBE_IDS 15u
#define SOURCE_PROBE_MAX_EVENTS 64u
static const unsigned char magic[8] = {'B','P','R','O','B','E','1','\n'};
static _Atomic unsigned next_event;
static int trace_fd = -1;

static void fail(void) {
    _exit(125);
}

static void write_at(const unsigned char *data, size_t size, off_t offset) {
    while (size) {
        ssize_t n = pwrite(trace_fd, data, size, offset);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) fail();
        size -= (size_t)n;
        offset += n;
        data += n;
    }
}

__attribute__((constructor))
static void start_trace(void) {
    const char *path = getenv("BLOOD_SOURCE_PROBE_TRACE");
    if (!path || path[0] != '/') fail();
    trace_fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (trace_fd < 0) fail();
    write_at(magic, sizeof magic, 0);
}

void blood_source_probe_b_hit(uint32_t id) {
    if (trace_fd < 0 || id >= SOURCE_PROBE_IDS) fail();
    unsigned i = atomic_fetch_add_explicit(&next_event, 1u, memory_order_relaxed);
    if (i >= SOURCE_PROBE_MAX_EVENTS) fail();
    const unsigned char record[4] = {
        (unsigned char)id, (unsigned char)(id >> 8),
        (unsigned char)(id >> 16), (unsigned char)(id >> 24)
    };
    write_at(record, sizeof record, (off_t)sizeof magic + (off_t)i * 4);
}
