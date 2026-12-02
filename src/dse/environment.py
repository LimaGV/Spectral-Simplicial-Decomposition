"""Portable software/hardware provenance without usernames, hostnames or secrets."""

import hashlib
import importlib
import importlib.metadata as metadata
import os
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ("numpy", "scipy", "pymoo", "moocore", "matplotlib", "PyYAML", "pytest", "pytest-cov", "ruff")


def capture():
    for name in ("numpy", "scipy", "pymoo", "moocore", "matplotlib", "yaml"):
        importlib.import_module(name)
    git = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                         text=True, check=False)
    dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True,
                           text=True, check=False)
    packages = {name: metadata.version(name) for name in PACKAGES}
    hardware = {}
    if sys.platform == "win32":
        import ctypes
        import winreg
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                        ("total_physical", ctypes.c_ulonglong), ("available_physical", ctypes.c_ulonglong),
                        ("total_page", ctypes.c_ulonglong), ("available_page", ctypes.c_ulonglong),
                        ("total_virtual", ctypes.c_ulonglong), ("available_virtual", ctypes.c_ulonglong),
                        ("extended_virtual", ctypes.c_ulonglong)]
        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            hardware["physical_memory_bytes"] = status.total_physical
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                hardware["cpu_model"] = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    return {"python": platform.python_version(), "implementation": platform.python_implementation(),
            "interpreter": sys.executable, "os": platform.platform(),
            "architecture": platform.machine(), "processor": platform.processor(),
            "logical_cpus": os.cpu_count(), "gpu_used": False, "hardware": hardware,
            "packages": packages,
            "all_packages": dict(sorted((d.metadata["Name"], d.version)
                                         for d in metadata.distributions())),
            "git_commit": git.stdout.strip() if git.returncode == 0 else None,
            "git_dirty": bool(dirty.stdout.strip()),
            "threads": {k: os.environ.get(k) for k in
                        ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}}


def code_hash():
    digest = hashlib.sha256()
    for directory, pattern in (("src", "*.py"), ("scripts", "*.py"),
                               ("configs", "*.yaml"), ("configs", "*.json")):
        for path in sorted((ROOT / directory).rglob(pattern)):
            digest.update(path.relative_to(ROOT).as_posix().encode())
            digest.update(path.read_bytes())
    for name in ("pyproject.toml", "uv.lock"):
        digest.update((ROOT / name).read_bytes())
    return digest.hexdigest()
