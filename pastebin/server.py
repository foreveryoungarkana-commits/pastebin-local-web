"""HTTP server and dark-mode UI for Pastebin Local Web."""

from __future__ import annotations

import argparse
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Type
from urllib.parse import parse_qs, urlparse

from .db import PasteDB

UI_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Local Pastebin</title>
  <style>
    :root { --bg: #0f172a; --card: #1e293b; --border: #334155; --text: #f8fafc; --muted: #94a3b8; --accent: #818cf8; }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: system-ui, sans-serif; background: var(--bg); color: var(--text); padding: 2rem; }
    .wrap { max-width: 960px; margin: 0 auto; display: grid; gap: 1.25rem; }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 1.25rem; }
    input, select, textarea { width: 100%; padding: 0.6rem; border-radius: 8px; border: 1px solid var(--border); background: var(--bg); color: var(--text); font-family: inherit; }
    textarea { min-height: 150px; font-family: ui-monospace, Consolas, monospace; }
    .row { display: grid; grid-template-columns: 2fr 1fr 1fr auto; gap: 0.65rem; margin-bottom: 0.75rem; align-items: center; }
    button { background: var(--accent); color: #020617; border: none; padding: 0.6rem 1.1rem; border-radius: 8px; font-weight: 700; cursor: pointer; }
    pre { background: #020617; border: 1px solid var(--border); padding: 1rem; border-radius: 8px; overflow-x: auto; }
    .item { display: flex; justify-content: space-between; padding: 0.6rem 0; border-bottom: 1px solid var(--border); }
    a { color: var(--accent); text-decoration: none; }
  </style>
</head>
<body>
  <div class="wrap">
    <h1>Local Code Pastebin</h1>
    <div class="card">
      <form id="pasteForm">
        <div class="row">
          <input id="title" placeholder="Snippet title" required />
          <select id="lang"><option>python</option><option>javascript</option><option>sql</option><option>bash</option><option>json</option><option>text</option></select>
          <input id="ttl" type="number" min="0" placeholder="TTL (min, optional)" />
          <label style="font-size:0.85rem;white-space:nowrap;"><input type="checkbox" id="burn" style="width:auto;" /> Burn</label>
        </div>
        <textarea id="content" placeholder="Paste code or text here..." required></textarea>
        <div style="margin-top:0.75rem;"><button type="submit">Save Paste</button></div>
      </form>
    </div>
    <div class="card" id="viewer" style="display:none;">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <h3 id="viewTitle"></h3>
        <a id="rawLink" target="_blank">Raw</a>
      </div>
      <pre><code id="viewCode"></code></pre>
    </div>
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.75rem;">
        <h3>Recent Snippets</h3>
        <input id="search" placeholder="Search..." style="max-width:240px;" />
      </div>
      <div id="list"></div>
    </div>
  </div>
  <script>
    async function loadList() {
      const q = document.getElementById('search').value;
      const items = await fetch('/api/pastes' + (q ? '?q=' + encodeURIComponent(q) : '')).then(r => r.json());
      document.getElementById('list').innerHTML = items.map(p => `
        <div class="item">
          <div><a href="#" onclick="openPaste('${p.id}');return false;"><strong>${p.title}</strong></a> <span style="color:var(--muted)">[${p.language}] ${p.burn_after_read ? '🔥 burn' : ''}</span></div>
          <div style="color:var(--muted);font-size:0.85rem;">${p.views} views · ${p.created_at}</div>
        </div>`).join('') || '<span style="color:var(--muted)">No snippets stored.</span>';
    }
    async function openPaste(id) {
      const res = await fetch('/api/pastes/' + id);
      if (!res.ok) { alert('Paste expired or burned.'); loadList(); return; }
      const p = await res.json();
      document.getElementById('viewer').style.display = 'block';
      document.getElementById('viewTitle').textContent = p.title + (p.burned ? ' (Burned after read)' : '');
      document.getElementById('viewCode').textContent = p.content;
      document.getElementById('rawLink').href = '/raw/' + p.id;
      loadList();
    }
    document.getElementById('pasteForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      await fetch('/api/pastes', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: title.value, language: lang.value, content: content.value,
          ttl_minutes: ttl.value ? Number(ttl.value) : null, burn_after_read: burn.checked
        })
      });
      e.target.reset(); loadList();
    });
    document.getElementById('search').addEventListener('input', loadList);
    loadList();
  </script>
</body>
</html>
"""


def make_handler(db: PasteDB) -> Type[BaseHTTPRequestHandler]:
    class PasteHandler(BaseHTTPRequestHandler):
        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            if parsed.path in {"/", "/index.html"}:
                body = UI_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if parsed.path == "/api/pastes":
                self._send_json(db.list_pastes(query=qs.get("q", [None])[0], language=qs.get("lang", [None])[0]))
                return
            if parsed.path.startswith("/api/pastes/"):
                pid = parsed.path.split("/api/pastes/", 1)[1]
                paste = db.get_paste(pid, consume=True)
                if not paste:
                    self._send_json({"error": "Paste not found or expired"}, status=HTTPStatus.NOT_FOUND)
                    return
                self._send_json(paste)
                return
            if parsed.path.startswith("/raw/"):
                pid = parsed.path.split("/raw/", 1)[1]
                paste = db.get_paste(pid, consume=True)
                if not paste:
                    self.send_error(HTTPStatus.NOT_FOUND, "Paste not found")
                    return
                body = paste["content"].encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            if urlparse(self.path).path != "/api/pastes":
                self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                data: Dict[str, Any] = json.loads(self.rfile.read(length).decode("utf-8") if length else "{}")
                created = db.create_paste(
                    content=str(data.get("content", "")),
                    title=str(data.get("title", "Untitled Snippet")),
                    language=str(data.get("language", "text")),
                    ttl_minutes=data.get("ttl_minutes"),
                    burn_after_read=bool(data.get("burn_after_read", False)),
                )
                self._send_json(created, status=HTTPStatus.CREATED)
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)

        def do_DELETE(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path.startswith("/api/pastes/"):
                pid = parsed.path.split("/api/pastes/", 1)[1]
                if db.delete_paste(pid):
                    self._send_json({"deleted": pid})
                    return
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    return PasteHandler


def create_server(host: str = "127.0.0.1", port: int = 8002, db_path: Path | str = "pastebin.db") -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(PasteDB(db_path)))


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Local Pastebin web server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8002)
    parser.add_argument("--db", default="pastebin.db")
    args = parser.parse_args()
    server = create_server(args.host, args.port, args.db)
    print(f"Pastebin running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
