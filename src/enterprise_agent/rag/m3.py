"""Pinned, offline BAAI dense and cross-encoder inference."""

import hashlib
import json
import struct
from pathlib import Path


def verify_file(path: Path, size: int, expected: str) -> None:
    if path.stat().st_size != size:
        raise ValueError(f"Size mismatch: {path.name}")
    digest = hashlib.sha256() if len(expected) == 64 else hashlib.sha1(f"blob {size}\0".encode())
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError(f"Hash mismatch: {path.name}")


class M3Model:
    def __init__(self, root: Path, *, reranker: bool = False):
        import torch
        from tokenizers import Tokenizer
        from transformers import AutoConfig, AutoModel, AutoModelForSequenceClassification

        name = "bge-reranker-v2-m3" if reranker else "bge-m3"
        spec = json.loads((root / "data/manifests/m14_models.json").read_text())[name]
        folder = root / "data/models" / name
        for filename, (size, digest) in spec["files"].items():
            verify_file(folder / filename, size, digest)
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        self.tokenizer.enable_truncation(max_length=512)
        model_class = AutoModelForSequenceClassification if reranker else AutoModel
        # Create the architecture without a second multi-GB copy of the weights.
        config = AutoConfig.from_pretrained(folder, local_files_only=True)
        with torch.device("meta"):
            self.model = model_class.from_config(config)
        import numpy as np
        if reranker:
            # Windows reserves commit for a writable copy-on-write mapping of the
            # entire file. These checksum-pinned FP32 inference tensors are read only.
            file = folder / "model.safetensors"
            with file.open("rb") as stream:
                header_size, = struct.unpack("<Q", stream.read(8))
                header = json.loads(stream.read(header_size))
            weights = {}
            for key, entry in header.items():
                if key == "__metadata__":
                    continue
                if entry["dtype"] != "F32":
                    raise ValueError(f"Unexpected weight type in {key}")
                array = np.memmap(file, dtype="<f4", mode="r", shape=tuple(entry["shape"]),
                                  offset=8 + header_size + entry["data_offsets"][0])
                weights[key] = torch.from_numpy(array)
        else:
            from torch._subclasses.fake_tensor import FakeTensorMode
            file = folder / "pytorch_model.bin"
            with FakeTensorMode():
                metadata = torch.load(file, weights_only=True, map_location="cpu")
            weights = {}
            for key, tensor in metadata.items():
                offset = tensor.untyped_storage()._checkpoint_offset
                if offset is None or tensor.dtype != torch.float32 or not tensor.is_contiguous():
                    raise ValueError(f"Unexpected checkpoint layout in {key}")
                array = np.memmap(file, dtype="<f4", mode="r", shape=tuple(tensor.shape),
                                  offset=offset + tensor.storage_offset() * tensor.element_size())
                weights[key] = torch.from_numpy(array)
        self.model.load_state_dict(weights, assign=True, strict=True)
        embeddings = (self.model.roberta if reranker else self.model).embeddings
        embeddings.register_buffer("position_ids", torch.arange(config.max_position_embeddings)[None, :],
                                   persistent=False)
        embeddings.register_buffer("token_type_ids", torch.zeros((1, config.max_position_embeddings),
                                                                  dtype=torch.long), persistent=False)
        self.model.eval()
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        if self.device == "cpu":
            torch.set_num_threads(min(torch.get_num_threads(), 4))
        self.model.to(self.device)
        self.reranker = reranker

    def predict(self, texts: list[str], *, question: str | None = None) -> list:
        import torch

        if self.reranker != (question is not None):
            raise ValueError("Cross-encoder inference requires a query and passage pair.")
        outputs = []
        with torch.inference_mode():
            for offset in range(0, len(texts), 4):
                batch = texts[offset:offset + 4]
                inputs = batch if question is None else [(question, text) for text in batch]
                enc = self.tokenizer.encode_batch(inputs)
                ids = torch.tensor([item.ids for item in enc], device=self.device)
                mask = torch.tensor([item.attention_mask for item in enc], device=self.device)
                prediction = self.model(input_ids=ids, attention_mask=mask)
                values = (torch.nn.functional.normalize(prediction.last_hidden_state[:, 0], dim=1)
                          if question is None else prediction.logits.reshape(-1))
                if not torch.isfinite(values).all():
                    raise ValueError("Non-finite M3 prediction.")
                outputs.extend(values.float().cpu().tolist())
        return outputs

    def embed_query(self, question: str) -> list[float]:
        return self.predict([question])[0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.predict(texts)
