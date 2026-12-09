"""readme-gen-api — generate a structured README.md for a project with an LLM.

POST /generate takes project metadata (name, description, features, tech
stack, install/usage notes) and returns a ready-to-use Markdown README.
POST /toc (table of contents from Markdown) and POST /badges (shields.io
badge Markdown) are deterministic and work without an LLM key.

The LLM call goes to any OpenAI-compatible chat API (OpenRouter by
default). Configuration via environment:

    LLM_BASE_URL  default https://openrouter.ai/api/v1
    LLM_API_KEY   required, otherwise /generate answers 503
    LLM_MODEL     default openrouter/free
"""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import List, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

SERVICE = "readme-gen-api"
DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openrouter/free"

app = FastAPI(title=SERVICE, version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------- errors
def error_response(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": message})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = ".".join(str(p) for p in first.get("loc", []) if p != "body")
    msg = first.get("msg", "Invalid input")
    return error_response(422, f"{loc}: {msg}" if loc else msg)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return error_response(exc.status_code, str(exc.detail))


# ---------------------------------------------------------------- models
class GenerateRequest(BaseModel):
    project: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    features: List[str] = Field(default_factory=list)
    tech_stack: List[str] = Field(default_factory=list)
    install: Optional[str] = None
    usage: Optional[str] = None


class GenerateResponse(BaseModel):
    markdown: str


class TocRequest(BaseModel):
    markdown: str = Field(..., min_length=1)
    max_depth: int = Field(default=3, ge=1, le=6)


class TocEntry(BaseModel):
    level: int
    text: str
    anchor: str


class TocResponse(BaseModel):
    toc: str
    entries: List[TocEntry]


class BadgeItem(BaseModel):
    label: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    color: str = Field(..., min_length=1)
    style: Optional[str] = None
    logo: Optional[str] = None


class BadgesRequest(BaseModel):
    badges: List[BadgeItem] = Field(..., min_length=1, max_length=50)


class BadgesResponse(BaseModel):
    markdown: str


# ---------------------------------------------------------------- LLM
def llm_api_key_missing() -> Optional[JSONResponse]:
    if os.getenv("LLM_API_KEY", "").strip():
        return None
    return error_response(
        503,
        "LLM_API_KEY is not set. Set the LLM_API_KEY environment variable "
        "(and optionally LLM_BASE_URL / LLM_MODEL) and restart the service. "
        "Example: LLM_API_KEY=sk-... uvicorn app:app --port 8000",
    )


def llm_chat(system: str, user: str):
    """Call an OpenAI-compatible /chat/completions endpoint via urllib.

    Returns (content, None) on success or (None, JSONResponse) on failure.
    """
    base_url = os.getenv("LLM_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    model = os.getenv("LLM_MODEL", DEFAULT_MODEL)
    api_key = os.getenv("LLM_API_KEY", "")
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.3,
    }
    req = urllib.request.Request(
        base_url + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:200] if exc.fp else ""
        return None, error_response(502, f"LLM upstream returned HTTP {exc.code}: {body}")
    except Exception as exc:  # network errors, timeouts, bad JSON, ...
        return None, error_response(502, f"LLM upstream unreachable: {exc}")
    try:
        return data["choices"][0]["message"]["content"], None
    except (KeyError, IndexError, TypeError):
        return None, error_response(502, "LLM upstream returned an unexpected response shape")


def strip_code_fence(text: str) -> str:
    """Remove a wrapping ```markdown fence if the model added one."""
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()
    return stripped


# ---------------------------------------------------------------- toc / badges (offline)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def github_anchor(text: str, seen: dict) -> str:
    """GitHub-style heading anchor: lowercase, drop punctuation, spaces
    become hyphens, duplicates get -1, -2, ... suffixes."""
    anchor = re.sub(r"[^\w\- ]", "", text.strip().lower(), flags=re.UNICODE)
    anchor = anchor.replace(" ", "-")
    base = anchor
    if base in seen:
        seen[base] += 1
        anchor = f"{base}-{seen[base]}"
    else:
        seen[base] = 0
    return anchor


def build_toc(markdown: str, max_depth: int):
    entries: List[TocEntry] = []
    seen: dict = {}
    in_fence = False
    for line in markdown.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = HEADING_RE.match(line)
        if not m:
            continue
        level = len(m.group(1))
        text = m.group(2).strip()
        anchor = github_anchor(text, seen)  # anchors exist for every heading
        if level > max_depth or not text:
            continue
        entries.append(TocEntry(level=level, text=text, anchor=anchor))
    if not entries:
        return "", entries
    min_level = min(e.level for e in entries)
    lines = [
        f"{'  ' * (e.level - min_level)}- [{e.text}](#{e.anchor})"
        for e in entries
    ]
    return "\n".join(lines), entries


def shields_escape(text: str) -> str:
    """Escape a shields.io static-badge path segment."""
    escaped = text.replace("-", "--").replace("_", "__").replace(" ", "_")
    return urllib.parse.quote(escaped, safe="")


def badge_markdown(item: BadgeItem) -> str:
    url = (
        "https://img.shields.io/badge/"
        f"{shields_escape(item.label)}-{shields_escape(item.message)}-{shields_escape(item.color)}"
    )
    params = {}
    if item.style:
        params["style"] = item.style
    if item.logo:
        params["logo"] = item.logo
    if params:
        url += "?" + urllib.parse.urlencode(params)
    return f"![{item.label}: {item.message}]({url})"


# ---------------------------------------------------------------- routes
@app.get("/")
def root():
    return {
        "service": SERVICE,
        "description": "Generate a structured README.md from project metadata with an LLM.",
        "endpoints": {
            "GET /": "Service info",
            "GET /health": "Health check",
            "POST /generate": "Generate a README {project, description, features[], tech_stack[], install?, usage?}",
            "POST /toc": "Table of contents from Markdown {markdown, max_depth?} — no LLM key needed",
            "POST /badges": "shields.io badge Markdown from [{label, message, color, style?, logo?}] — no LLM key needed",
        },
    }


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE}


@app.post("/toc")
def toc(payload: TocRequest):
    """Deterministic table of contents. No LLM key needed."""
    toc_text, entries = build_toc(payload.markdown, payload.max_depth)
    return TocResponse(toc=toc_text, entries=entries)


@app.post("/badges")
def badges(payload: BadgesRequest):
    """Deterministic shields.io badge Markdown. No LLM key needed."""
    markdown = "\n".join(badge_markdown(item) for item in payload.badges)
    return BadgesResponse(markdown=markdown)


@app.post("/generate")
def generate(payload: GenerateRequest):
    missing = llm_api_key_missing()
    if missing is not None:
        return missing

    system = (
        "You are a technical writer. Write a clean, structured README.md in "
        "Markdown for the given project. Structure: a level-1 title with the "
        "project name, one simple badge line, a short intro paragraph from "
        "the description, a 'Features' section with a bullet list, a 'Tech "
        "Stack' section, an 'Installation' section, a 'Usage' section, and a "
        "'License' section (MIT). Use ONLY the facts provided — do not invent "
        "features, commands, or URLs. Respond with ONLY the Markdown document, "
        "no code fence around it, no commentary."
    )
    parts = [f"Project name: {payload.project}", f"Description: {payload.description}"]
    if payload.features:
        parts.append("Features:\n" + "\n".join(f"- {f}" for f in payload.features))
    if payload.tech_stack:
        parts.append("Tech stack: " + ", ".join(payload.tech_stack))
    if payload.install:
        parts.append(f"Install notes:\n{payload.install}")
    if payload.usage:
        parts.append(f"Usage notes:\n{payload.usage}")
    content, failure = llm_chat(system, "\n\n".join(parts))
    if failure is not None:
        return failure

    markdown = strip_code_fence(content or "")
    if not markdown:
        return error_response(502, "LLM returned an empty document")
    return GenerateResponse(markdown=markdown)
