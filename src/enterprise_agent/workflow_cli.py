"""CLI for starting, inspecting and resuming a durable workflow."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from pydantic import ValidationError

from enterprise_agent.agent.contracts import CreateTicketDraft, ToolError
from enterprise_agent.db.store import DEFAULT_DB
from enterprise_agent.provider import ProviderError, live_client


def register(commands) -> None:
    group = commands.add_parser("workflow", help="Run or recover a local LangGraph workflow.")
    actions = group.add_subparsers(dest="operation", required=True)
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--db", type=Path, default=DEFAULT_DB)
    shared.add_argument("--checkpoints", type=Path, help="Separate SQLite checkpoint file.")
    shared.add_argument("--thread-id", required=True, help="Stable identifier for one workflow.")
    ask = actions.add_parser("ask", parents=[shared], help="Look up an exact ticket offline or ask a live question.")
    ask.add_argument("--question", required=True)
    ask.add_argument("--allow-draft", action="store_true")
    draft = actions.add_parser("draft", parents=[shared], help="Prepare an offline draft from JSON.")
    draft.add_argument("--args", help="JSON object, or pipe one on stdin.")
    actions.add_parser("inspect", parents=[shared], help="Display saved state.")
    recover = actions.add_parser("recover", parents=[shared], help="Continue interrupted work up to the next review.")
    for command in (ask, recover):
        command.add_argument("--live", action="store_true",
                             help="Permit remaining billable provider calls for this workflow.")
        command.add_argument("--env-file", type=Path)
    decide = actions.add_parser("decide", parents=[shared], help="Submit a human decision for the displayed draft.")
    decide.add_argument("--action-id", required=True)
    decide.add_argument("--draft-hash", required=True)
    decide.add_argument("--decision", required=True, choices=("approve", "reject"))


def execute(args) -> int:
    try:
        from enterprise_agent.agent.workflow import HumanEvent, open_workflow
        client = live_client(args.env_file) if getattr(args, "live", False) else None
        with open_workflow(args.db, args.checkpoints, client) as graph:
            thread = args.thread_id
            if args.operation == "draft":
                raw = args.args if args.args is not None else sys.stdin.read(16385)
                if len(raw) > 16384:
                    raise ToolError("INVALID_INPUT", "Draft JSON exceeds 16384 characters.")
                result = graph.start(thread, draft=CreateTicketDraft.model_validate_json(raw))
            elif args.operation == "ask":
                result = graph.start(thread, question=args.question, allow_draft=args.allow_draft)
            elif args.operation == "decide":
                result = graph.resume(HumanEvent(thread_id=thread, action_id=args.action_id,
                                                 draft_hash=args.draft_hash, decision=args.decision))
            elif args.operation == "recover":
                result = graph.recover(thread)
            else:
                result = graph.inspect(thread)
        print(json.dumps(result, indent=2))
        return int(result["run"]["status"] in {"ERROR", "BUDGET_EXHAUSTED", "EXPIRED"})
    except ImportError as exc:
        print(f"Install the project's graph extra ({exc.name} is unavailable).", file=sys.stderr)
    except (ToolError, ProviderError) as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
    except (OSError, sqlite3.Error, ValidationError) as exc:
        print(f"Workflow error: {exc}", file=sys.stderr)
    return 1
