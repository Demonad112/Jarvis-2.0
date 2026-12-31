"""Tests for OS-level plugin worker sandboxing (core/system/sandbox.py)."""

import sys

from core.system.sandbox import JobHandle, restrict_worker


def test_restrict_worker_handles_missing_pid_safely():
    assert restrict_worker(None) is None
    assert restrict_worker(0) is None


def test_restrict_worker_non_windows_noop():
    if sys.platform != "win32":
        assert restrict_worker(12345, max_memory_mb=256, max_processes=1) is None


def test_job_handle_close_is_idempotent():
    handle = JobHandle(0)
    handle.close()
    handle.close()
    assert handle.raw == 0
