"""Bound the player events a recent-event reply can describe."""

from dataclasses import dataclass
import re


EVENT_TTL_MS = 10 * 60 * 1000
EVENT_LIMIT = 32
PLAYER = r"(?P<player>[A-Za-z0-9_]{1,16})"
WHEN_ES = r"(?:hace poco|reci[eé]n|recientemente)"
QUESTIONS = (
    ("en", "join", rf"who joined(?: the server)? recently|did {PLAYER} join(?: the server)? recently"),
    ("en", "leave", rf"who left(?: the server)? recently|did {PLAYER} leave(?: the server)? recently"),
    ("en", "death", rf"who died(?: on (?:this|the) server)?(?: recently)?|(?:did|how did) {PLAYER} die(?: recently)?"),
    ("en", "death", rf"what happened to {PLAYER}"),
    ("es", "join", rf"qui[eé]n (?:entr[oó]|se conect[oó]) {WHEN_ES}|{PLAYER} (?:entr[oó]|se conect[oó]) {WHEN_ES}"),
    ("es", "leave", rf"qui[eé]n (?:sali[oó]|se desconect[oó]|se fue) {WHEN_ES}|{PLAYER} (?:sali[oó]|se desconect[oó]|se fue) {WHEN_ES}"),
    ("es", "death", rf"qui[eé]n(?: se)? muri[oó](?: en (?:este|el) servidor)?(?: {WHEN_ES})?|(?:c[oó]mo )?(?:se )?muri[oó] {PLAYER}(?: {WHEN_ES})?"),
    ("es", "death", rf"{PLAYER} (?:se )?muri[oó](?: {WHEN_ES})?"),
    ("es", "death", rf"qu[eé] le pas[oó] a {PLAYER}"),
)
EVENT_QUESTIONS = tuple(
    (language, kind, re.compile(pattern, re.IGNORECASE | re.ASCII))
    for language, kind, pattern in QUESTIONS
)
UNCERTAINTY = {
    "en": "I couldn't confirm a recent event for that question.",
    "es": "No pude confirmar un evento reciente para esa pregunta.",
}


TOUGH_ADVANCEMENT_TIERS = frozenset({"challenge", "goal"})


@dataclass(frozen=True)
class PlayerEvent:
    kind: str
    player: str
    epoch_ms: int
    detail: str = ""
    tier: str = ""


@dataclass(frozen=True)
class PlayerEventPrompt:
    language: str
    observed: PlayerEvent = None

    @property
    def uncertainty(self):
        return UNCERTAINTY[self.language]

    def fact(self):
        if self.observed is None or self.observed.kind != "death":
            return ""
        cause = f" ({self.observed.detail})" if self.observed.detail else ""
        if self.language == "es":
            return f"Evento reciente verificado del servidor: {self.observed.player} murió hace poco{cause}."
        return f"Verified recent server event: {self.observed.player} died recently{cause}."

    def reply(self):
        player = self.observed.player
        if self.observed.kind == "death":
            cause = f" ({self.observed.detail})" if self.observed.detail else ""
            if self.language == "es":
                return f"{player} murió hace poco{cause}."
            return f"{player} died recently{cause}."
        if self.language == "es":
            verb = "se conectó" if self.observed.kind == "join" else "se desconectó"
            return f"{player} {verb} hace poco."
        verb = "joined" if self.observed.kind == "join" else "left"
        return f"{player} {verb} the server recently."


class RecentPlayerEvents:
    def __init__(self, started_ms):
        self.started_ms = started_ms
        self.events = {}

    def expire(self, now_ms):
        self.events = {key: event for key, event in self.events.items() if 0 <= now_ms - event.epoch_ms < EVENT_TTL_MS}

    def record(self, event, now_ms):
        self.expire(now_ms)
        if self.started_ms <= event.epoch_ms <= now_ms and now_ms - event.epoch_ms < EVENT_TTL_MS:
            key = event.kind, event.player.casefold(), event.epoch_ms
            self.events.setdefault(key, event)
            if len(self.events) > EVENT_LIMIT:
                oldest = min(self.events, key=lambda key: key[2])
                del self.events[oldest]

    def recent_summary(self, now_ms, language, *, limit=5):
        self.expire(now_ms)
        if not self.events:
            return ""
        ordered = sorted(self.events.values(), key=lambda event: event.epoch_ms)[-limit:]
        parts = []
        for event in ordered:
            if event.kind == "join":
                parts.append(f"{event.player} entró" if language == "es" else f"{event.player} joined")
            elif event.kind == "leave":
                parts.append(f"{event.player} salió" if language == "es" else f"{event.player} left")
            elif event.kind == "death":
                cause = f" ({event.detail})" if event.detail else ""
                parts.append(f"{event.player} murió{cause}" if language == "es" else f"{event.player} died{cause}")
            elif event.kind == "advancement":
                title = f" [{event.detail}]" if event.detail else ""
                parts.append(f"{event.player} logró{title}" if language == "es" else f"{event.player} earned{title}")
        return "; ".join(parts)

    def prompt(self, question, now_ms):
        self.expire(now_ms)
        question = " ".join(question.strip(" \t¿?!.").split())
        for language, kind, pattern in EVENT_QUESTIONS:
            match = pattern.fullmatch(question)
            if match:
                player = match.groupdict().get("player")
                candidates = (event for event in self.events.values()
                              if event.kind == kind and (player is None or event.player.casefold() == player.casefold()))
                return PlayerEventPrompt(language, max(candidates, key=lambda event: event.epoch_ms, default=None))
        return None
