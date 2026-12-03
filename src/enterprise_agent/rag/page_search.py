"""In-memory page index for text questions and partial page images."""

import hashlib
from pathlib import Path

from enterprise_agent.rag.bilingual import ROOT, bilingual_terms
from enterprise_agent.rag.github_docs import save_bytes
from enterprise_agent.rag.media import open_image, parse_pdf, render_page
from enterprise_agent.rag.sparse import BM25Index


def features(image):
    import cv2
    import numpy as np

    image.thumbnail((1200, 1200))
    gray = np.asarray(image.convert("L"))
    points, desc = cv2.SIFT_create(nfeatures=1200).detectAndCompute(gray, None)
    return np.array([p.pt for p in points], dtype="float32"), desc


class PageSearch:
    def __init__(self, paths: list[Path], *, vision=None):
        self.features = {}
        self.vision = vision
        self.page_vectors = {}
        pages = []
        for path in paths:
            data = path.read_bytes()
            parsed = parse_pdf(data)
            for page in parsed["pages"]:
                number = page["page"]
                key = f"{parsed['sha256']}:{number}"
                if key in self.features:
                    raise ValueError("Duplicate PDF page in the page index.")
                image = render_page(data, number, 1100)
                self.features[key] = features(image.copy())
                if vision is not None:
                    self.page_vectors[key] = self.project_page(image)
                pages.append({"chunk_id": key, "section": "", "file": path.name, "page": number,
                              "sha256": parsed["sha256"], "text": "\n".join(r["text"] for r in page["regions"])})
        self.pages = {item["chunk_id"]: item for item in pages}
        self.lexical = BM25Index(pages, tokenizer=bilingual_terms)

    def project_page(self, image):
        import numpy as np
        import torch

        identity = hashlib.sha256(f"gemma3-page-v1/{self.vision.revision}/{image.size}".encode()
                                  + image.tobytes()).hexdigest()
        path = ROOT / "data/indexes/v3-pages" / (identity + ".bin")
        shape = (1, 256, 2560)
        if not path.exists():
            vector = self.vision.image_features(image).contiguous().view(torch.uint16).cpu().numpy()
            if vector.shape != shape:
                raise ValueError("Unexpected visual projection shape.")
            data = vector.astype("<u2", copy=False).tobytes()
            save_bytes(path, hashlib.sha256(data).digest() + data)
        if path.stat().st_size != 32 + 2 * int(np.prod(shape)):
            raise ValueError("Page vector cache size mismatch.")
        raw = path.read_bytes()
        if hashlib.sha256(raw[32:]).digest() != raw[:32]:
            raise ValueError("Page vector cache digest mismatch.")
        return torch.from_numpy(np.frombuffer(raw, dtype="<u2", offset=32).reshape(shape).copy()).view(torch.bfloat16)

    def search(self, *, question: str = "", image: bytes | None = None, top_k: int = 3,
               include_text: bool = True) -> list[dict]:
        import cv2
        import numpy as np

        if not 1 <= top_k <= 10 or not (question.strip() or image):
            raise ValueError("Supply a question or a page crop and choose top-k from 1 to 10.")
        text_hits = self.lexical.search(question, min(20, len(self.pages))) if question.strip() and include_text else []
        ranks = {hit["chunk_id"]: {"text_rank": hit["rank"]} for hit in text_hits}
        if self.vision is not None and question.strip():
            scores = {k:self.vision.relevance(v, question) for k,v in self.page_vectors.items()}
            for rank, key in enumerate(sorted(scores, key=lambda k: (-scores[k], k)), 1):
                ranks.setdefault(key, {}).update(page_image_rank=rank, relevance_logit=scores[key])
        if image:
            qp, qd = features(open_image(image))
            geometries = []
            for key, (points, descriptors) in self.features.items():
                if qd is None or descriptors is None or len(descriptors) < 2:
                    continue
                neighbors = cv2.BFMatcher().knnMatch(qd, descriptors, k=2)
                good = [a for a, b in neighbors if a.distance < 0.72 * b.distance]
                if len(good) < 8:
                    continue
                src = np.float32([qp[m.queryIdx] for m in good])
                dst = np.float32([points[m.trainIdx] for m in good])
                transform, mask = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC,
                                                              ransacReprojThreshold=4)
                inliers = int(mask.sum()) if transform is not None else 0
                if inliers >= 8:
                    geometries.append((key, inliers))
            for rank, (key, count) in enumerate(sorted(geometries, key=lambda pair: (-pair[1], pair[0])), 1):
                ranks.setdefault(key, {}).update(visual_rank=rank, matched_points=count)
        hits = []
        for key, branches in ranks.items():
            score = sum(1 / (60 + branches[field]) for field in ("text_rank", "visual_rank", "page_image_rank")
                        if field in branches)
            page = self.pages[key]
            hits.append({"file": page["file"], "page": page["page"], "sha256": page["sha256"],
                         "score": score, **branches})
        return sorted(hits, key=lambda hit: (-hit["score"], hit["sha256"], hit["page"]))[:top_k]
