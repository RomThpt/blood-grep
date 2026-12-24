"""Compare les sorties puis les temps de bgrep et rg sur le journal officiel."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent
LOG = "log50m.txt"
SHA256 = "5cd8bb327d8124c941add4ff761722957628528ea7ac02b142b62b2ff62663a4"
PATTERN = "svc-(0[0-9]|1[0-5]).*ms=[89][0-9]{2}"
CASES = {
    "Regex du site": ([PATTERN], 28166),
    "Regex en comptage": (["-c", PATTERN], 28166),
    "Texte rare": (["-F", "NEEDLE_A"], 502),
    "Comptage": (["-c", "ERROR"], 24926),
    "Début de ligne": (["-c", "^2026-"], 500000),
    "Sans ancre": (["-c", "2026-"], 500000),
}
ENV = {k: v for k, v in os.environ.items()
       if k not in ("RIPGREP_CONFIG_PATH", "BGREP_CONFIG_PATH")}


def search(tool: str, args: list[str], path: Path) -> tuple[bytes, float]:
    start = time.perf_counter_ns()
    result = subprocess.run(
        [tool, "--no-config", "-j1", *args, path], cwd=ROOT, env=ENV, check=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
    )
    return result.stdout, (time.perf_counter_ns() - start) / 1e6


def compare(tools: list[str], path: Path, scale: int) -> None:
    print(f"{path.stat().st_size} octets, médianes de 20 passages par outil.")
    for name, (args, matches) in CASES.items():
        expected, _ = search(tools[1], args, path)
        count = int(expected) if "-c" in args else expected.count(b"\n")
        if count != matches * scale:
            raise SystemExit(f"{name} : nombre de lignes inattendu ({count}).")
        times: list[list[float]] = [[], []]
        for cycle in range(11):
            for i in (0, 1, 1, 0):
                output, ms = search(tools[i], args, path)
                if output != expected:
                    raise SystemExit(f"{name} : résultats différents, mesure annulée.")
                if cycle:
                    times[i].append(ms)
        b = statistics.median(times[0])
        r = statistics.median(times[1])
        print(f"{name} | {count} lignes | bgrep {b:.2f} ms | "
              f"rg {r:.2f} ms | rg/bgrep {r / b:.2f}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", type=int, choices=(1, 10), default=1,
                        help="Nombre de copies consécutives du journal")
    scale = parser.parse_args().scale
    rg = shutil.which("rg")
    if not rg:
        raise SystemExit("ripgrep est nécessaire pour la comparaison.")
    path = ROOT / LOG
    if not (ROOT / "bgrep").is_file() or not path.is_file():
        raise SystemExit("Lancer bash prepare.sh avant le benchmark.")
    tools = [str(ROOT / "bgrep"), rg]
    for tool in tools:
        print(subprocess.check_output([tool, "--version"], env=ENV, text=True).splitlines()[0])
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise SystemExit("Le fichier diffère du corpus officiel.")
    if scale == 1:
        compare(tools, path, scale)
    else:
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            expanded = Path(folder) / LOG
            with expanded.open("wb") as stream:
                for _ in range(scale):
                    stream.write(data)
            compare(tools, expanded, scale)


if __name__ == "__main__":
    main()
