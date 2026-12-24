"""Exercise the actual stdio protocol and the engine selection rules."""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import server
from mcp import ClientSession, StdioServerParameters, stdio_client, types


class Routing(unittest.IsolatedAsyncioTestCase):
    async def test_empty_does_not_retry(self) -> None:
        with patch.object(
            server, "run", AsyncMock(return_value=server.Result(1, ""))
        ) as call:
            self.assertIn("No results", await server.code_search("regex", "xyz"))
            call.assert_awaited_once()

    async def test_rg_on_missing_or_regex_error(self) -> None:
        for first in (FileNotFoundError(), server.Result(2, "unsupported")):
            answers = [first, server.Result(0, "hit")]
            with patch.object(server, "run", AsyncMock(side_effect=answers)) as call:
                self.assertIn("[rg]", await server.code_search("regex", "-x"))
                self.assertEqual(
                    call.await_args_list[1].args[1][-3:], ["--", "-x", "."]
                )

    async def test_ck_requires_separate_consent(self) -> None:
        missing = server.Result(2, "cannot launch bgrep-sem")
        with patch.object(
            server,
            "run",
            AsyncMock(side_effect=[missing, missing, server.Result(0, "hit")]),
        ):
            with self.assertRaises(RuntimeError):
                await server.code_search("semantic", "pattern", allow_index=True)
            result = await server.code_search(
                "semantic", "pattern", allow_index=True, allow_ck=True
            )
            self.assertIn("[ck]", result)

    async def test_output_limit_and_timeout(self) -> None:
        result = await server.run(
            sys.executable, ["-c", "print('x'*200000)"], Path.cwd(), 5
        )
        self.assertTrue(result.limited)
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            await server.run(
                sys.executable, ["-c", "import time; time.sleep(5)"], Path.cwd(), 0
            )


class Stdio(unittest.IsolatedAsyncioTestCase):
    async def test_project_search(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "outside").symlink_to(root.parent, target_is_directory=True)
            (root / "src" / "example.py").write_text(
                "def load_settings(): pass\n# -x $(echo demo)\n"
            )
            params = StdioServerParameters(
                command=sys.executable,
                args=["-IB", str(Path(server.__file__).resolve())],
                cwd=root,
                env={
                    "PATH": os.environ["PATH"],
                    "XDG_CACHE_HOME": tmp,
                    "HF_HUB_OFFLINE": "1",
                },
            )
            async with (
                stdio_client(params) as streams,
                ClientSession(*streams) as client,
            ):
                await client.initialize()
                self.assertEqual(
                    [tool.name for tool in (await client.list_tools()).tools],
                    ["code_search"],
                )

                async def search(**kwargs: object) -> str:
                    response = await client.call_tool("code_search", kwargs)
                    self.assertFalse(response.isError, response.content)
                    item = response.content[0]
                    assert isinstance(item, types.TextContent)
                    return item.text

                self.assertIn("example.py", await search(mode="files"))
                self.assertIn(
                    "$(echo demo)",
                    await search(mode="literal", query="-x $(echo demo)"),
                )
                self.assertIn(
                    "load_settings",
                    await search(mode="regex", query="^def", directory="src"),
                )
                for args in (
                    {"mode": "files", "directory": "outside"},
                    {"mode": "files", "directory": ".."},
                    {"mode": "semantic", "query": "load settings"},
                    {"mode": "other"},
                ):
                    self.assertTrue(
                        (await client.call_tool("code_search", args)).isError
                    )
                if shutil.which("bgrep-sem"):
                    self.assertIn(
                        "load_settings",
                        await search(
                            mode="semantic",
                            query="load settings",
                            directory="src",
                            allow_index=True,
                        ),
                    )


if __name__ == "__main__":
    unittest.main()
