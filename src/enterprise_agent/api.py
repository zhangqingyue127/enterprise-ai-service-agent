"""Local single-user HTTP interface for read-only Git manual search."""

from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, Request
from pydantic import Field, StringConstraints
from typing import Annotated

from enterprise_agent.llm import Contract
from enterprise_agent.rag.efficient import ManualService


@asynccontextmanager
async def lifespan(app):
    mode = os.environ.get("MANUAL_MODEL_MODE", "lexical")
    if mode not in {"lexical", "adaptive", "quality"}:
        raise ValueError("MANUAL_MODEL_MODE must be lexical, adaptive or quality")
    encoder = ranker = None
    if mode != "lexical":
        from enterprise_agent.rag.embeddings import BGEEncoder, MODEL_DIR
        from enterprise_agent.rag.manual_retrieval import PairRanker, ROOT
        encoder = BGEEncoder(ROOT / MODEL_DIR)
        ranker = PairRanker(ROOT / "data/models/m8-tinybert")
    app.state.manuals = ManualService(encoder, ranker, always_rank=mode == "quality")
    yield


app = FastAPI(title="Git manual evidence", lifespan=lifespan)


class Lookup(Contract):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    compact: bool = Field(default=False)


@app.get("/health")
def health(request: Request):
    return {"status": "ready", "manuals": len(request.app.state.manuals.docs)}


@app.post("/manuals/search")
def search(body: Lookup, request: Request):
    return request.app.state.manuals.search(body.question, compact=body.compact)
