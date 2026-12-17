"""Tests des sorts personnalisés : formulaire, création, modification, suppression."""
from __future__ import annotations

from fastapi.testclient import TestClient

FORM = {
    "name_fr": "Étincelle du barde",
    "school": "évocation",
    "level_json": '{"barde": 2}',
    "casting_time": "1 action simple",
    "description_fr": "Une étincelle jaillit.",
}
SLUG = "etincelle-du-barde"


class TestNewSpell:
    def test_empty_form_is_displayed(self, client: TestClient):
        r = client.get("/spells/new")
        assert r.status_code == 200
        assert 'action="/spells/new"' in r.text
        assert "Nouveau sort personnalisé" in r.text
        assert "None" not in r.text

    def test_create_then_display(self, client: TestClient):
        r = client.post("/spells/new", data=FORM, follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == f"/spells/{SLUG}"
        detail = client.get(f"/spells/{SLUG}")
        assert detail.status_code == 200
        assert "Étincelle du barde" in detail.text

    def test_missing_name_redisplays_the_form(self, client: TestClient):
        r = client.post("/spells/new", data={**FORM, "name_fr": " "})
        assert r.status_code == 422
        assert "obligatoires" in r.text
        assert "Une étincelle jaillit." in r.text


class TestExistingSpell:
    def test_edit(self, client: TestClient):
        client.post("/spells/new", data=FORM)
        form = client.get(f"/spells/{SLUG}/edit")
        assert form.status_code == 200
        assert "Modifier le sort" in form.text
        assert "Étincelle du barde" in form.text

        r = client.post(f"/spells/{SLUG}/edit", data={**FORM, "casting_time": "1 round"})
        assert r.status_code == 200
        assert "1 round" in r.text

    def test_delete(self, client: TestClient):
        client.post("/spells/new", data=FORM)
        assert client.delete(f"/spells/{SLUG}").status_code == 200
        assert client.get(f"/spells/{SLUG}").status_code == 404

    def test_imported_spell_cannot_be_edited_or_deleted(self, populated_client: TestClient):
        assert populated_client.get("/spells/boule-de-feu/edit").status_code == 404
        assert populated_client.delete("/spells/boule-de-feu").status_code == 404
