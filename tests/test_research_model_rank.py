"""2026-12-11 (docs/research/results.md「樹模型改成直接學排名」): the LambdaRank gradients, and that the trees learn the top."""
import numpy as np

from quant_platform.research.model_rank import Ranker, fit, grades, lambdas

PARAMS = {"max_iter": 40, "learning_rate": 0.1, "max_leaf_nodes": 15, "min_samples_leaf": 20, "l2_regularization": 1.0}


def _ndcg(scores, grade, top=20):
    discount = 1 / np.log2(np.arange(top) + 2)
    gain = np.exp2(grade) - 1
    return (gain[np.argsort(-scores)][:top] * discount).sum() / (np.sort(gain)[::-1][:top] * discount).sum()


def test_grades_are_by_the_weeks_percentile():
    assert grades(np.array([0.0, 0.49, 0.5, 0.75, 0.9, 0.97, 1.0])).tolist() == [0, 0, 1, 2, 3, 4, 4]
    assert np.isnan(grades(np.array([np.nan]))[0])


def test_the_gradient_lifts_the_better_one_and_is_zero_where_nothing_is_wrong_or_known():
    gradient, hessian = lambdas(np.array([1.0, 0.0, -1.0]), np.array([0.0, 0.0, 4.0]))
    assert gradient[2] < 0 < gradient[0] and np.isclose(gradient.sum(), 0) and (hessian >= 0).all()
    assert gradient[0] > gradient[1]                                  # the one wrongly on top is pushed down the most
    flat, curve = lambdas(np.array([1.0, 0.0]), np.array([2.0, 2.0]))
    assert not flat.any() and not curve.any()


def test_the_gradient_is_the_pairwise_loss_it_says_it_is():
    """Against the two-stock formula: −σ(−Δ)·|ΔNDCG|/(0.01+|Δs|), then the week's normalization."""
    scores, grade = np.array([0.3, 0.1]), np.array([1.0, 3.0])
    gradient, _ = lambdas(scores, grade)
    gain, discount = np.exp2(grade) - 1, 1 / np.log2(np.array([2.0, 3.0]))
    change = abs(gain[0] - gain[1]) * (discount[0] - discount[1]) / (gain[1] * discount[0] + gain[0] * discount[1]) / (0.01 + 0.2)
    pull = change / (1 + np.exp(-0.2))
    pull *= np.log2(1 + 2 * pull) / (2 * pull)
    assert np.allclose(gradient, [pull, -pull])


def test_the_trees_put_the_winners_on_top_and_score_the_same_after_saving():
    import pickle

    rng = np.random.default_rng(0)
    weeks, stocks = 30, 200
    x = rng.random((weeks * stocks, 4))
    x[rng.random(len(x)) < 0.1, 2] = np.nan
    outcome = x[:, 0] ** 4 + 0.3 * rng.random(len(x))
    week = np.repeat(np.arange(weeks), stocks)
    grade = np.concatenate([grades((np.argsort(np.argsort(outcome[week == w])) + 1) / stocks) for w in range(weeks)])
    train = week < 20
    model = fit(x[train], grade[train], week[train], PARAMS, seed=1)
    assert isinstance(model, Ranker) and len(model.trees) == 40
    fresh = [(_ndcg(model.predict(x[week == w]), grade[week == w]), _ndcg(rng.random(stocks), grade[week == w]))
             for w in range(20, weeks)]
    learned, chance = np.mean(fresh, axis=0)
    assert learned > 0.6 > 0.3 > chance
    again = pickle.loads(pickle.dumps(model))
    assert np.array_equal(again.predict(x[:50]), model.predict(x[:50]))
