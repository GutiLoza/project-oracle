"""In-memory SQLite FTS5 index over verified vanilla Minecraft 1.21.2 Survival facts."""

import json
from pathlib import Path
from pkgutil import get_data
import sqlite3

from .reference import normalize_question


CATALOG_NAME = "minecraft-facts-1.21.json"
CATALOG_PATH = Path(__file__).resolve().parents[1] / "configs/inference" / CATALOG_NAME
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


class FactIndex:
    """Fast deterministic fact lookup requiring at least one domain anchor match."""

    def __init__(self, entries=None):
        if entries is None:
            try:
                raw = CATALOG_PATH.read_bytes()
            except OSError:
                raw = get_data(__package__ or "oracle_minecraft", CATALOG_NAME)
            entries = json.loads(raw.decode("utf-8"))
        self._cards = {}
        self._db = sqlite3.connect(":memory:", check_same_thread=False)
        self._db.execute("CREATE VIRTUAL TABLE facts USING fts5(id UNINDEXED, body)")
        for entry in entries:
            card_id = entry["id"]
            anchors = frozenset(normalize_question(word) for word in entry["anchors"] if normalize_question(word))
            body = " ".join((
                normalize_question(entry.get("keywords", "")),
                normalize_question(entry["es"]),
                normalize_question(entry["en"]),
            ))
            self._cards[card_id] = {
                "anchors": anchors,
                "es": entry["es"],
                "en": entry["en"],
            }
            self._db.execute("INSERT INTO facts(id, body) VALUES (?, ?)", (card_id, body))

    def lookup(self, question, language):
        raw_words = set(normalize_question(question).split())
        if "?" not in question and "¿" not in question and not (raw_words & MECHANIC_INTENT):
            return "", ""
        tokens = [tok for tok in normalize_question(question).split() if len(tok) >= 2 and tok not in STOPWORDS]
        if not tokens:
            return "", ""
        token_set = set(tokens)
        # Prefix query so singular/plural variants (e.g. elitra/elitras, libreria/librerias) match cleanly.
        fts_expr = " OR ".join(f'"{tok}"*' for tok in dict.fromkeys(tokens[:16]))
        rows = self._db.execute(
            "SELECT id, bm25(facts) FROM facts WHERE facts MATCH ? ORDER BY bm25(facts) LIMIT 5",
            (fts_expr,),
        ).fetchall()
        for card_id, _score in rows:
            card = self._cards[card_id]
            if self._matches_anchor(token_set, card["anchors"]):
                return card_id, card["es" if language == "es" else "en"]
        return "", ""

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
