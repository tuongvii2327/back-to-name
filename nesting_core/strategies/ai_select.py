"""Strategy driven by the trained models (brief 07).

Model 2 picks the strategy, Model 1 the piece order (and angle seeds); optional:
    ai_init         GA/SA start genomes from Model 1 (idea "khởi tạo GA bằng AI"; needs an optimizer)
    learned_scorer  engine scorer from the position model (idea "model chấm vị trí")
    pair_model      pre-pairing tries the pairs ranked by the pair model (idea "model cặp ghép")
    ai_angles       k > 0: greedy B tries only the model's top-k angles per piece plus 0/180 deg
    use_model2      False: always greedy B
    optimizer       optimizer for the chosen strategy ("none", "sa", "ga", "ga_sa"; default "sa" for A / hybrid)
Falls back to greedy B with its rules when the models or scikit-learn are missing.
"""

STRATEGY_NAME = "ai_select"
STRATEGY_VERSION = "002"  # bump when the results of this strategy change


def _models():
    try:
        from ml.predict import loadModels

        return loadModels()
    except ImportError:
        return {}


def solve(problem, deadline, ai_angles=0, use_model2=True, ai_init=False, learned_scorer=False, pair_model=False, optimizer=None):
    from . import getStrategy

    models = _models()
    opts = {}
    choice = "greedy_b"
    if models:
        from ml.predict import LearnedScorer, aiGenomes, pairScores, predictAngles, predictOrder, predictStrategy

        order = predictOrder(models, problem)
        if order is not None:
            opts["order"] = order
        if use_model2:
            choice = predictStrategy(models, problem) or "greedy_b"
        if ai_angles and choice == "greedy_b":
            top = predictAngles(models, problem, ai_angles)
            if top:
                opts["angles"] = {t: sorted(set(a + [0.0, 180.0])) for t, a in top.items()}
        if learned_scorer and "model_position" in models:
            opts["scorer"] = LearnedScorer(models)
        if pair_model:
            scores = pairScores(models, problem)
            if scores:
                opts["pairs"] = True
                opts["pair_scores"] = scores
        if ai_init:
            candidates = [t.candidate_angles_deg or [0.0, 90.0, 180.0, 270.0] for t in problem.types]
            opts["seeds"] = aiGenomes(models, problem, candidates)
    opt = optimizer if optimizer is not None else ("none" if choice == "greedy_b" else "sa")
    if choice == "greedy_b":
        if opts.get("pairs") and opt != "none":
            opts.pop("pairs")  # pairing is not used inside the optimizer runs
        if opt == "none":
            opts.pop("seeds", None)
        return getStrategy("greedy_b").solve(problem, deadline, optimizer=opt, restarts="order" not in opts, **opts)
    opts.pop("angles", None)
    if not isinstance(opts.get("scorer", ""), str) and choice == "tiling_a":
        opts.pop("scorer")  # tiling builds its cluster with its own scorer
    return getStrategy(choice).solve(problem, deadline, optimizer=opt, **opts)
