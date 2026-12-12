import tempfile
import unittest
from pathlib import Path

from costrep.report import UsageError, read_usage


class ReadUsageTest(unittest.TestCase):
    def write_log(self, lines):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "usage.jsonl"
        path.write_text("\n".join(lines), encoding="utf-8")
        return path

    def test_skips_blank_lines(self):
        path = self.write_log(
            [
                '{"day": "2024-05-01", "model": "a", "input_tokens": 5}',
                "",
                "   ",
                '{"day": "2024-05-02", "model": "a", "output_tokens": 7}',
            ]
        )
        records = read_usage(path)
        self.assertEqual(len(records), 2)
        self.assertEqual(records[1].output_tokens, 7)

    def test_reports_line_number_for_bad_json(self):
        path = self.write_log(['{"day": "2024-05-01", "model": "a"}', "not json"])
        with self.assertRaises(UsageError) as ctx:
            read_usage(path)
        self.assertIn("line 2", str(ctx.exception))
