"""Analytic optima and independent references for the original pymoo DTLZ."""

from itertools import product
from time import perf_counter, process_time

import numpy as np
from moocore import is_nondominated
from pymoo.problems import get_problem
from scipy.optimize import brentq
from scipy.special import ndtri
from scipy.stats.qmc import Sobol


def problem_for(name, config):
    family, m = name.split("-m")
    m = int(m)
    k = config["dtlz"][family]
    parameters = {"alpha": 100} if family == "dtlz4" else {}
    return get_problem(family, n_var=m + k - 1, n_obj=m, **parameters)


def h7(x):
    return x * (1 + np.sin(3 * np.pi * x))


def intervals7():
    def derivative(x):
        return 1 + np.sin(3 * np.pi * x) + 3 * np.pi * x * np.cos(3 * np.pi * x)

    grid = np.linspace(0, 1, 2049)
    roots = [brentq(derivative, a, b) for a, b in zip(grid[:-1], grid[1:])
             if derivative(a) * derivative(b) < 0]
    maxima = [root for root in roots if derivative(root + 1e-7) < 0]
    first, last = maxima
    low = brentq(lambda x: h7(x) - h7(first), .5 + 1e-7, last)
    if h7(last) < max(h7(x) for x in [0, 1, *roots]):
        raise ArithmeticError("Last record is not the global DTLZ7 maximum")
    return (0., first), (low, last)


def axis_decisions(problem, linear):
    m = problem.n_obj
    x = np.full((m, problem.n_var), .5)
    x[:, :m - 1] = int(linear)
    for axis in range(1, m):
        x[axis, m - 1 - axis] = int(not linear)
    return x


def anchors(name, problem, policy="canonical"):
    """Select exact single-objective minimizers and verify against lower bounds."""
    started, cpu = perf_counter(), process_time()
    family = name.split("-")[0]
    m = problem.n_obj
    ideal = np.zeros(m)
    if family in {"dtlz1", "dtlz2", "dtlz3", "dtlz4"}:
        axes = axis_decisions(problem, family == "dtlz1")
        indices = np.roll(np.arange(m), -1) if policy == "canonical" else [1] + [0] * (m - 1)
        x = axes[indices]
    elif family == "dtlz5":
        x = np.full((m, problem.n_var), .5)
        x[:-1, 0], x[-1, 0] = 1, 0
        if policy == "shared":
            x[:-1, 1:m - 1] = 0
    elif family == "dtlz7":
        peak = intervals7()[1][1]
        x = np.zeros((m, problem.n_var))
        x[-1, :m - 1] = peak
        if policy == "canonical":
            x[:-1, :m - 1] = peak
            x[np.arange(m - 1), np.arange(m - 1)] = 0
        ideal[-1] = 2 * m - (m - 1) * h7(peak)
    else:
        raise ValueError(f"No analytic anchors for {name}")
    payoff = problem.evaluate(x)
    if not np.allclose(payoff.diagonal(), ideal, rtol=0, atol=1e-10):
        raise ArithmeticError(f"{name}: anchors did not attain the global lower bounds")
    return x, payoff, ideal, len(x), perf_counter() - started, process_time() - cpu


def dtlz5_reference(problem, count, seed, power):
    """Sample the exact reduced image (angular variables and scalar g)."""
    m = problem.n_obj
    k = problem.n_var - m + 1
    arc_x = np.full((count, problem.n_var), .5)
    arc_x[:, 0] = np.linspace(0, 1, count)
    arc = problem.evaluate(arc_x)
    sample = Sobol(m, scramble=True, seed=seed).random_base2(power)
    x = np.empty((len(sample), problem.n_var))
    x[:, :m - 1] = sample[:, :-1]
    g = (k / 4) * sample[:, -1] ** 3
    x[:, m - 1:] = .5 + np.sqrt(g / k)[:, None]
    f = problem.evaluate(x)
    # A point on the arc dominates if its cosine and sine can both fit.
    min_cos = np.min(f[:, :-1] / arc[0, :-1], axis=1)
    outside = min_cos**2 + f[:, -1]**2 < 1 - 1e-12
    x, f = x[outside], f[outside]
    nd = is_nondominated(f)
    x, f = x[nd], f[nd]
    if not len(f):
        raise ArithmeticError("DTLZ5 reference failed to represent its nondegenerate part")
    rng = np.random.default_rng(seed)
    keep = rng.choice(len(f), size=min(count // 2, len(f)), replace=False)
    curve = np.linspace(0, count - 1, count // 2, dtype=int)
    return (np.vstack([arc_x[curve], x[keep]]), np.vstack([arc[curve], f[keep]]), arc,
            np.maximum(arc.max(axis=0), f.max(axis=0)), count + len(sample), len(f))


def reference(name, problem, config):
    family = name.split("-")[0]
    m, seed, power = problem.n_obj, config["reference_seed"], config["reference_power"]
    count = 2**power
    extra = {"arc": np.empty((0, m)), "off_arc_nd_candidates": 0}
    if family == "dtlz5":
        x, f, arc, upper, evaluations, off_arc = dtlz5_reference(
            problem, count, seed, config["dtlz5_candidates_power"]
        )
        extra.update(arc=arc, off_arc_nd_candidates=off_arc)
        lower = np.zeros(m)
        description = "Arco analítico + imagem empírica não dominada fora do arco"
    elif family == "dtlz7":
        intervals = intervals7()
        u = Sobol(m - 1, scramble=True, seed=seed).random_base2(power)
        branch = (u >= .5).astype(int)
        pairs = np.asarray(intervals)[branch]
        x = np.zeros((len(u) + 2**(m - 1), problem.n_var))
        x[:len(u), :m - 1] = pairs[..., 0] + (2 * u - branch) * np.ptp(pairs, axis=-1)
        peak = intervals[1][1]
        x[len(u):, :m - 1] = np.asarray(list(product((0., peak), repeat=m - 1)))
        f = problem.evaluate(x)
        lower = np.r_[np.zeros(m - 1), 2 * m - (m - 1) * h7(peak)]
        upper = np.r_[np.full(m - 1, peak), 2 * m]
        evaluations = len(x)
        description = f"Regiões analíticas do DTLZ7 ({2**(m - 1)} componentes)"
    else:
        linear = family == "dtlz1"
        u = Sobol(m, scramble=True, seed=seed).random_base2(power)
        if linear:
            directions = -np.log1p(-u)
            unit = directions / directions.sum(axis=1, keepdims=True)
            pos = np.cumsum(unit, axis=1)[:, -2::-1] / np.cumsum(unit, axis=1)[:, :0:-1]
        else:
            normals = np.abs(ndtri(np.clip(u, 1e-15, 1 - 1e-15)))
            unit = normals / np.linalg.norm(normals, axis=1, keepdims=True)
            radii = np.sqrt(np.cumsum(unit**2, axis=1)[:, -2::-1])
            pos = np.arctan2(unit[:, :0:-1], radii) * 2 / np.pi
            if family == "dtlz4":
                pos **= 1 / problem.alpha
        x = np.full((len(u), problem.n_var), .5)
        x[:, :m - 1] = pos
        x = np.vstack([x, axis_decisions(problem, linear)])
        f = problem.evaluate(x)
        expected = .5 * unit if linear else unit
        if not np.allclose(f[:len(u)], expected, atol=1e-10, rtol=0):
            raise ArithmeticError(f"{name}: analytical reference and evaluator disagree")
        lower, upper = np.zeros(m), np.full(m, .5 if linear else 1.)
        evaluations = len(x)
        description = "Simplexo analítico uniforme" if linear else "Ortante esférico analítico uniforme"
    return dict(X=x, F=f, ideal=lower, nadir=upper, evaluations=evaluations,
                description=description, **extra)
