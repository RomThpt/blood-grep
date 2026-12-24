"""Exercise the actual Blood entry point, including optional offline inference."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BINARY = ROOT / "bgrep"


class Dispatch(unittest.TestCase):
    def test_explicit_mode_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = {"PATH": tmp}
            result = subprocess.run(
                [BINARY, "--sem", "test"], env=env, capture_output=True, check=False
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"setup-semantic.sh", result.stderr)
            result = subprocess.run(
                [BINARY, "--no-config", "-F", "--", "--sem", "-"],
                env=env,
                input=b"--sem\n",
                capture_output=True,
                check=True,
            )
            self.assertEqual(result.stdout, b"--sem\n")

    def test_passes_arguments_and_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            helper = Path(tmp) / "bgrep-sem"
            helper.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\nexit 7\n")
            helper.chmod(0o700)
            args = ["--json", "--", "$HOME *; echo x", "with spaces"]
            result = subprocess.run(
                [BINARY, "--sem", *args],
                env={"PATH": tmp},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 7)
            self.assertEqual(result.stdout.splitlines(), args)


@unittest.skipUnless(shutil.which("bgrep-sem"), "run bash setup-semantic.sh first")
class OfflineSearch(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "sample with spaces"
        self.root.mkdir()
        self.env = {
            **os.environ,
            "PATH": f"{ROOT}{os.pathsep}{os.environ['PATH']}",
            "XDG_CACHE_HOME": self.temp.name,
            "HF_HUB_OFFLINE": "1",
        }

    def invoke(self, *args: str, code: int = 0) -> str:
        result = subprocess.run(
            [BINARY, "--sem", "--json", *args, self.root],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stdout

    def test_incremental(self) -> None:
        source = self.root / "example.blood"
        source.write_text("/// Load settings\npub fn read_settings() {}\n")
        other = self.root / "extra.py"
        other.write_text("def add(x, y): return x+y\n")
        (self.root / ".gitignore").write_text("ignored.py\n")
        (self.root / "ignored.py").write_text("def hidden(): pass")
        (self.root / "link.py").symlink_to(other)
        (self.root / "binary.py").write_bytes(b"bad\0bytes")
        (self.root / "hidden.py").write_bytes(b"\xff")
        (self.root / "big.py").write_bytes(b"x" * (1024 * 1024 + 1))

        def counts(changed: int, reused: int, removed: int) -> None:
            self.assertEqual(
                json.loads(self.invoke("--index")),
                {
                    "changed": changed,
                    "reused": reused,
                    "removed": removed,
                },
            )

        counts(2, 0, 0)
        counts(0, 2, 0)
        hit = json.loads(self.invoke("--limit", "1", "read settings"))
        self.assertEqual((hit["path"], hit["start"], hit["end"]), (source.name, 1, 2))
        source.write_text("/// Save settings\npub fn save_settings() {}\n")
        counts(1, 1, 0)
        self.assertIn("save_settings", self.invoke("save settings"))
        self.assertNotIn("read_settings", self.invoke("read settings"))
        other.unlink()
        counts(0, 1, 1)
        (self.root / ".gitignore").write_text("ignored.py\nexample.blood\n")
        counts(0, 0, 1)
        self.assertEqual(self.invoke("anything", code=1), "")
        self.assertFalse(list(self.root.rglob("*.sqlite")))

    def test_invalid_args(self) -> None:
        self.invoke("--limit", "0", "read files", code=2)
        self.invoke("", code=2)
        self.invoke("--index", "extra", code=2)
