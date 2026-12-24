"""Check which top-five spans contain a fixed declaration in the Blood sample."""

import argparse
import json
import os
import statistics
import subprocess
import time
from pathlib import Path

CASES = [
    (
        "main.blood",
        180,
        "read search patterns from a file instead of the command line",
        "lire les motifs de recherche depuis un fichier",
        "read patterns from a file",
    ),
    (
        "pattern.blood",
        237,
        "decide when uppercase letters make the search case sensitive",
        "décider si les majuscules imposent de respecter la casse",
        "smart case",
    ),
    (
        "cli/parse.blood",
        291,
        "turn configuration file contents into command line arguments",
        "convertir le fichier de configuration en arguments",
        "parse config file",
    ),
    (
        "file/zip.blood",
        246,
        "search inside compressed archives",
        "chercher dans des archives compressées",
        "search compressed files",
    ),
    (
        "output/multiline.blood",
        277,
        "print JSON records for matches spanning several lines",
        "afficher les résultats sur plusieurs lignes en JSON",
        "multiline JSON",
    ),
    (
        "search.blood",
        453,
        "count lines starting with a fixed prefix",
        "compter les lignes qui commencent par un préfixe fixe",
        "count line prefixes",
    ),
]


def run(
    root: Path, engine: str, query: str
) -> tuple[float, list[tuple[str, int, int]]]:
    args = (
        ["bgrep", "--sem", "--json"]
        if engine == "bgrep"
        else ["ck", "--" + engine, "--jsonl", "--no-snippet"]
    )
    start = time.perf_counter()
    proc = subprocess.run(
        [*args, "--limit", "5", query, "."],
        cwd=root,
        capture_output=True,
        check=False,
        text=True,
        timeout=600,
    )
    ms = 1000 * (time.perf_counter() - start)
    if proc.returncode not in (0, 1):
        raise RuntimeError(proc.stderr)
    hits = []
    for line in proc.stdout.splitlines():
        item = json.loads(line)
        if engine == "bgrep":
            hits.append((item["path"], item["start"], item["end"]))
        else:
            span = item["span"]
            hits.append(
                (
                    os.path.relpath(item["path"], root),
                    span["line_start"],
                    span["line_end"],
                )
            )
    return ms, hits


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "engine",
        choices=["bgrep", "sem", "hybrid"],
        help="sem and hybrid run ck and update its index",
    )
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    for path, number, *_ in CASES:
        if "fn " not in (root / path).read_text().splitlines()[number - 1]:
            parser.error(f"unexpected sample at {path}:{number}")
    run(root, args.engine, "search inside compressed archives")
    for label, index in (("short", 4), ("long", 2), ("fr", 3)):
        times = []
        files = spans = 0
        for case in CASES:
            path, number = case[:2]
            ms, hits = run(root, args.engine, str(case[index]))
            times.append(ms)
            files += any(p == path for p, _, _ in hits)
            found = any(p == path and low <= number <= high for p, low, high in hits)
            spans += found
            print(label, path, "hit" if found else "miss", f"{ms:.1f} ms")
        print(
            args.engine,
            label,
            f"files={files} spans={spans} median={statistics.median(times):.1f} ms",
        )


if __name__ == "__main__":
    main()
