"""Read public GitHub Docs evidence for an unresolved support question."""

import json
import re
from datetime import datetime, timezone
from http.client import HTTPException
from typing import Literal
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from enterprise_agent.llm import Contract
from enterprise_agent.rag.github_docs import ORIGIN


# Construct public search terms locally. Never forward free text, names, URLs or credentials.
PUBLIC_TERMS = frozenset("""
ssh rsa dsa ed25519 sha-2 sha-1 signature algorithm passphrase fingerprint
key certificate saml sso authentication agent signing token oauth passkey
git remote clone push pull fetch fork branch merge conflict rebase commit tag
repository repositories permission access protected protection ruleset approval
actions workflow runner artifact retention cache codespaces copilot billing limits
pages releases packages lfs deploy webhook markdown issue collaborator enterprise
host port verbose destination
""".split())
PRIVATE = re.compile(r"\b(?:private|internal|our (?:company|organi[sz]ation|team|repo\w*)|"
                     r"on[ -]call|on duty|my (?:password|token|secret))\b", re.I)
DATE_QUESTION = re.compile(r"\b(?:what|which)\b[^?\n]{0,45}\bdate\b", re.I)
MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
         r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
DATE = re.compile(rf"\b(?:{MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?|"
                  rf"\d{{1,2}}(?:st|nd|rd|th)?\s+{MONTH}(?:\s+\d{{4}})?|"
                  r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4})\b", re.I)


def requires_private_fact(question: str) -> bool:
    if not PRIVATE.search(question):
        return False
    # Public how-to instructions can still apply to a private repository.
    public_procedure = re.search(r"\bhow (?:to|(?:do|can|should) (?:i|we))\s+"
                                 r"(?:clone|create|configure|enable|disable|connect|add|remove)\b", question, re.I)
    return not public_procedure or bool(re.search(r"\b(?:internal policy|on duty|on[ -]call)\b", question, re.I))


class OnlineEvidence(Contract):
    status: Literal["found", "no_match", "unavailable", "private", "no_public_terms"]
    message: str
    query: str = ""
    url: str = ""
    quote: str = ""
    checked_at: str = ""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _read(endpoint: str, params: dict[str, str], limit: int) -> str:
    request = Request(ORIGIN + endpoint + "?" + urlencode(params),
                      headers={"User-Agent": "enterprise-agent-portfolio/1"})
    with build_opener(_NoRedirect()).open(request, timeout=8) as response:
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Response exceeded the lookup budget.")
        return data.decode("utf-8")


def _terms(text: str) -> list[str]:
    words = re.findall(r"sha-[12]\b|[a-z0-9]+", text.lower())
    terms = []
    for word in words:
        term = word if word in PUBLIC_TERMS else word.removesuffix("s")
        if term in PUBLIC_TERMS and term not in terms:
            terms.append(term)
    return terms


def search_public_docs(question: str) -> OnlineEvidence:
    if requires_private_fact(question):
        return OnlineEvidence(status="private", message="Public documentation cannot establish private settings or policy. Check the responsible internal source.")
    terms = _terms(question)[:8]
    if not terms:
        return OnlineEvidence(status="no_public_terms", message="No public GitHub Docs search terms could be identified for this question.")
    query = " ".join(terms)
    details = {"query": query, "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    try:
        payload = json.loads(_read("/api/search/v1", {"query": query, "language": "en", "size": "2",
                                                      "client_name": "enterprise-agent-portfolio"}, 96_000))
        hits = payload["hits"]
        if not isinstance(hits, list):
            raise ValueError("Malformed search response.")
        # Fetch a complete article paragraph. A search preview can cut a condition off mid-sentence.
        candidates = []
        article_failed = False
        needs_date = DATE_QUESTION.search(question)
        for hit in hits[:2]:
            path = hit.get("url", "")
            if not re.fullmatch(r"/en/(?:[a-zA-Z0-9@_-]+/)*[a-zA-Z0-9_-]+", path):
                continue
            try:
                body = _read("/api/article/body", {"pathname": path}, 256_000)
                if not body.lstrip().startswith("# "):
                    raise ValueError("Expected a Markdown article.")
            except (OSError, HTTPException, ValueError):
                article_failed = True
                continue
            for paragraph in re.split(r"\n[ \t]*>?[ \t]*\r?\n", body):
                quote = paragraph.strip()
                if not 35 <= len(quote) <= 1000 or quote.startswith(("#", "```", "<")) or "```" in quote:
                    continue
                if needs_date and not DATE.search(quote):
                    continue
                coverage = len(set(terms).intersection(_terms(quote)))
                if coverage >= min(2, len(terms)):
                    candidates.append((coverage, quote, path))
        if candidates:
            _, quote, path = max(candidates, key=lambda candidate: candidate[0])
            return OnlineEvidence(status="found", message="Related passage from the current GitHub Docs article.",
                                  url=ORIGIN + path, quote=quote, **details)
        if article_failed:
            raise ValueError("An article could not be verified.")
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return OnlineEvidence(status="unavailable", message="GitHub Docs could not be searched or its article could not be verified.", **details)
    return OnlineEvidence(status="no_match", message="No matching passage was verified in the online lookup.", **details)
