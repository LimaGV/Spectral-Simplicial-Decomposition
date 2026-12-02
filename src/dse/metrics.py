"""Indicators on a fixed, common minimization reference per problem."""

import numpy as np
from moocore import hypervolume, igd_plus, is_nondominated
from scipy.spatial.distance import cdist


def nondominated(x, f, g=None, h=None, tolerance=1e-8):
    x, f = np.asarray(x), np.asarray(f)
    feasible = np.isfinite(f).all(axis=1)
    if g is not None and np.size(g):
        feasible &= np.all(np.asarray(g) <= tolerance, axis=1)
    if h is not None and np.size(h):
        feasible &= np.all(np.abs(h) <= tolerance, axis=1)
    indices = np.flatnonzero(feasible)
    if not len(indices):
        return x[:0], f[:0]
    _, unique = np.unique(x[indices], axis=0, return_index=True)
    indices = indices[np.sort(unique)]
    indices = indices[is_nondominated(f[indices], keep_weakly=False)]
    return x[indices], f[indices]


def spacing(f):
    f = np.asarray(f, dtype=float)
    if len(f) < 2:
        return None
    distances = cdist(f, f, metric="cityblock")
    np.fill_diagonal(distances, np.inf)
    return float(np.std(distances.min(axis=1), ddof=1))


def gain_entropy(y, utopia, nadir):
    y, utopia, nadir = map(lambda a: np.asarray(a, dtype=float), (y, utopia, nadir))
    if y.shape[-1] < 2:
        raise ValueError("At least two responses required")
    delta = utopia - nadir
    gains = np.clip(np.divide(y - nadir, delta, out=np.zeros_like(y),
                              where=np.abs(delta) > 1e-12), 0, 1)
    total = gains.sum(axis=-1, keepdims=True)
    p = np.divide(gains, total, out=np.zeros_like(gains), where=total > 0)
    logs = np.log(p, out=np.zeros_like(p), where=p > 0)
    # Zero total gain => 0; coincident extremes contribute 0, with log(m) retained.
    return -(p * logs).sum(axis=-1) / np.log(y.shape[-1])


def topsis(y, utopia, nadir, *, problem, weights=None):
    if problem != "turning":
        raise ValueError("TOPSIS is only defined for the turning application")
    y, utopia, nadir = map(lambda a: np.asarray(a, dtype=float), (y, utopia, nadir))
    weights = np.ones(y.shape[-1]) / y.shape[-1] if weights is None else np.asarray(weights)
    if weights.shape != utopia.shape or np.any(weights < 0) or weights.sum() <= 0:
        raise ValueError("Invalid TOPSIS weights")
    weights = weights / weights.sum()
    scale = nadir - utopia
    z = np.divide(y - utopia, scale, out=np.zeros_like(y), where=np.abs(scale) > 1e-12)
    active = np.abs(scale) > 1e-12
    positive = np.linalg.norm(z * weights, axis=-1)
    negative = np.linalg.norm((z - active) * weights, axis=-1)
    return np.divide(negative, positive + negative, out=np.full_like(negative, .5),
                     where=positive + negative > 0)


def indicators(f, reference, ideal, nadir, hv_point):
    f, reference = np.asarray(f), np.asarray(reference)
    scale = np.asarray(nadir) - ideal
    if np.any(scale <= 0) or not len(reference):
        raise ValueError("Fixed references must have positive ranges and nonempty targets")
    if not len(f):
        return dict(igd_plus=None, hypervolume=0., spacing=None, gain_entropy=None,
                    hv_estimator="exact:moocore", hv_reference=np.asarray(hv_point).tolist())
    z, target = (f - ideal) / scale, (reference - ideal) / scale
    return dict(igd_plus=float(igd_plus(z, ref=target)),
                hypervolume=float(hypervolume(z, ref=hv_point)),
                spacing=spacing(z), gain_entropy=float(np.mean(gain_entropy(f, ideal, nadir))),
                hv_estimator="exact:moocore", hv_reference=np.asarray(hv_point).tolist())
