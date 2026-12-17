"""Peuple la base SQLite à partir des SpellData parsées."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from src.db import get_conn, init_db
from src.ingest.parser_fr import SpellData

log = logging.getLogger(__name__)

# Au-delà de cette part de sorts à retirer, le dump est sans doute incomplet.
_MAX_REMOVED_SHARE = 0.2


def upsert_spells(spells: list[SpellData]) -> tuple[int, int]:
    """Insère ou met à jour les sorts. Retourne (insérés, mis à jour).

    Les corrections (spell_overrides) sont dans leur propre table, rattachées au slug :
    elles ne sont pas touchées. Un sort personnalisé de même slug n'est pas écrasé.
    """
    init_db()

    now = datetime.now(timezone.utc).isoformat()
    inserted = updated = 0

    with get_conn() as conn:
        for spell in spells:
            existing = conn.execute(
                "SELECT id, is_custom FROM spells WHERE slug_fr = ?", (spell.slug_fr,)
            ).fetchone()
            if existing and existing["is_custom"]:
                log.warning("Sort personnalisé conservé, import ignoré : %s", spell.slug_fr)
                continue

            data = (
                spell.slug_fr,
                spell.name_fr,
                None,  # name_en
                spell.school,
                spell.subschool,
                spell.descriptors,
                json.dumps(spell.level_json, ensure_ascii=False),
                spell.casting_time,
                spell.components,
                spell.spell_range,
                spell.target,
                spell.area,
                spell.duration,
                spell.saving_throw,
                spell.spell_resistance,
                spell.description_fr,
                spell.source,
                spell.raw_url,
                int(spell.is_ogl),
                now,
            )

            if existing:
                conn.execute(
                    """
                    UPDATE spells SET
                        name_fr=?, name_en=?, school=?, subschool=?, descriptors=?,
                        level_json=?, casting_time=?, components=?, spell_range=?,
                        target=?, area=?, duration=?, saving_throw=?,
                        spell_resistance=?, description_fr=?, source=?,
                        raw_url=?, is_ogl=?, updated_at=?
                    WHERE slug_fr=?
                    """,
                    data[1:] + (spell.slug_fr,),
                )
                updated += 1
            else:
                conn.execute(
                    """
                    INSERT INTO spells (
                        slug_fr, name_fr, name_en, school, subschool, descriptors,
                        level_json, casting_time, components, spell_range, target, area,
                        duration, saving_throw, spell_resistance, description_fr,
                        source, raw_url, is_ogl, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    data,
                )
                inserted += 1

    log.info("Upsert terminé : %d insérés, %d mis à jour", inserted, updated)
    return inserted, updated


def remove_obsolete_spells(spells: list[SpellData]) -> int:
    """Retire les sorts importés autrefois et absents du dump complet `spells`.

    Sans cela, les titres mal lus par une ancienne version du parseur restent en base.
    Sont toujours conservés : les sorts personnalisés et ceux qui portent une correction.
    Retourne le nombre de sorts retirés.
    """
    current = {spell.slug_fr for spell in spells}

    with get_conn() as conn:
        imported = conn.execute(
            """
            SELECT s.slug_fr, o.slug_fr IS NOT NULL AS corrected
            FROM spells s LEFT JOIN spell_overrides o ON o.slug_fr = s.slug_fr
            WHERE COALESCE(s.is_custom, 0) = 0
            """
        ).fetchall()
        obsolete = [row for row in imported if row["slug_fr"] not in current]

        if len(obsolete) > _MAX_REMOVED_SHARE * len(imported):
            log.warning(
                "%d sorts sur %d absents du dump : nettoyage annulé", len(obsolete), len(imported)
            )
            return 0

        for row in obsolete:
            if row["corrected"]:
                log.warning("Sort absent du dump mais corrigé, conservé : %s", row["slug_fr"])
        removable = [(row["slug_fr"],) for row in obsolete if not row["corrected"]]
        conn.executemany("DELETE FROM spells WHERE slug_fr = ?", removable)

    log.info("Sorts obsolètes retirés : %d", len(removable))
    return len(removable)
