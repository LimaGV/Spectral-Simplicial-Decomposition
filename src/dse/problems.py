"""Historical registry plus certified DTLZ1; original model/domain preserved."""

import numpy as np
from pymoo.problems import get_problem
from scipy.optimize import minimize

from ._legacy.problems import axis_decisions
from .anchors import analytic_anchors, verify_anchors
from ._legacy.turning import SIGN, Turning, quadratic_anchor

BASE_NAMES = ("dtlz2", "dtlz5", "dtlz6", "wfg3", "maf6", "maf8", "maf9", "maf13", "turning")
NAMES = (*BASE_NAMES, "dtlz7", "wfg4", "dtlz1")


def make_problem(spec):
    name = spec["name"]
    if name not in NAMES or spec["n_objectives"] != 8:
        raise ValueError("Only registered eight-objective instances are allowed")
    if name == "dtlz1" and (spec["n_variables"] != 12 or spec.get("k") != 5):
        raise ValueError("DTLZ1 requires n_var=12 and k=5")
    if name == "dtlz7" and (spec["n_variables"] != 27 or spec.get("k") != 20):
        raise ValueError("DTLZ7 requires 27 variables and k=20")
    if name == "wfg4" and (spec["n_variables"] != 24 or spec.get("k") != 14 or spec.get("l") != 10):
        raise ValueError("WFG4 requires k=14, l=10, n_var=24")
    if name == "turning":
        p = Turning()
    elif name.startswith("maf"):
        from .maf import MaF
        p = MaF(int(name[3:]), n_obj=8, n_var=spec["n_variables"])
    else:
        kwargs = {"k": spec["k"]} if name in {"wfg3", "wfg4"} else {}
        if name == "wfg4":
            kwargs["l"] = spec["l"]
        p = get_problem(name, n_obj=8, n_var=spec["n_variables"], **kwargs)
    if p.n_var != spec["n_variables"]:
        raise ValueError("Decision dimension mismatch")
    if not (np.allclose(p.xl, spec["lower_bounds"]) and
            np.allclose(p.xu, spec["upper_bounds"])):
        raise ValueError("Configured bounds differ from the implemented problem")
    return p


def anchor_decisions(name, problem, ledger, *, maxiter=150):
    """Canonical historical anchors where available; numerical anchors remain provisional."""
    m = problem.n_obj
    diagnostics = []
    if name == "dtlz1":
        from .dtlz1_validation import front_decisions
        x = front_decisions(.5 * np.eye(8))[np.roll(np.arange(8), -1)]
        payoff, g, h = ledger.evaluate(problem, x, "payoff")
        verify_anchors(problem, x, payoff, np.zeros(8), g, h)
        return x, payoff, [{"global_certificate": True, "proof": "nonnegative simplex, g=0"} for _ in range(8)]
    if name in {"wfg3", "maf6", "maf8", "maf9", "maf13", "dtlz7", "wfg4"}:
        x, lower, diagnostics = analytic_anchors(name, problem)
        payoff, g, h = ledger.evaluate(problem, x, "payoff")
        residual = verify_anchors(problem, x, payoff, lower, g, h)
        for row, error in zip(diagnostics, residual, strict=True):
            row["lower_bound_residual"] = float(error)
            row["feasible"] = True
        return x, payoff, diagnostics
    if name == "dtlz2":
        x = axis_decisions(problem, False)[np.roll(np.arange(m), -1)]
    elif name in {"dtlz5", "dtlz6", "maf6"}:
        x = np.full((m, problem.n_var), .5)
        if name == "dtlz6":
            x[:, m - 1:] = 0
        x[:-1, 0], x[-1, 0] = 1, 0
    elif name == "turning":
        ledger.solver_calls += m
        solved = [quadratic_anchor(c * s, problem.radius) for c, s in zip(problem.coeff.T, SIGN)]
        x = np.asarray([s[0] for s in solved])
        diagnostics = [{"global_certificate": True, "multiplier": s[1], "residual": s[2],
                        "multiple": bool(s[3])} for s in solved]
    elif name == "maf8":
        x = problem.vertices.copy()
    else:
        x = []
        for j in range(m):
            ledger.solver_calls += 1
            def objective(point):
                return ledger.evaluate(problem, point, "anchor_solver")[0][0, j]
            def numerical_jac(function, point):
                ledger.gradients += 1
                center = function(point)
                columns = []
                for variable in range(problem.n_var):
                    step = np.sqrt(np.finfo(float).eps) * max(1., abs(point[variable]))
                    if point[variable] + step > problem.xu[variable]:
                        step = -step
                    probe = point.copy()
                    probe[variable] += step
                    columns.append((function(probe) - center) / step)
                return np.asarray(columns).T
            start = (problem.xl + problem.xu) / 2
            constraints = []
            if problem.n_ieq_constr:
                def inequality(z):
                    return -ledger.evaluate(problem, z, "anchor_constraint")[1][0]
                constraints = [{"type": "ineq", "fun": inequality,
                                "jac": lambda z: numerical_jac(inequality, z)}]
            result = minimize(objective, start, bounds=list(zip(problem.xl, problem.xu)),
                              method="SLSQP", jac=lambda z: numerical_jac(objective, z),
                              constraints=constraints,
                              options={"maxiter": maxiter, "ftol": 1e-10})
            x.append(result.x)
            diagnostics.append({"success": bool(result.success), "message": str(result.message),
                                "globally_certified": False})
        x = np.asarray(x)
    payoff = ledger.evaluate(problem, x, "payoff")[0]
    return x, payoff, diagnostics
