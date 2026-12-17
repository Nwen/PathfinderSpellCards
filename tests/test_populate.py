"""Tests de l'import en base : corrections conservées, sorts obsolètes retirés."""
from __future__ import annotations

from dataclasses import replace

from src.ingest.populate import remove_obsolete_spells, upsert_spells
from tests.conftest import CURE, FIREBALL, WISH

# Ligne laissée en base par une ancienne version du parseur
STALE = replace(
    FIREBALL,
    name_fr="{s:sortssimilaires|boule de feu}",
    slug_fr="ssortssimilairesboule-de-feu",
)
OTHERS = [replace(WISH, name_fr=f"Sort {i}", slug_fr=f"sort-{i}") for i in range(10)]
CURRENT = [FIREBALL, WISH, CURE, *OTHERS]


def _slugs(db) -> set[str]:
    with db.get_conn() as conn:
        return {r[0] for r in conn.execute("SELECT slug_fr FROM spells")}


def _import(spells) -> int:
    upsert_spells(spells)
    return remove_obsolete_spells(spells)


class TestReimport:
    def test_overrides_and_ids_survive(self, patch_db):
        _import(CURRENT)
        before = patch_db.get_spell("boule-de-feu")["id"]
        patch_db.save_overrides("boule-de-feu", {"description_fr": "Ma correction"})

        _import([replace(FIREBALL, level_json={"magicien": 3}), *CURRENT[1:]])

        row = patch_db.get_spell("boule-de-feu")
        assert row["id"] == before
        assert row["level_json"] == '{"magicien": 3}'
        assert patch_db.get_overrides("boule-de-feu") == {"description_fr": "Ma correction"}

    def test_custom_spell_is_not_overwritten(self, patch_db):
        slug = patch_db.create_custom_spell(
            {"name_fr": "Souhait", "school": "universel", "description_fr": "Le mien"}
        )
        assert slug == WISH.slug_fr
        assert upsert_spells([WISH]) == (0, 0)
        assert patch_db.get_spell(slug)["description_fr"] == "Le mien"


class TestRemoveObsolete:
    def test_removes_spells_absent_from_the_dump(self, patch_db):
        upsert_spells([*CURRENT, STALE])
        assert _import(CURRENT) == 1
        assert _slugs(patch_db) == {s.slug_fr for s in CURRENT}

    def test_keeps_corrected_and_custom_spells(self, patch_db):
        upsert_spells([*CURRENT, STALE])
        patch_db.save_overrides(STALE.slug_fr, {"name_fr": "Boule de feu bis"})
        custom = patch_db.create_custom_spell({"name_fr": "Mon sort", "school": "illusion"})

        assert _import(CURRENT) == 0
        assert {STALE.slug_fr, custom} <= _slugs(patch_db)
        assert patch_db.get_overrides(STALE.slug_fr) == {"name_fr": "Boule de feu bis"}

    def test_incomplete_dump_removes_nothing(self, patch_db):
        _import(CURRENT)
        assert _import([FIREBALL]) == 0
        assert len(_slugs(patch_db)) == len(CURRENT)
