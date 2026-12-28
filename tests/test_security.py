"""Ce qu'un sort piégé ou un autre site web ne doivent pas pouvoir faire."""
from __future__ import annotations

import http.server
import threading
import zlib

import pytest
from src.routes.card import _html_to_pdf

from tests.test_card import needs_weasyprint

SPELL = {"name_fr": "Piège", "school": "évocation", "level_json": "{}"}


@needs_weasyprint
def test_pdf_reads_neither_files_nor_lan(tmp_path):
    hits = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"SECRET-LAN")

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    secret = tmp_path / "secret.txt"
    secret.write_text("SECRET-FICHIER")
    lan = f"http://127.0.0.1:{server.server_port}"
    try:
        pdf = _html_to_pdf(
            f'<link rel="attachment" href="file://{secret}"><link rel="attachment" href="{lan}/a">'
            f'<link rel="stylesheet" href="{lan}/b"><img src="{lan}/c"><p>Texte</p>'
        )
    finally:
        server.shutdown()
    assert pdf.startswith(b"%PDF")
    assert hits == []
    streams = [part.split(b"endstream")[0].strip(b"\r\n") for part in pdf.split(b"stream")[1:]]
    texts = [pdf]
    for stream in streams:
        try:
            texts.append(zlib.decompressobj().decompress(stream))
        except zlib.error:
            pass
    assert not any(b"SECRET" in text for text in texts)


@pytest.mark.parametrize("origin", ["https://exemple.net", "null", "http://testserver.exemple.net"])
def test_write_from_another_site_is_refused(client, patch_db, origin):
    before = patch_db.spell_count()
    r = client.post("/spells/new", data=SPELL, headers={"origin": origin}, follow_redirects=False)
    assert r.status_code == 403
    assert patch_db.spell_count() == before


@pytest.mark.parametrize("headers", [{}, {"origin": "http://testserver"}])
def test_write_from_the_site_itself_works(client, headers):
    r = client.post("/spells/new", data=SPELL, headers=headers, follow_redirects=False)
    assert r.status_code == 303
