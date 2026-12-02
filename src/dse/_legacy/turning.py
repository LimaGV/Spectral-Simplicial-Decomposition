"""Original quadratic responses fitted to the 19 coded turning experiments."""

from pathlib import Path
from time import perf_counter, process_time

import numpy as np
from moocore import is_nondominated
from pymoo.core.problem import Problem
from pymoo.core.repair import Repair
from scipy.optimize import brentq
from scipy.special import ndtri
from scipy.stats.qmc import Sobol

LABELS = ("T", "MTTF", "WR", "Ra", "Rt", "Kp", "ROI", "OEE")
SIGN = np.array([-1, -1, 1, 1, 1, 1, -1, -1])
TERMS = ("intercept", "cs", "f", "md", "cs^2", "f^2", "md^2", "cs:f", "cs:md", "f:md")
import os
DATA = Path(os.environ.get("DSE_TURNING_DATA", Path(__file__).resolve().parents[3] / "data/raw/turning_ccd.csv"))
RADIUS = 2**.75


def features(x):
    return np.column_stack((np.ones(len(x)), x, x**2, x[:, 0] * x[:, 1],
                            x[:, 0] * x[:, 2], x[:, 1] * x[:, 2]))


class Turning(Problem):
    def __init__(self):
        observations = np.loadtxt(DATA, delimiter=",", skiprows=1)
        coeff, _, rank, _ = np.linalg.lstsq(features(observations[:, :3]),
                                          observations[:, 3:], rcond=None)
        if observations.shape != (19, 11) or rank != len(TERMS):
            raise ValueError("The original 19-run turning CCD is required")
        self.coeff = coeff
        self.radius = RADIUS
        super().__init__(n_var=3, n_obj=8, n_ieq_constr=1,
                         xl=np.full(3, -RADIUS), xu=np.full(3, RADIUS))

    def _evaluate(self, x, out, *args, **kwargs):
        out["F"] = (features(x) @ self.coeff) * SIGN
        out["G"] = np.sum(x**2, axis=1) - self.radius**2


class BallRepair(Repair):
    """Project trial decisions onto the original spherical feasible region."""

    def _do(self, problem, x, **kwargs):
        radius = problem.original.radius
        scale = np.maximum(1, np.linalg.norm(x, axis=1) / (radius * (1 - 4e-16)))
        return x / scale[:, None]


def quadratic_anchor(coeff, radius, side=1):
    """Solve the trust-region secular equation, including singular hard cases."""
    matrix = np.diag(2 * coeff[4:7])
    rows, cols = np.triu_indices(3, 1)
    matrix[rows, cols] = matrix[cols, rows] = coeff[7:]
    linear = coeff[1:4]
    values, vectors = np.linalg.eigh(matrix)
    rhs = vectors.T @ linear
    scale = max(np.abs(values).max(), np.abs(rhs).max(), np.finfo(float).tiny)
    h, b = values / scale, rhs / scale
    lower = max(0., -h[0])
    singular = h + lower <= 1e-13
    x = np.divide(-b, h + lower, out=np.zeros(3), where=~singular)
    multiple = False
    if np.linalg.norm(b[singular]) <= 1e-13 and np.linalg.norm(x) <= radius:
        free = np.sqrt(max(0., radius**2 - x @ x))
        if singular.any() and free > 1e-10:
            x[np.flatnonzero(singular)[0]] = side * free
            multiple = True
        lam = lower
    else:
        def secular(lam):
            with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
                terms = np.divide(b, h + lam, out=np.zeros(3), where=b != 0)
                return float(np.linalg.norm(terms) - radius)

        upper = lower + 1.
        while secular(upper) > 0:
            upper = lower + 2 * (upper - lower)
        lam = brentq(secular, lower, upper, xtol=1e-15)
        x = -b / (h + lam)
    x = vectors @ x
    lam *= scale
    norm = np.linalg.norm(x)
    residual = np.linalg.norm(matrix @ x + linear + lam * x)
    if (norm > radius + 1e-8 or residual > scale * 1e-8
            or lam * abs(norm - radius) > scale * 1e-8 or values[0] + lam < -scale * 1e-12):
        raise ArithmeticError("Quadratic anchor failed the global trust-region certificate")
    return x, lam, residual, multiple


def turning_anchors(problem, policy):
    wall, cpu = perf_counter(), process_time()
    solved = [quadratic_anchor(coeff * sign, problem.radius, 1 if policy == "canonical" else -1)
              for coeff, sign in zip(problem.coeff.T, SIGN)]
    x = np.asarray([row[0] for row in solved])
    payoff = problem.evaluate(x, return_values_of=["F"])
    return x, payoff, payoff.diagonal(), len(x), perf_counter() - wall, process_time() - cpu, solved


def turning_reference(problem, seed, power, count):
    """Independent scrambled Sobol points in the ball and on its surface."""
    u = Sobol(4, scramble=True, seed=seed).random_base2(power)
    normals = ndtri(np.clip(u[:, :3], 1e-15, 1 - 1e-15))
    sphere = problem.radius * normals / np.linalg.norm(normals, axis=1, keepdims=True)
    x = np.vstack((sphere * u[:, 3:]**(1 / 3), sphere))
    f = problem.evaluate(x, return_values_of=["F"])
    nd = is_nondominated(f, keep_weakly=False)
    x, f = x[nd], f[nd]
    extremes = np.r_[f.argmin(axis=0), f.argmax(axis=0)]
    sample = np.random.default_rng(seed).choice(len(f), min(count, len(f)), replace=False)
    keep = np.unique(np.r_[extremes, sample])
    return dict(X=x[keep], F=f[keep], ideal=f.min(axis=0), nadir=f.max(axis=0),
                arc=np.empty((0, 8)), evaluations=2 * len(u),
                description="Referência empírica Sobol independente na bola e na superfície",
                nd_candidates=len(f))
