"""Turn token usage logs into per-day and per-model cost tables."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

PER_MILLION = 1_000_000.0

SCHEMA = """
CREATE TABLE usage (
    day TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL
);
CREATE TABLE prices (
    model TEXT PRIMARY KEY,
    input_price REAL NOT NULL,
    output_price REAL NOT NULL
);
"""

AGGREGATE = """
SELECT
    u.day AS day,
    u.model AS model,
    SUM(u.input_tokens) AS input_tokens,
    SUM(u.output_tokens) AS output_tokens,
    SUM(u.input_tokens * COALESCE(p.input_price, 0) / ?) +
    SUM(u.output_tokens * COALESCE(p.output_price, 0) / ?) AS cost,
    MAX(CASE WHEN p.model IS NULL THEN 0 ELSE 1 END) AS priced
FROM usage AS u
LEFT JOIN prices AS p ON p.model = u.model
GROUP BY u.day, u.model
ORDER BY u.day, u.model
"""

HEADERS = ("day", "model", "input", "output", "cost")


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


def aggregate(records, prices, per_million=PER_MILLION):
    if per_million <= 0:
        raise UsageError("per_million must be positive")
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT INTO usage VALUES (?, ?, ?, ?)",
            [(r.day, r.model, r.input_tokens, r.output_tokens) for r in records],
        )
        conn.executemany(
            "INSERT INTO prices VALUES (?, ?, ?)",
            [(model, inp, out) for model, (inp, out) in prices.items()],
        )
        cursor = conn.execute(AGGREGATE, (per_million, per_million))
        return [
            {
                "day": row["day"],
                "model": row["model"],
                "input_tokens": row["input_tokens"],
                "output_tokens": row["output_tokens"],
                "cost": round(row["cost"], 6),
                "priced": bool(row["priced"]),
            }
            for row in cursor
        ]
    finally:
        conn.close()


def render_table(rows):
    body = [
        (
            row["day"],
            row["model"] + ("" if row["priced"] else " (unpriced)"),
            str(row["input_tokens"]),
            str(row["output_tokens"]),
            f"${row['cost']:.4f}",
        )
        for row in rows
    ]
    widths = [len(header) for header in HEADERS]
    for line in body:
        widths = [max(width, len(cell)) for width, cell in zip(widths, line)]
    out = ["  ".join(h.ljust(w) for h, w in zip(HEADERS, widths)).rstrip()]
    out.extend("  ".join(cell.ljust(w) for cell, w in zip(line, widths)).rstrip() for line in body)
    out.append("")
    out.append(f"total cost: ${sum(row['cost'] for row in rows):.4f}")
    return "\n".join(out)
