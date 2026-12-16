"""Memory-safe operational entry point; keep the running study's code identity intact.

Scientific code/configuration and its existing aggregate hash are unchanged.
This operational scheduler is versioned and its own hash is recorded separately.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import importlib.util
import json
import multiprocessing
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
WORKERS = 1
_engine = None


def engine():
    global _engine
    if _engine is None:
        path = ROOT / "scripts/run_cumulative_archive_pilot.py"
        spec = importlib.util.spec_from_file_location("cumulative_executor", path)
        _engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_engine)
    return _engine


def completed_case(job):
    """Only a completed receipt may enter the cache-only branch of execute_case."""
    m = engine()
    path = m.REPORT / "cases/search" / f"{job['key']}.json"
    if path.exists() and json.loads(path.read_text())["status"] == "completed":
        return m.execute_case(job)  # Checks study identity and every stored artifact hash.
    return None


def run_stage(jobs, function, name, maximum):
    m = engine()
    limits = m.settings()
    cap = min(WORKERS, maximum)
    outcomes, remaining = [], []
    for job in jobs:
        cached = completed_case(job) if name == "search" else None
        if cached is None:
            remaining.append(job)
        else:
            outcomes.append(cached)
    initial_memory = m.memory_status()

    def save(state, **extra):
        m.atomic_json(
            m.REPORT / f"{name}_status.json",
            dict(
                completed=len(outcomes),
                total=len(jobs),
                workers_maximum=cap,
                reused=sum(bool(r.get("reused")) for r in outcomes),
                cases=outcomes,
                failures=[r for r in outcomes if r.get("failure")],
                state=state,
                initial_memory=initial_memory,
                **extra,
            ),
        )

    save("ready")
    if outcomes:
        print(
            f"{name}: reused {len(outcomes)}/{len(jobs)}; no new queries for completed cases",
            flush=True,
        )
    last_notice = -float("inf")
    while remaining:
        if name == "search" and (m.REPORT / "STOP_NEW_SEARCHES").exists():
            save("stopped")
            raise RuntimeError(
                "STOP_NEW_SEARCHES is present; completed cases/checkpoints preserved"
            )
        snapshot = m.memory_status()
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
        count = min(cap, len(remaining), int(capacity))
        if count < 1:
            if time.monotonic() - last_notice >= 30:
                save(
                    "waiting_memory",
                    memory=snapshot,
                    required_available_bytes=limits["system_memory_reserve_bytes"]
                    + limits["worker_memory_estimate_bytes"],
                )
                print(
                    f"{name}: waiting for memory; {len(outcomes)}/{len(jobs)} preserved", flush=True
                )
                last_notice = time.monotonic()
            time.sleep(5)
            continue
        batch, remaining = remaining[:count], remaining[count:]
        # Crucially: join/release the whole pool before measuring memory again.
        with ProcessPoolExecutor(
            max_workers=count,
            mp_context=multiprocessing.get_context("spawn"),
            max_tasks_per_child=1,
        ) as pool:
            futures = {pool.submit(function, job): job for job in batch}
            for future in as_completed(futures):
                job = futures[future]
                try:
                    result = future.result()
                except Exception as exc:
                    result = dict(
                        case=job.get("key", job.get("problem")),
                        failure=f"{type(exc).__name__}: {exc}",
                    )
                outcomes.append(result)
                save("running", workers=count)
                if len(outcomes) % 8 == 0 or result.get("failure"):
                    print(
                        f"{name}: {len(outcomes)}/{len(jobs)}; failures={sum(bool(r.get('failure')) for r in outcomes)}",
                        flush=True,
                    )
        if any(r.get("failure") for r in outcomes):
            save("failed")
            raise RuntimeError(f"{name}: failure retained; no automatic search restart")
    save("completed")


def main():
    global WORKERS
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--workers", type=int, choices=(1, 2), default=1)
    parser.add_argument("--check-only", action="store_true")
    options, forwarded = parser.parse_known_args()
    WORKERS = options.workers
    m = engine()
    m.branch_guard()
    m.prepare()  # Existing configuration/code/frozen inputs must still match exactly.
    if options.check_only:
        reused = [r for j in m.plan() if (r := completed_case(j)) is not None]
        print(
            json.dumps(
                dict(
                    completed_validated=len(reused),
                    remaining=192 - len(reused),
                    optimization_evaluations_preserved=50000 * len(reused),
                    new_searches=0,
                    scientific_code_identity_unchanged=True,
                    workers=WORKERS,
                )
            )
        )
        return
    m.OWNED_FILES += (
        "ops/resume_cumulative_archive_pilot.py",
        "tests/unit/test_cumulative_resume.py",
    )
    m.TESTS += ("tests/unit/test_cumulative_resume.py",)
    m.atomic_json(
        m.REPORT / "runtime_scheduler.json",
        dict(
            source="ops/resume_cumulative_archive_pilot.py",
            source_sha256=m.sha256(Path(__file__)),
            scientific_code_sha256=json.loads((m.REPORT / "preparation.json").read_text())[
                "code_sha256"
            ],
            scientific_code_identity_unchanged=True,
            workers_maximum=WORKERS,
            admission="reserve plus per-worker estimate, measured only after previous pool closes",
            low_memory="wait and retry; never restart completed searches",
        ),
    )
    m.run_stage = run_stage
    sys.argv = [str(ROOT / "scripts/run_cumulative_archive_pilot.py"), *forwarded]
    m.main()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
