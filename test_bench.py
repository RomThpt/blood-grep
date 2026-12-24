"""Vérifie les règles de comparaison indépendamment des deux exécutables."""

import contextlib
import io
import unittest
from unittest.mock import patch

import bench


class BenchmarkTests(unittest.TestCase):
    def compare(self, outputs: list[bytes], scale: int = 1) -> str:
        data = io.StringIO()
        with (
            patch.dict(bench.CASES, {"test": (["abc"], 1)}, clear=True),
            patch("bench.search", side_effect=[(output, 1.0) for output in outputs]),
            contextlib.redirect_stdout(data),
        ):
            bench.compare(["bgrep", "rg"], bench.ROOT / "bench.py", scale)
        return data.getvalue()

    def test_equal_counts_do_not_imply_equal_output(self) -> None:
        with self.assertRaisesRegex(SystemExit, "résultats différents"):
            self.compare([b"abc\n", b"abcd\n"])

    def test_unexpected_reference_count(self) -> None:
        with self.assertRaisesRegex(SystemExit, "nombre de lignes"):
            self.compare([b"abc\n"], scale=10)

    def test_all_timed_runs_are_checked(self) -> None:
        with self.assertRaisesRegex(SystemExit, "résultats différents"):
            self.compare([b"abc\n"] * 44 + [b"bad\n"])

    def test_repeated_log(self) -> None:
        report = self.compare([b"abc\n" * 10] * 45, scale=10)
        self.assertIn("10 lignes", report)
        self.assertIn("rg/bgrep 1.00", report)


if __name__ == "__main__":
    unittest.main()
