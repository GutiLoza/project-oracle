"""Keep one acknowledged, in-memory Oracle exchange per player."""

from dataclasses import dataclass, field
import re

from .reference import normalize_question


EXCHANGE_LIMIT = 14
EXCHANGE_TTL_S = 300
EXCHANGE_TEXT_LIMIT = 256
FOLLOWUP = re.compile(
    r"(?:and )?why(?: is that)?|(?:can|could) you (?:explain that|give me an example)|tell me more|"
    r"(?:y )?(?:eso )?por que(?: es eso)?|(?:me (?:podes|puedes) explicar|explicame) eso|"
    r"(?:me das|dame) un ejemplo|(?:contame|cuentame) mas"
)
CLARIFICATION = {"es": "¿A qué te referís?", "en": "What are you referring to?"}


@dataclass(frozen=True, repr=False)
class Exchange:
    question: str
    reply: str


@dataclass
class ConversationSlot:
    expires: float
    exchange: Exchange = field(default=None, repr=False)


@dataclass(frozen=True)
class ConversationTurn:
    slot: ConversationSlot = field(repr=False)
    followup: bool = False
    previous: Exchange = field(default=None, repr=False)


class RecentConversations:
    def __init__(self):
        self.slots = {}

    def expire(self, now):
        self.slots = {key: slot for key, slot in self.slots.items() if slot.expires > now}

    def begin(self, player, question, now, deadline):
        key = player.casefold()
        self.expire(now)
        previous = self.slots.pop(key, None)
        if len(self.slots) >= EXCHANGE_LIMIT:
            self.slots.pop(next(iter(self.slots)))
        slot = self.slots[key] = ConversationSlot(deadline)
        followup = FOLLOWUP.fullmatch(normalize_question(question)) is not None
        return ConversationTurn(slot, followup, previous.exchange if followup and previous is not None else None)

    def acknowledge(self, player, turn, question, reply, now):
        key = player.casefold()
        slot = self.slots.get(key)
        if turn is not None and slot is turn.slot and now < slot.expires:
            slot.exchange = Exchange(question[:EXCHANGE_TEXT_LIMIT], reply[:EXCHANGE_TEXT_LIMIT])
            slot.expires = now + EXCHANGE_TTL_S
            # Refresh eviction order according to delivery, even if requests queued out of order.
            self.slots[key] = self.slots.pop(key)
