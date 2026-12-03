"""Build clearly synthetic support fixtures; capture a real Git diagnostic in a temporary repo."""

import io
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "data/media"


def font(size: int):
    for path in (Path("C:/Windows/Fonts/consola.ttf"),
                 Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf")):
        if path.is_file():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default(size=size)


def prepare() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        for args in (["init", "-q"], ["remote", "add", "origin", "https://example.invalid/demo.git"]):
            subprocess.run(["git", "-C", directory, *args], check=True, capture_output=True)
        result = subprocess.run(["git", "-C", directory, *args], capture_output=True, text=True)
        if result.returncode == 0 or "already exists" not in result.stderr:
            raise ValueError("Unexpected Git output in the disposable fixture.")
    image = Image.new("RGB", (930, 160), "#19212b")
    drawing = ImageDraw.Draw(image)
    drawing.text((22, 20), "Git Bash   |   demo", fill="#bfccd6", font=font(22))
    drawing.text((22, 62), "$ git remote add origin https://example.invalid/demo.git",
                 fill="white", font=font(23))
    drawing.text((22, 105), result.stderr.strip(), fill="#ffa6a0", font=font(25))
    image.save(DEST / "remote-error.png")

    doc = canvas.Canvas(str(DEST / "support-profiles.pdf"), pagesize=(600, 420), invariant=True)
    doc.setTitle("Support profiles - synthetic service desk fixture")
    doc.setFont("Helvetica-Bold", 21)
    doc.drawString(42, 360, "Support profiles")
    doc.setFont("Helvetica", 12)
    doc.drawString(42, 331, "Synthetic operating limits for this demonstration.")
    rows = [("Profile", "Retry delay", "Cache limit"), ("Desktop", "8 seconds", "64 MiB"),
            ("Gateway", "35 seconds", "192 MiB"), ("Archive", "90 seconds", "512 MiB")]
    for i in range(5):
        doc.line(42, 292 - i * 44, 550, 292 - i * 44)
    for x in (42, 212, 380, 550):
        doc.line(x, 116, x, 292)
    for i, row in enumerate(rows):
        for x, cell in zip((55, 225, 393), row, strict=True):
            doc.drawString(x, 264 - i * 44, cell)
    doc.showPage()
    scan = Image.new("RGB", (1000, 540), "white")
    draw = ImageDraw.Draw(scan)
    for i, text in enumerate(["Maintenance handoff", "Synthetic scan for service desk training",
                              "Archive verification window: 48 hours", "Record the operator and completion time."]):
        draw.text((55, 50 + i * 100), text, fill="#162334", font=font(32))
    doc.drawImage(ImageReader(scan), 0, 48, width=600, height=324)
    doc.showPage()
    doc.save()


if __name__ == "__main__":
    prepare()
