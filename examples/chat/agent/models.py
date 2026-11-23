"""Lista de modelos do OpenRouter (só os que aceitam ferramentas)."""

from __future__ import annotations

from dataclasses import dataclass, field

MODELS_URL = "https://openrouter.ai/api/v1/models"
MODELS_TIMEOUT = 15
PER_MILLION = 1_000_000


@dataclass(frozen=True)
class ModelsLoaded:
    models: tuple[tuple[str, str], ...]
    # id -> (janela de contexto em tokens, preço por token de entrada, preço por token de saída)
    limits: dict[str, tuple[int, float, float]] = field(default_factory=dict)


@dataclass(frozen=True)
class ModelsFailed:
    error: str


def _model_entry(item: object) -> tuple[str, str] | None:
    """(id, descrição) de um modelo da API, ou None se não serve (sem ferramentas ou dados estranhos)."""
    if not isinstance(item, dict) or not isinstance(item.get("id"), str):
        return None
    params = item.get("supported_parameters") or []
    if not isinstance(params, list) or "tools" not in params:
        return None
    parts = []
    ctx = item.get("context_length")
    if isinstance(ctx, int) and ctx > 0:
        parts.append(f"{ctx // 1000}k")
    pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
    try:
        cost_in = float(pricing.get("prompt", "")) * PER_MILLION
        cost_out = float(pricing.get("completion", "")) * PER_MILLION
        parts.append("free" if cost_in == cost_out == 0 else f"${cost_in:g}/${cost_out:g} per 1M")
    except (TypeError, ValueError):
        pass
    return item["id"], " · ".join(parts)


def _model_limits(item: dict) -> tuple[int, float, float]:
    """(janela de contexto, preço por token de entrada, de saída); zero no que a API não informou."""
    ctx = item.get("context_length")
    pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
    try:
        prices = float(pricing.get("prompt", "")), float(pricing.get("completion", ""))
    except (TypeError, ValueError):
        prices = 0.0, 0.0
    return (ctx if isinstance(ctx, int) and ctx > 0 else 0, *prices)


def fetch_models():
    """Cmd (roda numa thread): busca todos os modelos do OpenRouter que aceitam ferramentas."""
    import json
    import urllib.request

    try:
        with urllib.request.urlopen(MODELS_URL, timeout=MODELS_TIMEOUT) as resp:
            data = json.load(resp).get("data", [])
    except Exception as e:
        return ModelsFailed(f"{type(e).__name__}: {e}")
    items = [(e, item) for item in (data if isinstance(data, list) else []) if (e := _model_entry(item))]
    if not items:
        return ModelsFailed("the API returned no models")
    limits = {e[0]: _model_limits(item) for e, item in items}
    return ModelsLoaded(tuple(sorted(e for e, _ in items)), limits)
