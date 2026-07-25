import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from costrep.cli import main

USAGE = (
    '{"day": "2024-05-01", "model": "gpt-4o-mini", "input_tokens": 1000000, "output_tokens": 0}\n'
    '{"day": "2024-05-01", "model": "llama-3-70b", "input_tokens": 2000000, "output_tokens": 0}\n'
)
PRICES = {
    "gpt-4o-mini": {"input": 1.0, "output": 2.0},
    "llama-3-70b": {"input": 0.5, "output": 1.0},
}


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.usage = root / "usage.jsonl"
        self.usage.write_text(USAGE, encoding="utf-8")
        self.prices = root / "prices.json"
        self.prices.write_text(json.dumps(PRICES), encoding="utf-8")

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_table_output(self):
        code, out, _ = self.run_cli(str(self.usage), "--prices", str(self.prices))
        self.assertEqual(code, 0)
        self.assertIn("total cost: $2.0000", out)

    def test_json_output(self):
        code, out, _ = self.run_cli(str(self.usage), "--prices", str(self.prices), "--json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["total_cost"], 2.0)

    def test_model_filter(self):
        code, out, _ = self.run_cli(
            str(self.usage), "--prices", str(self.prices), "--model", "gpt-4o-mini"
        )
        self.assertEqual(code, 0)
        self.assertNotIn("llama-3-70b", out)

    def test_missing_file_exits_two(self):
        missing = Path(self.tmp.name) / "nope.jsonl"
        code, _, err = self.run_cli(str(missing), "--prices", str(self.prices))
        self.assertEqual(code, 2)
        self.assertIn("costrep:", err)
