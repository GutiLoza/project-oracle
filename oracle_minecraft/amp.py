"""Connect AMP console events to Oracle through caller-supplied I/O."""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import partial
import hashlib
import json
import re
import time

from .chat import PLAYER_NAME, tellraw
from .engine import Oracle
from .player_events import PlayerEvent
from .routing import addressed_question, detect_language, mentioned_question, online_count_language


AMP_DATE = re.compile(r"/Date\(([0-9]{1,15})\)/")
AMP_UTC_DATE = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})(?:\.([0-9]{1,7}))?Z")
MAX_FRAME_LENGTH = 16_384
MAX_CHAT_CHARS = 256
MAX_RECENT_EVENTS = 256
AMP_DELIVERY_MARGIN_S = 0.5


@dataclass(frozen=True)
class ChatEvent:
    player: str
    contents: str
    epoch_ms: int


def parse_chat_event(frame):
    if not isinstance(frame, (str, bytes)) or len(frame) > MAX_FRAME_LENGTH:
        return None
    try:
        envelope = json.loads(frame)
    except (UnicodeError, ValueError, RecursionError):
        return None
    if not isinstance(envelope, dict) or envelope.get("Message") != "ConsoleEntry":
        return None
    return parse_chat_fields(envelope.get("Parameters"))


def amp_epoch_ms(timestamp):
    raw = AMP_DATE.fullmatch(timestamp)
    if raw:
        return int(raw[1])
    utc = AMP_UTC_DATE.fullmatch(timestamp)
    if not utc:
        return None
    # The WebSocket uses the JSON date wrapper. Polling emits ISO UTC, with
    # up to seven fractional digits that older Python versions may reject.
    try:
        second = datetime.strptime(utc[1], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return int(second.timestamp()) * 1000 + int((utc[2] or "").ljust(3, "0")[:3])


def parse_chat_fields(fields):
    """Validate the common fields in AMP console deltas and live chat frames."""
    if not isinstance(fields, dict) or fields.get("Type") != "Chat":
        return None
    player = fields.get("Source")
    contents = fields.get("Contents")
    timestamp = fields.get("Timestamp")
    if (
        not isinstance(player, str)
        or not PLAYER_NAME.fullmatch(player)
        or not isinstance(contents, str)
        or not 0 < len(contents) <= MAX_CHAT_CHARS
        or any(char in contents for char in "\r\n\x00")
        or not isinstance(timestamp, str)
    ):
        return None
    stamp = amp_epoch_ms(timestamp)
    if stamp is None:
        return None
    return ChatEvent(player, contents, stamp)


def parse_player_event(fields, event_types):
    """Accept a structured event only with an explicitly supplied type mapping."""
    if not isinstance(fields, dict):
        return None
    event_type = fields.get("Type")
    if not isinstance(event_type, str) or event_type == "Chat":
        return None
    kind = event_types.get(event_type)
    if kind not in ("join", "leave"):
        return None
    player, timestamp = fields.get("Source"), fields.get("Timestamp")
    if not isinstance(player, str) or not PLAYER_NAME.fullmatch(player) or not isinstance(timestamp, str):
        return None
    stamp = amp_epoch_ms(timestamp)
    return PlayerEvent(kind, player, stamp) if stamp is not None else None


class AmpAdapter:
    """Accept frames from one verified instance and emit literal AMP reply payloads.

    The caller owns the authenticated connection. Its publisher accepts an AMP
    reply payload and a monotonic delivery deadline, and returns whether it
    accepted the payload without blocking.
    """

    def __init__(self, inference, publish, report, *, wall_clock=time.time, session_lines=None, send_reply=None,
                 send_tracked_reply=None, send_online_count=None, recent_events=None, recent_conversations=None,
                 repair_context=False, public_chat=False, mention_anywhere=False, fact_index=None, player_roster=None):
        self.publish = publish
        self.report = report
        self.wall_clock = wall_clock
        self.started_ms = int(wall_clock() * 1000)
        self.recent = {}
        self.send_online_count = send_online_count
        self.recent_events = recent_events
        self.recent_conversations = recent_conversations
        self.mention_anywhere = mention_anywhere
        self.oracle = Oracle(inference, send_reply if send_reply is not None else self.send, report,
                             delivery_margin_s=AMP_DELIVERY_MARGIN_S,
                             session_lines=session_lines, send_tracked_reply=send_tracked_reply, repair_context=repair_context,
                             public_chat=public_chat, fact_index=fact_index, player_roster=player_roster)

    def send(self, player, text, deadline):
        return self.publish({"message": tellraw(player, text)}, deadline)

    def submit(self, frame):
        self.submit_event(parse_chat_event(frame))

    def submit_event(self, event, *, repair_item=None, repair_token=None, room_chat=()):
        if self.oracle.closed:
            return False
        received = asyncio.get_running_loop().time()
        now_ms = self.wall_clock() * 1000
        if not event:
            return False
        if self.mention_anywhere:
            question, is_direct = mentioned_question(event.contents)
        else:
            question, is_direct = addressed_question(event.contents), True
        if not question:
            return False

        age = (now_ms - event.epoch_ms) / 1000
        if event.epoch_ms < self.started_ms or not 0 <= age < self.oracle.deadline_s:
            self.report(event="amp_timestamp_rejected")
            return False

        self.recent = {key: end for key, end in self.recent.items() if end > received}
        fields = json.dumps([event.player.casefold(), event.epoch_ms, event.contents])
        fingerprint = hashlib.blake2s(fields.encode()).digest()
        if fingerprint in self.recent:
            self.report(event="amp_duplicate")
            return False
        if len(self.recent) >= MAX_RECENT_EVENTS:
            self.report(event="amp_replay_buffer_full")
            return False

        started = received - age
        deadline = started + self.oracle.deadline_s
        self.recent[fingerprint] = deadline
        if self.send_online_count is not None:
            language = online_count_language(question)
            if language:
                return self.send_online_count(event.player, language, deadline)
        event_prompt = self.recent_events.prompt(question, int(now_ms)) if self.recent_events is not None else None
        server_events = ""
        if event_prompt is None and self.recent_events is not None:
            server_events = self.recent_events.recent_summary(int(now_ms), detect_language(question))
        begin_conversation = None
        if self.recent_conversations is not None and (
            event_prompt is None or (event_prompt.observed is not None and event_prompt.observed.kind == "death")
        ):
            begin_conversation = partial(self.recent_conversations.begin, event.player, question, received, deadline)
        self.oracle.submit(
            event.player, event.contents, started, repair_item=repair_item, repair_token=repair_token,
            event_prompt=event_prompt, begin_conversation=begin_conversation,
            question_override=None if is_direct else question,
            indirect_mention=not is_direct,
            room_chat=room_chat,
            server_events=server_events,
        )
        return True

    def submit_npc_interact(self, player, epoch_ms, *, language="es", room_chat=()):
        if self.oracle.closed or not isinstance(player, str) or not PLAYER_NAME.fullmatch(player):
            return False
        received = asyncio.get_running_loop().time()
        now_ms = self.wall_clock() * 1000
        age = (now_ms - epoch_ms) / 1000
        if epoch_ms < self.started_ms or not 0 <= age < self.oracle.deadline_s:
            self.report(event="amp_timestamp_rejected")
            return False
        lang = "en" if language == "en" else "es"
        greeting = "Hey Oracle!" if lang == "en" else "¡Hola Oracle!"
        self.recent = {key: end for key, end in self.recent.items() if end > received}
        fields = json.dumps(["npc_interact", player.casefold(), epoch_ms])
        fingerprint = hashlib.blake2s(fields.encode()).digest()
        if fingerprint in self.recent:
            self.report(event="amp_duplicate")
            return False
        if len(self.recent) >= MAX_RECENT_EVENTS:
            self.report(event="amp_replay_buffer_full")
            return False
        started = received - age
        deadline = started + self.oracle.deadline_s
        server_events = (
            self.recent_events.recent_summary(int(now_ms), lang)
            if self.recent_events is not None else ""
        )
        begin_conversation = (
            partial(self.recent_conversations.begin, player, greeting, received, deadline)
            if self.recent_conversations is not None else None
        )
        admitted = self.oracle.submit(
            player, greeting, started,
            begin_conversation=begin_conversation,
            question_override=greeting,
            language_override=lang,
            room_chat=room_chat,
            server_events=server_events,
            npc_interact=True,
        )
        if admitted:
            self.recent[fingerprint] = deadline
        return admitted

    def submit_event_reaction(self, event, *, language="es"):
        if self.oracle.closed or not isinstance(event, PlayerEvent):
            return False
        if not isinstance(event.player, str) or not PLAYER_NAME.fullmatch(event.player):
            return False
        if event.kind == "death":
            reaction = "death"
        elif event.kind == "advancement" and event.tier in ("challenge", "goal"):
            reaction = f"advancement_{event.tier}"
        else:
            return False
        received = asyncio.get_running_loop().time()
        now_ms = self.wall_clock() * 1000
        age = (now_ms - event.epoch_ms) / 1000
        if event.epoch_ms < self.started_ms or not 0 <= age < self.oracle.deadline_s:
            self.report(event="amp_timestamp_rejected")
            return False
        lang = "en" if language == "en" else "es"
        self.recent = {key: end for key, end in self.recent.items() if end > received}
        fields = json.dumps(["event_reaction", reaction, event.player.casefold(), event.epoch_ms, event.detail])
        fingerprint = hashlib.blake2s(fields.encode()).digest()
        if fingerprint in self.recent:
            self.report(event="amp_duplicate")
            return False
        if len(self.recent) >= MAX_RECENT_EVENTS:
            self.report(event="amp_replay_buffer_full")
            return False
        started = received - age
        deadline = started + self.oracle.deadline_s
        if reaction == "death":
            cause = f" ({event.detail})" if event.detail else ""
            if lang == "es":
                fact = f"Evento verificado del servidor: {event.player} murió{cause}."
                trigger = f"{event.player} acaba de morir{cause}."
            else:
                fact = f"Verified server event: {event.player} died{cause}."
                trigger = f"{event.player} just died{cause}."
        else:
            title = f" [{event.detail}]" if event.detail else ""
            if lang == "es":
                verb = "completó el desafío" if event.tier == "challenge" else "alcanzó la meta"
                fact = f"Evento verificado del servidor: {event.player} {verb}{title}."
                trigger = f"{event.player} {verb}{title}."
            else:
                verb = "completed the challenge" if event.tier == "challenge" else "reached the goal"
                fact = f"Verified server event: {event.player} {verb}{title}."
                trigger = f"{event.player} {verb}{title}."
        admitted = self.oracle.submit(
            event.player, trigger, started,
            event_prompt=fact,
            question_override=trigger,
            language_override=lang,
            event_reaction=reaction,
        )
        if admitted:
            self.recent[fingerprint] = deadline
        return admitted

    async def close(self):
        await self.oracle.close()
        self.recent.clear()
        if self.recent_conversations is not None:
            self.recent_conversations.slots.clear()
