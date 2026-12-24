"""Offline code search. Model provisioning is separate from queries."""

import argparse
import hashlib
import heapq
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

import numpy as np
import onnxruntime as ort
from numpy.typing import NDArray
from tokenizers import Tokenizer

VERSION = "jina-v2-code-516f4baf-q8-v1"
MAX_SIZE = 1024 * 1024
SOURCES = {
    ".blood",
    ".py",
    ".pyi",
    ".js",
    ".jsx",
    ".cjs",
    ".mjs",
    ".ts",
    ".tsx",
    ".rs",
    ".go",
    ".java",
    ".kt",
    ".kts",
    ".scala",
    ".c",
    ".cc",
    ".cpp",
    ".h",
    ".hpp",
    ".m",
    ".mm",
    ".swift",
    ".cs",
    ".fs",
    ".rb",
    ".php",
    ".lua",
    ".r",
    ".dart",
    ".zig",
    ".ex",
    ".exs",
    ".erl",
    ".hs",
    ".jl",
    ".sol",
    ".sh",
    ".bash",
    ".zsh",
    ".fish",
    ".sql",
    ".html",
    ".vue",
    ".svelte",
    ".css",
    ".scss",
    ".md",
    ".mdx",
    ".toml",
    ".yml",
    ".yaml",
    ".proto",
    ".graphql",
    ".tf",
}
DECL = re.compile(
    r"^\s*(?:(?:pub|priv|export|default|async|public|private|static|abstract|unsafe)\s+)*"
    r"(?:fn|def|func|function|class|struct|interface|enum|trait|type|const|impl)\s+(\w+)"
)
Vector = NDArray[np.float32]


class Model:
    def __init__(self, directory: Path):
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=160)
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(directory / "onnx/model_quantized.onnx"),
            options,
            providers=["CPUExecutionProvider"],
        )

    def encode(self, texts: list[str]) -> Vector:
        batch = self.tokenizer.encode_batch(texts)
        mask = np.array([item.attention_mask for item in batch], dtype=np.int64)
        ids = np.array([item.ids for item in batch], dtype=np.int64)
        hidden = self.session.run(
            ["last_hidden_state"],
            {
                "input_ids": ids,
                "attention_mask": mask,
            },
        )[0]
        pooled = (hidden * mask[:, :, None].astype(np.float32)).sum(axis=1)
        pooled /= np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
        return np.asarray(pooled, dtype=np.float32)


class Chunk(NamedTuple):
    start: int
    end: int
    symbol: str
    text: str


def chunks(path: str, source: str) -> Iterator[Chunk]:
    lines = source.splitlines()
    boundaries = {0: ""}
    for i, line in enumerate(lines):
        match = DECL.match(line)
        if match:
            start = i
            while start and lines[start - 1].lstrip().startswith(
                ("//", "#", "*", "/*")
            ):
                start -= 1
            boundaries[start] = match[1]
    boundaries[len(lines)] = ""
    for (first, symbol), last in zip(boundaries.items(), list(boundaries)[1:]):
        for i in range(first, last, 24):
            end = min(i + 24, last)
            body = "\n".join(lines[i:end]).strip()
            if body:
                name = re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", symbol)
                yield Chunk(i + 1, end, symbol, f"{name}\n{path}\n{body[:2000]}")


def files(root: Path) -> Iterator[tuple[str, bytes]]:
    binary = shutil.which("bgrep")
    if not binary:
        raise RuntimeError("add bgrep to PATH before indexing")
    listing = subprocess.run(
        [
            str(Path(binary).resolve()),
            "--no-config",
            "--files",
            "--no-require-git",
            "-0",
            ".",
        ],
        check=False,
        cwd=root,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
    )
    if listing.returncode not in (0, 1):
        raise RuntimeError("bgrep could not enumerate sources")
    for item in listing.stdout.split(b"\0"):
        if not item:
            continue
        try:
            path = Path(item.decode())
        except UnicodeDecodeError:
            continue
        if path.suffix.lower() not in SOURCES and path.name not in (
            "Makefile",
            "Dockerfile",
        ):
            continue
        full = root / path
        info = full.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_SIZE:
            continue
        if not full.resolve().is_relative_to(root):
            continue
        data = full.read_bytes()
        if b"\0" not in data:
            yield str(path), data


def refresh(db: sqlite3.Connection, root: Path, model: Model) -> dict[str, int]:
    db.execute("BEGIN IMMEDIATE")
    db.execute("CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, digest BLOB)")
    db.execute("""CREATE TABLE IF NOT EXISTS chunks(
        path TEXT, start INTEGER, end INTEGER, symbol TEXT, vector BLOB,
        PRIMARY KEY(path, start))""")
    previous = dict(db.execute("SELECT path, digest FROM files"))
    changed = reused = 0
    for path, data in files(root):
        digest = hashlib.sha256(data).digest()
        if previous.get(path) == digest:
            del previous[path]
            reused += 1
            continue
        try:
            source = data.decode()
        except UnicodeDecodeError:
            continue
        previous.pop(path, None)
        changed += 1
        db.execute("INSERT OR REPLACE INTO files VALUES (?,?)", (path, digest))
        db.execute("DELETE FROM chunks WHERE path=?", (path,))
        parts = sorted(chunks(path, source), key=lambda c: len(c.text))
        for i in range(0, len(parts), 12):
            batch = parts[i : i + 12]
            vectors = model.encode([c.text for c in batch])
            db.executemany(
                "INSERT INTO chunks VALUES (?,?,?,?,?)",
                [
                    (path, c.start, c.end, c.symbol, v.tobytes())
                    for c, v in zip(batch, vectors, strict=True)
                ],
            )
    for table in ("chunks", "files"):
        db.executemany(f"DELETE FROM {table} WHERE path=?", [(p,) for p in previous])
    db.commit()
    return {"changed": changed, "reused": reused, "removed": len(previous)}


def terms(text: str) -> set[str]:
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return {
        w.removesuffix("s")
        for w in re.findall(r"[^\W_]+", spaced.lower())
        if w not in {"a", "an", "the", "in", "from", "to", "for", "of", "with"}
    }


def rank(
    db: sqlite3.Connection, model: Model, query: str, limit: int
) -> list[dict[str, object]]:
    vector = model.encode([query])[0]
    words = terms(query)

    def candidates() -> Iterator[tuple[float, str, int, int, str]]:
        for path, start, end, symbol, blob in db.execute("SELECT * FROM chunks"):
            cosine = float(vector @ np.frombuffer(blob, dtype=np.float32))
            overlap = len(words & terms(symbol)) / max(1, len(words))
            yield cosine + 0.18 * overlap, path, start, end, symbol

    return [
        {
            "path": path,
            "start": start,
            "end": end,
            "symbol": symbol,
            "score": round(score, 6),
        }
        for score, path, start, end, symbol in heapq.nsmallest(
            limit, candidates(), key=lambda row: (-row[0], row[1], row[2])
        )
    ]


def main() -> int:
    parser = argparse.ArgumentParser(prog="bgrep --sem")
    parser.add_argument(
        "--index", action="store_true", help="refresh and report counts only"
    )
    parser.add_argument("--json", action="store_true", help="one JSON object per line")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("args", nargs="+", metavar="QUERY_OR_DIRECTORY")
    opts = parser.parse_args()
    if not 1 <= opts.limit <= 100:
        parser.error("--limit must be between 1 and 100")
    if opts.index and len(opts.args) != 1:
        parser.error("--index requires one directory")
    if len(opts.args) > 2 or not opts.args[0].strip():
        parser.error("expected QUERY [DIRECTORY]")
    root = Path(opts.args[-1] if opts.index or len(opts.args) == 2 else ".").resolve()
    if not root.is_dir():
        parser.error(f"not a directory: {root}")
    cache = (
        Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
        / "bgrep"
        / VERSION
    )
    cache.mkdir(parents=True, mode=0o700, exist_ok=True)
    name = hashlib.sha256(os.fsencode(root)).hexdigest()
    model = Model(Path(__file__).resolve().parent / "code-model")
    db = sqlite3.connect(cache / f"{name}.sqlite", timeout=60)
    try:
        counts = refresh(db, root, model)
        if opts.index:
            print(
                json.dumps(counts)
                if opts.json
                else " ".join(f"{k}={v}" for k, v in counts.items())
            )
            return 0
        hits = rank(db, model, opts.args[0], opts.limit)
        for hit in hits:
            if opts.json:
                print(json.dumps(hit))
            else:
                print("{path}:{start}-{end}: {symbol} ({score})".format(**hit))
        return 0 if hits else 1
    finally:
        db.close()


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except (OSError, sqlite3.Error, RuntimeError, ValueError) as error:
        print(f"bgrep --sem: {error}", file=sys.stderr)
        sys.exit(2)
