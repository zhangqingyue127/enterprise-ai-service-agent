"""GitHub Docs snapshot scope and transformations for rendered article Markdown."""

import re
from pathlib import Path
from tempfile import NamedTemporaryFile


SSH = "/en/authentication/connecting-to-github-with-ssh/"
ARTICLES = {
    SSH + "about-ssh": "ssh",
    SSH + "checking-for-existing-ssh-keys": "ssh",
    SSH + "adding-a-new-ssh-key-to-your-github-account": "ssh",
    SSH + "testing-your-ssh-connection": "ssh",
    "/en/authentication/troubleshooting-ssh/error-permission-denied-publickey": "ssh",
    "/en/repositories/creating-and-managing-repositories/troubleshooting-cloning-errors": "git",
    "/en/get-started/git-basics/managing-remote-repositories": "git",
    "/en/pull-requests/collaborating-with-pull-requests/addressing-merge-conflicts/about-merge-conflicts": "git",
}
ORIGIN = "https://docs.github.com"
RAW_DIR = Path("data/raw/github-docs")
MANIFEST = Path("data/manifests/document_sources.csv")
PROCESSED = Path("data/processed/documents.jsonl")

SCOPES = {"mac": "macOS", "windows": "Windows", "linux": "Linux",
          "cli": "GitHub CLI", "webui": "Web interface"}
SPAN = re.compile(r'<span class="platform-(mac|linux|windows)">([^<>]+)</span>')
SPAN_GROUP = re.compile(f"(?:{SPAN.pattern})+")
DIV = re.compile(r'<div class="ghd-tool (mac|linux|windows|cli|webui)">')
ICON = re.compile(r'<svg\b[^>]*class="octicon [^"]+"[^>]*><path\b[^>]*></path></svg> *')
FENCE_LINE = re.compile(r"^\s*(?:>\s*)*(`{3,}|~{3,})(.*)$")


def save_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = NamedTemporaryFile(dir=path.parent, delete=False)
    name = Path(tmp.name)
    try:
        with tmp:
            tmp.write(data)
        name.replace(path)
    finally:
        name.unlink(missing_ok=True)


def clean_article(raw: bytes) -> tuple[str, str]:
    """Retain all variants, code and links. Reject unfamiliar rendering artifacts."""
    lines = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n").splitlines()
    if not lines or not lines[0].startswith("# ") or not lines[0][2:].strip():
        raise ValueError("Missing published Markdown article title.")
    scopes: list[str] = []
    out = []
    fence = ""
    for line in lines:
        marker = FENCE_LINE.match(line)
        if fence:
            out.append(line)
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
            continue
        if marker:
            fence = marker[1]
            out.append(line)
            continue
        if "{{" in line or "{%" in line:
            raise ValueError("Unresolved Liquid in article prose.")
        tag = DIV.fullmatch(line.strip())
        indent = line[:len(line) - len(line.lstrip())]
        if tag:
            scopes.append(SCOPES[tag[1]])
            line = f"{indent}**{scopes[-1]} instructions**"
        elif line.strip() == "</div>":
            if not scopes:
                raise ValueError("Unmatched platform or tool wrapper.")
            line = f"{indent}**End of {scopes.pop()} instructions**"
        else:
            line = ICON.sub("", line)
            line = SPAN_GROUP.sub(
                lambda group: " / ".join(f"{label} ({SCOPES[platform]})"
                                         for platform, label in SPAN.findall(group[0])), line)
        if re.search(r"</?[A-Za-z][\w-]*(?:\s[^>]*|/?)>|<!--", line):
            raise ValueError("Unexpected HTML in published Markdown.")
        out.append(line)
    if fence or scopes or not any(line.strip() for line in out[1:]):
        raise ValueError("Incomplete article body, scope or code fence.")
    return lines[0][2:].strip(), "\n".join(out).strip() + "\n"
