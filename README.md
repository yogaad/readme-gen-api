# readme-gen-api

Describe a project — name, description, features, tech stack, install and
usage notes — and get back a structured, ready-to-commit `README.md`,
written by any OpenAI-compatible LLM API (OpenRouter by default).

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

## License

MIT — Yoga (yogaad)
