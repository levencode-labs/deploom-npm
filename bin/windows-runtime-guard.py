"""Give the Windows Node launcher kernel ownership of the MCP process tree.

The runtime assigns itself before importing MCP or spawning descendants. Its
non-inheritable Job Object handle is duplicated into the live Node parent, then
closed locally. KILL_ON_JOB_CLOSE therefore also works for TerminateProcess or
an abrupt host exit, when Node cannot run a JavaScript signal handler.
"""
import ctypes
import os
import runpy
import sys
from ctypes import wintypes


class BasicLimits(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong), ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD), ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]


class ExtendedLimits(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", BasicLimits), ("IoInfo", ctypes.c_ulonglong * 6),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


def own_parent(parent_pid):
    if sys.platform != "win32":
        raise RuntimeError("WINDOWS_RUNTIME_OWNERSHIP_REQUIRED")
    if type(parent_pid) is not int or parent_pid <= 0 or parent_pid != os.getppid():
        raise RuntimeError("WINDOWS_RUNTIME_PARENT_IDENTITY_CHANGED")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    signatures = {
        "GetCurrentProcess": ([], wintypes.HANDLE),
        "OpenProcess": ([wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE),
        "GetProcessTimes": ([wintypes.HANDLE, *([ctypes.POINTER(wintypes.FILETIME)] * 4)], wintypes.BOOL),
        "WaitForSingleObject": ([wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
        "CreateJobObjectW": ([ctypes.c_void_p, wintypes.LPCWSTR], wintypes.HANDLE),
        "SetInformationJobObject": ([wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD], wintypes.BOOL),
        "AssignProcessToJobObject": ([wintypes.HANDLE, wintypes.HANDLE], wintypes.BOOL),
        "DuplicateHandle": ([wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.HANDLE),
                             wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.BOOL),
        "CloseHandle": ([wintypes.HANDLE], wintypes.BOOL),
    }
    for name, (arguments, result) in signatures.items():
        function = getattr(kernel, name)
        function.argtypes, function.restype = arguments, result

    def checked(value):
        if not value:
            raise ctypes.WinError(ctypes.get_last_error())
        return value

    def creation(handle):
        values = [wintypes.FILETIME() for _ in range(4)]
        checked(kernel.GetProcessTimes(handle, *(ctypes.byref(value) for value in values)))
        return values[0].dwHighDateTime << 32 | values[0].dwLowDateTime

    current = kernel.GetCurrentProcess()
    # PROCESS_DUP_HANDLE | PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE.
    parent = checked(kernel.OpenProcess(0x0040 | 0x1000 | 0x00100000, False, parent_pid))
    job = None
    try:
        # A PID reused after this interpreter started cannot become its owner.
        if creation(parent) > creation(current) or kernel.WaitForSingleObject(parent, 0) != 0x102:
            raise RuntimeError("WINDOWS_RUNTIME_PARENT_IDENTITY_CHANGED")
        job = checked(kernel.CreateJobObjectW(None, None))
        limits = ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = 0x00002000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        checked(kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)))
        checked(kernel.AssignProcessToJobObject(job, current))
        target = wintypes.HANDLE()
        # No descendant inherits a second handle that could keep the job alive.
        checked(kernel.DuplicateHandle(current, job, parent, ctypes.byref(target), 0, False, 2))
    except BaseException as error:
        # If assignment succeeded, closing the last handle may terminate this
        # interpreter immediately. Emit the refusal before closing that handle.
        print(f"Windows runtime ownership refused: {error}", file=sys.stderr, flush=True)
        raise
    finally:
        if job:
            checked(kernel.CloseHandle(job))
        checked(kernel.CloseHandle(parent))


def main():
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        raise RuntimeError("Expected the exact launcher process ID")
    own_parent(int(sys.argv[1]))
    sys.argv = ["deploom_mcp"]
    runpy.run_module("deploom_mcp", run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
