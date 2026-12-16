"""Reference-blind diversity selection and independent stored-history validation."""

from decimal import Decimal, localcontext
import hashlib
import subprocess

import numpy as np

from .environment import ROOT
from .diagnostic_hv import JAVA_HOME
from .metrics import normalize, nondominated

ORACLE_CLASSES = ROOT / ".cache/history-protocol-oracle"


def sha256(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            value.update(block)
    return value.hexdigest()


def unique_objectives(f):
    """Lexicographically ordered unique objective vectors; first paid representative."""
    values, indices = np.unique(np.asarray(f), axis=0, return_index=True)
    return values, indices


def diverse_indices(f, k, low, high):
    """Farthest-first Euclidean diversity, data-only common range, deterministic ties.

    No ideal, nadir, reference front, IGD+, HV, weights or random seed is accepted.
    Seed is farthest from the observed joint box centre; remaining points maximize
    distance to the selected set. Equal scores within 1e-12 use objective lex order.
    """
    values, original = unique_objectives(f)
    if not 0 <= k <= len(values):
        raise ValueError("Cardinality exceeds distinct nondominated objective vectors")
    span = np.asarray(high) - np.asarray(low)
    active = span > 0
    z = np.divide(values - low, span, out=np.zeros_like(values), where=active)
    centre = np.where(active, 0.5, 0.0)
    score = np.sum((z - centre) ** 2, axis=1)
    chosen = []
    distance = np.full(len(z), np.inf)
    available = np.ones(len(z), dtype=bool)
    for iteration in range(k):
        value = score if iteration == 0 else distance
        best = float(value[available].max())
        index = int(np.flatnonzero(available & (value >= best - 1e-12))[0])
        chosen.append(index)
        available[index] = False
        distance = np.minimum(distance, np.sum((z - z[index]) ** 2, axis=1))
    return original[np.asarray(chosen, dtype=int)]


def equal_cardinality(full, dsc, capacity):
    """Only the two observed ND sets enter scales and equal cardinality."""
    a, _ = unique_objectives(full)
    b, _ = unique_objectives(dsc)
    q = min(capacity, len(a), len(b))
    low = np.minimum(a.min(axis=0), b.min(axis=0))
    high = np.maximum(a.max(axis=0), b.max(axis=0))
    return (
        diverse_indices(full, q, low, high),
        diverse_indices(dsc, q, low, high),
        dict(
            cardinality=q,
            capacity=capacity,
            observed_joint_min=low.tolist(),
            observed_joint_max=high.tolist(),
            selection_tolerance=1e-12,
            reference_data_used=False,
        ),
    )


def history_archive(output, spec, expected_hashes):
    """Validate original bytes, all paid responses, duplicates and final archive."""
    for name, expected in expected_hashes.items():
        if sha256(output / name) != expected:
            raise ValueError(f"Stored artifact hash differs: {output.name}/{name}")
    with np.load(output / "history.npz", allow_pickle=False) as data:
        history = {k: data[k].copy() for k in ("X", "F", "G", "H", "phase", "group")}
    with np.load(output / "solutions.npz", allow_pickle=False) as data:
        final = {k: data[k].copy() for k in ("X", "F", "G", "H", "nd_X", "nd_F")}
    x, f, g, h = (history[k] for k in ("X", "F", "G", "H"))
    if len(x) != 50000 or f.shape != (50000, 8) or x.shape[1] != spec["n_variables"]:
        raise ValueError("Stored history shape/budget differs")
    if not all(np.isfinite(history[k]).all() for k in ("X", "F", "G", "H")):
        raise ValueError("Nonfinite paid history")
    if not (
        (x >= np.asarray(spec["lower_bounds"]) - 1e-10).all()
        and (x <= np.asarray(spec["upper_bounds"]) + 1e-10).all()
    ):
        raise ValueError("Decision outside original domain")
    feasible = (g <= 1e-8).all(axis=1) & (abs(h) <= 1e-8).all(axis=1)
    if not feasible.all():
        # Filtering remains valid, while any infeasible counts are made explicit.
        pass
    _, indices, inverse = np.unique(x, axis=0, return_index=True, return_inverse=True)
    for k in ("F", "G", "H"):
        if not np.array_equal(history[k], history[k][indices[inverse]]):
            raise ValueError("Duplicate decisions have conflicting responses/feasibility")
    # Global ND in all eight objectives, exactly the previous canonical definition.
    nx, nf = nondominated(x, f, g, h)
    ax, af = nondominated(*(final[k] for k in ("X", "F", "G", "H")))
    if not np.array_equal(ax, final["nd_X"]) or not np.array_equal(af, final["nd_F"]):
        raise ValueError("Stored conventional global ND archive differs")
    paid = {row.tobytes(): i for i, row in enumerate(x)}
    for i, row in enumerate(final["X"]):
        index = paid.get(row.tobytes())
        if index is None or any(
            not np.array_equal(final[k][i], history[k][index]) for k in ("F", "G", "H")
        ):
            raise ValueError("Returned decision/response has no exact paid association")
    return (
        history,
        final,
        nx,
        nf,
        dict(
            history_rows=len(x),
            feasible_rows=int(feasible.sum()),
            infeasible_rows=int((~feasible).sum()),
            unique_decisions=len(indices),
            duplicate_decision_rows=len(x) - len(indices),
            distinct_history_objectives=len(np.unique(f[feasible], axis=0)),
            conventional_count=len(af),
            global_history_count=len(nf),
            global_history_unique_objectives=len(np.unique(nf, axis=0)),
            original_hashes_verified=True,
            decision_response_integrity=True,
        ),
    )


def normalization_check(f, reference_record):
    ideal = np.asarray(reference_record["ideal"])
    nadir = np.asarray(reference_record["nadir"])
    z = normalize(f, ideal, nadir)
    # Independent per-coordinate algebra and selected high-precision Decimal values.
    expected = np.column_stack(
        [(f[:, j] - float(ideal[j])) / (float(nadir[j]) - float(ideal[j])) for j in range(8)]
    )
    np.testing.assert_array_equal(z, expected)
    ids = np.unique(
        np.r_[
            np.linspace(0, len(f) - 1, min(24, len(f)), dtype=int),
            np.argmin(f, axis=0),
            np.argmax(f, axis=0),
        ]
    )
    error = 0.0
    with localcontext() as context:
        context.prec = 50
        for i in ids:
            for j in range(8):
                a, b, v = map(
                    Decimal.from_float, (float(ideal[j]), float(nadir[j]), float(f[i, j]))
                )
                oracle = float((v - a) / (b - a))
                delta = abs(oracle - z[i, j])
                if delta > 1e-11 + 1e-12 * abs(oracle):
                    raise ValueError("Independent high-precision normalization mismatch")
                error = max(error, delta)
    return z, dict(
        decimal_checked_values=len(ids) * 8, maximum_absolute_difference=error, clipping_used=False
    )


class IndependentOracle:
    def __init__(self):
        self.process = subprocess.Popen(
            [
                str(JAVA_HOME / "bin/java.exe"),
                "-Xmx512m",
                "-XX:ActiveProcessorCount=1",
                "-cp",
                str(ORACLE_CLASSES),
                "HistoryOracle",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="ascii",
            bufsize=1,
        )

    def measure(self, f, reference, scale, queries=None):
        queries = np.empty((0, 8)) if queries is None else queries

        def rows(values):
            return "".join(" ".join(format(v, ".17g") for v in row) + "\n" for row in values)

        payload = (
            f"{len(f)} 8 {len(queries)} {len(reference)}\n"
            + rows([scale])
            + rows(f)
            + rows(queries)
            + rows(reference)
        )
        self.process.stdin.write(payload)
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError("Independent oracle failed: " + self.process.stderr.read())
        igd, self_dom, missing, dom, unique, seconds = map(float, line.split())
        return dict(
            igd_plus=None if len(reference) == 0 else igd,
            dominated_archive_rows=int(self_dom),
            unrepresented_nd_source_rows=int(missing),
            dominated_source_rows=int(dom),
            unique_objectives=int(unique),
            wall_seconds=seconds,
        )

    def close(self):
        if self.process.poll() is None:
            self.process.stdin.write("quit\n")
            self.process.stdin.flush()
            self.process.wait(timeout=10)
        self.process.stdin.close()
        self.process.stdout.close()
        self.process.stderr.close()
