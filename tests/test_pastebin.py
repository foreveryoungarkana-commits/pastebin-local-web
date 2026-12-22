"""Unit and HTTP tests for Pastebin Local Web."""

from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from pastebin.db import PasteDB
from pastebin.server import create_server


class TestPastebin(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "pastebin.db"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_burn_after_read_and_ttl(self) -> None:
        db = PasteDB(self.db_path)
        burn = db.create_paste("secret key", title="Secret", burn_after_read=True)
        first = db.get_paste(burn["id"])
        self.assertIsNotNone(first)
        assert first is not None
        self.assertTrue(first["burned"])
        self.assertIsNone(db.get_paste(burn["id"]))

        short = db.create_paste("ephemeral", ttl_minutes=0.001)
        time.sleep(0.08)
        self.assertIsNone(db.get_paste(short["id"]))

    def test_http_crud_and_raw_endpoint(self) -> None:
        server = create_server("127.0.0.1", 0, self.db_path)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{port}"
        try:
            req = Request(
                f"{base}/api/pastes",
                data=json.dumps({"title": "Hello", "language": "python", "content": "print(42)"}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req) as resp:
                self.assertEqual(resp.status, 201)
                pid = json.loads(resp.read().decode())["id"]

            with urlopen(f"{base}/raw/{pid}") as resp:
                self.assertEqual(resp.read().decode(), "print(42)")

            with urlopen(f"{base}/api/pastes?q=Hello") as resp:
                items = json.loads(resp.read().decode())
                self.assertEqual(len(items), 1)

            with urlopen(Request(f"{base}/api/pastes/{pid}", method="DELETE")) as resp:
                self.assertEqual(resp.status, 200)

            with self.assertRaises(HTTPError):
                urlopen(f"{base}/api/pastes/{pid}")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
