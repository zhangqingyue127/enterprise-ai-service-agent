"""Local manual lookup and versioned service desk API."""

from contextlib import asynccontextmanager
import os

from fastapi import Depends, FastAPI, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import Field, StringConstraints
from typing import Annotated

from enterprise_agent.service_api import configure, service_lifespan
from enterprise_agent.service_auth import authenticate, bearer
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
    async with service_lifespan(app):
        yield


app = FastAPI(title="Enterprise Service Agent", version="1.0", lifespan=lifespan)
configure(app)


class Lookup(Contract):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    compact: bool = Field(default=False)


@app.get("/health")
def health(request: Request):
    return {"status": "ready", "manuals": len(request.app.state.manuals.docs)}


@app.post("/manuals/search")
def search(body: Lookup, request: Request,
           credential: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    service = request.app.state.manuals
    if request.app.state.identities:
        actor = authenticate(request, credential)
        service = request.app.state.private_manuals[actor.subject]
    return service.search(body.question, compact=body.compact)
