"""Convert the pinned local Ollama Gemma 3 4B snapshot into a read-only CPU cache."""

import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

import numpy as np
from gguf import GGMLQuantizationType, GGML_QUANT_SIZES, dequantize

from enterprise_agent.rag.bilingual import ROOT


SOURCE_SHA = "aeda25e63ebd698fab8638ffb778e68bed908b960d39d0becc650fa981609d25"
DIR = ROOT / "data/models/gemma3-local"


def tensor_directory(path: Path) -> dict:
    """Read the pinned little-endian v3 header without materializing the token vocabulary."""
    widths = {0:1, 1:1, 2:2, 3:2, 4:4, 5:4, 6:4, 7:1, 10:8, 11:8, 12:8}
    with path.open("rb") as src:
        def scalar(fmt):
            return struct.unpack(fmt, src.read(struct.calcsize(fmt)))[0]

        def string():
            return src.read(scalar("<Q")).decode("utf-8")

        def skip(kind, count):
            if kind in widths:
                src.seek(widths[kind] * count, 1)
            elif kind == 8:
                for _ in range(count):
                    src.seek(scalar("<Q"), 1)
            else:
                raise ValueError(f"Unexpected GGUF metadata type {kind}")

        if src.read(4) != b"GGUF" or scalar("<I") != 3:
            raise ValueError("Expected GGUF v3.")
        num_tensors, num_fields = struct.unpack("<QQ", src.read(16))
        alignment = 32
        for _ in range(num_fields):
            name, kind = string(), scalar("<I")
            if name == "general.alignment":
                alignment = scalar("<I")
            elif kind == 9:
                skip(scalar("<I"), scalar("<Q"))
            else:
                skip(kind, 1)
        entries = {}
        for _ in range(num_tensors):
            name = string()
            shape = tuple(reversed([scalar("<Q") for _ in range(scalar("<I"))]))
            kind, offset = GGMLQuantizationType(scalar("<I")), scalar("<Q")
            entries[name] = (shape, kind, offset)
        base = (src.tell() + alignment - 1) // alignment * alignment
        return {k:(shape, kind, offset + base) for k,(shape,kind,offset) in entries.items()}


def ollama_name(key: str) -> str:
    # Inverse lookup using the replacements in Ollama's v0.6.2 Gemma 3 converter.
    for old, new in (
        ("model.vision_tower.embeddings", "v"), ("model.vision_tower", "v"),
        ("model.language_model.embed_tokens", "token_embd"), ("model.language_model.norm", "output_norm"),
        ("model.language_model.layers", "blk"), ("encoder.layers", "blk"),
        ("model.multi_modal_projector", "mm"), ("input_projection_weight", "input_projection.weight"),
        ("input_layernorm", "attn_norm"), ("self_attn.q_proj", "attn_q"), ("self_attn.q_norm", "attn_q_norm"),
        ("self_attn.k_proj", "attn_k"), ("self_attn.k_norm", "attn_k_norm"), ("self_attn.v_proj", "attn_v"),
        ("self_attn.o_proj", "attn_output"), ("self_attn.out_proj", "attn_output"),
        ("mlp.gate_proj", "ffn_gate"), ("mlp.down_proj", "ffn_down"), ("mlp.up_proj", "ffn_up"),
        ("post_attention_layernorm", "post_attention_norm"), ("pre_feedforward_layernorm", "ffn_norm"),
        ("post_feedforward_layernorm", "post_ffw_norm"),
    ):
        key = key.replace(old, new)
    return key


def parameter_shapes() -> dict:
    import torch
    from transformers import AutoConfig, Gemma3ForConditionalGeneration
    config = AutoConfig.from_pretrained(DIR, local_files_only=True)
    config.text_config.vocab_size = 262144  # The Ollama export omits unused padding rows.
    with torch.device("meta"):
        model = Gemma3ForConditionalGeneration(config)
    return {key:list(value.shape) for key,value in model.named_parameters()}


def convert(path: Path) -> None:
    spec = json.loads((ROOT / "data/manifests/gemma3_metadata.json").read_text())
    for name, (size, digest) in spec["metadata"].items():
        data = (DIR / name).read_bytes()
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Gemma metadata mismatch: {name}")
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SOURCE_SHA:
            raise ValueError("GGUF differs from the supported Ollama snapshot.")
    tensors = tensor_directory(path)
    params = json.loads(subprocess.check_output([sys.executable, __file__, "--shapes"], timeout=120))
    if {ollama_name(k) for k in params} != set(tensors):
        raise ValueError("GGUF and Transformers tensor names differ.")
    manifest = {"source_sha256": SOURCE_SHA, "metadata_sha256": {}, "tensors": {}}
    for name in ("config.json", "tokenizer.json", "tokenizer_config.json", "preprocessor_config.json"):
        manifest["metadata_sha256"][name] = hashlib.sha256((DIR / name).read_bytes()).hexdigest()
    with TemporaryDirectory(dir=DIR) as tmp:
        weights = Path(tmp) / "weights.bf16"
        with weights.open("wb") as out:
            for key, expected_shape in params.items():
                shape, kind, offset = tensors[ollama_name(key)]
                if shape != tuple(expected_shape):
                    raise ValueError(f"Wrong shape for {key}: {shape} vs {expected_shape}")
                manifest["tensors"][key] = [out.tell(), list(shape)]
                block_size, type_size = GGML_QUANT_SIZES[kind]
                byte_shape = (*shape[:-1], shape[-1] * type_size // block_size)
                data = np.memmap(path, mode="r", dtype="u1", shape=byte_shape, offset=offset)
                step = max(1, (1 << 19) // max(1, int(np.prod(shape[1:]))))
                for start in range(0, shape[0], step):
                    block = dequantize(data[start:start+step], kind)
                    # Round IEEE float32 to bfloat16, ties to even. Limit work
                    # to a slice so the large vocabulary matrix fits on this PC.
                    bits = block.astype("<f4", copy=False).view("<u4")
                    rounded = (bits + np.uint32(0x7fff) + ((bits >> 16) & 1)) >> 16
                    rounded.astype("<u2").tofile(out)
                if out.tell() - manifest["tensors"][key][0] != 2 * int(np.prod(shape)):
                    raise ValueError(f"Converted size mismatch for {key}")
        with weights.open("rb") as f:
            manifest["weights_sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
        dest = DIR / (manifest["weights_sha256"] + ".bf16")
        os.replace(weights, dest)
        receipt = Path(tmp) / "converted.json"
        receipt.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        os.replace(receipt, DIR / "converted.json")
        print(f"Verified {len(params)} tensors, {dest.stat().st_size} bytes", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--shapes"]:
        print(json.dumps(parameter_shapes()))
        sys.exit(0)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gguf", type=Path)
    parser.add_argument("--fetch-metadata", action="store_true",
                        help="Explicitly download the pinned tokenizer and configuration files only.")
    args = parser.parse_args()
    if args.fetch_metadata:
        from enterprise_agent.rag.github_docs import save_bytes
        spec = json.loads((ROOT / "data/manifests/gemma3_metadata.json").read_text())
        for name, (size, digest) in spec["metadata"].items():
            if (DIR / name).exists():
                continue
            url = f"https://huggingface.co/{spec['repo']}/resolve/{spec['revision']}/{name}"
            with urlopen(url, timeout=60) as response:
                content = response.read(size + 1)
            if len(content) != size or hashlib.sha256(content).hexdigest() != digest:
                raise ValueError(f"Metadata download mismatch for {name}.")
            save_bytes(DIR / name, content)
    convert(args.gguf)
