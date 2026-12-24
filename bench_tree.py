"""Compare unsorted parallel walks at equal thread counts, checking results outside timing."""

from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile
import time

from bench import ENV, ROOT


def make_tree(root: Path, groups: int = 20, leaves: int = 50) -> None:
    project = root / "proj"
    project.mkdir()
    (project / ".gitignore").write_text(
        "".join(f"ignored_{i}/\n" for i in range(500)) + "*.tmp\n"
    )
    for group in range(groups):
        parent = project / f"g{group}"
        parent.mkdir()
        if group % 5 == 0:
            (parent / ".gitignore").write_text("!visible.tmp\n")
        for index in range(leaves):
            folder = parent / str(index)
            folder.mkdir()
            for file in range(8):
                (folder / f"f{file}.txt").write_bytes(b"line\nNEEDLE_A\n")
            (folder / "visible.tmp").write_bytes(b"NEEDLE_A\n")
            (folder / "hidden.tmp").write_bytes(b"NEEDLE_A\n")
        excluded = parent / "ignored_7"
        excluded.mkdir()
        (excluded / "hidden").write_bytes(b"NEEDLE_A\n")


def search_tree(tool: str, root: Path, threads: int, flags: list[str]) -> tuple[list[bytes], float]:
    args = [tool, "--no-config", "--no-require-git", "--no-ignore-parent",
            "--no-ignore-global", "-j", str(threads), *flags, "."]
    start = time.perf_counter_ns()
    run = subprocess.run(args, cwd=root, env=ENV, check=True, stdout=subprocess.PIPE,
                         stdin=subprocess.DEVNULL, timeout=60)
    duration = (time.perf_counter_ns() - start) / 1e6
    return sorted(run.stdout.splitlines()), duration


def main() -> None:
    rg = shutil.which("rg")
    if not rg:
        raise SystemExit("Install ripgrep first.")
    tools = [str(ROOT / ".local/bgrep-original"), str(ROOT / "bgrep"), rg]
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        make_tree(root)
        for flags in (["--files"], ["-c", "NEEDLE_A"]):
            expected, _ = search_tree(rg, root, 1, flags)
            if len(expected) != 8200:
                raise SystemExit(f"Unexpected reference size: {len(expected)}")
            for threads in (1, 8):
                samples: list[list[float]] = [[], [], []]
                for cycle in range(6):
                    for i in (0, 1, 2, 2, 1, 0):
                        rows, ms = search_tree(tools[i], root, threads, flags)
                        if rows != expected:
                            raise SystemExit(f"Mismatch: {tools[i]}, {flags}, -j{threads}")
                        if cycle:
                            samples[i].append(ms)
                medians = [round(statistics.median(times), 2) for times in samples]
                print(f"{flags} -j{threads} | {len(expected)} rows | "
                      f"original, patched, rg (ms): {medians}", flush=True)


if __name__ == "__main__":
    main()
