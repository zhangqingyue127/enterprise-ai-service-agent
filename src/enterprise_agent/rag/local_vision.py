"""Offline Gemma 3 image interpretation and page relevance scoring on the CPU."""

import hashlib
import json
from pathlib import Path

from enterprise_agent.rag.bilingual import ROOT


class LocalVision:
    def __init__(self, folder: Path = ROOT / "data/models/gemma3-local"):
        import numpy as np
        import torch
        from tokenizers import Tokenizer
        from transformers import AutoConfig, Gemma3ForConditionalGeneration
        from transformers.models.gemma3.modeling_gemma3 import Gemma3RotaryEmbedding

        receipt = json.loads((folder / "converted.json").read_text(encoding="utf-8"))
        if receipt["source_sha256"] != "aeda25e63ebd698fab8638ffb778e68bed908b960d39d0becc650fa981609d25":
            raise ValueError("Unsupported vision model snapshot.")
        layout = json.dumps(receipt["tensors"], sort_keys=True, separators=(",", ":")).encode()
        if hashlib.sha256(layout).hexdigest() != "6b4fa6810e42086c75867b9d5771001a3aabfef603d06e8745182443f7b8c6f1":
            raise ValueError("Unexpected local Gemma tensor layout.")
        for name, digest in receipt["metadata_sha256"].items():
            if hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest:
                raise ValueError(f"Changed vision metadata: {name}")
        weights = folder / (receipt["weights_sha256"] + ".bf16")
        self.revision = receipt["weights_sha256"] + "-rms-v2"
        with weights.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != receipt["weights_sha256"]:
                raise ValueError("Vision weight cache differs from the conversion receipt.")
        torch.set_num_threads(min(4, torch.get_num_threads()))
        config = AutoConfig.from_pretrained(folder, local_files_only=True)
        config.text_config.vocab_size = 262144
        with torch.device("meta"):
            model = Gemma3ForConditionalGeneration(config)
        state = {}
        for key, (offset, shape) in receipt["tensors"].items():
            array = np.memmap(weights, dtype="<u2", mode="r", offset=offset, shape=tuple(shape))
            state[key] = torch.from_numpy(array).view(torch.bfloat16)
            # Ollama's Gemma converter folds +1 into every non-vision RMS
            # scale. Transformers' Gemma3RMSNorm adds it during forward.
            if key.endswith("norm.weight") and not key.startswith("model.vision_tower."):
                state[key] = (state[key].float() - 1).to(torch.bfloat16)
        state["lm_head.weight"] = state["model.language_model.embed_tokens.weight"]
        model.load_state_dict(state, strict=True, assign=True)
        language = model.model.language_model
        language.rotary_emb = Gemma3RotaryEmbedding(config.text_config)
        language.embed_tokens.embed_scale = torch.tensor(config.text_config.hidden_size ** 0.5)
        vision = model.model.vision_tower.embeddings
        vision.position_ids = torch.arange(vision.position_embedding.num_embeddings)[None, :]
        self.model = model.eval()
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))

    def pixels(self, image):
        import numpy as np
        import torch
        from PIL import Image

        side = self.model.config.vision_config.image_size
        resized = image.convert("RGB").resize((side, side), Image.Resampling.BILINEAR)
        pixels = torch.tensor(np.asarray(resized), dtype=torch.bfloat16).permute(2, 0, 1)[None, :]
        return pixels / 127.5 - 1

    def image_features(self, image):
        import torch
        with torch.inference_mode():
            return self.model.get_image_features(pixel_values=self.pixels(image)).pooler_output

    def inputs(self, prompt: str) -> dict:
        import torch

        if not 0 < len(prompt) <= 4000:
            raise ValueError("Provide a visual question of at most 4000 characters.")
        config = self.model.config
        def encode(text):
            return self.tokenizer.encode(text, add_special_tokens=False).ids
        ids = [self.tokenizer.token_to_id("<bos>")] + encode("<start_of_turn>user\n\n\n")
        ids += [config.boi_token_id] + [config.image_token_id] * config.mm_tokens_per_image + [config.eoi_token_id]
        ids += encode("\n\n" + prompt + "<end_of_turn>\n<start_of_turn>model\n")
        input_ids = torch.tensor([ids])
        return {"input_ids": input_ids, "attention_mask": torch.ones_like(input_ids),
                "token_type_ids": (input_ids == config.image_token_id).long()}

    def describe(self, image, prompt: str, max_tokens: int = 48) -> str:
        import torch

        if not 1 <= max_tokens <= 96:
            raise ValueError("Visual generation supports 1 to 96 output tokens.")
        inputs = self.inputs(prompt)
        with torch.inference_mode():
            out = self.model.generate(**inputs, pixel_values=self.pixels(image), max_new_tokens=max_tokens, max_time=240,
                                      do_sample=False,
                                      eos_token_id=[1, 106], pad_token_id=0)
        return self.tokenizer.decode(out[0, inputs["input_ids"].shape[1]:].tolist(), skip_special_tokens=True).strip()

    def relevance(self, features, question: str) -> float:
        import torch

        prompt = f"Does this page provide evidence relevant to this request? Reply Yes or No. Request: {question}"
        from transformers.modeling_outputs import BaseModelOutputWithPooling
        inputs = self.inputs(prompt)
        inputs["mm_encoder_outputs"] = {"image": BaseModelOutputWithPooling(pooler_output=features)}
        with torch.inference_mode():
            logits = self.model(**inputs, use_cache=False, logits_to_keep=1).logits[0, -1].float()
        yes, no = [self.tokenizer.encode(t, add_special_tokens=False).ids for t in ("Yes", "No")]
        if len(yes) != 1 or len(no) != 1:
            raise ValueError("Expected single-token relevance choices.")
        return float(logits[yes[0]] - logits[no[0]])

    def answer(self, question: str, hits: list[dict], language: str) -> dict:
        """Draft a localized answer. Publish it only with an exact quote in its cited passage."""
        import torch

        if language not in {"English", "Chinese"}:
            raise ValueError("Select English or Chinese.")
        sources = [{"source": i, "text": hit["text"]} for i, hit in enumerate(hits[:3], 1)]
        prompt = (f"Answer the question in {language} using only the supplied evidence. "
                  'Return only JSON with keys "answer", "source" (integer), and "quote" '
                  "(short verbatim substring in the original language). If insufficient, return {}.\n"
                  + json.dumps({"question":question[:1400], "evidence":sources}, ensure_ascii=False))
        ids = [self.tokenizer.token_to_id("<bos>")] + self.tokenizer.encode(
            "<start_of_turn>user\n" + prompt + "<end_of_turn>\n<start_of_turn>model\n",
            add_special_tokens=False).ids
        with torch.inference_mode():
            out = self.model.generate(input_ids=torch.tensor([ids]), attention_mask=torch.ones(1,len(ids),dtype=torch.long),
                                      max_new_tokens=160, max_time=720, do_sample=False, eos_token_id=[1,106], pad_token_id=0)
        raw = self.tokenizer.decode(out[0,len(ids):].tolist(),skip_special_tokens=True).strip()
        try:
            reply = json.loads(raw.removeprefix("```json").removesuffix("```").strip())
        except ValueError:
            reply = {}
        source = reply.get("source") if isinstance(reply, dict) else None
        if type(source) is int and 1 <= source <= len(sources):
            answer, quote = reply.get("answer"), reply.get("quote")
            hit = hits[source-1]
            if (isinstance(answer, str) and answer.strip() and isinstance(quote,str) and quote.strip()
                    and quote in hit["text"]):
                start = hit["start"] + hit["text"].index(quote)
                return {"answer":answer, "quote":quote, "source_url":hit["source_url"],
                        "start":start, "end":start+len(quote), "raw":raw}
        return {"answer":None, "reason":"Missing or invalid source quote.", "raw":raw}
