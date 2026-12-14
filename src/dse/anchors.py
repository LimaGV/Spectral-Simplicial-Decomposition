"""Analytic individual minima; tie policies are fixed before geometry is inspected.

Proofs, nonuniqueness and policy sensitivity are recorded in the validation report.
These witnesses certify objective minima, not invariance of DSE under other ties.
"""

from functools import lru_cache

import numpy as np
from scipy.optimize import brentq

ANCHOR_POLICY = "analytic-pareto-witness-v1"


def maf13_link(a, b):
    """A feasible residual-zero point: x_j=2*x_2*sin(2*pi*x_1+j*pi/5)."""
    return np.r_[a, b, 2 * b * np.sin(2 * np.pi * a + np.arange(3, 6) * np.pi / 5)]


def analytic_anchors(name, problem):
    """Return (decisions, proven lower bounds, independent acceptance explanations)."""
    m = problem.n_obj
    if name == "dtlz7":
        _, _, peak = dtlz7_landmarks()
        x = np.zeros((m, problem.n_var))
        x[:, :m - 1] = peak
        x[np.arange(m - 1), np.arange(m - 1)] = 0.
        lower = np.r_[np.zeros(m - 1), 2 * m - (m - 1) * dtlz7_q(peak)]
        proof = "f_i=x_i>=0 for i<M; f_M=2M+9M*mean(distance)-sum(q); unique global q peak certified"
        ties = "other shape coordinates at global q peak; all distance coordinates zero"
    elif name == "wfg4":
        x = wfg4_axis_decisions(problem)[np.roll(np.arange(m), -1)]
        lower = np.zeros(m)
        proof = "s_multi>=0; zero distance at y=.35; endpoint position transforms 0/1 give scaled sphere axes e_j, j!=i"
        ties = "cyclic scaled-axis witnesses; alternate axes and endpoint encodings explored separately"
    elif name == "wfg3":
        # At t_M=0, the degenerate position coordinates 2..M-1 are all 1/2.
        # The first reduced position is 0 (objectives 1..7) or 1 (objective 8).
        if problem.k % (m - 1):
            raise ValueError("WFG3 position blocks must have equal integer sizes")
        x = np.tile(problem.xu * .5, (m, 1))
        x[:, problem.k:] = problem.xu[problem.k:] * .35
        width = problem.k // (m - 1)
        x[:-1, :width] = 0.
        x[-1, :width] = problem.xu[:width]
        lower = np.zeros(m)
        proof = "nonnegative WFG3 distance and linear shape; constructed t_M=0 and t_1 endpoint"
        ties = "unused position blocks do not change the full vector at these minima"
    elif name == "maf9":
        # Projection of the origin onto each supporting line: unique minimum norm
        # among its infinitely many zero-distance minimizers, and in the Pareto polygon.
        x = (problem.vertices + np.roll(problem.vertices, -1, axis=0)) / 2
        lower = np.zeros(m)
        proof = "distance >=0; original edge midpoint has distance zero and is feasible"
        ties = "minimum decision norm among global minimizers; independent of DSE or optimizer scores"
    elif name == "maf13":
        # Select among residual-zero witnesses by minimum squared distance of (a,b)
        # to (1/2,1/2), with lexicographic (a,b) tie-breaking. This is an explicit policy.
        if problem.n_var != 5:
            raise ValueError("Certified MaF13 witnesses require the canonical five variables")
        x = np.tile(maf13_link(0., .5), (m, 1))
        x[1] = maf13_link(.5, 0.)
        x[2] = maf13_link(.5, 1.)
        lower = np.r_[0., 0., 0., np.full(m - 3, 1 / 16)]
        proof = "first three nonnegative; for extras u+v^5+w^5 >= u+(1-u)^5/16 >=1/16"
        ties = "residual-zero witness nearest shape center, then lexicographic; extras have unique minimizer"
    elif name in {"maf6", "maf8"}:
        lower = np.zeros(m)
        if name == "maf6":
            x = np.full((m, problem.n_var), .5)
            x[:-1, 0], x[-1, 0] = 1., 0.
            proof = "nonnegative trigonometric objectives; g=0 and x_1 endpoints attain zero"
            ties = "g=0 avoids dominated anchors; unused angular decisions fixed at 1/2"
        else:
            x = problem.vertices.copy()
            proof = "distance >=0, attained uniquely at the corresponding target vertex"
            ties = "unique minimizers for fixed vertex order"
    else:
        raise ValueError(f"No certified analytic anchor construction for {name}")
    details = [{"objective": i, "proven_lower_bound": float(lower[i]),
                "global_certificate": True, "proof": proof, "tie_policy": ties,
                "policy_id": ANCHOR_POLICY} for i in range(m)]
    return x, lower, details


def verify_anchors(problem, x, payoff, lower, g, h, atol=1e-9):
    """A solver status is never an acceptance certificate."""
    if x.shape != (problem.n_obj, problem.n_var) or payoff.shape != (problem.n_obj, problem.n_obj):
        raise ArithmeticError("Anchor/payoff dimensions differ from the original problem")
    if not np.isfinite(x).all() or not np.isfinite(payoff).all():
        raise ArithmeticError("Non-finite anchor data")
    if np.any(x < problem.xl - atol) or np.any(x > problem.xu + atol):
        raise ArithmeticError("Anchor violates original bounds")
    if (g.size and np.any(g > 0)) or (h.size and np.any(np.abs(h) > atol)):
        raise ArithmeticError("Anchor violates the original feasible domain")
    residual = np.abs(payoff.diagonal() - lower)
    if np.any(residual > atol):
        raise ArithmeticError("Anchor does not attain the proven lower bound")
    return residual


def dtlz7_q(t):
    return t * (1 + np.sin(3 * np.pi * t))


@lru_cache(maxsize=1)
def dtlz7_landmarks():
    """First maximum a, second-record crossing b, unique global maximum c.

    q''<0 on (1/6,1/3) and (5/6,1). For t<=2/3, q<=4/3,
    whereas q(5/6)=5/3. q'>0 on [2/3,5/6]. Thus c is global.
    q decreases from a to 1/2 and increases from 1/2 to c, giving
    nondominated coordinate intervals [0,a] and (b,c]. b is excluded:
    q(b)=q(a), so a dominates b. All root solves are algebra, not model calls.
    """
    def derivative(t):
        return 1 + np.sin(3 * np.pi * t) + 3 * np.pi * t * np.cos(3 * np.pi * t)
    kwargs = {"xtol": 5e-15, "rtol": 1e-14}
    a = brentq(derivative, 1 / 6, 1 / 3, **kwargs)
    c = brentq(derivative, 5 / 6, 1., **kwargs)
    b = brentq(lambda t: dtlz7_q(t) - dtlz7_q(a), .5, 2 / 3, **kwargs)
    return float(a), float(b), float(c)


def dtlz7_certificate():
    a, b, c = dtlz7_landmarks()
    def derivative(t):
        return 1 + np.sin(3 * np.pi * t) + 3 * np.pi * t * np.cos(3 * np.pi * t)
    return {"first_peak": a, "record_crossing_excluded": b, "global_peak": c,
            "q_global_max": float(dtlz7_q(c)), "last_objective_minimum": float(16 - 7 * dtlz7_q(c)),
            "first_stationarity_residual": float(abs(derivative(a))),
            "global_stationarity_residual": float(abs(derivative(c))),
            "crossing_residual": float(abs(dtlz7_q(b) - dtlz7_q(a))),
            "global_exclusion_bound_t_le_2_over_3": 4 / 3,
            "attained_value_at_5_over_6": 5 / 3,
            "root_brackets": [[1 / 6, 1 / 3], [.5, 2 / 3], [5 / 6, 1.]],
            "intervals": [[0., a], [b, c]], "second_interval_left_closed": False,
            "regions": 128, "proof": "q''<0 on both peak brackets; q<=4/3 before 2/3, q(5/6)=5/3; q'>0 on [2/3,5/6]"}


def wfg4_axis_decisions(problem, upper=False):
    """Canonical concave-shape axes; no inversion or objective evaluations."""
    m = problem.n_obj
    if m != 8 or problem.k != 14 or problem.n_var != 24:
        raise ValueError("WFG4 certificate requires the configured 14/10/8 instance")
    width = problem.k // (m - 1)
    y = np.full((m, problem.n_var), .35)
    y[:, :problem.k] = float(upper)  # s_multi(0)=s_multi(1)=1
    for axis in range(1, m):
        block = (m - 1 - axis) * width
        y[axis, block:block + width] = .35  # s_multi(.35)=0
    return y * problem.xu
