"""2026-12-11 (docs/research/results.md「模型 Y：只用免費資料的接班版」, written before the run): model X without the paid
tables' features, plus the two signals measured that day."""
import json
from pathlib import Path

from quant_platform.research import daily, model
from quant_platform.research.scan import SHORT, failed_models


def test_model_y_reads_nothing_paid_and_differs_from_its_base_by_the_two_signals():
    mine, base = model.version_features("gbm-2.20.0"), model.version_features("gbm-2.20.1")
    paid = set(model.PAID_LONG) | set(model.PAID_SHORT)
    assert not paid & set(mine) and len(set(mine)) == len(mine)
    assert set(base) == set(model.version_features("gbm-2.19.0")) - paid          # model X less the paid ones
    assert mine == base + ("signed_volume_120", "trust_streak_10")
    assert all(name in daily.RULE_FACTORS for name in model.FLOW_FEATURES_Y)
    for factor in ("ml_gbm_y", "ml_gbm_y_base"):
        assert model.MODELS[factor]["target"] == "down_residual" and factor in daily.MODEL_FACTORS
        assert model.DOWN_GATES[model.MODELS[factor]["version"]] == "gbm-2.7.0"
    assert SHORT["ml_gbm_y"] == "模型Y"


def test_standing_in_means_not_worse_and_is_not_a_pass():
    good = {"fallen": 0.006, "against_fallen": 0.0055, "top20_gain": 0.0105, "against_top20_gain": 0.0149, "years_ahead": 4}
    assert model.stands_in(good)
    assert not model.stands_in({**good, "fallen": 0.005})                # worse where TAIEX fell
    assert not model.stands_in({**good, "top20_gain": 0.0098})           # more than half a point less over all
    assert not model.stands_in({**good, "years_ahead": 3})
    assert not model.stands_in({**good, "fallen": None}) and not model.stands_in({}) and not model.stands_in(None)


def test_its_rules_need_the_gate_or_the_stand_in_and_only_the_gate_opens_the_searches(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert daily.BATCHES["modely"]() == []                               # not trained: no rules
    folder = tmp_path / "instance" / "research" / "models" / "gbm-2.20.0"
    folder.mkdir(parents=True)

    def judged(**numbers) -> list:
        (folder / "meta.json").write_text(json.dumps({"down_gate": numbers}), encoding="utf-8")
        return daily.BATCHES["modely"]()

    base = {"against_fallen": 0.0055, "against_top20_gain": 0.0149, "years_ahead": 4, "passed": False}
    assert judged(**base, fallen=0.004, top20_gain=0.0149) == []
    rules = judged(**base, fallen=0.008, top20_gain=0.0140)
    assert len(rules) == 3 and all(rule.factors == {"ml_gbm_y": 1.0} for rule in rules)
    assert "ml_gbm_y" in failed_models(folder.parent)                    # standing in is not a pass
    assert len(judged(**{**base, "passed": True}, fallen=0.02, top20_gain=0.02)) == 3


def test_the_flow_is_there():
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"modely"' in (root / name).read_text(encoding="utf-8-sig")
    flow = (root / "research-pipeline.ps1").read_text(encoding="utf-8-sig")
    for version in ("gbm-2.20.0", "gbm-2.20.1"):
        assert f'"model", "--model-version", "{version}"' in flow
