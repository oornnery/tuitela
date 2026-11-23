"""Lista de modelos do OpenRouter (só os que aceitam ferramentas)."""

from __future__ import annotations

from dataclasses import dataclass

MODELS_URL = "https://openrouter.ai/api/v1/models"
MODELS_TIMEOUT = 15
PER_MILLION = 1_000_000


@dataclass(frozen=True)
class ModelsLoaded:
    models: tuple[tuple[str, str], ...]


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
        parts.append("grátis" if cost_in == cost_out == 0 else f"${cost_in:g}/${cost_out:g} por 1M")
    except (TypeError, ValueError):
        pass
    return item["id"], " · ".join(parts)


def fetch_models():
    """Cmd (roda numa thread): busca todos os modelos do OpenRouter que aceitam ferramentas."""
    import json
    import urllib.request

    try:
        with urllib.request.urlopen(MODELS_URL, timeout=MODELS_TIMEOUT) as resp:
            data = json.load(resp).get("data", [])
    except Exception as e:  # noqa: BLE001 — sem rede: fica a lista fixa
        return ModelsFailed(f"{type(e).__name__}: {e}")
    models = sorted(e for e in map(_model_entry, data if isinstance(data, list) else []) if e)
    return ModelsLoaded(tuple(models)) if models else ModelsFailed("a API não devolveu modelos")
