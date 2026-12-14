"""Bounded offline subprocess execution and Windows memory containment."""

import ctypes
import json
import os
import stat
import subprocess
import time
from ctypes import wintypes

from ..registry import KnowledgeError


def directory_bytes(path):
    total = 0
    if path.exists():
        for item in path.rglob("*"):
            try:
                info = item.lstat()
            except FileNotFoundError:
                # SQLite may remove its transient journal between enumeration and stat.
                continue
            if stat.S_ISLNK(info.st_mode) or (
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                raise KnowledgeError("Execution storage contains an unsupported link.")
            if stat.S_ISREG(info.st_mode):
                total += info.st_size
    return total


def memory_bytes(process=None):
    if os.name != "nt":
        raise KnowledgeError("The reviewed executor memory boundary requires Windows.")

    class Memory(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (n, ctypes.c_size_t)
            for n in (
                "peak_rss",
                "rss",
                "peak_pool",
                "pool",
                "peak_nonpool",
                "nonpool",
                "pagefile",
                "peak_pagefile",
                "private",
            )
        ]

    value = Memory()
    value.cb = ctypes.sizeof(value)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    handle = process._handle if process is not None else kernel.GetCurrentProcess()
    call = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    call.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
    if not call(handle, ctypes.byref(value), value.cb):
        raise KnowledgeError("Executor memory accounting failed closed.")
    return max(value.rss, value.private)


class MemoryJob:
    """No child survives the job; hard job memory cap complements parent/tree polling."""

    def __init__(self, process, limit):
        if os.name != "nt":
            raise KnowledgeError("The reviewed hard memory boundary is unavailable.")

        class Basic(ctypes.Structure):
            _fields_ = [
                ("per_process_time", ctypes.c_int64),
                ("per_job_time", ctypes.c_int64),
                ("flags", wintypes.DWORD),
                ("min_ws", ctypes.c_size_t),
                ("max_ws", ctypes.c_size_t),
                ("active", wintypes.DWORD),
                ("affinity", ctypes.c_size_t),
                ("priority", wintypes.DWORD),
                ("scheduling", wintypes.DWORD),
            ]

        class IO(ctypes.Structure):
            _fields_ = [
                (name, ctypes.c_uint64)
                for name in (
                    "read_ops",
                    "write_ops",
                    "other_ops",
                    "read_bytes",
                    "write_bytes",
                    "other_bytes",
                )
            ]

        class Extended(ctypes.Structure):
            _fields_ = [
                ("basic", Basic),
                ("io", IO),
                ("process_limit", ctypes.c_size_t),
                ("job_limit", ctypes.c_size_t),
                ("peak_process", ctypes.c_size_t),
                ("peak_job", ctypes.c_size_t),
            ]

        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self.kernel.CreateJobObjectW.restype = wintypes.HANDLE
        self.kernel.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        self.kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.kernel.QueryInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.c_void_p,
        ]
        self.information_type = Extended
        self.handle = self.kernel.CreateJobObjectW(None, None)
        info = Extended()
        info.basic.flags = 0x2000 | 0x100 | 0x200
        info.process_limit = limit
        info.job_limit = limit
        if (
            not self.handle
            or not self.kernel.SetInformationJobObject(
                self.handle, 9, ctypes.byref(info), ctypes.sizeof(info)
            )
            or not self.kernel.AssignProcessToJobObject(self.handle, process._handle)
        ):
            self.close()
            raise KnowledgeError("Hard executor memory containment could not be established.")

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None

    def peak_memory(self):
        info = self.information_type()
        if not self.kernel.QueryInformationJobObject(
            self.handle, 9, ctypes.byref(info), ctypes.sizeof(info), None
        ):
            raise KnowledgeError("Executor job-memory accounting failed closed.")
        return info.peak_job


def worker_environment(storage_path):
    environment = {
        key: value
        for key, value in os.environ.items()
        if not any(
            word in key.upper()
            for word in (
                "TOKEN",
                "KEY",
                "SECRET",
                "PASSWORD",
                "CREDENTIAL",
                "GROQ",
                "SUPABASE",
                "OPENAI",
            )
        )
    }
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE"):
        environment.pop(key, None)
    environment.update(
        {
            key: "1"
            for key in (
                "HF_HUB_OFFLINE",
                "TRANSFORMERS_OFFLINE",
                "HF_DATASETS_OFFLINE",
                "HF_HUB_DISABLE_TELEMETRY",
                "PYTHONDONTWRITEBYTECODE",
            )
        }
    )
    environment.update(
        TOKENIZERS_PARALLELISM="false",
        OMP_NUM_THREADS="4",
        MKL_NUM_THREADS="4",
        HF_HOME=str(storage_path / "offline-hf-cache"),
    )
    return environment


def run_worker(
    command,
    payload,
    *,
    deadline,
    memory_limit,
    storage_path,
    storage_limit,
    cancelled=lambda: False,
):
    if cancelled():
        raise KnowledgeError("Execution cancelled before worker start.")
    parent = memory_bytes()
    if parent >= memory_limit or time.time() >= deadline:
        raise KnowledgeError("Execution deadline or memory cap exhausted.")
    if directory_bytes(storage_path) >= storage_limit:
        raise KnowledgeError("Execution working-storage cap exhausted.")
    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=worker_environment(storage_path),
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    job = None
    peak = parent
    started = time.monotonic()
    try:
        job = MemoryJob(process, max(1, memory_limit - parent))
        data = json.dumps(payload, ensure_ascii=True).encode()
        while True:
            if cancelled():
                raise KnowledgeError("Execution cancelled; uncommitted batch discarded.")
            if time.time() >= deadline:
                raise KnowledgeError("Execution deadline reached; uncommitted batch discarded.")
            used = memory_bytes() + max(memory_bytes(process), job.peak_memory())
            peak = max(peak, used)
            if used > memory_limit:
                raise KnowledgeError("Execution process-tree memory cap reached.")
            if directory_bytes(storage_path) > storage_limit:
                raise KnowledgeError("Execution working-storage cap reached.")
            try:
                output, _ = process.communicate(
                    data, timeout=min(0.05, max(0.001, deadline - time.time()))
                )
                break
            except subprocess.TimeoutExpired:
                data = None
        if process.returncode or len(output) > 2 * 1024**2:
            raise KnowledgeError(
                "The offline embedding worker failed; model input and diagnostics were suppressed."
            )
        try:
            result = json.loads(output)
        except (ValueError, UnicodeError):
            raise KnowledgeError("Invalid offline worker output.") from None
        peak = max(peak, memory_bytes() + job.peak_memory())
        if (
            time.time() >= deadline
            or directory_bytes(storage_path) > storage_limit
            or peak > memory_limit
        ):
            raise KnowledgeError(
                "Execution completed outside its deadline, memory or storage limit."
            )
        return result, {"seconds": time.monotonic() - started, "peak_tree_bytes": peak}
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=10)
        if job:
            job.close()
