"""2026-12-11 (docs/research/results.md「樹模型改成直接學排名」, written before the run): gradient boosted trees on the
LambdaRank objective (Burges 2010; Poh et al. 2020 for stocks), which the first ensemble could only stand in for with a
classifier of the top fifth (model_ensemble.py: scikit-learn has no such loss).

A regression weighs a mistake in the middle of the list as much as one at the top, and the account buys the top 20 only.
Here every pair of one week's stocks in the wrong order pulls on both by what swapping them would change in NDCG@20, so
almost all of the learning is about who belongs at the top. The trees are scikit-learn's own grower on those gradients
(binned once), with the platform's tree settings."""

from __future__ import annotations

import numpy as np

TOP = 20                                            # the account's list
TRUNCATION = 30                                     # pairs with at least one stock among the week's first 30 so far
GRADE_FROM = (0.50, 0.75, 0.90, 0.97)               # a week's outcome percentile → grade 0..4 (the best 3% is about 20)


def grades(percentiles: np.ndarray) -> np.ndarray:
    """0..4 by the outcome's percentile within its week; NaN where there is no outcome."""
    found = np.searchsorted(GRADE_FROM, np.nan_to_num(percentiles, nan=0.0), side="right").astype(np.float32)
    return np.where(np.isfinite(percentiles), found, np.nan)


def lambdas(scores: np.ndarray, grade: np.ndarray, truncation: int = TRUNCATION, top: int = TOP) -> tuple[np.ndarray, np.ndarray]:
    """One week's gradients and hessians (of a loss to lower) under LambdaRank, weighted by the change in NDCG@``top``
    and normalized within the week as LightGBM does."""
    count = len(scores)
    gradient, hessian = np.zeros(count, np.float64), np.zeros(count, np.float64)
    gain = np.exp2(grade.astype(np.float64)) - 1.0
    discount = np.where(np.arange(count) < top, 1.0 / np.log2(np.arange(count) + 2.0), 0.0)
    ideal = float((np.sort(gain)[::-1] * discount).sum())
    if count < 2 or ideal <= 0:
        return gradient, hessian
    order = np.argsort(-scores, kind="stable")
    ranked_gain, ranked_score = gain[order], scores[order].astype(np.float64)
    first = min(truncation, count)
    # rows: the stocks now in the first places; columns: every stock below them
    below = np.arange(count)[None, :] > np.arange(first)[:, None]
    apart = ranked_gain[:first, None] - ranked_gain[None, :]
    use = below & (apart != 0)
    change = np.abs(apart) * np.abs(discount[:first, None] - discount[None, :]) / ideal
    distance = ranked_score[:first, None] - ranked_score[None, :]               # ≥ 0: the row is ahead now
    if ranked_score[0] != ranked_score[-1]:
        change = change / (0.01 + np.abs(distance))
    ahead = np.sign(apart)                                                      # +1: the row deserves to be ahead
    wrong = 1.0 / (1.0 + np.exp(np.clip(ahead * distance, -50, 50)))
    pull = np.where(use, wrong * change, 0.0)                                   # raises the better one, lowers the other
    curve = np.where(use, wrong * (1.0 - wrong) * change, 0.0)
    by_rank, curve_by_rank = np.zeros(count), curve.sum(axis=0)
    by_rank += (ahead * pull).sum(axis=0)                                       # the column's side
    by_rank[:first] -= (ahead * pull).sum(axis=1)
    curve_by_rank[:first] += curve.sum(axis=1)
    total = 2.0 * pull.sum()
    scale = np.log2(1.0 + total) / total if total > 0 else 1.0
    gradient[order], hessian[order] = by_rank * scale, curve_by_rank * scale
    return gradient, hessian


class Ranker:
    """The boosted trees; ``predict`` scores rows (higher is better), comparable within one week only."""

    def __init__(self, trees: list) -> None:
        self.trees = trees

    def predict(self, x: np.ndarray) -> np.ndarray:
        from sklearn.ensemble._hist_gradient_boosting.common import X_DTYPE
        from sklearn.utils._openmp_helpers import _openmp_effective_n_threads

        x = np.ascontiguousarray(x, dtype=X_DTYPE)
        none, where = np.zeros((0, 8), dtype=np.uint32), np.zeros(x.shape[1], dtype=np.uint32)
        output = np.zeros(len(x))
        for tree in self.trees:
            output += tree.predict(x, none, where, _openmp_effective_n_threads())
        return output


def fit(x: np.ndarray, grade: np.ndarray, week: np.ndarray, params: dict, seed: int = 0, max_features: float = 0.5) -> Ranker:
    """``x``: rows × features; ``grade``: 0..4 a row; ``week``: each row's week (rows of a week next to each other).
    ``params``: model.PARAMS, the settings of every tree model here."""
    from sklearn.ensemble._hist_gradient_boosting.binning import _BinMapper
    from sklearn.ensemble._hist_gradient_boosting.grower import TreeGrower

    edges = np.flatnonzero(np.diff(week)) + 1
    weeks = list(zip([0, *edges], [*edges, len(week)], strict=True))
    if len({int(week[start]) for start, _end in weeks}) != len(weeks):
        raise ValueError("the rows of a week must be next to each other")
    mapper = _BinMapper(n_bins=256, random_state=seed)
    binned = np.asfortranarray(mapper.fit_transform(np.asarray(x, dtype=np.float64)))
    missing = np.isnan(x).any(axis=0).astype(np.uint8)
    rng, scores, trees = np.random.default_rng(seed), np.zeros(len(x)), []
    for _step in range(params["max_iter"]):
        gradient, hessian = np.empty(len(x), np.float32), np.empty(len(x), np.float32)
        for start, end in weeks:
            gradient[start:end], hessian[start:end] = lambdas(scores[start:end], grade[start:end])
        grower = TreeGrower(X_binned=binned, gradients=gradient, hessians=hessian, n_bins=256,
                            n_bins_non_missing=mapper.n_bins_non_missing_, has_missing_values=missing,
                            max_leaf_nodes=params["max_leaf_nodes"], min_samples_leaf=params["min_samples_leaf"],
                            l2_regularization=params["l2_regularization"], feature_fraction_per_split=max_features,
                            rng=rng, shrinkage=params["learning_rate"])
        grower.grow()
        for leaf in grower.finalized_leaves:
            scores[leaf.sample_indices] += leaf.value
        trees.append(grower.make_predictor(binning_thresholds=mapper.bin_thresholds_))
    return Ranker(trees)
