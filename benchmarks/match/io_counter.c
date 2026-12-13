// SPDX-License-Identifier: MIT
// Process-only kernel disk accounting. This is not a count of NAND transfers.
#include <stdint.h>
#ifdef __APPLE__
#include <libproc.h>
#include <sys/resource.h>
#include <unistd.h>
int64_t match_disk_read_bytes(void) {
    struct rusage_info_v4 info = {0};
    if (proc_pid_rusage(getpid(), RUSAGE_INFO_V4, (rusage_info_t *)&info) != 0)
        return -1;
    return (int64_t)info.ri_diskio_bytesread;
}
#endif
