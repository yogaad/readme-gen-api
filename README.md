# readme-gen-api

Describe a project — name, description, features, tech stack, install and
usage notes — and get back a structured, ready-to-commit `README.md`,
written by any OpenAI-compatible LLM API (OpenRouter by default).
Two deterministic helpers need no LLM key: `POST /toc` builds a table of
contents from Markdown, and `POST /badges` renders shields.io badge
Markdown.

Built with FastAPI. The only runtime dependencies are `fastapi` and
`uvicorn`; the LLM call itself uses Python's standard-library `urllib`.

## Run locally

```bash
pip install -r requirements.txt

export LLM_API_KEY=sk-...
export LLM_BASE_URL=https://openrouter.ai/api/v1   # optional, this is the default
export LLM_MODEL=openrouter/free                    # optional, this is the default

uvicorn app:app --port 8000
```

Without `LLM_API_KEY` the service still starts, but `POST /generate`
answers `503` with instructions instead of crashing:

```json
{"error": "LLM_API_KEY is not set. Set the LLM_API_KEY environment variable (and optionally LLM_BASE_URL / LLM_MODEL) and restart the service. Example: LLM_API_KEY=sk-... uvicorn app:app --port 8000"}
```

## Endpoints

| Method | Path        | Description                              |
| ------ | ----------- | ---------------------------------------- |
| GET    | `/`         | Service info and endpoint list           |
| GET    | `/health`   | Health check → `{"status": "ok", ...}`   |
| POST   | `/generate` | Generate a README from project metadata  |
| POST   | `/toc`      | Table of contents from Markdown (offline, no LLM key) |
| POST   | `/badges`   | shields.io badge Markdown (offline, no LLM key) |

All errors use a consistent shape: `{"error": "..."}`.
CORS is wide open — this is a developer tool.

## Example

```bash
curl -X POST http://localhost:8000/generate \
  -H 'Content-Type: application/json' \
  -d '{"project": "cool-app", "description": "A cool app that syncs files.", "features": ["Fast sync", "Offline mode"], "tech_stack": ["Python", "FastAPI"], "install": "pip install cool-app", "usage": "cool-app run"}'
```

Response:

```json
{
  "markdown": "# cool-app\n\nA cool app that syncs files.\n\n## Features\n\n- Fast sync\n- Offline mode\n\n## Tech Stack\n\n- Python\n- FastAPI\n\n## Installation\n\npip install cool-app\n\n## Usage\n\ncool-app run\n\n## License\n\nMIT\n"
}
```

Rendered, the `markdown` field is a complete README containing every
fact from the request: title, intro, features, tech stack, installation,
and usage.

### Request fields

- `project` (string, required) — project name, used as the title.
- `description` (string, required) — one or two sentences for the intro.
- `features` (string array, optional) — rendered as the Features list.
- `tech_stack` (string array, optional) — rendered as the Tech Stack section.
- `install` (string, optional) — install notes/commands.
- `usage` (string, optional) — usage notes/commands.

The model is instructed to use only the facts provided — no invented
features, commands, or URLs — and a wrapping code fence, if the model
adds one, is stripped before returning.

## Table of contents — `POST /toc`

Parses ATX headings (headings inside code fences are ignored), computes
GitHub-style anchors (duplicates get `-1`, `-2`, … suffixes), and
returns both a ready-to-paste nested bullet list and the structured
entries. `max_depth` defaults to 3.

```bash
curl -X POST http://localhost:8000/toc \
  -H 'Content-Type: application/json' \
  -d '{"markdown": "# My Project\n\n## Features\n\n## Usage\n\n### Advanced Usage\n"}'
```

```json
{
  "toc": "- [My Project](#my-project)\n  - [Features](#features)\n  - [Usage](#usage)\n    - [Advanced Usage](#advanced-usage)",
  "entries": [
    {"level": 1, "text": "My Project", "anchor": "my-project"},
    {"level": 2, "text": "Features", "anchor": "features"},
    {"level": 2, "text": "Usage", "anchor": "usage"},
    {"level": 3, "text": "Advanced Usage", "anchor": "advanced-usage"}
  ]
}
```

## Badges — `POST /badges`

Send a list of `{label, message, color}` (optional `style` and `logo`)
and get shields.io static-badge Markdown, one badge per line, with
correct shields escaping (`-` → `--`, `_` → `__`, space → `_`).

```bash
curl -X POST http://localhost:8000/badges \
  -H 'Content-Type: application/json' \
  -d '{"badges": [{"label": "build", "message": "passing", "color": "brightgreen"}, {"label": "python", "message": "3.12", "color": "blue"}]}'
```

```json
{
  "markdown": "![build: passing](https://img.shields.io/badge/build-passing-brightgreen)\n![python: 3.12](https://img.shields.io/badge/python-3.12-blue)"
}
```

## Tests

```bash
pip install pytest httpx
pytest
```

## License

MIT — Yoga (yogaad)
