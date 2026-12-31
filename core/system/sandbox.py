"""OS-level process hardening for isolated plugin workers (core/system/).

Only `core/system/` may inspect which OS is running (Invariant #5).
On Windows, attaches a Job Object to the plugin worker PID with:
  - JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE (no orphaned workers if core dies)
  - JOB_OBJECT_LIMIT_ACTIVE_PROCESS (blocks spawning child processes)
  - JOB_OBJECT_LIMIT_PROCESS_MEMORY (caps worker address space)

On non-Windows systems, returns None (POSIX RLIMITs remain in plugin_isolation).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

_JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
_JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
_JOB_OBJECT_EXTENDED_LIMIT_INFO = 9
_PROCESS_SET_QUOTA = 0x0100
_PROCESS_TERMINATE = 0x0001


@dataclass
class JobHandle:
    """Opaque handle to an attached Windows Job Object."""

    raw: int

    def close(self) -> None:
        if not self.raw:
            return
        if sys.platform == "win32":
            import ctypes

            try:
                ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(self.raw))
            except Exception:
                pass
        self.raw = 0


def restrict_worker(
    pid: int | None,
    *,
    max_memory_mb: int = 512,
    max_processes: int = 1,
) -> JobHandle | None:
    """Attach Windows Job-Object limits to `pid`. Safe no-op outside Windows."""
    if not pid or sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [(name, ctypes.c_ulonglong) for name in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
        )]

    class _BASIC_LIMIT_INFO(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_longlong),
            ("PerJobUserTimeLimit", ctypes.c_longlong),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _EXTENDED_LIMIT_INFO(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BASIC_LIMIT_INFO),
            ("IoInfo", _IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    k32 = ctypes.windll.kernel32
    job = k32.CreateJobObjectW(None, None)
    if not job:
        return None
    try:
        info = _EXTENDED_LIMIT_INFO()
        info.BasicLimitInformation.LimitFlags = (
            _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            | _JOB_OBJECT_LIMIT_ACTIVE_PROCESS
            | _JOB_OBJECT_LIMIT_PROCESS_MEMORY
        )
        info.BasicLimitInformation.ActiveProcessLimit = max(1, int(max_processes))
        info.ProcessMemoryLimit = max(64, int(max_memory_mb)) * 1024 * 1024
        ok = k32.SetInformationJobObject(
            ctypes.c_void_p(job),
            _JOB_OBJECT_EXTENDED_LIMIT_INFO,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            k32.CloseHandle(ctypes.c_void_p(job))
            return None
        proc = k32.OpenProcess(_PROCESS_SET_QUOTA | _PROCESS_TERMINATE, False, int(pid))
        if not proc:
            k32.CloseHandle(ctypes.c_void_p(job))
            return None
        try:
            assigned = k32.AssignProcessToJobObject(ctypes.c_void_p(job), ctypes.c_void_p(proc))
        finally:
            k32.CloseHandle(ctypes.c_void_p(proc))
        if not assigned:
            k32.CloseHandle(ctypes.c_void_p(job))
            return None
        return JobHandle(int(job))
    except Exception:
        k32.CloseHandle(ctypes.c_void_p(job))
        return None
