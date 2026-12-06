"""Keep a short, acknowledged Oracle conversation in memory per player."""

from dataclasses import dataclass, field
import re

from .reference import normalize_question


EXCHANGE_LIMIT = 14
EXCHANGE_TTL_S = 600
EXCHANGE_TEXT_LIMIT = 256
EXCHANGES_PER_PLAYER = 2
ROOM_MESSAGE_LIMIT = 8
ROOM_TEXT_LIMIT = 160
FOLLOWUP = re.compile(
    r"(?:and )?why(?: is that)?|(?:can|could) you (?:explain that|give me an example)|tell me more|"
    r"(?:y )?(?:eso )?por que(?: es eso)?|(?:me (?:podes|puedes) explicar|explicame) eso|"
    r"(?:me das|dame) un ejemplo|(?:contame|cuentame) mas"
)
TOPIC_CHANGE = re.compile(r"(?:cambio de tema|otra cosa|changing the subject|new topic)(?: |$)")
CLARIFICATION = {"es": "¿A qué te referís?", "en": "What are you referring to?"}


@dataclass(frozen=True, repr=False)
class Exchange:
    question: str
    reply: str
    expires: float
    reviewed_topic: str = ""


@dataclass
class ConversationSlot:
    expires: float
    exchanges: tuple[Exchange, ...] = field(default=(), repr=False)


@dataclass(frozen=True)
class ConversationTurn:
    slot: ConversationSlot = field(repr=False)
    followup: bool = False
    history: tuple[Exchange, ...] = field(default=(), repr=False)

    @property
    def previous(self):
        return self.history[-1] if self.history else None


@dataclass(frozen=True, repr=False)
class RoomMessage:
    player: str
    text: str
    expires: float


class RoomChatBuffer:
    """Keep a tiny, RAM-only window of recent public server chat for context."""

    def __init__(self, *, limit=ROOM_MESSAGE_LIMIT, ttl_s=EXCHANGE_TTL_S):
        self.limit = limit
        self.ttl_s = ttl_s
        self.messages = []

    def expire(self, now):
        self.messages = [msg for msg in self.messages if msg.expires > now]

    def record(self, player, text, now):
        self.expire(now)
        cleaned = " ".join(text.split())[:ROOM_TEXT_LIMIT]
        if not cleaned:
            return
        self.messages.append(RoomMessage(player, cleaned, now + self.ttl_s))
        if len(self.messages) > self.limit:
            self.messages = self.messages[-self.limit:]

    def snapshot(self, now):
        self.expire(now)
        return tuple((msg.player, msg.text) for msg in self.messages)

    def clear(self):
        self.messages.clear()


class RecentConversations:
    def __init__(self, *, ttl_s=EXCHANGE_TTL_S):
        self.ttl_s = ttl_s
        self.slots = {}

    def expire(self, now):
        self.slots = {key: slot for key, slot in self.slots.items() if slot.expires > now}
        for slot in self.slots.values():
            slot.exchanges = tuple(exchange for exchange in slot.exchanges if exchange.expires > now)

    def begin(self, player, question, now, deadline):
        key = player.casefold()
        self.expire(now)
        previous = self.slots.pop(key, None)
        if len(self.slots) >= EXCHANGE_LIMIT:
            self.slots.pop(next(iter(self.slots)))
        slot = self.slots[key] = ConversationSlot(deadline)
        normalized = normalize_question(question)
        followup = FOLLOWUP.fullmatch(normalized) is not None
        history = previous.exchanges if previous is not None and not TOPIC_CHANGE.match(normalized) else ()
        return ConversationTurn(slot, followup, history)

    def acknowledge(self, player, turn, question, reply, now, *, reviewed_topic=""):
        key = player.casefold()
        slot = self.slots.get(key)
        if turn is not None and slot is turn.slot and now < slot.expires:
            slot.expires = now + self.ttl_s
            exchange = Exchange(question[:EXCHANGE_TEXT_LIMIT], reply[:EXCHANGE_TEXT_LIMIT], slot.expires, reviewed_topic)
            recent = tuple(exchange for exchange in turn.history if exchange.expires > now)
            slot.exchanges = (*recent, exchange)[-EXCHANGES_PER_PLAYER:]
            # Refresh eviction order according to delivery, even if requests queued out of order.
            self.slots[key] = self.slots.pop(key)
