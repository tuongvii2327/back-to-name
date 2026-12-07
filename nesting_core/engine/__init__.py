"""Placement engines: one piece per call on top of a Layout."""

from .layout import Layout, Placement
from .scoring import SCORERS, HugScorer, bottomLeft
from .shapes import OrientedShape, ShapeCache

# Engine version: bump (003, 004, ...) whenever placement behaviour changes.
# 001 = NFP/BLF + bottom-left only; 002 = adds HugScorer. Independent of strategy versions.
ENGINE_VERSION = "002"

__all__ = [
    "ENGINE_VERSION",
    "Layout",
    "Placement",
    "bottomLeft",
    "HugScorer",
    "SCORERS",
    "OrientedShape",
    "ShapeCache",
]
