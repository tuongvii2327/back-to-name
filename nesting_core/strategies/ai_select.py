"""Strategy driven by the trained models (brief 07): Model 2 picks the strategy, Model 1 the order.

Falls back to greedy B (restarts + gap fill) when the models or scikit-learn are missing.

Options:
    ai_angles  k > 0: greedy B tries only the model's top-k angles per piece plus 0/180 deg
               (faster placements); 0 (default) keeps every candidate angle
    use_model2 False: always greedy B, only Model 1's order is used
"""

STRATEGY_NAME = "ai_select"
STRATEGY_VERSION = "001"  # bump when the results of this strategy change


def _models():
    try:
        from ml.predict import loadModels

        return loadModels()
    except ImportError:
        return {}


def solve(problem, deadline, ai_angles=0, use_model2=True):
    from . import getStrategy

    models = _models()
    order = None
    angles = None
    choice = "greedy_b"
    if models:
        from ml.predict import predictAngles, predictOrderKey, predictStrategy

        key = predictOrderKey(models, problem)
        if key:
            order = sorted(range(len(problem.types)), key=lambda i: -problem.types[i].features.get(key, problem.types[i].area))
        if use_model2:
            choice = predictStrategy(models, problem) or "greedy_b"
        if ai_angles:
            top = predictAngles(models, problem, ai_angles)
            if top:
                angles = {t: sorted(set(a + [0.0, 180.0])) for t, a in top.items()}
    if choice == "greedy_b":
        return getStrategy("greedy_b").solve(problem, deadline, order=order, angles=angles, gap_fill=True, restarts=order is None)
    return getStrategy(choice).solve(problem, deadline, optimizer="sa", order=order)
