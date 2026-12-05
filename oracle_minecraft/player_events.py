"""Bound the player events a recent-event reply can describe."""

from dataclasses import dataclass
import re


EVENT_TTL_MS = 10 * 60 * 1000
EVENT_LIMIT = 32
PLAYER = r"(?P<player>[A-Za-z0-9_]{1,16})"
QUESTIONS = (
    ("en", "join", rf"who joined(?: the server)? recently|did {PLAYER} join(?: the server)? recently"),
    ("en", "leave", rf"who left(?: the server)? recently|did {PLAYER} leave(?: the server)? recently"),
    ("es", "join", rf"qui[eé]n (?:entr[oó]|se conect[oó]) hace poco|{PLAYER} (?:entr[oó]|se conect[oó]) hace poco"),
    ("es", "leave", rf"qui[eé]n (?:sali[oó]|se desconect[oó]|se fue) hace poco|{PLAYER} (?:sali[oó]|se desconect[oó]|se fue) hace poco"),
)
EVENT_QUESTIONS = tuple(
    (language, kind, re.compile(pattern, re.IGNORECASE | re.ASCII))
    for language, kind, pattern in QUESTIONS
)
UNOBSERVED_QUESTIONS = {
    "en": re.compile(r"who died(?: on (?:this|the) server)?(?: recently)?", re.IGNORECASE),
    "es": re.compile(r"qui[eé]n muri[oó](?: en (?:este|el) servidor)?(?: hace poco)?", re.IGNORECASE),
}
UNCERTAINTY = {
    "en": "I couldn't confirm a recent event for that question.",
    "es": "No pude confirmar un evento reciente para esa pregunta.",
}


@dataclass(frozen=True)
class PlayerEvent:
    kind: str
    player: str
    epoch_ms: int


@dataclass(frozen=True)
class PlayerEventPrompt:
    language: str
    observed: PlayerEvent = None

    @property
    def uncertainty(self):
        return UNCERTAINTY[self.language]

    def reply_forms(self):
        player = self.observed.player
        if self.language == "es":
            verbs = (("se conectó", "entró al servidor") if self.observed.kind == "join"
                     else ("se desconectó", "salió del servidor"))
            return tuple(f"{player} {verb} hace poco." for verb in verbs)
        verb = "joined" if self.observed.kind == "join" else "left"
        return (f"{player} {verb} the server recently.", f"{player} recently {verb} the server.")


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

    def prompt(self, question, now_ms):
        self.expire(now_ms)
        question = " ".join(question.strip(" \t¿?!.").split())
        for language, kind, pattern in EVENT_QUESTIONS:
            match = pattern.fullmatch(question)
            if match:
                player = match["player"]
                candidates = (event for event in self.events.values()
                              if event.kind == kind and (player is None or event.player.casefold() == player.casefold()))
                return PlayerEventPrompt(language, max(candidates, key=lambda event: event.epoch_ms, default=None))
        for language, pattern in UNOBSERVED_QUESTIONS.items():
            if pattern.fullmatch(question):
                return PlayerEventPrompt(language)
        return None
