# Pastebin Local Web

A self-hosted, zero-dependency local code snippet & pastebin web app written in Python (`sqlite3` + `http.server`).

## Features

- **Dark-Mode Web UI**: Create, search, view, and share snippets locally.
- **Expiration TTL**: Auto-expire pastes after a configurable number of minutes.
- **Burn-After-Read**: One-time secret snippets that delete themselves immediately after being viewed.
- **Raw Endpoint**: Fetch clean `text/plain` content at `/raw/<id>`.
- **REST API**: `GET/POST /api/pastes`, `GET/DELETE /api/pastes/<id>`, `GET /raw/<id>`.

## Quick Start

```bash
python -m pastebin --port 8002
```

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT
