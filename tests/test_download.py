"""La dernière archive du wiki ne se perd pas : le site ne la publie plus toujours."""
from __future__ import annotations

import http.server
import threading

import py7zr
import pytest

from src.ingest.download import download_dump, extract_dump


def _archive(path, text: str) -> bytes:
    with py7zr.SevenZipFile(path, "w") as z:
        z.writestr(text, "Out/Pathfinder-RPG/Page.xml")
    return path.read_bytes()


@pytest.fixture()
def site():
    """Un site dont chaque test choisit la réponse."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(server.body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


async def _refresh(site, data):
    archive = await download_dump(f"http://127.0.0.1:{site.server_port}/wikixml.7z", data)
    return extract_dump(archive, data)


async def test_new_archive_replaces_the_old_one_and_stays(site, tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    _archive(data / "wikixml.7z", "<ancien/>")
    site.body = _archive(tmp_path / "nouveau.7z", "<nouveau/>")
    xml_dir = await _refresh(site, data)
    assert (xml_dir / "Page.xml").read_text() == "<nouveau/>"
    assert (data / "wikixml.7z").read_bytes() == site.body


@pytest.mark.parametrize("cut", [None, 60])
async def test_bad_answer_keeps_the_old_archive(site, tmp_path, cut):
    """Une page HTML en 200, ou un téléchargement coupé."""
    data = tmp_path / "data"
    data.mkdir()
    old = _archive(data / "wikixml.7z", "<ancien/>")
    extract_dump(data / "wikixml.7z", data)
    site.body = _archive(tmp_path / "n.7z", "<nouveau/>")[:cut] if cut else b"<html>Site refait</html>"
    with pytest.raises(Exception):  # noqa: B017 — py7zr a plusieurs erreurs selon la coupure
        await _refresh(site, data)
    assert (data / "wikixml.7z").read_bytes() == old
    assert (data / "Out/Pathfinder-RPG/Page.xml").read_text() == "<ancien/>"
