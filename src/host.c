#include "capacity.h"
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <psapi.h>
#endif

void probe_host(Memory *mem) {
    memset(mem, 0, sizeof(*mem));
#if defined(_WIN32)
    MEMORYSTATUSEX s = {0};
    s.dwLength = sizeof(s);
    if (GlobalMemoryStatusEx(&s)) {
        mem->installed = s.ullTotalPhys;  /* OS-visible physical total */
        mem->installed_known = true;
        mem->host_available = s.ullAvailPhys;
        mem->available_known = true;
        apply_ceiling(mem, s.ullAvailPhys);
        apply_ceiling(mem, s.ullAvailPageFile); /* process commit headroom */
    }
    BOOL in_job = FALSE;
    if (!IsProcessInJob(GetCurrentProcess(), NULL, &in_job)) return;
    if (!in_job) {
        mem->limits_complete = true;
        return;
    }
    /* A nested job can have an inaccessible parent. Known ceilings still rule out fit. */
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION job = {0};
    if (!QueryInformationJobObject(NULL, JobObjectExtendedLimitInformation,
                                   &job, sizeof(job), NULL)) return;
    DWORD flags = job.BasicLimitInformation.LimitFlags;
    if (flags & JOB_OBJECT_LIMIT_JOB_MEMORY) apply_ceiling(mem, job.JobMemoryLimit);
    if (flags & JOB_OBJECT_LIMIT_PROCESS_MEMORY) {
        PROCESS_MEMORY_COUNTERS_EX p = {0};
        uint64_t used = 0;
        if (GetProcessMemoryInfo(GetCurrentProcess(), (PROCESS_MEMORY_COUNTERS*)&p, sizeof(p)))
            used = p.PrivateUsage;
        apply_ceiling(mem, job.ProcessMemoryLimit > used ? job.ProcessMemoryLimit - used : 0);
    }
#elif defined(__linux__)
    probe_linux(mem, "/proc", "");
#else
    /* Unsupported platform: distinguish missing data from insufficient RAM. */
    (void)mem;
#endif
}
