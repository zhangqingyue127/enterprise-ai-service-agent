"""Download or verify the two approved, pinned BAAI snapshots inside the project."""

import argparse
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from enterprise_agent.rag.m3 import verify_file as verify


ROOT = Path(__file__).resolve().parents[1]


def ranged_file(url: str, dest: Path, size: int, expected: str) -> None:
    """Resume completed HTTP ranges. Publish only after validating the official digest."""
    step = 16 << 20
    cache = dest.parent / (dest.name + ".ranges")
    cache.mkdir(exist_ok=True)
    starts = list(range(0, size, step))

    def download(start: int) -> Path:
        end = min(start + step, size) - 1
        piece = cache / str(start)
        if piece.exists() and piece.stat().st_size == end - start + 1:
            return piece
        temp = piece.with_suffix(".tmp")
        result = subprocess.run(["curl", "--fail", "--location", "--silent", "--show-error",
            "--connect-timeout", "20", "--max-time", "140", "--retry", "2",
            "--range", f"{start}-{end}", "--max-filesize", str(end-start+1),
            "--output", str(temp), "--write-out", "%{http_code}",
            f"{url}?download=true&range={start}-{end}"], capture_output=True, text=True)
        if result.returncode or result.stdout != "206" or temp.stat().st_size != end-start+1:
            raise ValueError(f"Range download failed at {start}: {result.stdout} {result.stderr[:200]}")
        temp.replace(piece)
        return piece

    with ThreadPoolExecutor(max_workers=6) as pool:
        pieces = list(pool.map(download, starts))
    assembled = dest.with_suffix(".assembling")
    with assembled.open("wb") as output:
        for piece in pieces:
            with piece.open("rb") as source:
                for block in iter(lambda: source.read(1 << 20), b""):
                    output.write(block)
    verify(assembled, size, expected)
    assembled.replace(dest)
    for piece in pieces:
        piece.unlink()
    cache.rmdir()


def fetch(model: str, check: bool, ranges: bool) -> None:
    spec = json.loads((ROOT / "data/manifests/m14_models.json").read_text())[model]
    folder = ROOT / "data/models" / model
    for name, (size, expected) in spec["files"].items():
        dest = folder / name
        if check or dest.exists():
            verify(dest, size, expected)
        else:
            folder.mkdir(parents=True, exist_ok=True)
            part = dest.with_suffix(dest.suffix + ".part")
            url = f"https://huggingface.co/{spec['repo']}/resolve/{spec['revision']}/{name}"
            if ranges and size > 32 << 20:
                ranged_file(url, dest, size, expected)
                print(f"Verified {model}/{name} ({size} bytes)", flush=True)
                continue
            if not part.exists() or part.stat().st_size < size:
                subprocess.run(["curl", "--fail", "--location", "--silent", "--show-error",
                                "--connect-timeout", "25", "--max-time", "1800", "--retry", "2",
                                "--continue-at", "-", "--max-filesize", str(size),
                                "--output", str(part), f"{url}?download=true&ts={int(time.time())}"], check=True)
            verify(part, size, expected)
            part.replace(dest)
        print(f"Verified {model}/{name} ({size} bytes)", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=["bge-m3", "bge-reranker-v2-m3"])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--ranges", action="store_true", help="Use resumable ranges on large files.")
    args = parser.parse_args()
    fetch(args.model, args.check, args.ranges)
