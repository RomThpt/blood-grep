"""Differential checks against ripgrep 16 for the locally built bgrep."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from bench import ENV, ROOT
from bench_tree import make_tree, search_tree


class CompatibilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bgrep = str(ROOT / "bgrep")
        if not Path(self.bgrep).is_file() or not shutil.which("rg"):
            self.fail("Build bgrep with bash prepare.sh and install ripgrep first.")

    def check_output(self, data: bytes, *options: str) -> None:
        def run(tool: str) -> tuple[int, bytes]:
            proc = subprocess.run([tool, "--no-config", *options, "-"], env=ENV,
                                  input=data, capture_output=True, timeout=10)
            self.assertIn(proc.returncode, (0, 1), proc.stderr)
            if "--json" in options:
                records = [json.loads(row) for row in proc.stdout.splitlines()]
                # End and summary include elapsed time.
                return proc.returncode, json.dumps(
                    [r for r in records if r["type"] in ("match", "context")],
                    sort_keys=True,
                ).encode()
            return proc.returncode, proc.stdout

        with self.subTest(options=options):
            self.assertEqual(run("rg"), run(self.bgrep))

    def test_smart_case(self) -> None:
        for pattern in (r"\p{Ll}", r"\P{Ll}", r"foo\p{Lu}", "[[:lower:]]",
                        r"foo\p{Ll}", r"[\p{Ll}]", "FOO", "foo"):
            self.check_output(b"fooA\nFOOA\nfooa\nFOOa\nabc\nABC\n", "-S", pattern)

    def test_multiline(self) -> None:
        for pattern in (r"\W*", r"\s*", r"b\nc|d\n|", r"\w+\n|x*"):
            self.check_output(b"ab\ncd\nef\n", "-U", "--json", pattern)
        self.check_output(b"prefix foo\nbar tail\n", "-U", "--vimgrep",
                          "-r", "$2-$1", r"(foo)\n(bar)")
        self.check_output(b"ab\ncd\n", "-U", "--vimgrep", r"\W*")
        self.check_output(b"b\n\n\nB", "-U", "--json", "-r", "<$0$1>", r"(?m)^\s*$")

    def test_prefix_boundaries(self) -> None:
        for literal in ("x", "2026-", "A"*9, "a"*17, "été"):
            word = literal.encode()
            data = b"".join(word + b"_"*i + b"\n!" + word + b"\n"
                            for i in range(130)) + word
            options: list[list[str]] = [[], ["-v"], ["-i"], ["-m", "2"], ["-w"]]
            for extra in options:
                self.check_output(data, "-c", *extra, "^" + literal)
            self.check_output(data.replace(b"\n", b"\r\n"), "-c", "--crlf", "^" + literal)
        self.check_output(b"2026-ok\n" * 100000, "-c", "^2026-")
        self.check_output(b"2026-ok\n" * 100000, "-c", "^2027-")

    def test_sibling_rules_do_not_leak(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            make_tree(root, groups=7, leaves=6)
            for flags in (["--files"], ["-c", "NEEDLE_A"], ["NEEDLE_A"],
                          ["-g", "*.txt", "NEEDLE_A"]):
                want, _ = search_tree("rg", root, 1, flags)
                self.assertEqual(len(want), 336 if "-g" in flags else 348)
                for threads in (1, 2, 8):
                    with self.subTest(flags=flags, threads=threads):
                        rows, _ = search_tree(self.bgrep, root, threads, flags)
                        self.assertEqual(want, rows)
