"""Indicators on a fixed, common minimization reference per problem."""

import numpy as np
from moocore import hypervolume, igd_plus, is_nondominated
from scipy.spatial import cKDTree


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
    f = _matrix(f, name="spacing population")
    if len(f) < 2:
        return None
    # The second exact L1 neighbor excludes self, retaining zero distances for
    # duplicate objective vectors. Avoid the previous O(n²) memory allocation.
    nearest = cKDTree(f).query(f, k=2, p=1, eps=0.)[0][:, 1]
    return float(np.std(nearest, ddof=1))


def gain_entropy(y, utopia, nadir):
    y, utopia, nadir = map(lambda a: np.asarray(a, dtype=float), (y, utopia, nadir))
    if (y.ndim not in {1, 2} or utopia.shape != (y.shape[-1],) or nadir.shape != utopia.shape or
            not np.isfinite(y).all() or not np.isfinite(utopia).all() or not np.isfinite(nadir).all()):
        raise ValueError("Finite responses and matching fixed gain extremes are required")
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


def _matrix(values, *, name, columns=None):
    result = np.asarray(values, dtype=float)
    if result.ndim == 1 and result.size == 0:
        result = result.reshape(0, columns or 2)
    if result.ndim != 2 or result.shape[1] < 2 or (columns is not None and result.shape[1] != columns):
        raise ValueError(f"{name}: expected a matrix with matching objective columns")
    if not np.isfinite(result).all():
        raise ValueError(f"{name}: nonfinite objective values")
    return result


def normalize(values, ideal, nadir):
    ideal, nadir = np.asarray(ideal, dtype=float), np.asarray(nadir, dtype=float)
    if ideal.ndim != 1 or len(ideal) < 2 or nadir.shape != ideal.shape or not np.isfinite([ideal, nadir]).all():
        raise ValueError("Finite matching fixed ideal/nadir vectors are required")
    scale = nadir - ideal
    tolerance = 1e-12 * np.maximum(1., np.maximum(abs(ideal), abs(nadir)))
    if not np.isfinite(scale).all() or np.any(scale <= tolerance):
        raise ValueError("Zero, reversed or numerically negligible normalization range")
    values = _matrix(values, name="normalization population", columns=len(ideal))
    return (values - ideal) / scale  # deliberately no clipping


def indicators(f, reference, ideal, nadir, hv_point):
    target = normalize(reference, ideal, nadir)
    if not len(target):
        raise ValueError("A nonempty fixed reference is required")
    z = normalize(f, ideal, nadir)
    hv_point = np.asarray(hv_point, dtype=float)
    if hv_point.shape != (z.shape[1],) or not np.isfinite(hv_point).all():
        raise ValueError("Finite matching fixed HV reference point required")
    if not len(z):
        return dict(igd_plus=None, hypervolume=0., spacing=None, gain_entropy=None,
                    hv_estimator="exact:moocore", hv_reference=hv_point.tolist(), hv_excluded_points=0)
    # A box with any coordinate >= r has zero volume. Exclude it only from HV;
    # all vectors still enter IGD+, Spacing and gain entropy without clipping.
    contributes = np.all(z < hv_point, axis=1)
    hv = float(hypervolume(z[contributes], ref=hv_point)) if contributes.any() else 0.
    return dict(igd_plus=float(igd_plus(z, ref=target)), hypervolume=hv,
                spacing=spacing(z), gain_entropy=float(np.mean(gain_entropy(f, ideal, nadir))),
                hv_estimator="exact:moocore", hv_reference=hv_point.tolist(),
                hv_excluded_points=int((~contributes).sum()))
