"""Local project search over MCP stdio for macOS and Linux."""

import asyncio
import os
import signal
from contextlib import suppress
from pathlib import Path
from typing import Literal, NamedTuple

import anyio
from mcp.server.fastmcp import FastMCP

server = FastMCP("bgrep", log_level="WARNING")
ROOT = Path.cwd().resolve()
MAX_BYTES = 48_000
MAX_CHARS = 12_000
MAX_LINES = 100


class Result(NamedTuple):
    status: int
    output: str
    limited: bool = False


async def run(engine: str, args: list[str], cwd: Path, timeout: int) -> Result:
    proc = await asyncio.create_subprocess_exec(
        engine,
        *args,
        cwd=cwd,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        start_new_session=True,
    )
    assert proc.stdout is not None
    data = bytearray()
    try:
        async with asyncio.timeout(timeout):
            while block := await proc.stdout.read(8192):
                data.extend(block)
                if len(data) > MAX_BYTES or data.count(b"\n") > MAX_LINES:
                    return Result(0, data.decode(errors="replace"), True)
            return Result(await proc.wait(), data.decode(errors="replace"))
    except TimeoutError as error:
        raise RuntimeError(f"{engine} timed out after {timeout}s") from error
    finally:
        if proc.returncode is None:
            with anyio.CancelScope(shield=True):
                with suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                await proc.communicate()


@server.tool()
async def code_search(
    mode: Literal["literal", "regex", "files", "semantic"],
    query: str = "",
    directory: str = ".",
    allow_index: bool = False,
    allow_ck: bool = False,
) -> str:
    """Search project code with bgrep first. Use files to list paths.

    Supply a project subdirectory and a query except in files mode. For concepts
    use a short English phrase. Semantic mode updates a local index and requires
    user consent (allow_index). Only set allow_ck with separate consent for ck.
    Locations are relative to the selected directory.
    """
    cwd = (ROOT / directory).resolve()
    if not directory.strip() or not cwd.is_dir() or not cwd.is_relative_to(ROOT):
        raise ValueError("Choose a directory inside the project")
    if cwd in (Path.home().resolve(), Path("/")):
        raise ValueError("Select a project directory before searching")
    if mode != "files" and not query.strip():
        raise ValueError("A query is required")
    semantic = mode == "semantic"
    if semantic and not allow_index:
        raise ValueError("Ask for indexing permission before setting allow_index")
    if semantic:
        args = ["--sem", "--limit", "5", "--", query, "."]
    elif mode == "files":
        args = ["--no-config", "--files", "--", "."]
    else:
        flags = ["-F"] if mode == "literal" else []
        args = ["--no-config", "-n", *flags, "--", query, "."]

    engine = "bgrep"
    try:
        result = await run(engine, args, cwd, 600 if semantic else 15)
    except FileNotFoundError:
        result = Result(127, "bgrep not found on PATH")
    missing = result.status == 127 or (
        semantic
        and result.status == 2
        and (
            "cannot launch bgrep-sem" in result.output
            or "unrecognized flag '--sem'" in result.output
        )
    )
    if semantic and missing and allow_ck:
        engine = "ck"
        result = await run(
            engine,
            ["--sem", "--limit", "5", "--jsonl", "--no-snippet", "--", query, "."],
            cwd,
            600,
        )
    elif not semantic and (missing or (mode == "regex" and result.status == 2)):
        engine = "rg"
        result = await run(engine, args, cwd, 15)

    if result.status not in (0, 1) or (result.status == 1 and result.output.strip()):
        raise RuntimeError(f"{engine} failed ({result.status}) {result.output[:1000]}")
    lines = result.output.splitlines()
    text = "\n".join(lines[:MAX_LINES])
    limited = result.limited or len(lines) > MAX_LINES or len(text) > MAX_CHARS
    suffix = "\nOutput limited. Narrow the search." if limited else ""
    return f"[{engine}]\n{(text[:MAX_CHARS] or 'No results')}{suffix}"


if __name__ == "__main__":
    server.run(transport="stdio")
