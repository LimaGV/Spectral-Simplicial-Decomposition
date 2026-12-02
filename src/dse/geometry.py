"""Exact historical minimum-overlap selection, exhaustive for eight labels."""

from ._legacy.desc import CoverSearch, best_cover, build_geometry
from ._legacy.minimize_overlap import intersection_fraction, select_cover
from ._legacy.spectral import full_dimensional, intersection_margin

__all__ = ["CoverSearch", "best_cover", "build_geometry", "intersection_fraction",
           "select_cover", "full_dimensional", "intersection_margin"]
