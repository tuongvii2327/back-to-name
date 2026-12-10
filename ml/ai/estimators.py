"""Model kinds a config.json can name: {"kind": ..., "params": {...}}; the seed is added per run."""

from sklearn.ensemble import (
    ExtraTreesClassifier,
    ExtraTreesRegressor,
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)

REGRESSORS = {"rf": RandomForestRegressor, "et": ExtraTreesRegressor, "hgb": HistGradientBoostingRegressor}
CLASSIFIERS = {"rf": RandomForestClassifier, "et": ExtraTreesClassifier, "hgb": HistGradientBoostingClassifier}


def makeModel(spec, seed, task):
    table = REGRESSORS if task == "reg" else CLASSIFIERS
    return table[spec["kind"]](random_state=seed, **spec.get("params", {}))
