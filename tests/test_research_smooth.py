"""2026-12-11 (docs/research/results.md「分數取近 5 日平均」): a passing rule's twin ranking on the five-session average of
its factors, and the draw of originals no earlier batch used."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from quant_platform.research import daily
from quant_platform.research.daily import DailyRule


def test_the_twin_only_smooths_and_says_so_in_its_name():
    plain = DailyRule(name="甲｜持有：固定持有 20 天", factors={"momentum_3": 1.0}, top=20)
    twin = daily.smooth_twin(plain.canonical(), 9)
    assert daily.SMOOTH_SESSIONS == 5 and twin.smooth == 5
    assert twin.name == "甲・分數取近 5 日平均（#9）｜持有：固定持有 20 天"
    assert {**twin.canonical(), "name": "", "smooth": 0} == {**plain.canonical(), "name": "", "smooth": 0}
    assert twin.rule_hash != plain.rule_hash and "smooth" not in plain.canonical()
    long = DailyRule(name="很" * 65 + "｜持有：固定持有 20 天", factors={"momentum_3": 1.0})
    assert len(daily.smooth_twin(long.canonical(), 12345).name) <= 80


def test_the_draw_is_by_the_hash_after_the_ones_used_and_only_what_belongs(tmp_path, monkeypatch):
    from quant_platform.research import registry

    monkeypatch.chdir(tmp_path)
    reports = tmp_path / "instance" / "research" / "reports"
    reports.mkdir(parents=True)
    end = daily.RECENT_END.isoformat()

    def record(number: int, spec: dict, when: str = "2026-12-01T00:00:00", passed: bool = True, until: str = end):
        (reports / f"{number}.json").write_text(json.dumps({"spec": spec}), encoding="utf-8")
        return SimpleNamespace(spec_hash=f"h{number}", trial_id=number, created_at=when, report_file=f"{number}.json",
                               metrics={"end": until, "passed": passed}, kind="candidate", period="recent")

    good = [record(number, {"name": f"r{number}"}) for number in range(1, 7)]
    rest = [record(7, {"name": "smoothed", "smooth": 5}), record(8, {"kind": "blend"}),
            record(9, {"name": "late"}, when="2026-12-12T00:00:00"), record(10, {"name": "failed"}, passed=False),
            record(11, {"name": "older"}, until="2026-09-30")]
    monkeypatch.setattr(registry, "TrialRegistry", lambda path: SimpleNamespace(records=lambda: good + rest))
    monkeypatch.setattr(registry, "newest", lambda records, keep: {item.spec_hash: item for item in records if keep(item)})
    monkeypatch.setattr(daily, "tier", lambda metrics: (daily.PASSING_TIERS[0] if metrics["passed"] else "T3", ""))
    order = sorted((item.trial_id for item in good), key=lambda number: hashlib.sha256(f"h{number}".encode()).hexdigest())
    drawn = daily.drawn_originals("2026-12-11T00:00:00", 2, 3, lambda spec: not spec.get("smooth"))
    assert [trial for _spec, trial in drawn] == order[2:5]


def test_the_batch_and_the_flow_are_there():
    assert daily.BATCHES["smooth5"] is daily.smooth_sample
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"smooth5"' in (root / name).read_text(encoding="utf-8-sig")
    flow = (root / "research-pipeline.ps1").read_text(encoding="utf-8-sig")
    assert '"daily", "--name", "smooth5", "--broker", "cathay", "--no-half"' in flow
