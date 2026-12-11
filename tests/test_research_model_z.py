"""2026-12-11 (docs/research/results.md「模型 Z：學得差的那些週多學一點」, written before the run): the weeks a model that has
not seen them orders worst count twice in the training."""
import json
from pathlib import Path

import numpy as np

from quant_platform.research import daily, model, model_ensemble
from quant_platform.research.scan import SHORT, failed_models

PARAMS = {"max_iter": 20, "learning_rate": 0.1, "max_leaf_nodes": 8, "min_samples_leaf": 20}


def test_the_weeks_ordered_worst_count_twice():
    """The feature orders the stocks in most weeks and says nothing in the marked ones: those are the hard ones."""
    rng = np.random.default_rng(0)
    weeks, stocks = 60, 80
    x = rng.random((weeks, stocks, 2)).astype(np.float32)
    odd = set(range(3, weeks, 3))
    y = np.stack([rng.normal(size=stocks) if week in odd else x[week, :, 0] + 0.05 * rng.normal(size=stocks) for week in range(weeks)])
    rank = np.argsort(np.argsort(y, axis=1), axis=1) / (stocks - 1)
    weights = model_ensemble.hard_weeks(x, y, rank, list(range(weeks)), PARAMS)
    assert set(weights) == set(range(weeks)) and set(weights.values()) == {1.0, model_ensemble.HARD_WEIGHT}
    assert sum(value > 1 for value in weights.values()) == weeks // 2
    assert all(weights[week] > 1 for week in odd)                                   # 19 of the 30 marked are the odd ones


def test_a_week_is_scored_by_a_model_that_has_seen_neither_it_nor_its_neighbours(monkeypatch):
    from sklearn import ensemble

    seen = []

    class Spy:
        def __init__(self, **_params): pass

        def fit(self, features, target):
            seen.append({int(value) for value in features[:, 0]})
            return self

        def predict(self, features):
            return features[:, 1]

    monkeypatch.setattr(ensemble, "HistGradientBoostingRegressor", Spy)
    x = np.zeros((50, 30, 2), dtype=np.float32)
    x[:, :, 0] = np.arange(50)[:, None]
    x[:, :, 1] = np.random.default_rng(1).random((50, 30))
    model_ensemble.hard_weeks(x, x[:, :, 1], x[:, :, 1], list(range(50)), PARAMS)
    assert len(seen) == model_ensemble.HARD_FOLDS
    for block, trained in enumerate(seen):
        assert trained == set(range(50)) - set(range(block * 10 - 4, block * 10 + 14))


def test_model_z_differs_from_the_free_base_by_the_weights_only(tmp_path, monkeypatch):
    mine, base = dict(model.MODELS["ml_gbm_z"]), dict(model.MODELS["ml_gbm_y_base"])
    assert mine.pop("hard_weeks") is True and mine.pop("version") == "gbm-2.21.0" and base.pop("version") == "gbm-2.20.1"
    assert mine == base and model.version_features("gbm-2.21.0") == model.version_features("gbm-2.20.1")
    assert model.DOWN_GATES["gbm-2.21.0"] == "gbm-2.7.0" and SHORT["ml_gbm_z"] == "模型Z" and "ml_gbm_z" in daily.MODEL_FACTORS
    assert Path(model.__file__).read_text(encoding="utf-8").count('.get("hard_weeks")') == 2     # the yearly fit and the refit
    monkeypatch.chdir(tmp_path)
    assert daily.BATCHES["modelz"]() == []
    folder = tmp_path / "instance" / "research" / "models" / "gbm-2.21.0"
    folder.mkdir(parents=True)
    (folder / "meta.json").write_text(json.dumps({"down_gate": {"passed": False, "top20_gain": 0.012,
                                                               "against_top20_gain": 0.013}}), encoding="utf-8")
    assert daily.BATCHES["modelz"]() == [] and "ml_gbm_z" in failed_models(folder.parent)
    (folder / "meta.json").write_text(json.dumps({"down_gate": {"passed": True}}), encoding="utf-8")
    assert len(daily.BATCHES["modelz"]()) == 3
    flow = (Path(__file__).resolve().parents[1] / "scripts" / "research-pipeline.ps1").read_text(encoding="utf-8-sig")
    assert '"model", "--model-version", "gbm-2.21.0"' in flow
