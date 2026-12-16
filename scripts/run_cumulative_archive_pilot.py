"""Prepare by default; explicitly execute only the independent accumulated-archive pilot."""

# ruff: noqa: E402 -- set thread limits before importing numerical libraries

import argparse
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
import json
import multiprocessing
import os
from pathlib import Path
import subprocess
import sys

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"
os.environ["PYTHONUTF8"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dse.checkpoint import atomic_json
from dse.cumulative_analysis import analyze_pair, consolidate, pairs
from dse.cumulative_hv import run_hv
from dse.cumulative_pilot import BASE, BRANCH, REPORT, execute_case, plan, prepare, settings
from dse.environment import ROOT
from dse.history_protocols import ORACLE_CLASSES, sha256
from dse.diagnostic_hv import JAVA_HOME, available as hv_available

TESTS = ("tests/unit/test_history_protocols.py", "tests/unit/test_cumulative_pilot.py")
OWNED_FILES = (
    ".gitignore",
    "configs/cumulative_archive_pilot.yaml",
    "src/dse/history_protocols.py",
    "src/dse/cumulative_pilot.py",
    "src/dse/cumulative_analysis.py",
    "src/dse/cumulative_hv.py",
    "scripts/run_cumulative_archive_pilot.py",
    "scripts/java/HistoryOracle.java",
    *TESTS,
    "docs/cumulative_archive_performance.md",
)


def memory_status():
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [
            ("length", ctypes.c_ulong),
            ("load", ctypes.c_ulong),
            *[
                (n, ctypes.c_ulonglong)
                for n in (
                    "total",
                    "available",
                    "page",
                    "page_available",
                    "virtual",
                    "virtual_available",
                    "extended",
                )
            ],
        ]

    value = Status()
    value.length = ctypes.sizeof(value)
    if os.name == "nt" and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(value)):
        return dict(total_bytes=int(value.total), available_bytes=int(value.available))
    return dict(total_bytes=None, available_bytes=None)


def prepare_oracle():
    source = ROOT / "scripts/java/HistoryOracle.java"
    receipt = ORACLE_CLASSES / "source.sha256"
    if (
        (ORACLE_CLASSES / "HistoryOracle.class").exists()
        and receipt.exists()
        and receipt.read_text() == sha256(source)
    ):
        return
    ORACLE_CLASSES.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [str(JAVA_HOME / "bin/javac.exe"), "-d", str(ORACLE_CLASSES), str(source)],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    receipt.write_text(sha256(source), encoding="ascii")


def branch_guard():
    branch = subprocess.check_output(
        ["git", "branch", "--show-current"], cwd=ROOT, text=True
    ).strip()
    if branch != BRANCH:
        raise ValueError(f"Run only on {BRANCH}; found {branch}")
    subprocess.run(["git", "merge-base", "--is-ancestor", BASE, "HEAD"], cwd=ROOT, check=True)
    import yaml

    for path in (ROOT / "configs/experiment.yaml", ROOT / "configs/adaptive_dsc.yaml"):
        if yaml.safe_load(path.read_text()).get("campaign_enabled") is not False:
            raise ValueError("The definitive campaign must remain disabled")


def run_stage(jobs, function, name, maximum):
    """Bound concurrent processes and memory; retire each process after one case."""
    status = REPORT / f"{name}_status.json"
    limits = settings()
    snapshot = memory_status()
    available = snapshot["available_bytes"]
    capacity = (
        1
        if available is None
        else max(
            0,
            (available - limits["system_memory_reserve_bytes"])
            // limits["worker_memory_estimate_bytes"],
        )
    )
    workers = min(maximum, int(capacity))
    if workers < 1:
        raise MemoryError("Insufficient available memory; no new jobs launched")
    outcomes = []
    pending = iter(jobs)
    stopped = False
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=multiprocessing.get_context("spawn"), max_tasks_per_child=1
    ) as pool:
        active = {}
        exhausted = False
        while active or not exhausted:
            if (REPORT / "STOP_NEW_SEARCHES").exists() and name == "search":
                stopped = True
                exhausted = True
            while not exhausted and len(active) < workers:
                current = memory_status()["available_bytes"]
                if (
                    current is not None
                    and current
                    < limits["system_memory_reserve_bytes"] + limits["worker_memory_estimate_bytes"]
                ):
                    if not active:
                        raise MemoryError("Memory headroom lost; resume later")
                    break
                try:
                    job = next(pending)
                except StopIteration:
                    exhausted = True
                    break
                active[pool.submit(function, job)] = job
            if not active:
                continue
            done, _ = wait(active, timeout=5, return_when=FIRST_COMPLETED)
            for future in done:
                job = active.pop(future)
                try:
                    result = future.result()
                except Exception as exc:
                    result = dict(
                        case=job.get("key", job.get("problem")),
                        failure=f"{type(exc).__name__}: {exc}",
                    )
                outcomes.append(result)
            if done:
                atomic_json(
                    status,
                    dict(
                        completed=len(outcomes),
                        total=len(jobs),
                        workers=workers,
                        failures=[r for r in outcomes if r.get("failure")],
                        cases=outcomes,
                        initial_memory=snapshot,
                        stopped=stopped,
                    ),
                )
                if len(outcomes) % 8 == 0 or any(r.get("failure") for r in outcomes):
                    print(
                        f"{name}: {len(outcomes)}/{len(jobs)}; failures={sum(bool(r.get('failure')) for r in outcomes)}",
                        flush=True,
                    )
                if any(r.get("failure") for r in outcomes):
                    exhausted = True
    if stopped or len(outcomes) != len(jobs) or any(r.get("failure") for r in outcomes):
        raise RuntimeError(
            f"{name} incomplete; structured checkpoints/failures retained; rerun the same command"
        )


def scoped_tests():
    env = os.environ | {"DSE_VALIDATE_WITHOUT_NBI": "1", "DSE_VALIDATE_WITHOUT_MOLA": "1"}
    checked = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", *TESTS],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    atomic_json(
        REPORT / "tests.json",
        dict(
            exit_code=checked.returncode,
            command=["python", "-m", "pytest", "-q", *TESTS],
            output=checked.stdout[-5000:],
            stderr=checked.stderr[-2000:],
            new_optimizations=False,
        ),
    )
    checked.check_returncode()


def finalize_git():
    """Publish only this study, after execution/validation; never stage user instructions."""
    branch_guard()
    v = json.loads((REPORT / "validation.json").read_text())
    if not v["validated"] or v["searches"] != 192 or v["optimization_evaluations"] != 9600000:
        raise ValueError("Cannot finalize before all fresh runs and independent validation")
    prefix = REPORT.relative_to(ROOT).as_posix() + "/"

    def allowed(path):
        return path in OWNED_FILES or (
            path.startswith(prefix) and not path.startswith(prefix + "raw/")
        )

    staged = subprocess.check_output(
        ["git", "diff", "--cached", "--name-only"], cwd=ROOT, text=True
    ).splitlines()
    if any(not allowed(p) for p in staged):
        raise ValueError("Existing staged user changes found; no commit or push performed")
    selected = [
        *OWNED_FILES,
        *[
            p.relative_to(ROOT).as_posix()
            for p in REPORT.rglob("*")
            if p.is_file()
            and "raw" not in p.relative_to(REPORT).parts
            and p.suffix in (".json", ".csv", ".md")
        ],
    ]
    manifest = REPORT / "raw/git-pathspecs.nul"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_bytes(b"\0".join(p.encode("utf-8") for p in selected) + b"\0")
    subprocess.run(
        ["git", "add", f"--pathspec-from-file={manifest}", "--pathspec-file-nul"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    changed = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT)
    if changed.returncode == 1:
        subprocess.run(
            ["git", "commit", "-m", "Validate independent cumulative-archive DSC pilot [skip ci]"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
    elif changed.returncode != 0:
        raise RuntimeError("Cannot inspect staged changes")
    subprocess.run(
        ["git", "push", "-u", "origin", BRANCH],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--acknowledge-reference-scale-dependency", action="store_true")
    parser.add_argument(
        "--retry-hv",
        action="store_true",
        help="Explicitly allocate one additional bounded HV stage",
    )
    parser.add_argument("--finalize-git", action="store_true")
    args = parser.parse_args()
    if (args.finalize_git or args.retry_hv) and not args.execute:
        parser.error("--finalize-git/--retry-hv require --execute")
    branch_guard()
    prepare_oracle()
    prepare()
    if not args.execute:
        print(
            "Prepared: 192 independent searches; 9,600,000 optimization vectors; no searches launched."
        )
        return
    if not args.acknowledge_reference_scale_dependency:
        parser.error(
            "AGENTS.md reference-scale boundary violated by frozen construction; acknowledge explicitly before executing"
        )
    lock = REPORT / "EXECUTOR.lock"
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    with os.fdopen(descriptor, "w") as stream:
        json.dump(dict(pid=os.getpid(), branch=BRANCH), stream)
    try:
        atomic_json(
            REPORT / "execution_exception.json",
            dict(
                acknowledged=True,
                held_out_boundary_compliant=False,
                frozen_methodology_preserved=True,
                exact_hv_helper_available=hv_available(),
            ),
        )
        run_stage(plan(), execute_case, "search", settings()["search_workers_maximum"])
        run_stage(pairs(), analyze_pair, "igd", settings()["analysis_workers_maximum"])
        run_hv(retry=args.retry_hv)
        status = consolidate()
        scoped_tests()
        if args.finalize_git:
            finalize_git()
        print(json.dumps(status, ensure_ascii=False))
    except Exception as exc:
        atomic_json(
            REPORT / "executor_failure.json",
            dict(
                failure=f"{type(exc).__name__}: {exc}",
                searches_restarted_automatically=False,
                checkpoints_preserved=True,
            ),
        )
        raise
    finally:
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
