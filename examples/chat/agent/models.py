"""List of OpenRouter models (only those that accept tools)."""

from __future__ import annotations

from dataclasses import dataclass, field

MODELS_URL = "https://openrouter.ai/api/v1/models"
MODELS_TIMEOUT = 15
PER_MILLION = 1_000_000


@dataclass(frozen=True)
class ModelsLoaded:
    models: tuple[tuple[str, str], ...]
    # id -> (context window in tokens, price per input token, price per output token)
    limits: dict[str, tuple[int, float, float]] = field(default_factory=dict)


@dataclass(frozen=True)
class ModelsFailed:
    error: str


def _model_entry(item: object) -> tuple[str, str] | None:
    """(id, description) of a model from the API, or None if unusable (no tools, or odd data)."""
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
    """(context window, price per input token, per output token); zero for what the API did not give."""
    ctx = item.get("context_length")
    pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
    try:
        prices = float(pricing.get("prompt", "")), float(pricing.get("completion", ""))
    except (TypeError, ValueError):
        prices = 0.0, 0.0
    return (ctx if isinstance(ctx, int) and ctx > 0 else 0, *prices)


# MODELS_URL is a fixed https URL, so the urlopen below (bandit B310) cannot open a file: or custom scheme.
def fetch_models():
    """Cmd (runs in a thread): fetch every OpenRouter model that accepts tools."""
    import json
    import urllib.request

    try:
        with urllib.request.urlopen(MODELS_URL, timeout=MODELS_TIMEOUT) as resp:  # nosec B310
            data = json.load(resp).get("data", [])
    except Exception as e:  # noqa: BLE001 - any failure fetching models falls back to the built-in list
        return ModelsFailed(f"{type(e).__name__}: {e}")
    items = [(e, item) for item in (data if isinstance(data, list) else []) if (e := _model_entry(item))]
    if not items:
        return ModelsFailed("the API returned no models")
    limits = {e[0]: _model_limits(item) for e, item in items}
    return ModelsLoaded(tuple(sorted(e for e, _ in items)), limits)
