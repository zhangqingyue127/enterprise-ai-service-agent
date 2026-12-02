"""Explicitly fetch only the two checksum-pinned files used for local inference."""

import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from enterprise_agent.rag.embeddings import FILES, MODEL, MODEL_DIR, REVISION, verify_asset


def fetch(directory: Path) -> None:
    for name, (size, _) in FILES.items():
        dest = directory / name
        if dest.exists():
            verify_asset(dest, name)
            print(f"Verified cached {name}")
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = NamedTemporaryFile(dir=dest.parent, delete=False)
        scratch = Path(tmp.name)
        try:
            with tmp, urlopen(f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}", timeout=45) as response:
                received = 0
                while block := response.read(1024 * 1024):
                    received += len(block)
                    if received > size:
                        raise ValueError(f"Download exceeded pinned size: {name}")
                    tmp.write(block)
            verify_asset(scratch, name)
            scratch.replace(dest)
            print(f"Verified {name}: {size} bytes", flush=True)
        finally:
            scratch.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        fetch(Path(__file__).resolve().parents[1] / MODEL_DIR)
    except (OSError, ValueError) as exc:
        sys.exit(f"Model setup failed: {exc}")
