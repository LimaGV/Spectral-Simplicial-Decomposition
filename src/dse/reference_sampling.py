"""Independent mathematical sampling; no optimizers, payoff search or campaign data."""

import numpy as np
from scipy.stats.qmc import Sobol

from .anchors import maf13_link
from .reference_candidates import dtlz7_reference, wfg4_reference

EMPIRICAL = ("dtlz5", "dtlz6", "wfg3", "maf6")
SEED = 20261214


def sphere(count, dimensions, seed):
    rng = np.random.default_rng(seed)
    v = abs(rng.normal(size=(count, dimensions)))
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    return np.vstack((v, np.eye(dimensions)))


def sphere_decisions(v):
    x = np.full((len(v), 17), .5)
    for j in range(7):
        x[:, j] = 2 / np.pi * np.arctan2(v[:, 7 - j], np.linalg.norm(v[:, :7 - j], axis=1))
    return x


def polygon_decisions(problem, exponent, seed):
    samples = Sobol(2, scramble=True, rng=seed).random_base2(exponent - 3)
    root = np.sqrt(samples[:, 0])
    points = []
    for a, b in zip(problem.vertices, np.roll(problem.vertices, -1, axis=0), strict=True):
        points.append(root[:, None] * ((1 - samples[:, 1:]) * a + samples[:, 1:] * b))
        # Include complete edge support at a smaller independent boundary stratum.
        t = np.linspace(0., 1., 129)
        points.append((1 - t[:, None]) * a + t[:, None] * b)
    return np.unique(np.vstack((*points, [[0., 0.]])), axis=0)


def analytic_sample(name, problem, exponent=14, seed=SEED):
    if name == "dtlz2":
        f = sphere(2**exponent, 8, seed)
        return {"F": f, "X": sphere_decisions(f), "ideal": np.zeros(8), "nadir": np.ones(8)}
    if name == "dtlz7":
        return dtlz7_reference(2**(exponent - 7), seed)
    if name == "wfg4":
        return wfg4_reference(2**exponent, seed)
    if name in {"maf8", "maf9"}:
        x = polygon_decisions(problem, exponent, seed)
        bound = 2. if name == "maf8" else 2 * np.cos(np.pi / 8)
        return {"X": x, "ideal": np.zeros(8), "nadir": np.full(8, bound)}
    if name == "maf13":
        uvw = sphere(2**exponent, 3, seed)
        uvw = np.vstack((uvw, [0., 2**-.5, 2**-.5]))
        a = 2 / np.pi * np.arcsin(uvw[:, 0])
        b = 2 / np.pi * np.arctan2(uvw[:, 1], uvw[:, 2])
        x = np.array([maf13_link(first, second) for first, second in zip(a, b, strict=True)])
        extra = uvw[:, 0]**2 + uvw[:, 1]**10 + uvw[:, 2]**10
        f = np.c_[uvw, np.tile(extra[:, None], (1, 5))]
        return {"X": x, "F": f, "ideal": np.r_[np.zeros(3), np.full(5, 1 / 16)], "nadir": np.ones(8)}
    raise ValueError("No complete analytic-front sampler for this instance")


def collapsed_sample(name, problem, exponent=16, seed=SEED, *, return_last_target=False):
    """Stratify the full eight-parameter attainable image, not just g=0.

    Objective nondominance of a finite sample is only an empirical approximation
    to the full front. All decision mappings are constructive and feasible.
    """
    if name not in EMPIRICAL:
        raise ValueError("This sampler is only for the four incomplete-front cases")
    u = Sobol(8, scramble=True, rng=seed).random_base2(exponent)
    count = len(u)
    corners = ((np.arange(count)[:, None] >> np.arange(6)) & 1).astype(float)
    u[:count // 2, 7] **= 3
    u[count // 2:, 1:7] = corners[count // 2:]
    u[3 * count // 4:7 * count // 8, 0] = 1. if name == "wfg3" else 0.
    u[7 * count // 8:, 7] = 1.
    grid = []
    for g in np.linspace(0., 1., 33):
        block = np.empty((64, 8))
        block[:, 0] = 1. if name == "wfg3" else 0.
        block[:, 1:7] = ((np.arange(64)[:, None] >> np.arange(6)) & 1)
        block[:, 7] = g
        grid.append(block)
    arc = np.full((1025, 8), .5)
    arc[:, 0], arc[:, 7] = np.linspace(0., 1., len(arc)), 0.
    if name != "wfg3":
        arc[:, 0] = np.sin(arc[:, 0] * np.pi / 2)  # retain uniform arc angle at g=0
    witness = np.ones((1, 8))
    witness[0, 0] = 1. if name == "wfg3" else 0.
    witness[0, 7] = .1 if name == "wfg3" else 1.
    u = np.vstack((u, *grid, arc, witness))
    if name == "wfg3":
        y = np.empty((len(u), 24))
        y[:, :14] = np.repeat(u[:, :7], 2, axis=1)
        d = u[:, 7]
        # r_nonsep(a,b;2)=(a+b+2*|a-b|)/3; identical pairs reach only 2/3.
        left = np.where(d <= 2 / 3, 1.5 * d, 1.)
        right = np.where(d <= 2 / 3, 1.5 * d, 3 * (1 - d))
        y[:, 14::2] = (.35 + .65 * left)[:, None]
        y[:, 15::2] = (.35 + .65 * right)[:, None]
        x = y * problem.xu
    else:
        x = np.empty((len(u), problem.n_var))
        x[:, :7] = u[:, :7]
        gmax = 10. if name == "dtlz6" else 2.5
        g = u[:, 7] * gmax
        radius = 1 + (100. if name == "maf6" else 1.) * g
        # The certified pole (0,...,0,1) dominates all points with f8>=1
        # except itself. Parameterize f8 directly, covering the entire relevant
        # image even when the feasible x1 range is extremely narrow.
        x[:, 0] = 2 / np.pi * np.arcsin(u[:, 0] / radius)
        distance = (g / 10)**10 if name == "dtlz6" else .5 + np.sqrt(g / 10)
        x[:, 7:] = distance[:, None]
    x, indices = np.unique(x, axis=0, return_index=True)
    if return_last_target:
        return x, u[indices, 0] if name != "wfg3" else None
    return x


def exact_reference_endpoints(name, x, f, last_target=None):
    f = f.copy()
    if name in {"dtlz5", "dtlz6", "maf6"}:
        # cos(pi/2)=0 mathematically. Store that exact reference endpoint, not a
        # numerical epsilon artifact that creates false tradeoffs at the pole.
        f[x[:, 0] == 1., :7] = 0.
        if last_target is not None:
            # This is the analytically prescribed construction coordinate, not
            # clipping of model outputs or metric normalization.
            f[:, 7] = last_target
    return f


def maf6_off_arc_stratum(exponent=16, seed=SEED + 71):
    """Construct rare off-arc image strata using an analytic improvement bound.

    At fixed g,y=f8, a point improves arc objective j only if
    b_j < a_j*sqrt(1-y²)/sqrt(r²-y²). Along a segment toward the
    angular corner minimizing b_j, b_j is monotone. Bisection here constructs
    feasible samples satisfying that inequality; it never optimizes a model.
    The general sampler still covers the rest of the attainable parameters.
    """
    u = Sobol(10, scramble=True, rng=seed).random_base2(exponent)
    objective = np.arange(len(u)) % 3
    g = 1.5 + u[:, 6]

    def shape(angles):
        theta = (1 + 2 * g[:, None] * angles) * np.pi / (4 * (1 + g[:, None]))
        answer = np.empty(len(u))
        for j in range(3):
            rows = objective == j
            prefix = 6 if j == 0 else 6 - j
            answer[rows] = np.prod(np.cos(theta[rows, :prefix]), axis=1)
            if j:
                answer[rows] *= np.sin(theta[rows, prefix])
        return answer

    corner = np.ones((len(u), 6))
    corner[objective == 1, 5] = 0.
    corner[objective == 2, 4] = 0.
    corner[objective == 2, 5] = u[objective == 2, 5]
    a = np.where(objective == 2, 2**-2.5, .125)
    radius = 1 + 100 * g
    smallest = shape(corner)
    impossible = smallest * radius >= a
    g[impossible] = 2.5
    radius = 1 + 100 * g
    smallest = shape(corner)
    upper_y = np.sqrt(np.maximum(0., (a*a - smallest*smallest*radius*radius) / (a*a - smallest*smallest)))
    target = upper_y * u[:, 7]
    bound = a * np.sqrt(1 - target*target) / np.sqrt(radius*radius - target*target)
    initial = u[:, :6]
    lo, hi = np.zeros(len(u)), np.ones(len(u))
    for _ in range(40):
        mid = (lo + hi) / 2
        above = shape(initial + mid[:, None] * (corner - initial)) > bound
        lo = np.where(above, mid, lo)
        hi = np.where(above, hi, mid)
    fraction = hi + (1 - hi) * u[:, 8]
    x = np.empty((len(u), 17))
    x[:, 0] = 2 / np.pi * np.arcsin(target / radius)
    x[:, 1:7] = initial + fraction[:, None] * (corner - initial)
    x[:, 7:] = (.5 + np.sqrt(g / 10))[:, None]
    return x, target
