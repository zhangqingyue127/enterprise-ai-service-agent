"""Local PDF and screenshot evidence with page and region coordinates."""

import hashlib
import io
import re
import subprocess
import tempfile
from pathlib import Path

from enterprise_agent.rag.bilingual import OVERLAP, WINDOW, bilingual_terms
from enterprise_agent.rag.sparse import BM25Index


MAX_BYTES = 10 * 1024 * 1024


def check_size(data: bytes) -> None:
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Provide a nonempty file of at most 10 MiB.")


def open_image(data: bytes):
    from PIL import Image, ImageOps

    check_size(data)
    with Image.open(io.BytesIO(data)) as source:
        if source.format not in {"PNG", "JPEG"} or source.width * source.height > 12_000_000:
            raise ValueError("Use a PNG or JPEG of at most 12 megapixels.")
        return ImageOps.exif_transpose(source).convert("RGB")


def ocr_lines(image) -> list[dict]:
    import numpy as np
    from rapidocr_onnxruntime import RapidOCR

    engine = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
    result, _ = engine(np.asarray(image)[:, :, ::-1].copy())
    lines = []
    for points, text, score in (result or []):
        xs, ys = zip(*points)
        lines.append({"text": text, "confidence": float(score),
                      "bbox": [min(xs), min(ys), max(xs), max(ys)]})
    return lines


def render_page(data: bytes, page: int, size: int = 1400):
    """Run Poppler on a private temporary file and cap raster dimensions."""
    from PIL import Image

    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder) / "source.pdf", Path(folder) / "page"
        source.write_bytes(data)
        subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-scale-to", str(size),
                        "-singlefile", "-png", str(source), str(target)], check=True,
                       capture_output=True, timeout=35)
        with Image.open(target.with_suffix(".png")) as img:
            return img.convert("RGB")


def regions(page, method: str) -> list[dict]:
    if method == "plain":
        body = page.extract_text() or ""
        pieces = []
        for start in range(0, len(body), WINDOW - OVERLAP):
            end = min(start + WINDOW, len(body))
            pieces.append({"kind": "plain", "bbox": list(page.bbox), "text": body[start:end],
                           "start": start, "end": end})
            if end == len(body):
                break
        return pieces
    clean = page.dedupe_chars()
    tables = clean.find_tables()
    result = []
    for table in tables:
        cells = table.extract()
        if len(cells) < 2 or len(cells[0]) < 2:
            continue
        headers = [str(c or "").replace("\n", " ") for c in cells[0]]
        for row, values in zip(table.rows[1:], cells[1:], strict=True):
            text = " | ".join(f"{key}: {value or ''}" for key, value in zip(headers, values, strict=True))
            result.append({"kind": "table_row", "bbox": list(row.bbox), "text": text})

    # Separate words across a wide central gutter before joining a line. Keep
    # ordinary prose together when a word straddles the center.
    middle = page.width / 2
    for line in clean.extract_text_lines(return_chars=True):
        chars = line["chars"]
        left = [c for c in chars if c["x1"] <= middle]
        right = [c for c in chars if c["x0"] >= middle]
        columns = (left and right and len(left) + len(right) == len(chars)
                   and min(c["x0"] for c in right) - max(c["x1"] for c in left) > 0.026 * page.width)
        groups = [left, right] if columns else [chars]
        for group in groups:
            box = [min(c["x0"] for c in group), min(c["top"] for c in group),
                   max(c["x1"] for c in group), max(c["bottom"] for c in group)]
            # Use the grouped characters themselves to avoid reintroducing other columns.
            from pdfplumber.utils import extract_text
            text = extract_text(group).strip()
            if text:
                result.append({"kind": "line", "bbox": box, "text": text})
    return result


def parse_pdf(data: bytes, *, method: str = "structure") -> dict:
    import pdfplumber

    check_size(data)
    if not data.startswith(b"%PDF-") or method not in {"structure", "plain"}:
        raise ValueError("Provide a PDF and a supported extraction method.")
    pages = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        if not 1 <= len(pdf.pages) <= 12:
            raise ValueError("The local demo accepts one to twelve pages.")
        for number, page in enumerate(pdf.pages, 1):
            blocks = regions(page, method)
            if method == "structure":
                # A native heading can sit above a screenshot whose labels exist
                # only as pixels. OCR sizeable embedded regions as well as scans.
                areas = [(0, 0, page.width, page.height)] if not blocks else sorted(
                    {(max(0,i["x0"]), max(0,i["top"]), min(page.width,i["x1"]), min(page.height,i["bottom"]))
                     for i in page.images if i["width"] >= 90 and i["height"] >= 30
                     and i["width"] * i["height"] >= 0.03 * page.width * page.height},
                    key=lambda box: -(box[2]-box[0])*(box[3]-box[1]))[:4]
                if areas:
                    image = render_page(data, number)
                    sx, sy = image.width / page.width, image.height / page.height
                    for left, top, right, bottom in areas:
                        if right <= left or bottom <= top:
                            continue
                        x, y = round(left*sx), round(top*sy)
                        crop = image.crop((x, y, round(right*sx), round(bottom*sy)))
                        for line in ocr_lines(crop):
                            x0, y0, x1, y1 = line["bbox"]
                            line["bbox"] = [(x+x0)/sx, (y+y0)/sy, (x+x1)/sx, (y+y1)/sy]
                            blocks.append({"kind": "ocr", **line})
            pages.append({"page": number, "width": page.width, "height": page.height, "regions": blocks})
    return {"sha256": hashlib.sha256(data).hexdigest(), "method": method, "pages": pages}


def search_regions(document: dict, question: str, top_k: int = 3) -> list[dict]:
    chunks = []
    for page in document["pages"]:
        for i, item in enumerate(page["regions"]):
            if not item["text"].strip():
                continue
            chunks.append({**item, "section": "", "page": page["page"], "sha256": document["sha256"],
                           "chunk_id": f"{page['page']}:{i}"})
    if not chunks:
        return []
    return BM25Index(chunks, tokenizer=bilingual_terms).search(question, top_k)


def screenshot_search(data: bytes, question: str, service, *, vision=None) -> dict:
    image = open_image(data)
    lines = ocr_lines(image)
    # OCR can split "error:" and its diagnostic into different boxes on the same row.
    rows: list[list[dict]] = []
    for line in sorted(lines, key=lambda item: (sum(item["bbox"][1::2]), item["bbox"][0])):
        center = (line["bbox"][1] + line["bbox"][3]) / 2
        height = line["bbox"][3] - line["bbox"][1]
        previous = rows[-1][0]["bbox"] if rows else None
        if previous is None or abs(center - (previous[1] + previous[3]) / 2) > height / 2:
            rows.append([])
        rows[-1].append(line)
    text_rows = [" ".join(line["text"] for line in sorted(row, key=lambda r: r["bbox"][0])) for row in rows]
    errors = [text for text in text_rows if re.search(r"error|fatal|denied|错误|失败", text, re.I)]
    observed = errors or text_rows
    description = ""
    if vision is not None:
        description = vision.describe(image, "Transcribe the error message visible in this screenshot, in one line.")
    # Keep the literal diagnostic authoritative when it is legible. A visual
    # description can supply search terms when OCR found no diagnostic row.
    supplement = description[:700] if not errors else ""
    query = "\n".join(s for s in (question.strip()[:1400], "\n".join(observed)[:1800], supplement) if s)
    passages = service.search(query)["passages"] if query else []
    return {"sha256": hashlib.sha256(data).hexdigest(), "ocr": lines, "rows": text_rows,
            "visual_observation": description, "search_text": query,
            "passages": passages}
