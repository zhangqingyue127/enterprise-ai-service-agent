"""Two diagnostic QA pairs from M5. Default to local evidence inspection."""

import argparse
import json
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from random import SystemRandom

from enterprise_agent.provider import ProviderError, live_client
from enterprise_agent.rag.answer import RAGService, SYSTEM_PROMPT
from enterprise_agent.rag.context import prompt_context
from enterprise_agent.rag.index import ROOT
from scripts.evaluate_holdout import TEST, json_file, verify_freeze


ORIGINAL = Path("runs/m5_holdout/20261201T151530881454Z/raw_results.jsonl")
CASE_IDS = ("R06", "R09")


class SingleRequest:
    def __init__(self, client, question, context):
        self.client = client
        self.expected = "Question:\n" + question + "\n\nSource passages (JSON):\n" + prompt_context(context)
        self.attempts = 0
        self.response = None

    def chat(self, messages, tools=None, *, timeout=30):
        if (self.attempts or tools or len(messages) != 2 or messages[0].role != "system"
                or messages[0].content != SYSTEM_PROMPT or messages[1].role != "user"
                or messages[1].content != self.expected):
            raise ProviderError("PILOT_GUARD", "Request differs from the verified prompt or exceeds the cap.")
        self.attempts += 1
        self.response = self.client.chat(messages, timeout=min(30,timeout))
        return self.response


def review(live: bool, env_file: Path | None, reference: Path = ORIGINAL):
    freeze = verify_freeze(ROOT)
    questions = {c["case_id"]:c["query"] for c in map(json.loads,(ROOT/TEST).read_bytes().splitlines())}
    saved = {(r["case_id"],r["strategy"]):r for r in map(json.loads,(ROOT/reference).read_bytes().splitlines())}
    services = {s:RAGService(ROOT,strategy=s) for s in freeze["retrieval"]["strategies"]}
    contexts = {}
    # Check both arms for both questions before a provider can be constructed.
    for cid in CASE_IDS:
        for strategy,service in services.items():
            passages = service.retrieve_context(questions[cid])
            if [p.model_dump() for p in passages] != saved[cid,strategy]["context"]:
                raise ValueError("Context differs from the first frozen run.")
            contexts[cid,strategy] = passages
    client = live_client(env_file) if live else None
    out = ROOT / "runs/m5_answer_pilot" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out.mkdir(parents=True)
    json_file(out/"config.json", dict(mode="live" if live else "offline_preview", ids=CASE_IDS,
              max_requests=4 if live else 0, retries=0, web_lookup=False, system_sha256=sha256(SYSTEM_PROMPT.encode()).hexdigest(),
              reference_run=str(reference), requested_model=getattr(client,"model",None)))
    pairs = []
    attempts = 0
    failed = False
    with (out/"results.jsonl").open("x",encoding="utf-8") as stream:
        for cid in CASE_IDS:
            labels = ["A","B"]
            SystemRandom().shuffle(labels)
            for label,(strategy,service) in zip(labels,services.items(),strict=True):
                passage = contexts[cid,strategy]
                guarded = SingleRequest(client, questions[cid], passage)
                result = service.answer(questions[cid], (lambda: guarded) if live else None)
                if [p.model_dump() for p in result.evidence] != [p.model_dump() for p in passage] and not result.error_code:
                    raise ValueError("Displayed evidence changed.")
                attempts += guarded.attempts
                row = {"case_id":cid,"strategy":strategy,"blind_label":label,"attempts":guarded.attempts,
                       "result":result.model_dump(), "provider_response":guarded.response.model_dump() if guarded.response else None}
                stream.write(json.dumps(row,ensure_ascii=False)+"\n")
                stream.flush()
                pairs.append((cid,label,result))
                failed |= bool(result.error_code)
                if result.error_code and result.error_code.startswith(("PROVIDER_", "PILOT_")):
                    break
            if pairs[-1][2].error_code and pairs[-1][2].error_code.startswith(("PROVIDER_", "PILOT_")):
                break
    if live:
        lines = ["# Answer review", "", "Rate each requested fact against the evidence and check whether any missing fact "
                 "was guessed. The two questions were selected after retrieval results were known.", ""]
        for cid,label,result in sorted(pairs,key=lambda x:(x[0],x[1])):
            lines.extend([f"## {cid} / {label}", "", questions[cid], "", result.answer_text, "",
                          f"Application status: {result.status}.", ""])
            lines.extend(f"- [{c.source_id}] {c.quote}" for c in result.citations)
            lines.append("")
        (out/"blind_review.md").write_text("\n".join(lines),encoding="utf-8")
    print(f"{len(pairs)} recorded arms, {attempts} provider requests. {out}",flush=True)
    return int(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true",help="Authorize up to four billable requests.")
    parser.add_argument("--env-file",type=Path)
    parser.add_argument("--reference",type=Path,default=ORIGINAL,help="Raw results from a verified M5 retrieval run.")
    args = parser.parse_args()
    raise SystemExit(review(args.live,args.env_file,args.reference))
