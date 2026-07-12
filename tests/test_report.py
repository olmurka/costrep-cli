import json
import tempfile
import unittest
from pathlib import Path

from costrep.report import UsageError, aggregate, load_prices, parse_line, render_table


class ParseLineTest(unittest.TestCase):
    def test_reads_day_and_tokens(self):
        record = parse_line(
            '{"day": "2024-05-01", "model": "gpt-4o-mini", "input_tokens": 120, "output_tokens": 30}',
            1,
        )
        self.assertEqual(record.day, "2024-05-01")
        self.assertEqual(record.input_tokens, 120)
        self.assertEqual(record.output_tokens, 30)

    def test_falls_back_to_timestamp(self):
        record = parse_line('{"ts": "2024-05-02T11:04:00Z", "model": "llama-3-70b"}', 7)
        self.assertEqual(record.day, "2024-05-02")
        self.assertEqual(record.input_tokens, 0)

    def test_rejects_negative_tokens(self):
        with self.assertRaises(UsageError):
            parse_line('{"day": "2024-05-01", "model": "x", "input_tokens": -1}', 3)

    def test_rejects_missing_model(self):
        with self.assertRaises(UsageError):
            parse_line('{"day": "2024-05-01"}', 2)


class LoadPricesTest(unittest.TestCase):
    def test_reads_per_million_prices(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text(json.dumps({"gpt-4o-mini": {"input": 0.15, "output": 0.6}}), encoding="utf-8")
            prices = load_prices(path)
        self.assertEqual(prices["gpt-4o-mini"], (0.15, 0.6))

    def test_rejects_string_price(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text(json.dumps({"m": {"input": "cheap"}}), encoding="utf-8")
            with self.assertRaises(UsageError):
                load_prices(path)


class AggregateTest(unittest.TestCase):
    def setUp(self):
        self.records = [
            parse_line('{"day": "2024-05-01", "model": "a", "input_tokens": 1000000, "output_tokens": 0}', 1),
            parse_line('{"day": "2024-05-01", "model": "a", "input_tokens": 1000000, "output_tokens": 0}', 2),
            parse_line('{"day": "2024-05-02", "model": "b", "input_tokens": 500000, "output_tokens": 0}', 3),
        ]

    def test_sums_per_day_and_model(self):
        rows = aggregate(self.records, {"a": (3.0, 15.0)})
        self.assertEqual(rows[0]["model"], "a")
        self.assertEqual(rows[0]["input_tokens"], 2000000)
        self.assertEqual(rows[0]["cost"], 6.0)
        self.assertFalse(rows[1]["priced"])

    def test_rejects_bad_unit(self):
        with self.assertRaises(UsageError):
            aggregate(self.records, {}, per_million=0)


class RenderTableTest(unittest.TestCase):
    def test_includes_total(self):
        rows = aggregate(
            [parse_line('{"day": "2024-05-01", "model": "a", "input_tokens": 1000000}', 1)],
            {"a": (2.0, 0.0)},
        )
        text = render_table(rows)
        self.assertIn("2024-05-01", text)
        self.assertIn("total cost: $2.0000", text)
