"""Core nesting package: checker, geometry, output writer."""

from .check import EPS, GAP, check

# Solver code version. Bump (002, 003, ...) whenever solver behaviour changes;
# benchmark CSVs and commit messages carry this code.
CODE_VERSION = "001"

__all__ = ["check", "EPS", "GAP", "CODE_VERSION"]
