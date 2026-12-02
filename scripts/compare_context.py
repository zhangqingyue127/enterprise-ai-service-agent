"""Compare strict source selection with deterministic abstention on the M1.4 cases."""

import argparse
import json
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from random import SystemRandom
from time import monotonic

from enterprise_agent.llm import TextMessage
from enterprise_agent.provider import ProviderError, live_client
from enterprise_agent.rag.answer import Draft, QAError, RAGService, SYSTEM_PROMPT, pending_text, resolve
from enterprise_agent.rag.context import prompt_context
from enterprise_agent.rag.index import INDEX_DIR, ROOT
from enterprise_agent.rag.online_docs import requires_private_fact


def run(env_file: Path) -> int:
    cases_file = ROOT / "evaluation/m1_4_context_comparison.jsonl"
    frozen = cases_file.read_bytes()
    cases = [json.loads(line) for line in frozen.splitlines()]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = ROOT / "runs/m1_4_evidence_only_comparison" / stamp
    output.mkdir(parents=True)
    manifest = {"protocol": "strict_evidence_only", "empty_arm": "deterministic abstention",
                "model_prompt": SYSTEM_PROMPT, "system_prompt_sha256": sha256(SYSTEM_PROMPT.encode()).hexdigest(),
                "case_file_sha256": sha256(frozen).hexdigest(), "temperature": 0, "thinking": "disabled",
                "max_output_tokens": 1000, "retries": 0, "index_manifest_sha256":
                sha256((ROOT / INDEX_DIR / "manifest.json").read_bytes()).hexdigest()}
    (output / "settings.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    service, client = RAGService(), live_client(env_file)
    failed = False
    with (output / "results.jsonl").open("x", encoding="utf-8") as raw, (
            output / "blind.jsonl").open("x", encoding="utf-8") as blind:
        for i, case in enumerate(cases):
            question = case["question"]
            passages = service.retrieve_context(question)
            arms = ["retrieved", "empty"] if i % 2 == 0 else ["empty", "retrieved"]
            labels = ["A", "B"]
            SystemRandom().shuffle(labels)
            pair = {}
            for arm, label in zip(arms, labels, strict=True):
                context = passages if arm == "retrieved" else []
                messages = [TextMessage(role="system", content=SYSTEM_PROMPT), TextMessage(
                    role="user", content="Question:\n" + question + "\n\nExcerpts (JSON):\n" + prompt_context(context))]
                start = monotonic()
                response = None
                answer, error = None, None
                try:
                    elapsed = round(monotonic() - start, 3)
                    if context and not requires_private_fact(question):
                        response = client.chat(messages)
                        elapsed = round(monotonic() - start, 3)
                        if response.finish_reason != "stop" or response.tool_calls or not response.text:
                            raise ValueError("Incomplete response")
                        draft = Draft.model_validate_json(response.text)
                        answer, _ = resolve(draft, context, question=question)
                    else:
                        answer = pending_text(question)
                        elapsed = 0.0
                except QAError as exc:
                    answer, error = pending_text(question), exc.code
                except ProviderError as exc:
                    elapsed, error = round(monotonic() - start, 3), exc.code
                except ValueError:
                    error = "INVALID_RESPONSE"
                row = {"case_id": case["case_id"], "question": question, "arm": arm, "blind_label": label,
                       "evidence": [p.model_dump() for p in context], "answer": answer, "error": error,
                       "model_reply": response.model_dump() if response else None, "provider_seconds": elapsed}
                raw.write(json.dumps(row, ensure_ascii=False) + "\n")
                raw.flush()
                pair[label] = {"answer": answer, "error": error}
                failed |= error is not None
                if error in {"PROVIDER_HTTP_ERROR", "PROVIDER_CONFIGURATION", "PROVIDER_UNCONFIGURED"}:
                    print(output.relative_to(ROOT), error, flush=True)
                    return 1
            blind.write(json.dumps({"case_id": case["case_id"], **dict(sorted(pair.items()))}, ensure_ascii=False) + "\n")
            blind.flush()
            print(case["case_id"], "pair recorded", flush=True)
    print(output.relative_to(ROOT), flush=True)
    return int(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True, help="Send up to four billable requests, only for nonempty contexts.")
    parser.add_argument("--env-file", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().env_file))
