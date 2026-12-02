"""Pinned CPU encoder for English passages and retrieval queries."""

from hashlib import sha1, sha256
from pathlib import Path


MODEL = "Xenova/bge-small-en-v1.5"
REVISION = "ea104dacec62c0de699686887e3f920caeb4f3e3"
FILES = {
    "onnx/model_int8.onnx": (33_760_831, "bf64d05457cb391fa88d045faf5927a15ea36d96228ddf23ea970087afdc1197"),
    "tokenizer.json": (711_396, "688882a79f44442ddc1f60d70334a7ff5df0fb47"),
}
MODEL_DIR = Path("data/models/bge-small-en-v1.5-int8")
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
DIMENSION = 384
MAX_LENGTH = 512


def verify_asset(path: Path, remote: str) -> None:
    size, expected = FILES[remote]
    if not path.is_file():
        raise ValueError(f"Missing model asset {remote}. Run scripts/fetch_embedding.py first.")
    if path.stat().st_size != size:
        raise ValueError(f"Model asset size mismatch: {remote}")
    data = path.read_bytes()
    # The Hub exposes an LFS SHA-256 for weights and a Git blob ID for the tokenizer.
    digest = sha256(data) if len(expected) == 64 else sha1(f"blob {size}\0".encode() + data)
    if digest.hexdigest() != expected:
        raise ValueError(f"Model asset digest mismatch: {remote}")


class BGEEncoder:
    def __init__(self, directory: Path) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name in FILES:
            verify_asset(directory / name, name)
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(directory / "onnx/model_int8.onnx"), options,
                                            providers=["CPUExecutionProvider"])

    def offsets(self, text: str) -> list[tuple[int, int]]:
        return self.tokenizer.encode(text, add_special_tokens=False).offsets

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        import numpy as np

        vectors = []
        for start in range(0, len(texts), 8):
            encodings = self.tokenizer.encode_batch(texts[start:start + 8])
            width = max(len(enc.ids) for enc in encodings)
            if width > MAX_LENGTH:
                raise ValueError(f"Embedding input uses {width} tokens, above the {MAX_LENGTH} limit.")
            ids = np.full((len(encodings), width), self.tokenizer.token_to_id("[PAD]"), dtype=np.int64)
            mask = np.zeros_like(ids)
            for row, enc in enumerate(encodings):
                ids[row, :len(enc.ids)] = enc.ids
                mask[row, :len(enc.ids)] = 1
            inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
            hidden, = self.session.run(["last_hidden_state"], inputs)
            cls = hidden[:, 0, :]
            norms = np.linalg.norm(cls, axis=1, keepdims=True)
            if cls.shape[1] != DIMENSION or not np.all(np.isfinite(norms) & (norms > 0)):
                raise ValueError("Invalid encoder output shape or norm.")
            vectors.extend((cls / norms).tolist())
        return vectors

    def embed_query(self, question: str) -> list[float]:
        return self.embed_documents([QUERY_PREFIX + question])[0]
