"""Command-line entry point for local diagnostics."""

import argparse
import json
import platform
import site
import sqlite3
import sys
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path

from pydantic import ValidationError

from enterprise_agent.config import load_settings
from enterprise_agent.llm import FakeLLM, ModelResponse, TextMessage
from enterprise_agent.rag.chunker import SPLITTER_VERSION, ChunkConfig, map_citations, split_document
from enterprise_agent.rag.fusion import STRATEGIES
from enterprise_agent.rag.loader import load_fixtures


def doctor(env_file: Path | None) -> int:
    print(f"Package: enterprise-agent {version('enterprise-agent')}")
    print(f"Python: {platform.python_version()} ({sys.executable})")
    os_version = platform.version() if sys.platform == "win32" else platform.release()
    print(f"Platform: {platform.system()} {os_version} ({platform.machine()})")
    isolated = sys.prefix != sys.base_prefix and site.ENABLE_USER_SITE is False
    print(f"Virtual environment: {'active' if isolated else 'check isolation'}")

    try:
        settings = load_settings(env_file)
    except ValidationError as exc:
        # Even a malformed extra field can carry secrets. Only report known field names.
        for error in exc.errors(include_input=False, include_context=False):
            field = error["loc"][0] if error["loc"] else None
            label = field if field in {"model", "base_url", "api_key"} else "configuration"
            print(f"Configuration error: {label} ({error['type']})", file=sys.stderr)
        return 1
    except (OSError, UnicodeError) as exc:
        print(f"Could not read the selected environment file ({type(exc).__name__}).", file=sys.stderr)
        return 1

    for name in ("api_key", "base_url", "model"):
        state = "present" if getattr(settings, name) is not None else "unset"
        print(f"LLM_{name.upper()}: {state}")

    client = FakeLLM([ModelResponse(model_id="fake-doctor", finish_reason="stop", text="ok")])
    reply = client.chat([TextMessage(role="user", content="Health check")])
    fake_ok = reply.text == "ok"
    print(f"FakeLLM offline check: {'passed' if fake_ok else 'failed'}")
    print("Provider capability: live_unverified")
    return 0 if isolated and fake_ok else 1


def inspect_fixtures(directory: Path, size: int, overlap: int) -> int:
    summaries = []
    samples = []
    try:
        config = ChunkConfig(size, overlap)
        for doc in load_fixtures(directory):
            chunks = split_document(doc, config)
            longest = next(chunks)  # The splitter raises ValueError on an empty body.
            count = 1
            for chunk in chunks:
                count += 1
                if chunk.token_count > longest.token_count:
                    longest = chunk
            samples.append(longest)
            summaries.append((doc.source_path, count))
    except (ValueError, OSError) as exc:
        print(f"Fixture inspection failed: {exc}", file=sys.stderr)
        return 1

    print(f"Synthetic fixtures: {len(summaries)} | Chunks: {sum(n for _, n in summaries)}")
    print(f"Splitter: {SPLITTER_VERSION} | Lexical token limit: {size} | Overlap: {overlap}")
    for source_path, count in summaries:
        print(f"{source_path}: {count} chunks")
    print("Sample citations (longest chunk per fixture):")
    for label, sample in map_citations(samples).items():
        print(f"{label} {' > '.join(sample.section_path)} | chars [{sample.char_start}, {sample.char_end})")
        print(f"  {sample.source_url}")
        suffix = "..." if len(sample.text) > 140 else ""
        print(f"  Excerpt: {sample.text[:140]!r}{suffix}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="enterprise-agent")
    commands = parser.add_subparsers(dest="command", required=True)
    from enterprise_agent import workflow_cli
    workflow_cli.register(commands)
    manual = commands.add_parser("manual-search", help="Retrieve adaptive local Git manual evidence.")
    manual.add_argument("--question", required=True)
    bilingual = commands.add_parser("bilingual-search", help="Search the M13 English and Chinese evidence.")
    bilingual.add_argument("--question", required=True)
    bilingual.add_argument("--translation", help="Search with this supplied translation of the question.")
    bilingual.add_argument("--top-k", type=int, default=3)
    from enterprise_agent.rag.bilingual import STRATEGIES as bilingual_strategies
    bilingual.add_argument("--strategy", choices=bilingual_strategies, default="bm25")
    bilingual.add_argument("--answer-language", choices=("English", "Chinese"),
                           help="Generate a local answer and validate its source quote using the prepared Gemma model.")
    check = commands.add_parser("doctor", help="Check the local package and offline provider.")
    check.add_argument("--env-file", type=Path, help="Read provider configuration from this file.")
    inspect = commands.add_parser("inspect-fixtures", help="Preview local synthetic documents and citations.")
    inspect.add_argument("--fixtures-dir", type=Path,
                         default=Path(__file__).resolve().parents[2] / "data" / "fixtures",
                         help="Directory containing the fixture manifest and Markdown/TXT files.")
    inspect.add_argument("--chunk-size", type=int, default=ChunkConfig.max_tokens)
    inspect.add_argument("--overlap", type=int, default=ChunkConfig.overlap)
    commands.add_parser("build-index", help="Build or verify the frozen local Chroma index.")
    commands.add_parser("build-sparse", help="Build or verify BM25 over the same frozen passages.")
    seed_command = commands.add_parser("seed-tickets", help="Create or verify the local synthetic ticket database.")
    seed_command.add_argument("--count", type=int, default=100)
    seed_command.add_argument("--seed", type=int, default=42)
    seed_command.add_argument("--db", type=Path, help="Use a separate SQLite file.")
    tool = commands.add_parser("tool", help="Run one allowlisted local tool. Pipe a JSON object or use --args.")
    tool.add_argument("name", nargs="?", help="Omit to list the four tool definitions.")
    tool.add_argument("--args", help="JSON argument object. Defaults to stdin or {}.")
    tool.add_argument("--db", type=Path, help="Use a separate initialized ticket database.")
    tool.add_argument("--thread-id", help="Application thread identifier for a draft.")
    tool.add_argument("--request-id", help="Stable application request identifier for a draft.")
    agent = commands.add_parser("agent", help="Run one bounded native service-desk turn.")
    agent.add_argument("--question", required=True)
    agent.add_argument("--live", required=True, action="store_true", help="Send up to four billable chat requests.")
    agent.add_argument("--env-file", type=Path)
    agent.add_argument("--db", type=Path)
    agent.add_argument("--thread-id")
    agent.add_argument("--run-id", help="Reuse with the same thread to retry draft preparation.")
    agent.add_argument("--allow-draft", action="store_true", help="Allow this turn to prepare one pending draft.")
    review = commands.add_parser("review-ticket", help="Inspect a draft or submit a human decision.")
    review.add_argument("--db", type=Path, help="Database containing the draft.")
    review.add_argument("--thread-id", required=True)
    review.add_argument("--action-id", required=True)
    review.add_argument("--decision", choices=("approve", "reject"), help="Omit to preview the stored draft.")
    review.add_argument("--draft-hash", help="Exact hash from the preview. Required with a decision.")
    retrieve = commands.add_parser("search", help="Retrieve ranked passages from the local corpus.")
    retrieve.add_argument("--question", required=True)
    retrieve.add_argument("--top-k", type=int, default=5)
    ask = commands.add_parser("ask", help="Inspect QA evidence or request one live cited answer.")
    ask.add_argument("--question", required=True)
    ask.add_argument("--live", action="store_true", help="Send this question and its evidence to DeepSeek.")
    ask.add_argument("--verify-web", action="store_true",
                     help="With --live, allow one extra model request to assess a fetched official excerpt.")
    ask.add_argument("--env-file", type=Path, help="Read live provider settings from this file.")
    for command in (retrieve, ask, tool, agent):
        command.add_argument("--strategy", choices=STRATEGIES, default="dense", help="Local retrieval method.")
    args = parser.parse_args(argv)
    if args.command == "bilingual-search":
        from enterprise_agent.rag.bilingual import BilingualSearch
        try:
            result = BilingualSearch(strategy=args.strategy).search(args.question, args.top_k, translation=args.translation)
            if args.answer_language and result["passages"]:
                from enterprise_agent.rag.local_vision import LocalVision
                result["reply"] = LocalVision().answer(args.question, result["passages"], args.answer_language)
            ascii_only = (sys.stdout.encoding or "").lower() not in {"utf-8", "utf8"}
            print(json.dumps(result, ensure_ascii=ascii_only, indent=2))
            return 0
        except (ValueError, OSError, KeyError, ImportError) as exc:
            print(f"Bilingual lookup failed: {exc}", file=sys.stderr)
            return 1
    if args.command == "manual-search":
        from enterprise_agent.rag.adaptive import AdaptiveManualSearch
        try:
            print(json.dumps(AdaptiveManualSearch().search(args.question), indent=2))
            return 0
        except (OSError, ValueError, KeyError) as exc:
            print(f"Manual lookup failed: {exc}", file=sys.stderr)
            return 1
    if args.command == "workflow":
        return workflow_cli.execute(args)
    if args.command == "review-ticket":
        from enterprise_agent.agent.contracts import ToolError
        from enterprise_agent.db.approval import decide_ticket, review_ticket
        from enterprise_agent.db.store import DEFAULT_DB

        path = args.db or DEFAULT_DB
        try:
            if args.decision:
                if not args.draft_hash:
                    raise ToolError("HASH_REQUIRED", "Copy the draft hash from the preview.")
                result = decide_ticket(path, args.thread_id, args.action_id, args.draft_hash, args.decision)
            else:
                result = review_ticket(path, args.thread_id, args.action_id)
        except ToolError as exc:
            print(json.dumps({"error_code": exc.code, "message": str(exc)}), file=sys.stderr)
            return 1
        except sqlite3.Error as exc:
            print(json.dumps({"error_code": "DB_ERROR", "message": str(exc)}), file=sys.stderr)
            return 1
        print(result.model_dump_json(indent=2))
        return int(bool(args.decision) and result.state == "expired")
    if args.command == "agent":
        from enterprise_agent.agent.loop import NativeAgent
        from enterprise_agent.agent.tools import ToolRegistry
        from enterprise_agent.db.store import DEFAULT_DB
        from enterprise_agent.provider import ProviderError, live_client
        from enterprise_agent.rag.answer import RAGService
        try:
            client = live_client(args.env_file)
        except ProviderError as exc:
            print(f"{exc.code}: {exc}", file=sys.stderr)
            return 1
        result = NativeAgent(client, ToolRegistry(args.db or DEFAULT_DB, RAGService(strategy=args.strategy))).run(
            args.question, thread_id=args.thread_id, run_id=args.run_id, allow_draft=args.allow_draft)
        print(result.model_dump_json(indent=2))
        return int(result.status in {"ERROR", "BUDGET_EXHAUSTED"})
    if args.command == "tool":
        from enterprise_agent.agent.contracts import Outcome
        from enterprise_agent.agent.tools import ToolRegistry, definitions
        from enterprise_agent.db.store import DEFAULT_DB
        from enterprise_agent.rag.answer import RAGService
        if args.name is None:
            print(json.dumps([d.model_dump() for d in definitions()], indent=2))
            return 0
        raw = args.args
        if raw is None:
            raw = "{}" if sys.stdin.isatty() else sys.stdin.read(16385)
        try:
            if len(raw) > 16384:
                raise ValueError("Oversized input.")
            values = json.loads(raw if raw.strip() else "{}")
        except (ValueError, RecursionError):
            result = Outcome(ok=False, error_code="INVALID_ARGUMENTS", message="Expected a JSON object of at most 16384 characters.")
        else:
            result = ToolRegistry(args.db or DEFAULT_DB, RAGService(strategy=args.strategy)).execute(args.name, values,
                thread_id=args.thread_id, request_id=args.request_id)
        print(result.model_dump_json(indent=2))
        return int(not result.ok)
    if args.command == "seed-tickets":
        from enterprise_agent.db.seed import seed_tickets
        from enterprise_agent.db.store import DEFAULT_DB
        try:
            print(json.dumps(seed_tickets(args.db or DEFAULT_DB, args.count, args.seed), indent=2))
            return 0
        except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
            print(f"Ticket seed failed: {exc}", file=sys.stderr)
            return 1
    if args.command == "ask":
        from enterprise_agent.provider import live_client
        from enterprise_agent.rag.interactive_qa import InteractiveQA
        from enterprise_agent.rag.online_docs import search_public_docs
        if args.verify_web and not args.live:
            parser.error("--verify-web requires --live")
        provider = (lambda: live_client(args.env_file)) if args.live else None
        result = InteractiveQA(strategy=args.strategy).answer(args.question, provider,
            web_lookup=search_public_docs if args.live else None, verify_web=args.verify_web)
        print(result.model_dump_json(indent=2))
        return int(result.status == "error")
    if args.command in {"build-index", "build-sparse", "search"}:
        from enterprise_agent.rag.answer import QAError, RAGService
        try:
            from enterprise_agent.rag.embeddings import BGEEncoder, MODEL_DIR
            from enterprise_agent.rag.index import ROOT, build_index
            if args.command == "build-index":
                manifest = build_index(ROOT, BGEEncoder(ROOT / MODEL_DIR))
                print(f"{manifest['document_count']} documents | {manifest['chunk_count']} chunks | "
                      f"{manifest['collection']}")
            elif args.command == "build-sparse":
                from enterprise_agent.rag.sparse import TOKENIZER_VERSION, build_sparse
                sparse = build_sparse(ROOT)
                print(f"{len(sparse.chunks)} chunks | {len(sparse.postings)} lexical terms | {TOKENIZER_VERSION}")
            else:
                hits = RAGService(strategy=args.strategy).retrieve_hits(args.question, args.top_k)
                print(json.dumps(hits, indent=2, ensure_ascii=True))
            return 0
        except (ImportError, OSError, ValueError, KeyError, QAError) as exc:
            print(f"Retrieval error: {exc}", file=sys.stderr)
            return 1
    if args.command == "inspect-fixtures":
        return inspect_fixtures(args.fixtures_dir, args.chunk_size, args.overlap)
    return doctor(args.env_file)


if __name__ == "__main__":
    raise SystemExit(main())
