"""Read-only known-player roster backed by Minecraft whitelist.json / usercache.json."""

import json
import os
from pathlib import Path
import re
import stat
import time
import unicodedata

from .reference import normalize_question


def _fold_preserving_usernames(text):
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^A-Za-z0-9_]+", " ", plain).split())


MAX_ROSTER_BYTES = 131_072
MAX_ROSTER_PLAYERS = 256
REFRESH_INTERVAL_S = 15.0
MAX_LIST_CHARS = 180

JAVA_USERNAME = re.compile(r"^[A-Za-z0-9_]{1,16}$")

ROSTER_LIST_QUESTIONS = (
    ("es", re.compile(
        r"quien(?:es)? (?:juegan?|estan?|figuran?) en (?:este |el )?(?:server|servidor|whitelist|lista blanca)"
        r"|cual es la (?:whitelist|lista(?: blanca)? de jugadores)(?: del (?:server|servidor))?"
    )),
    ("en", re.compile(
        r"who (?:plays?|is) on (?:this |the )?(?:server|whitelist)"
        r"|who(?:'s| is) whitelisted(?: here| on (?:this|the) server)?"
        r"|list (?:the )?(?:known players|whitelist)"
    )),
)

KNOW_PLAYER_PATTERNS = (
    re.compile(r"(?:conoces|conoce|sabes quien es) a? ?(?P<player>[A-Za-z0-9_]{1,16})\b", re.IGNORECASE | re.ASCII),
    re.compile(r"\b(?P<player>[A-Za-z0-9_]{1,16}) juega (?:aqui|aca|en (?:este|el) (?:server|servidor))\b",
               re.IGNORECASE | re.ASCII),
    re.compile(r"\bdo you know (?P<player>[A-Za-z0-9_]{1,16})\b", re.IGNORECASE | re.ASCII),
    re.compile(r"\bdoes (?P<player>[A-Za-z0-9_]{1,16}) play (?:here|on (?:this|the) server)\b",
               re.IGNORECASE | re.ASCII),
)

NOT_A_PLAYER = frozenset({
    "el", "la", "los", "las", "un", "una", "alguien", "nadie", "todos", "oracle",
    "the", "a", "an", "anyone", "nobody", "everyone", "someone", "me", "him", "her", "them",
})


def _read_roster_file(path):
    """Read and validate one whitelist.json or usercache.json file without following symlinks."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError("roster file must be a regular file")
        if st.st_size > MAX_ROSTER_BYTES:
            raise ValueError("roster file exceeds size limit")
        raw = os.read(fd, MAX_ROSTER_BYTES + 1)
        if len(raw) > MAX_ROSTER_BYTES:
            raise ValueError("roster file exceeds size limit")
        signature = (st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size)
    finally:
        os.close(fd)

    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, list):
        raise ValueError("roster file must contain a JSON array")

    names = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if isinstance(name, str) and JAVA_USERNAME.fullmatch(name):
            names.append(name)
    return signature, tuple(names)


class PlayerRoster:
    """In-memory, auto-reloading set of known Minecraft players from read-only JSON files."""

    def __init__(self, paths, *, refresh_interval_s=REFRESH_INTERVAL_S):
        self.paths = tuple(Path(p) for p in paths)
        if not self.paths:
            raise ValueError("at least one roster file path is required")
        self.refresh_interval_s = float(refresh_interval_s)
        self._signatures = {}
        self._players = {}
        self._last_checked = 0.0
        self._load(strict=True)

    def _load(self, *, strict=False):
        signatures = {}
        players = {}
        for path in self.paths:
            try:
                sig, names = _read_roster_file(path)
            except (OSError, ValueError, UnicodeDecodeError):
                if strict:
                    raise
                return False
            signatures[path] = sig
            for name in names:
                key = name.casefold()
                if key not in players and len(players) < MAX_ROSTER_PLAYERS:
                    players[key] = name
        self._signatures = signatures
        self._players = players
        self._last_checked = time.monotonic()
        return True

    def refresh(self, *, force=False):
        now = time.monotonic()
        if not force and now - self._last_checked < self.refresh_interval_s:
            return
        self._last_checked = now
        changed = False
        for path in self.paths:
            try:
                st = os.stat(path, follow_symlinks=False)
            except OSError:
                return
            sig = (st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size)
            if self._signatures.get(path) != sig:
                changed = True
                break
        if changed:
            self._load(strict=False)

    def names(self):
        self.refresh()
        return tuple(sorted(self._players.values(), key=str.casefold))

    def contains(self, username):
        self.refresh()
        if not isinstance(username, str) or not JAVA_USERNAME.fullmatch(username):
            return None
        return self._players.get(username.casefold())

    def list_reply(self, question):
        normalized = normalize_question(question)
        for language, pattern in ROSTER_LIST_QUESTIONS:
            if pattern.fullmatch(normalized):
                players = self.names()
                if not players:
                    return (
                        language,
                        "No hay jugadores registrados en la lista del servidor."
                        if language == "es" else
                        "There are no players listed in the server roster.",
                    )
                prefix = "Jugadores conocidos del servidor: " if language == "es" else "Known server players: "
                shown = []
                used = len(prefix)
                for name in players:
                    sep = ", " if shown else ""
                    if used + len(sep) + len(name) > MAX_LIST_CHARS:
                        break
                    shown.append(name)
                    used += len(sep) + len(name)
                remaining = len(players) - len(shown)
                listing = ", ".join(shown)
                if remaining > 0:
                    suffix = f" (+{remaining} más)." if language == "es" else f" (+{remaining} more)."
                else:
                    suffix = "."
                return language, f"{prefix}{listing}{suffix}"
        return None

    def player_fact(self, question, language):
        folded = _fold_preserving_usernames(question)
        for pattern in KNOW_PLAYER_PATTERNS:
            match = pattern.search(folded)
            if not match:
                continue
            raw_name = match["player"]
            if raw_name.casefold() in NOT_A_PLAYER:
                continue
            display_name = raw_name
            canonical = self.contains(raw_name)
            if canonical is not None:
                if language == "es":
                    return f"Lista verificada del servidor: {canonical} juega en este servidor."
                return f"Verified server roster: {canonical} is a known player on this server."
            if language == "es":
                return f"Lista verificada del servidor: {display_name} NO figura en la lista de jugadores del servidor."
            return f"Verified server roster: {display_name} is NOT in the server's known-player roster."
        return ""
