"""Turn token usage logs into per-day and per-model cost tables."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

PER_MILLION = 1_000_000.0


class UsageError(ValueError):
    """Bad usage line or price entry."""


@dataclass(frozen=True)
class UsageRecord:
    day: str
    model: str
    input_tokens: int
    output_tokens: int


def _tokens(payload, field, lineno):
    value = payload.get(field, 0)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise UsageError(f"line {lineno}: {field} must be a non-negative integer")
    return value


def parse_line(raw, lineno):
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise UsageError(f"line {lineno}: invalid json ({exc.msg})") from exc
    if not isinstance(payload, dict):
        raise UsageError(f"line {lineno}: expected a json object")
    day = payload.get("day") or str(payload.get("ts", ""))[:10]
    if not isinstance(day, str) or len(day) != 10 or day[4] != "-" or day[7] != "-":
        raise UsageError(f"line {lineno}: day must look like YYYY-MM-DD")
    model = payload.get("model")
    if not isinstance(model, str) or not model.strip():
        raise UsageError(f"line {lineno}: model is required")
    return UsageRecord(
        day=day,
        model=model.strip(),
        input_tokens=_tokens(payload, "input_tokens", lineno),
        output_tokens=_tokens(payload, "output_tokens", lineno),
    )


def read_usage(path):
    records = []
    with Path(path).open(encoding="utf-8") as handle:
        for lineno, raw in enumerate(handle, start=1):
            if raw.strip():
                records.append(parse_line(raw, lineno))
    return records


def _price(value, model, side):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise UsageError(f"prices: {model}.{side} must be a non-negative number")
    return float(value)


def load_prices(path):
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise UsageError(f"prices: invalid json ({exc.msg})") from exc
    if not isinstance(payload, dict):
        raise UsageError("prices: expected an object keyed by model")
    prices = {}
    for model, entry in payload.items():
        if not isinstance(entry, dict):
            raise UsageError(f"prices: {model} must map to an object")
        prices[model] = (
            _price(entry.get("input", 0.0), model, "input"),
            _price(entry.get("output", 0.0), model, "output"),
        )
    return prices
