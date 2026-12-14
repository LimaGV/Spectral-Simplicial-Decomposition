"""Scalar mathematical oracles used only by validation, not production models.

DTLZ7: separated sum form. WFG4: scalar transition/reduction/concave shape,
independently coded from the canonical WFG equations. No Pymoo internals called.
"""

from math import cos, floor, fsum, pi, sin


def multimodal(y):
    z = abs(y - .35) / (2 * (floor(.35 - y) + .35))
    return min(1., max(0., (1 + cos(122 * pi * (.5 - z)) + 40 * z * z) / 12))


def dtlz7(x):
    distance = fsum(x[7:]) / 20
    last = 16 + 72 * distance - fsum(t * (1 + sin(3 * pi * t)) for t in x[:7])
    return [*x[:7], last]


def wfg4(x):
    transformed = [multimodal(v / (2 * (i + 1))) for i, v in enumerate(x)]
    t = [fsum(transformed[2 * i:2 * i + 2]) / 2 for i in range(7)]
    distance = fsum(transformed[14:]) / 10
    result = []
    for objective in range(8):
        factors = [sin(pi * value / 2) for value in t[:7 - objective]]
        if objective:
            factors.append(cos(pi * t[7 - objective] / 2))
        shape = 1.
        for value in factors:
            shape *= value
        result.append(distance + 2 * (objective + 1) * shape)
    return result
