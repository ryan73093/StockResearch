"""2026-12-07: loading the web code does not import torch. The model list asked torch about CUDA while its module
loaded, so the site, the scheduler and every warm-up round (a new process every five minutes) each took 0.9 GB of
commit for a list only the models page and the model jobs read."""
import os
import subprocess
import sys
from pathlib import Path

import quant_platform
from quant_platform.application import model_research
from quant_platform.machine_learning import model_zoo


def test_loading_the_web_code_leaves_torch_alone():
    code = ("import sys\n"
            "from quant_platform import container\n"
            "from quant_platform.dashboard import app, v2, warm\n"
            "from quant_platform.application import research_pipeline\n"
            "print('torch' in sys.modules)\n")
    env = {**os.environ, "PYTHONPATH": str(Path(quant_platform.__file__).resolve().parents[1])}
    done = subprocess.run([sys.executable, "-X", "utf8", "-c", code], capture_output=True, text=True, env=env, timeout=300)
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.strip().splitlines()[-1] == "False"


def test_the_model_list_asks_about_cuda_when_first_read_and_once(monkeypatch):
    asked = []
    monkeypatch.setattr(model_zoo, "_ASKED", {})
    monkeypatch.setattr(model_zoo, "_torch_cuda_available", lambda: asked.append(1) or True)
    assert asked == []
    catalog = model_zoo.model_catalog()
    assert asked == [1] and model_zoo.model_catalog() is catalog and model_zoo.torch_cuda_available() and asked == [1]
    assert {item.name: item.available for item in catalog}["torch_cuda_mlp"] is True
    assert [item.name for item in catalog][:2] == ["historical_mean", "ridge_linear"] and len(catalog) == 11
    # the names they had still read the same things
    from quant_platform import machine_learning

    assert machine_learning.MODEL_CATALOG is catalog and model_zoo.MODEL_CATALOG is catalog
    assert model_zoo.TORCH_CUDA_AVAILABLE is True
    assert model_research.AVAILABLE_MODELS == model_research.available_models()
    assert "torch_cuda_mlp" in model_research.available_models()


def test_without_cuda_the_gpu_model_is_not_offered(monkeypatch):
    monkeypatch.setattr(model_zoo, "_ASKED", {})
    monkeypatch.setattr(model_zoo, "_torch_cuda_available", lambda: False)
    assert "torch_cuda_mlp" not in model_research.available_models()
    assert "historical_mean" in model_research.available_models()
