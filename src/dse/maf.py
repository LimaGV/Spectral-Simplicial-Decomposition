"""MaF6/8/9/13 formulas, cross-checked against BIMK/PlatEMO sources.

Research use attribution: Tian et al., PlatEMO, IEEE CIM 12(4), 2017, 73-87.
Benchmark definition: Cheng et al., Complex & Intelligent Systems 3, 2017, 67-81.
See docs/third_party.md for exact upstream locations and validation limits.
"""

import numpy as np
from pymoo.core.problem import Problem
from scipy.spatial.distance import cdist


class MaF(Problem):
    def __init__(self, number, n_obj=8, n_var=None):
        if number not in {6, 8, 9, 13}:
            raise ValueError("Unsupported MaF number")
        if not isinstance(n_obj, (int, np.integer)) or n_obj < 3:
            raise ValueError("MaF requires at least three objectives")
        self.number = number
        if number in {8, 9}:
            if n_var not in {None, 2}:
                raise ValueError("MaF8/9 require two decision variables")
            n_var, lower, upper = 2, np.full(2, -10000.), np.full(2, 10000.)
            angles = np.pi / 2 - np.arange(1, n_obj + 1) * 2 * np.pi / n_obj
            self.vertices = np.column_stack((np.cos(angles), np.sin(angles)))
            self.polygons = []
            if number == 9:
                for length in range(1, int(np.ceil(n_obj / 2 - 2)) + 1):
                    for head in range(n_obj):
                        tail = head + length
                        a, b, c, d = self.vertices[
                            np.array([head - 1, head, tail, tail + 1]) % n_obj]
                        matrix = np.column_stack((b - a, -(d - c)))
                        intersect = a + np.linalg.solve(matrix, c - a)[0] * (b - a)
                        points = self.vertices[np.arange(head, tail + 1) % n_obj]
                        self.polygons.append(np.vstack((points, 2 * intersect - points)))
        elif number == 6:
            n_var = n_obj + 9 if n_var is None else n_var
            if n_var < n_obj:
                raise ValueError("MaF6 requires at least one distance variable")
            lower, upper = np.zeros(n_var), np.ones(n_var)
        else:
            n_var = 5 if n_var is None else n_var
            if n_var != 5:
                raise ValueError("Canonical MaF13 requires exactly five variables")
            lower, upper = np.r_[0., 0., np.full(n_var - 2, -2.)], np.r_[1., 1., np.full(n_var - 2, 2.)]
        super().__init__(n_var=n_var, n_obj=n_obj, n_ieq_constr=int(number == 9),
                         xl=lower, xu=upper)

    def invalid_mask(self, x):
        x = np.atleast_2d(np.asarray(x, dtype=float))
        if x.shape[1] != 2 or not np.isfinite(x).all():
            raise ValueError("Expected finite two-dimensional decisions")
        def inside(vertices, strict=False):
            membership = np.zeros(len(x), dtype=bool)
            boundary = np.zeros(len(x), dtype=bool)
            for a, b in zip(vertices, np.roll(vertices, -1, axis=0), strict=True):
                edge = b - a
                norm2 = edge @ edge
                t = np.clip((x - a) @ edge / norm2, 0, 1)
                boundary |= np.linalg.norm(x - (a + t[:, None] * edge), axis=1) <= 1e-10
                # Discard only exactly horizontal edges. Skipping a tiny nonzero
                # rise can drop one crossing and invert parity far from the edge.
                if edge[1] != 0:
                    crossing = ((a[1] > x[:, 1]) != (b[1] > x[:, 1]))
                    membership ^= crossing & (x[:, 0] < a[0] + edge[0] * (x[:, 1] - a[1]) / edge[1])
            return membership & ~boundary if strict else membership | boundary
        bad = np.zeros(len(x), dtype=bool)
        for polygon in self.polygons:
            bad |= inside(polygon, strict=True)
        return bad & ~inside(self.vertices)

    def _evaluate(self, x, out, *args, **kwargs):
        x = np.asarray(x, dtype=float)
        if x.ndim != 2 or x.shape[1] != self.n_var or not np.isfinite(x).all():
            raise ValueError("Invalid or nonfinite decision matrix")
        m = self.n_obj
        if self.number == 6:
            g = np.sum((x[:, m - 1:] - .5)**2, axis=1)
            theta = x[:, :m - 1].copy()
            theta[:, 1:] = (1 + 2 * g[:, None] * theta[:, 1:]) / (2 + 2 * g[:, None])
            cosine = np.column_stack((np.ones(len(x)), np.cos(theta * np.pi / 2)))
            sine = np.column_stack((np.ones(len(x)), np.sin(theta[:, ::-1] * np.pi / 2)))
            out["F"] = (1 + 100 * g[:, None]) * np.cumprod(cosine, axis=1)[:, ::-1] * sine
        elif self.number == 8:
            out["F"] = cdist(x, self.vertices)
        elif self.number == 9:
            a, b = self.vertices, np.roll(self.vertices, -1, axis=0)
            edge = b - a
            relative = x[:, None, :] - a[None, :, :]
            out["F"] = np.abs(edge[None, :, 0] * relative[:, :, 1] -
                              edge[None, :, 1] * relative[:, :, 0]) / np.linalg.norm(edge, axis=1)
            out["G"] = np.where(self.invalid_mask(x), 1., -1.)[:, None]
        else:
            d = self.n_var
            y = x - 2 * x[:, 1:2] * np.sin(2 * np.pi * x[:, :1] +
                                           np.arange(1, d + 1) * np.pi / d)
            a, b = x[:, 0] * np.pi / 2, x[:, 1] * np.pi / 2
            f1 = np.sin(a) + 2 * np.mean(y[:, 3::3]**2, axis=1)
            f2 = np.cos(a) * np.sin(b) + 2 * np.mean(y[:, 4::3]**2, axis=1)
            f3 = np.cos(a) * np.cos(b) + 2 * np.mean(y[:, 2::3]**2, axis=1)
            extra = f1**2 + f2**10 + f3**10 + 2 * np.mean(y[:, 3:]**2, axis=1)
            out["F"] = np.column_stack((f1, f2, f3, np.tile(extra[:, None], (1, m - 3))))
