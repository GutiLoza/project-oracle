"""In-memory SQLite FTS5 index over verified vanilla Minecraft facts and optional server lore."""

import json
import os
from pathlib import Path
from pkgutil import get_data
import sqlite3
import stat

from .reference import normalize_question


CATALOG_NAME = "minecraft-facts-1.21.json"
CATALOG_PATH = Path(__file__).resolve().parents[1] / "configs/inference" / CATALOG_NAME
MAX_LORE_BYTES = 131_072
MAX_LORE_CARDS = 128
MAX_LORE_TEXT_CHARS = 300
STOPWORDS = frozenset("""
a al algo and are at can como con cual cuales cuando cuantas cuantos dame de del
do does donde el en es esta estan for from get give hay how i in is it la las le
lo los make me mi mis my need necesito of on or para por puedo que quien se si
sobre the this to un una unas unos use what when where which who why with y ya
""".split())
MECHANIC_INTENT = frozenset("""
aparece aparecen armar armo bloquea breeding build capa capas cocinar consigo
conseguir craft craftea craftear crafting curar cure cuantos cuantas daño damage
depth domesticar dormir drop dropea dropean drops efecto efectos enchant encantar
encontrar find fix funciona fundir get hago how hacer incompatible level librerias
loot make many mend minar mine necesito need nivel obtener pick picar portal
puedo recipe receta repair repara reparar requisito requisitos rompe romper saca
sacar sale salen sirve sleep smelt spawn spawnea spawnean suelta sueltan tame
tier trade tradeo trueque upgrade usar use what when where which why work works
""".split())


def _clean_lore_text(value, field_name):
    if not isinstance(value, str):
        raise ValueError(f"lore field {field_name} must be a string")
    text = " ".join(value.split())
    if not text or len(text) > MAX_LORE_TEXT_CHARS:
        raise ValueError(f"lore field {field_name} must be 1..{MAX_LORE_TEXT_CHARS} chars")
    if "§" in text or any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise ValueError(f"lore field {field_name} contains disallowed control characters")
    return text


def load_server_lore(path):
    """Read and validate an owner-maintained server-lore.json file without following symlinks."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError("server lore file must be a regular file")
        if st.st_size > MAX_LORE_BYTES:
            raise ValueError("server lore file exceeds size limit")
        raw = os.read(fd, MAX_LORE_BYTES + 1)
        if len(raw) > MAX_LORE_BYTES:
            raise ValueError("server lore file exceeds size limit")
    finally:
        os.close(fd)

    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, list):
        raise ValueError("server lore file must contain a JSON array")
    if len(data) > MAX_LORE_CARDS:
        raise ValueError(f"server lore exceeds {MAX_LORE_CARDS} cards")

    cards = []
    seen_ids = set()
    for entry in data:
        if not isinstance(entry, dict):
            raise ValueError("each server lore entry must be an object")
        card_id = entry.get("id")
        if not isinstance(card_id, str) or not 1 <= len(card_id.strip()) <= 64:
            raise ValueError("server lore id must be a 1..64 char string")
        card_id = f"lore:{card_id.strip()}"
        if card_id in seen_ids:
            raise ValueError(f"duplicate server lore id: {card_id}")
        seen_ids.add(card_id)

        raw_anchors = entry.get("anchors")
        if not isinstance(raw_anchors, list) or not raw_anchors:
            raise ValueError(f"server lore {card_id} must define non-empty anchors")
        anchors = [word.strip() for word in raw_anchors if isinstance(word, str) and normalize_question(word)]
        if not anchors:
            raise ValueError(f"server lore {card_id} has no valid anchors")

        es_text = _clean_lore_text(entry.get("es"), "es")
        en_text = _clean_lore_text(entry.get("en"), "en")
        keywords = entry.get("keywords", "")
        if not isinstance(keywords, str) or len(keywords) > MAX_LORE_TEXT_CHARS:
            raise ValueError(f"server lore {card_id} keywords must be a string <= {MAX_LORE_TEXT_CHARS} chars")
        cards.append({
            "id": card_id,
            "anchors": anchors,
            "keywords": keywords,
            "es": es_text,
            "en": en_text,
        })
    return tuple(cards)


class FactIndex:
    """Fast deterministic fact lookup requiring at least one domain anchor match."""

    def __init__(self, entries=None, *, lore_entries=()):
        if entries is None:
            try:
                raw = CATALOG_PATH.read_bytes()
            except OSError:
                raw = get_data(__package__ or "oracle_minecraft", CATALOG_NAME)
            entries = json.loads(raw.decode("utf-8"))
        self._cards = {}
        self._has_lore = bool(lore_entries)
        self._db = sqlite3.connect(":memory:", check_same_thread=False)
        self._db.execute("CREATE VIRTUAL TABLE facts USING fts5(id UNINDEXED, source UNINDEXED, body)")
        for source, group in (("lore", lore_entries), ("vanilla", entries)):
            for entry in group:
                card_id = entry["id"]
                anchors = frozenset(normalize_question(word) for word in entry["anchors"] if normalize_question(word))
                body = " ".join((
                    normalize_question(entry.get("keywords", "")),
                    normalize_question(entry["es"]),
                    normalize_question(entry["en"]),
                ))
                self._cards[card_id] = {
                    "source": source,
                    "anchors": anchors,
                    "es": entry["es"],
                    "en": entry["en"],
                }
                self._db.execute("INSERT INTO facts(id, source, body) VALUES (?, ?, ?)", (card_id, source, body))

    def _search(self, question, language, *, source=None):
        tokens = [tok for tok in normalize_question(question).split() if len(tok) >= 2 and tok not in STOPWORDS]
        if not tokens:
            return "", ""
        token_set = set(tokens)
        # Prefix query so singular/plural variants (e.g. elitra/elitras, libreria/librerias) match cleanly.
        fts_expr = " OR ".join(f'"{tok}"*' for tok in dict.fromkeys(tokens[:16]))
        rows = self._db.execute(
            "SELECT id, bm25(facts) FROM facts WHERE facts MATCH ? ORDER BY bm25(facts) LIMIT 8",
            (fts_expr,),
        ).fetchall()
        for card_id, _score in rows:
            card = self._cards[card_id]
            if source is not None and card["source"] != source:
                continue
            if self._matches_anchor(token_set, card["anchors"]):
                return card_id, card["es" if language == "es" else "en"]
        return "", ""

    def lookup_lore(self, question, language):
        if not self._has_lore:
            return "", ""
        return self._search(question, language, source="lore")

    def lookup(self, question, language):
        lore_id, lore_fact = self.lookup_lore(question, language)
        if lore_fact:
            return lore_id, lore_fact
        raw_words = set(normalize_question(question).split())
        if "?" not in question and "¿" not in question and not (raw_words & MECHANIC_INTENT):
            return "", ""
        return self._search(question, language, source="vanilla")

    def card(self, card_id, language):
        entry = self._cards.get(card_id)
        return entry["es" if language == "es" else "en"] if entry else ""

    @staticmethod
    def _matches_anchor(tokens, anchors):
        if tokens & anchors:
            return True
        for tok in tokens:
            if len(tok) >= 4:
                for anchor in anchors:
                    if len(anchor) >= 4 and (tok.startswith(anchor) or anchor.startswith(tok)):
                        return True
        return False


DEFAULT_FACTS = FactIndex()
