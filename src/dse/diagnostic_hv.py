"""Optional exact WFG indicator engine; same fixed normalized hypervolume.

Uses the locally verified MOEA Framework 5.1, never its optimization algorithms
or benchmark functions. The canonical metrics module and references stay intact.
"""

import hashlib
import os
import subprocess
from pathlib import Path

import numpy as np

from .environment import ROOT

MOEA_HOME = ROOT / ".cache/maf-validation/MOEAFramework-5.1"
JAVA_HOME = ROOT / ".cache/maf-validation/jdk/jdk-21.0.13.1+2"
CLASSES = ROOT / ".cache/evolutionary-hv"


def available():
    return (
        (MOEA_HOME / "lib/MOEAFramework-5.1.jar").is_file()
        and (JAVA_HOME / "bin" / "java.exe").is_file()
        and (CLASSES / "ExactHV.class").is_file()
    )


def child_peak_rss(pid):
    if os.name != "nt":
        try:
            for line in Path(f"/proc/{pid}/status").read_text().splitlines():
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) * 1024
        except OSError:
            return None
        return None
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("faults", wintypes.DWORD),
            *[
                (name, ctypes.c_size_t)
                for name in ("peak", "working", "pp", "p", "np", "n", "page", "pagepeak")
            ],
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(Counters),
        wintypes.DWORD,
    ]
    handle = kernel.OpenProcess(0x0400 | 0x0010, False, pid)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        result = Counters()
        result.cb = ctypes.sizeof(result)
        if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(result), result.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return int(result.peak)
    finally:
        kernel.CloseHandle(handle)


class ExactWFG:
    def __init__(self):
        if not available():
            raise FileNotFoundError(
                "Prepare the local exact indicator helper described in docs/evolutionary_performance.md"
            )
        self.process = None
        self.cpu_seconds = 0.0
        self.peak_rss_bytes = 0
        self.peak_memory_pool_bytes = 0
        self.calls = 0

    def start(self):
        cp = str(CLASSES) + os.pathsep + str(MOEA_HOME / "lib/*")
        self.process = subprocess.Popen(
            [
                str(JAVA_HOME / "bin/java.exe"),
                "-Xms16m",
                "-Xmx1g",
                "-XX:ActiveProcessorCount=1",
                "-cp",
                cp,
                "ExactHV",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="ascii",
            bufsize=1,
        )

    def __call__(self, points, *, ref):
        points = np.asarray(points, dtype=float)
        ref = np.asarray(ref, dtype=float)
        if points.ndim != 2 or points.shape[1] != len(ref) or not np.isfinite(points).all():
            raise ValueError("Finite matching objective matrix required")
        if not np.all(points < ref):
            raise ValueError("Only already filtered contributing boxes may reach WFG")
        if self.process is None:
            self.start()
        payload = f"{len(points)} {len(ref)}\n" + " ".join(format(v, ".17g") for v in ref) + "\n"
        payload += "".join(" ".join(format(v, ".17g") for v in row) + "\n" for row in points)
        self.process.stdin.write(payload)
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError("Exact WFG helper failed: " + self.process.stderr.read())
        hv, cpu, peak, pid = line.split()
        self.cpu_seconds = float(cpu) / 1e9
        self.peak_memory_pool_bytes = max(self.peak_memory_pool_bytes, int(peak))
        self.peak_rss_bytes = max(self.peak_rss_bytes, child_peak_rss(int(pid)) or 0)
        self.calls += 1
        return float(hv)

    def provenance(self):
        jar = MOEA_HOME / "lib/MOEAFramework-5.1.jar"
        source = ROOT / "scripts/java/ExactHV.java"
        return dict(
            engine="exact:MOEAFramework-WFG",
            version="5.1",
            reference_and_normalization="unchanged",
            jar_sha256=hashlib.sha256(jar.read_bytes()).hexdigest(),
            helper_source_sha256=hashlib.sha256(source.read_bytes()).hexdigest()
            if source.is_file()
            else None,
            python_wrapper_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            java_cpu_seconds_including_startup=self.cpu_seconds,
            indicator_peak_rss_bytes=self.peak_rss_bytes,
            memory_pool_peak_sum_upper_bound=self.peak_memory_pool_bytes,
            calls=self.calls,
            model_queries=0,
        )

    def close(self):
        if self.process is None:
            return
        if self.process.poll() is None:
            self.process.stdin.write("quit\n")
            self.process.stdin.flush()
            self.process.wait(timeout=30)
        self.process.stdin.close()
        self.process.stdout.close()
        self.process.stderr.close()
