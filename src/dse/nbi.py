"""NBI with the Das-Dennis quasi-normal; no replacement method on failure.

Full and local groups use original objectives, bounds and constraints.
Overdetermined systems use trust-constr/SVD, other systems use SLSQP.
This adapter is infrastructure-tested; campaign numerical validation is pending.
"""

import numpy as np
from scipy.optimize import Bounds, NonlinearConstraint, minimize

from .budget import BudgetExhausted


def chim(payoff):
    payoff = np.asarray(payoff, dtype=float)
    k = len(payoff)
    ideal = payoff.diagonal().copy()
    scale = payoff.max(axis=0) - ideal
    if np.any(scale <= 1e-12):
        raise ValueError("CHIM coincident extremes")
    vertices = (payoff - ideal) / scale
    if np.linalg.matrix_rank(vertices[1:] - vertices[0], tol=1e-10) != k - 1:
        raise ValueError("CHIM affine rank deficient")
    phi = vertices.T
    direction = -phi @ np.ones(k)
    if np.linalg.norm(direction) <= 1e-12:
        raise ValueError("CHIM has no usable quasi-normal")
    return ideal, scale, phi, direction / np.linalg.norm(direction)


def solve(problem, subset, anchor_x, payoff, beta, ledger, maxiter=100, *, prepared_chim=None):
    subset = np.asarray(subset)
    local_x = np.asarray(anchor_x)[subset]
    local_p = np.asarray(payoff)[np.ix_(subset, subset)]
    try:
        ideal, scale, phi, normal = chim(local_p) if prepared_chim is None else prepared_chim
    except ValueError as exc:
        return None, {"status": "degenerate_chim", "message": str(exc)}
    beta = np.asarray(beta, dtype=float)
    if beta.shape != (len(subset),) or np.any(beta < 0) or not np.isclose(beta.sum(), 1):
        raise ValueError("Invalid NBI barycentric coordinates")
    base = phi @ beta
    ledger.solver_calls += 1

    def values(z, phase="nbi_solver"):
        f, g, h = ledger.evaluate(problem, z[:-1], phase)
        eq = (f[0, subset] - ideal) / scale - base - z[-1] * normal
        return eq, g[0], h[0]

    def finite_jac(z, part):
        ledger.gradients += 1
        ledger.jacobians = getattr(ledger, "jacobians", 0) + 1
        center = values(z, "nbi_finite_difference")[part]
        jac = np.zeros((len(center), len(z)))
        for j in range(problem.n_var):
            step = np.sqrt(np.finfo(float).eps) * max(1., abs(z[j]))
            if z[j] + step > problem.xu[j]:
                step = -step
            probe = z.copy()
            probe[j] += step
            jac[:, j] = (values(probe, "nbi_finite_difference")[part] - center) / step
        if part == 0:
            jac[:, -1] = -normal
        return jac

    x0 = np.r_[beta @ local_x, 0.]
    def objective_jac(z):
        ledger.gradients += 1
        return np.r_[np.zeros(problem.n_var), -1.]

    bounds = Bounds(np.r_[problem.xl, -np.inf], np.r_[problem.xu, np.inf])
    overdetermined = len(subset) + problem.n_eq_constr > problem.n_var + 1
    if overdetermined:
        constraints = [NonlinearConstraint(lambda z: values(z)[0], 0., 0.,
                                           jac=lambda z: finite_jac(z, 0))]
        if problem.n_ieq_constr:
            constraints.append(NonlinearConstraint(lambda z: values(z)[1], -np.inf, 0.,
                                                    jac=lambda z: finite_jac(z, 1)))
        if problem.n_eq_constr:
            constraints.append(NonlinearConstraint(lambda z: values(z)[2], 0., 0.,
                                                    jac=lambda z: finite_jac(z, 2)))
        method, options = "trust-constr", {"maxiter": maxiter, "gtol": 1e-9,
                                           "factorization_method": "SVDFactorization"}
    else:
        constraints = [{"type": "eq", "fun": lambda z: values(z)[0],
                        "jac": lambda z: finite_jac(z, 0)}]
        if problem.n_ieq_constr:
            constraints.append({"type": "ineq", "fun": lambda z: -values(z)[1],
                                "jac": lambda z: -finite_jac(z, 1)})
        if problem.n_eq_constr:
            constraints.append({"type": "eq", "fun": lambda z: values(z)[2],
                                "jac": lambda z: finite_jac(z, 2)})
        method, options = "SLSQP", {"maxiter": maxiter, "ftol": 1e-10}
    try:
        result = minimize(lambda z: -z[-1], x0, method=method,
                          jac=objective_jac,
                          bounds=bounds, constraints=constraints, options=options)
        eq, g, h = values(result.x, "nbi_acceptance")  # Any new model vector is an optimization query.
    except BudgetExhausted:
        return None, {"status": "budget_exhausted", "solver": method}
    residual = float(np.max(np.abs(eq)))
    feasible = (np.all(g <= 1e-8) and np.all(np.abs(h) <= 1e-8) and
                np.all(result.x[:-1] >= problem.xl - 1e-10) and
                np.all(result.x[:-1] <= problem.xu + 1e-10))
    accepted = bool(result.success and feasible and residual <= 1e-7)
    return (result.x[:-1] if accepted else None), {
        "status": "accepted" if accepted else "solver_failure", "solver": method,
        "success": bool(result.success), "message": str(result.message),
        "equality_residual": residual, "feasible": bool(feasible),
        "nfev_scalar_objective": int(result.nfev), "iterations": int(result.nit)}
