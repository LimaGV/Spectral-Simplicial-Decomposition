"""Candidate references for DTLZ7/WFG4 only; no global metric policy changes."""

import numpy as np

from .anchors import dtlz7_landmarks, dtlz7_q


def dtlz7_front_mask(x):
    """Analytical Pareto membership, including the strict record-crossing bound."""
    x = np.atleast_2d(np.asarray(x, dtype=float))
    if x.shape[1] != 27:
        raise ValueError("Expected DTLZ7 decisions with 27 variables")
    a, b, c = dtlz7_landmarks()
    t = x[:, :7]
    return (np.isfinite(x).all(axis=1) & np.all(x[:, 7:] == 0., axis=1) &
            np.all(((t >= 0.) & (t <= a)) | ((t > b) & (t <= c)), axis=1))


def dtlz7_reference(per_region=128, seed=20261214):
    if not isinstance(per_region, int) or per_region < 1:
        raise ValueError("A positive number of points per region is required")
    a, b, c = dtlz7_landmarks()
    rng = np.random.default_rng(seed)
    labels = np.repeat(np.arange(128), per_region)
    bits = ((labels[:, None] >> np.arange(7)) & 1).astype(bool)
    lo, hi = np.where(bits, b, 0.), np.where(bits, c, a)
    # Stay strictly inside the second interval; b itself is dominated by a.
    unit = np.clip(rng.random((len(labels), 7)), 1e-10, 1 - 1e-10)
    x = np.zeros((len(labels) + 9, 27))
    x[:len(labels), :7] = lo + (hi - lo) * unit
    x[-8:-1, :7] = np.eye(7) * c
    x[-1, :7] = c
    labels = np.r_[labels, 0, 1 << np.arange(7), 127]
    f = np.c_[x[:, :7], 16 - dtlz7_q(x[:, :7]).sum(axis=1)]
    ideal = np.r_[np.zeros(7), 16 - 7 * dtlz7_q(c)]
    nadir = np.r_[np.full(7, c), 16.]
    assert dtlz7_front_mask(x).all()
    return {"X": x, "F": f, "region": labels, "ideal": ideal, "nadir": nadir,
            "hv_reference_candidate_raw": nadir + .1 * (nadir - ideal)}


def wfg4_reference(count=16384, seed=20261214):
    if not isinstance(count, int) or count < 1:
        raise ValueError("A positive sphere sample count is required")
    rng = np.random.default_rng(seed)
    u = np.abs(rng.normal(size=(count, 8)))
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    u = np.vstack((u, np.eye(8)))
    scale = 2 * np.arange(1, 9)
    f = u * scale
    return {"F": f, "ideal": np.zeros(8), "nadir": scale,
            "hv_reference_candidate_raw": 1.1 * scale}
