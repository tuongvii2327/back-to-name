"""Read constants.toml (repo root): every tunable constant and the on/off switches of the ideas.

    from nesting_core.constants import section, switches
    GA = section("optimize.ga")      # dict of one [optimize.ga] table
    SW = switches()                  # dict of the [switches] table

Another file can be used with the env var NESTING_CONSTANTS=path/to/file.toml.
Values are read once per process, at first use.
"""

import os
import tomllib
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "constants.toml"


def constantsPath():
    return Path(os.environ.get("NESTING_CONSTANTS", DEFAULT_PATH))


@lru_cache(maxsize=1)
def loadAll():
    with open(constantsPath(), "rb") as handle:
        return tomllib.load(handle)


def section(name):
    """Table by dotted name, e.g. "engine.shapes"."""
    node = loadAll()
    for part in name.split("."):
        if part not in node:
            raise KeyError(f"[{name}] missing in {constantsPath()}")
        node = node[part]
    return node


def switches():
    return dict(section("switches"))
