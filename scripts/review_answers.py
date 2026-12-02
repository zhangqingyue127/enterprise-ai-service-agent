"""Replay the approved dev questions. Score against labels only after each QA call."""

import argparse
import json
from collections.abc import Sequence
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import monotonic

from enterprise_agent.llm import ChatMessage, ModelResponse, TextMessage, ToolDefinition
from enterprise_agent.provider import live_client
from enterprise_agent.rag.answer import RAGService
from enterprise_agent.rag.github_docs import PROCESSED
from enterprise_agent.rag.index import ROOT


class ReviewCall:
    """Retain the provider's visible draft even when the application rejects it."""

    def __init__(self, env_file: Path | None):
        self.env_file = env_file
        self.attempts = 0
        self.reply: ModelResponse | None = None
        self.elapsed_seconds: float | None = None
        self.system_prompt: str | None = None

    def chat(self, messages: Sequence[ChatMessage], tools: Sequence[ToolDefinition] | None = None,
             *, timeout: float = 30) -> ModelResponse:
        if self.attempts:
            raise RuntimeError("The QA replay allows one request per question.")
        client = live_client(self.env_file)
        self.system_prompt, = [m.content for m in messages if isinstance(m, TextMessage) and m.role == "system"]
        self.attempts += 1
        start = monotonic()
        try:
            self.reply = client.chat(messages, tools, timeout=timeout)
            return self.reply
        finally:
            self.elapsed_seconds = round(monotonic() - start, 3)


def run(live: bool, env_file: Path | None, case_ids: Sequence[str] = ()) -> int:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    directory = ROOT / "runs" / "m1_4_qa" / (stamp + ("-live" if live else "-local"))
    service = RAGService()
    path = ROOT / "evaluation/dev_smoke.jsonl"
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if case_ids:
        unknown = set(case_ids).difference(case["case_id"] for case in cases)
        if unknown:
            raise ValueError(f"Unknown development case IDs: {', '.join(sorted(unknown))}")
        cases = [case for case in cases if case["case_id"] in case_ids]
    directory.mkdir(parents=True)
    documents = [json.loads(line) for line in (ROOT / PROCESSED).read_text(encoding="utf-8").splitlines()]
    hashes = {(doc["doc_id"], doc["revision"]): doc["content_sha256"] for doc in documents}
    statuses: dict[str, int] = {}
    prompt_hashes: dict[str, str] = {}
    found = total = calls_with_response = attempts = 0
    with (directory / "results.jsonl").open("x", encoding="utf-8") as output:
        for case in cases:
            call = ReviewCall(env_file)
            provider = (lambda: call) if live else None
            result = service.answer(case["query"], provider)
            support = []
            for label in case["evidence"]:
                source = next((p.source_id for p in result.evidence if p.doc_id == label["doc_id"]
                               and hashes[(p.doc_id, p.revision)] == label["content_sha256"]
                               and p.start <= label["char_start"] and p.end >= label["char_end"]
                               and p.text[label["char_start"]-p.start:label["char_end"]-p.start] == label["quote"]), None)
                support.append(source)
            total += len(support)
            found += sum(s is not None for s in support)
            calls_with_response += result.model_id is not None
            attempts += call.attempts
            statuses[result.status] = statuses.get(result.status, 0) + 1
            if call.system_prompt is not None:
                prompt_hashes[case["case_id"]] = sha256(call.system_prompt.encode()).hexdigest()
            row = {"case_id": case["case_id"], "question": case["query"], "answerable": case["is_answerable"],
                   "gold_span_context_ids": support, "result": result.model_dump(),
                   "model_reply": call.reply.model_dump() if call.reply else None,
                   "system_prompt": call.system_prompt, "system_prompt_sha256": prompt_hashes.get(case["case_id"]),
                   "provider_elapsed_seconds": call.elapsed_seconds, "attempts": call.attempts}
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
            output.flush()
            print(case["case_id"], result.error_code or result.status, support, flush=True)
            if live and result.error_code in {"PROVIDER_CONFIGURATION", "PROVIDER_UNCONFIGURED", "PROVIDER_HTTP_ERROR"}:
                break
    summary = {"mode": "live" if live else "local_evidence", "case_sha256": sha256(path.read_bytes()).hexdigest(),
               "planned_cases": len(cases), "case_ids": [c["case_id"] for c in cases],
               "processed_cases": sum(statuses.values()), "statuses": statuses,
               "provider_responses_received": calls_with_response, "provider_attempts": attempts,
               "system_prompt_sha256_by_case": prompt_hashes, "gold_spans_present": found,
               "gold_spans_evaluated": total, "semantic_support_review": None}
    (directory / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(directory.relative_to(ROOT), json.dumps(summary), flush=True)
    return int("error" in statuses)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Send up to nine billable requests to DeepSeek.")
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--case", action="append", default=[], help="Only run this case ID. Repeat to select more.")
    args = parser.parse_args()
    try:
        raise SystemExit(run(args.live, args.env_file, args.case))
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
