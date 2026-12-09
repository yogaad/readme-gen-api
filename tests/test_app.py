"""Tests for readme-gen-api. Run: pip install pytest httpx && pytest.

/generate is tested with a mocked llm_chat and with no API key
(clean 503). /toc and /badges are fully offline.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.pop("LLM_API_KEY", None)

from fastapi.testclient import TestClient

import app as app_module
from app import app

client = TestClient(app)


def test_root_and_health():
    assert client.get("/").json()["service"] == "readme-gen-api"
    assert client.get("/health").json()["status"] == "ok"


def test_generate_without_key_is_503():
    r = client.post("/generate", json={"project": "x", "description": "y"})
    assert r.status_code == 503
    assert "LLM_API_KEY" in r.json()["error"]


def test_generate_with_mocked_llm(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    doc = "# cool-app\n\nA cool app that syncs files.\n\n## Features\n\n- Fast sync\n"
    monkeypatch.setattr(app_module, "llm_chat", lambda system, user: (doc, None))
    body = client.post("/generate", json={
        "project": "cool-app",
        "description": "A cool app that syncs files.",
        "features": ["Fast sync"],
        "tech_stack": ["Python"],
    }).json()
    assert body["markdown"].startswith("# cool-app")
    assert "Fast sync" in body["markdown"]


def test_generate_strips_code_fence(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setattr(
        app_module, "llm_chat",
        lambda system, user: ("```markdown\n# fenced\n```", None),
    )
    body = client.post("/generate", json={"project": "f", "description": "d"}).json()
    assert body["markdown"] == "# fenced"


# ---------------------------------------------------------------- new: /toc
DOC = """# My Project

Intro.

## Features

- a

## Usage

```bash
# not a heading
echo hi
```

### Advanced Usage

## Features
"""


def test_toc_entries_and_anchors():
    body = client.post("/toc", json={"markdown": DOC}).json()
    texts = [(e["level"], e["text"], e["anchor"]) for e in body["entries"]]
    assert texts == [
        (1, "My Project", "my-project"),
        (2, "Features", "features"),
        (2, "Usage", "usage"),
        (3, "Advanced Usage", "advanced-usage"),
        (2, "Features", "features-1"),  # duplicate heading gets a suffix
    ]
    assert "- [My Project](#my-project)" in body["toc"]
    assert "  - [Features](#features)" in body["toc"]
    assert "    - [Advanced Usage](#advanced-usage)" in body["toc"]
    assert "not a heading" not in body["toc"]  # fenced code is skipped


def test_toc_max_depth():
    body = client.post("/toc", json={"markdown": DOC, "max_depth": 2}).json()
    assert all(e["level"] <= 2 for e in body["entries"])
    assert len(body["entries"]) == 4


def test_toc_no_headings():
    body = client.post("/toc", json={"markdown": "just a paragraph"}).json()
    assert body == {"toc": "", "entries": []}


# ---------------------------------------------------------------- new: /badges
def test_badges_basic():
    body = client.post("/badges", json={"badges": [
        {"label": "build", "message": "passing", "color": "brightgreen"},
        {"label": "python", "message": "3.12", "color": "blue"},
    ]}).json()
    lines = body["markdown"].splitlines()
    assert lines[0] == "![build: passing](https://img.shields.io/badge/build-passing-brightgreen)"
    assert lines[1] == "![python: 3.12](https://img.shields.io/badge/python-3.12-blue)"


def test_badges_escaping_and_params():
    body = client.post("/badges", json={"badges": [
        {"label": "code style", "message": "black-ish", "color": "000000",
         "style": "flat-square", "logo": "python"},
    ]}).json()
    assert body["markdown"] == (
        "![code style: black-ish]"
        "(https://img.shields.io/badge/code_style-black--ish-000000?style=flat-square&logo=python)"
    )


def test_badges_empty_list_rejected():
    r = client.post("/badges", json={"badges": []})
    assert r.status_code == 422
