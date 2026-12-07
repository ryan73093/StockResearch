from quant_platform.machine_learning.model_zoo import (
    MODEL_VERSION,
    ModelSpec,
    build_model,
    model_catalog,
)
from quant_platform.machine_learning.automl import AutoMLResult, AutoMLSearch

__all__ = ["AutoMLResult", "AutoMLSearch", "MODEL_CATALOG", "MODEL_VERSION", "ModelSpec", "build_model", "model_catalog"]


def __getattr__(name: str):
    if name == "MODEL_CATALOG":          # 2026-12-07: made when first read — it imports torch to ask about CUDA
        return model_catalog()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
