"""Independent scalar DTLZ1 oracle and analytic simplex parametrization.

No pymoo call is used to compute expected objectives or the reference front.
"""

from math import cos, pi, prod

import numpy as np


def objective_oracle(x):
    x = np.atleast_2d(np.asarray(x, dtype=float))
    if x.shape[1] != 12 or not np.isfinite(x).all() or np.any((x < 0) | (x > 1)):
        raise ValueError("DTLZ1 requires twelve finite decisions in [0,1]")
    rows = []
    for row in x:
        g = 100 * sum((v - 0.5) ** 2 + 1 - cos(20 * pi * (v - 0.5)) for v in row[7:])
        rows.append(
            [0.5 * (1 + g) * prod(row[: 7 - j]) * (1 - row[7 - j] if j else 1) for j in range(8)]
        )
    return np.asarray(rows)


def front_decisions(f):
    """Inverse stick breaking; zeros have deterministic shape encoding zero."""
    f = np.atleast_2d(np.asarray(f, dtype=float))
    if f.shape[1] != 8 or np.any(f < 0) or not np.allclose(f.sum(axis=1), 0.5, atol=1e-14, rtol=0):
        raise ValueError("Expected points on the nonnegative DTLZ1 simplex")
    x = np.full((len(f), 12), 0.5)
    for j in range(7):
        total = f[:, : 8 - j].sum(axis=1)
        x[:, j] = np.divide(f[:, : 7 - j].sum(axis=1), total, out=np.zeros(len(f)), where=total > 0)
    return x


def reference_front(count=16384, seed=2026121516):
    rng = np.random.default_rng(seed)
    u = rng.random((count, 8))
    weights = -np.log(np.maximum(u, np.finfo(float).tiny))
    interior = 0.5 * weights / weights.sum(axis=1, keepdims=True)
    # Cover all vertices and all one-dimensional edges independently of payoff.
    boundary = [0.5 * np.eye(8)]
    for i in range(8):
        for j in range(i + 1, 8):
            edge = np.zeros((15, 8))
            edge[:, i] = np.arange(1, 16) / 32
            edge[:, j] = 0.5 - edge[:, i]
            boundary.append(edge)
    f = np.unique(np.vstack([interior, *boundary]), axis=0)
    return f, front_decisions(f)
