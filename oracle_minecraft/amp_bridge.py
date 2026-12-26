"""Run Oracle's public Minecraft bridge with bounded work and AMP reconnects."""

import argparse
import asyncio
from dataclasses import dataclass
import json
import os
from pathlib import Path
import signal
import stat
import time

from .amp import AMP_DELIVERY_MARGIN_S, AmpAdapter
from .amp_client import AmpClient, AmpError, POLL_S
from .chat import tellraw
from .conversation import RecentConversations, RoomChatBuffer
from .engine import MAX_PENDING
from .inference import Inference, InferenceError
from .knowledge import FactIndex, load_server_lore
from .player_events import PlayerEvent, RecentPlayerEvents, TOUGH_ADVANCEMENT_TIERS
from .roster import PlayerRoster
from .routing import addressed_question, detect_language, explicit_item_question, mentioned_question
from .server_log import ServerLogTailer


OUTBOX_LIMIT = 16
RECONNECT_MAX_S = 30
REPAIR_CONTEXT_LIMIT = 14
REPAIR_CONTEXT_TTL_S = 300
ONLINE_COUNT_TTL_S = 5
ONLINE_COUNT_QUERY_S = 1
INDIRECT_COOLDOWN_S = 5.0
NPC_INTERACT_COOLDOWN_S = 8.0
EVENT_REACTION_PLAYER_COOLDOWN_S = 60.0
EVENT_REACTION_GLOBAL_COOLDOWN_S = 20.0
MAX_PLAYERS = 14


@dataclass(frozen=True)
class OnlineCount:
    count: int
    observed_at: float  # Monotonic time of the observation, in the bridge loop's clock.


@dataclass
class RepairContext:
    item: str
    expires: float


def online_count_reply(snapshot, language, *, session_started, now):
    if (not isinstance(snapshot, OnlineCount) or type(snapshot.count) is not int
            or not 0 <= snapshot.count <= MAX_PLAYERS
            or type(snapshot.observed_at) not in (int, float)
            or not session_started <= snapshot.observed_at <= now
            or now - snapshot.observed_at >= ONLINE_COUNT_TTL_S):
        return ("No pude confirmar cuántos jugadores hay en línea." if language == "es"
                else "I couldn't confirm how many players are online.")
    count = snapshot.count
    if language == "es":
        return "Hay 1 jugador en línea." if count == 1 else f"Hay {count} jugadores en línea."
    return "There is 1 player online." if count == 1 else f"There are {count} players online."


def systemd_credential(path, status):
    directory = os.environ.get("CREDENTIALS_DIRECTORY")
    if (not directory or path != Path(directory) / "amp-password"
            or path.parent.parent != Path("/run/credentials")
            or status.st_uid != 0 or stat.S_IMODE(status.st_mode) not in (0o400, 0o440)):
        return False
    parent = path.parent.stat()
    return parent.st_uid == 0 and not parent.st_mode & 0o027


def read_credential(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as credential:
        status = os.fstat(credential.fileno())
        owner_only = status.st_uid == os.geteuid() and not status.st_mode & 0o077
        if not stat.S_ISREG(status.st_mode) or not (owner_only or systemd_credential(path, status)):
            raise ValueError("unsafe credential file")
        raw = credential.read(4097)
    if not 0 < len(raw) <= 4096:
        raise ValueError("invalid credential size")
    password = raw.decode("utf-8").rstrip("\r\n")
    if not password or any(char in password for char in "\r\n\x00"):
        raise ValueError("invalid credential contents")
    return password


def report(**event):
    print(json.dumps({"oracle": event}), flush=True)


async def serve_session(client, inference, emit, *, poll_s=POLL_S, repair_context=False,
                        online_count_source=None, player_event_types=None, conversation_context=False,
                        conversation_ttl_s=None, server_log_path=None, mention_anywhere=False, room_chat=False,
                        roster_paths=(), server_lore_path=None, event_reactions=False,
                        event_reaction_player_cooldown_s=EVENT_REACTION_PLAYER_COOLDOWN_S,
                        event_reaction_global_cooldown_s=EVENT_REACTION_GLOBAL_COOLDOWN_S):
    """Drain the backlog and serve fresh chat with an optional online count source."""
    loop = asyncio.get_running_loop()
    session_started = loop.time()
    player_roster = PlayerRoster(roster_paths) if roster_paths else None
    fact_index = FactIndex(lore_entries=load_server_lore(server_lore_path)) if server_lore_path is not None else None
    log_tailer = None
    if server_log_path is not None:
        log_tailer = ServerLogTailer(server_log_path)
        log_tailer.open_at_end()
    async for _ in client.events():
        pass
    event_options = {"player_event_types": player_event_types} if player_event_types is not None else {}
    recent_events = RecentPlayerEvents(int(time.time() * 1000)) if (event_options or log_tailer is not None) else None
    if conversation_context:
        recent_conversations = (
            RecentConversations() if conversation_ttl_s is None else RecentConversations(ttl_s=conversation_ttl_s)
        )
    else:
        recent_conversations = None
    room_buffer = (
        RoomChatBuffer(ttl_s=conversation_ttl_s) if (room_chat and conversation_ttl_s is not None)
        else (RoomChatBuffer() if room_chat else None)
    )
    outbox = asyncio.Queue(maxsize=OUTBOX_LIMIT)
    repair_items = {}
    npc_interacted_at = {}
    event_reacted_at = {}
    last_event_reaction_at = -event_reaction_global_cooldown_s
    last_indirect_at = -INDIRECT_COOLDOWN_S

    def send(player, text, deadline, prompt=None, *, count_language=None):
        try:
            outbox.put_nowait((player, text, deadline, prompt, count_language))
        except asyncio.QueueFull:
            return False
        return True

    def send_online_count(player, language, deadline):
        return send(player, None, deadline, count_language=language)

    async def publish():
        while True:
            player, text, deadline, prompt, count_language = await outbox.get()
            if loop.time() >= deadline:
                emit(event="bridge_reply_expired")
                continue
            if count_language is not None:
                snapshot = await online_count_source(deadline)
                if loop.time() >= deadline:
                    emit(event="bridge_reply_expired")
                    continue
                text = online_count_reply(snapshot, count_language, session_started=session_started, now=loop.time())
            payload = {"message": tellraw(player, text, public=True)}
            # A failed acknowledgment is ambiguous. Never retry the same command.
            await client.reply(payload, deadline)
            acknowledged_at = loop.time()
            if recent_conversations is not None and prompt is not None and acknowledged_at < deadline:
                recent_conversations.acknowledge(player, prompt.conversation, prompt.question, text, acknowledged_at,
                                                 reviewed_topic=prompt.reviewed_topic)
            if room_buffer is not None and acknowledged_at < deadline:
                room_buffer.record("Oracle", text, acknowledged_at)
            if prompt is not None and prompt.repair_token is not None and acknowledged_at < deadline:
                player_key = player.casefold()
                context = repair_items.get(player_key)
                if context is prompt.repair_token:
                    item, _ = explicit_item_question(prompt.question)
                    context.item = item or prompt.repair_subject
                    if context.item:
                        context.expires = acknowledged_at + REPAIR_CONTEXT_TTL_S
                    else:
                        repair_items.pop(player_key)
            emit(event="bridge_reply_acknowledged")

    def player_language(player_key, room_snapshot, now):
        for speaker, line in reversed(room_snapshot):
            if speaker.casefold() == player_key:
                return detect_language(line)
        if recent_conversations is not None:
            slot = recent_conversations.slots.get(player_key)
            if slot is not None and slot.expires > now and slot.exchanges:
                return detect_language(slot.exchanges[-1].question)
        return "es"

    adapter = AmpAdapter(inference, None, emit, send_reply=send, public_chat=True,
                         send_tracked_reply=send if repair_context or conversation_context else None,
                         send_online_count=send_online_count if online_count_source is not None else None,
                         recent_events=recent_events, recent_conversations=recent_conversations,
                         repair_context=repair_context, mention_anywhere=mention_anywhere,
                         fact_index=fact_index, player_roster=player_roster)
    publisher = asyncio.create_task(publish())
    emit(event="bridge_listening", audience="public", deadline_s=adapter.oracle.deadline_s)
    try:
        while True:
            if publisher.done():
                publisher.result()
            if log_tailer is not None and recent_events is not None:
                try:
                    log_now_ms = int(time.time() * 1000)
                    for log_event in log_tailer.poll(log_now_ms):
                        if log_event.kind == "npc_interact":
                            now = loop.time()
                            player_key = log_event.player.casefold()
                            last_click = npc_interacted_at.get(player_key)
                            if last_click is not None and now - last_click < NPC_INTERACT_COOLDOWN_S:
                                emit(event="bridge_npc_interact_cooldown")
                                continue
                            if outbox.qsize() >= OUTBOX_LIMIT - 2 * MAX_PENDING:
                                emit(event="bridge_request_not_admitted")
                                continue
                            room_snapshot = room_buffer.snapshot(now) if room_buffer is not None else ()
                            click_lang = player_language(player_key, room_snapshot, now)
                            if adapter.submit_npc_interact(
                                log_event.player, log_event.epoch_ms,
                                language=click_lang, room_chat=room_snapshot,
                            ):
                                npc_interacted_at.pop(player_key, None)
                                if len(npc_interacted_at) >= MAX_PLAYERS:
                                    npc_interacted_at.pop(next(iter(npc_interacted_at)))
                                npc_interacted_at[player_key] = now
                                emit(event="bridge_npc_interact_admitted", language=click_lang)
                        else:
                            recent_events.record(log_event, log_now_ms)
                            is_reactable = (
                                log_event.kind == "death"
                                or (log_event.kind == "advancement" and log_event.tier in TOUGH_ADVANCEMENT_TIERS)
                            )
                            if event_reactions and is_reactable:
                                now = loop.time()
                                player_key = log_event.player.casefold()
                                last_player = event_reacted_at.get(player_key)
                                if (
                                    now - last_event_reaction_at < event_reaction_global_cooldown_s
                                    or (last_player is not None and now - last_player < event_reaction_player_cooldown_s)
                                ):
                                    emit(event="bridge_event_reaction_cooldown", kind=log_event.kind)
                                    continue
                                if outbox.qsize() >= OUTBOX_LIMIT - 2 * MAX_PENDING:
                                    emit(event="bridge_request_not_admitted")
                                    continue
                                room_snapshot = room_buffer.snapshot(now) if room_buffer is not None else ()
                                react_lang = player_language(player_key, room_snapshot, now)
                                if adapter.submit_event_reaction(log_event, language=react_lang):
                                    event_reacted_at.pop(player_key, None)
                                    if len(event_reacted_at) >= MAX_PLAYERS:
                                        event_reacted_at.pop(next(iter(event_reacted_at)))
                                    event_reacted_at[player_key] = now
                                    last_event_reaction_at = now
                                    emit(
                                        event="bridge_event_reaction_admitted",
                                        kind=log_event.kind,
                                        tier=log_event.tier,
                                        language=react_lang,
                                    )
                except (OSError, ValueError):
                    emit(event="bridge_server_log_unavailable")
            async for event in client.events(**event_options):
                if publisher.done():
                    publisher.result()
                if isinstance(event, PlayerEvent):
                    if recent_events is not None:
                        recent_events.record(event, int(time.time() * 1000))
                    continue
                if mention_anywhere:
                    question, is_direct = mentioned_question(event.contents)
                else:
                    question, is_direct = addressed_question(event.contents), True
                now = loop.time()
                room_snapshot = room_buffer.snapshot(now) if room_buffer is not None else ()
                if room_buffer is not None:
                    room_buffer.record(event.player, event.contents, now)
                if not question:
                    continue
                if not is_direct and now - last_indirect_at < INDIRECT_COOLDOWN_S:
                    emit(event="bridge_indirect_cooldown")
                    continue
                language = detect_language(question)
                if outbox.qsize() >= OUTBOX_LIMIT - 2 * MAX_PENDING:
                    emit(event="bridge_request_not_admitted")
                    continue
                player_key = event.player.casefold()
                context = repair_items.get(player_key)
                if context is not None and context.expires <= now:
                    repair_items.pop(player_key, None)
                    context = None
                explicit_item, _ = explicit_item_question(question) if repair_context else (None, None)
                if explicit_item:
                    # The new question supersedes the old item even if generation later abstains.
                    context = RepairContext(None, now + adapter.oracle.deadline_s)
                if adapter.submit_event(event, repair_item=context.item if context else None,
                                        repair_token=context, room_chat=room_snapshot):
                    if not is_direct:
                        last_indirect_at = now
                    if explicit_item:
                        repair_items.pop(player_key, None)
                        if len(repair_items) >= REPAIR_CONTEXT_LIMIT:
                            repair_items.pop(next(iter(repair_items)))
                        repair_items[player_key] = context
                    emit(event="bridge_admitted", language=language, direct=is_direct)

            await asyncio.sleep(poll_s)
            now = loop.time()
            repair_items = {player: entry for player, entry in repair_items.items() if entry.expires > now}
            npc_interacted_at = {
                player: clicked for player, clicked in npc_interacted_at.items()
                if now - clicked < NPC_INTERACT_COOLDOWN_S
            }
            event_reacted_at = {
                player: reacted for player, reacted in event_reacted_at.items()
                if now - reacted < event_reaction_player_cooldown_s
            }
            if recent_events is not None:
                recent_events.expire(int(time.time() * 1000))
            if recent_conversations is not None:
                recent_conversations.expire(now)
            if room_buffer is not None:
                room_buffer.expire(now)
    finally:
        if log_tailer is not None:
            log_tailer.close()
        publisher.cancel()
        await adapter.close()
        await asyncio.gather(publisher, return_exceptions=True)


async def run_bridge(client, inference, username, password, emit, *, reconnect_s=1.0, poll_s=POLL_S,
                     repair_context=False, online_count_source=None, online_count=False, player_event_types=None,
                     conversation_context=False, conversation_ttl_s=None, server_log_path=None,
                     mention_anywhere=False, room_chat=False, roster_paths=(), server_lore_path=None,
                     event_reactions=False):
    """Reconnect without replaying console history or in-flight sends."""
    delay = reconnect_s
    loop = asyncio.get_running_loop()

    async def read_amp_count(deadline):
        started = loop.time()
        budget = min(ONLINE_COUNT_QUERY_S, deadline - AMP_DELIVERY_MARGIN_S - started)
        if budget <= 0:
            return None
        try:
            count = await asyncio.wait_for(client.online_count(started + budget), budget)
        except (AmpError, asyncio.TimeoutError):
            emit(event="bridge_online_count_unavailable")
            return None
        if count is None:
            emit(event="bridge_online_count_unavailable")
            return None
        return OnlineCount(count, started)

    if online_count:
        online_count_source = read_amp_count
    while True:
        listening_since = None
        stage = "amp_login"
        try:
            await client.login(username, password=password)
            listening_since = loop.time()
            stage = "amp_session"
            await serve_session(client, inference, emit, poll_s=poll_s, repair_context=repair_context,
                                online_count_source=online_count_source, player_event_types=player_event_types,
                                conversation_context=conversation_context, conversation_ttl_s=conversation_ttl_s,
                                server_log_path=server_log_path, mention_anywhere=mention_anywhere,
                                room_chat=room_chat, roster_paths=roster_paths,
                                server_lore_path=server_lore_path, event_reactions=event_reactions)
        except (AmpError, InferenceError, OSError, asyncio.TimeoutError) as error:
            if stage == "amp_login" and isinstance(error, AmpError) and str(error) in {
                "amp_login_failed", "amp_auth_or_permission", "amp_request_rejected",
            }:
                raise AmpError("bridge_credentials_rejected") from error
            reason = str(error) if isinstance(error, AmpError) else type(error).__name__
            emit(event="bridge_disconnected", stage=stage, reason=reason)
        finally:
            try:
                await client.logout()
            except AmpError:
                emit(event="bridge_logout_failed")
        if listening_since is not None and loop.time() - listening_since >= RECONNECT_MAX_S:
            delay = reconnect_s
        emit(event="bridge_reconnecting", delay_s=delay)
        await asyncio.sleep(delay)
        delay = min(RECONNECT_MAX_S, 2 * delay)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--amp-url", required=True, help="direct Minecraft AMP instance loopback origin")
    parser.add_argument("--username", required=True, help="approved instance-scoped AMP account")
    parser.add_argument("--credential-file", type=Path, required=True, help="private AMP password file")
    parser.add_argument("--inference-socket", type=Path, required=True, help="private inference forward")
    parser.add_argument("--repair-context", action="store_true", help="enable the experimental item follow-up context")
    parser.add_argument("--online-count", action="store_true", help="answer online count questions using AMP status")
    parser.add_argument("--conversation-context", action=argparse.BooleanOptionalAction, default=True,
                        help="keep bounded recent conversation context per player (default: enabled)")
    parser.add_argument("--conversation-ttl", type=int, default=None, help="conversation context TTL in seconds (60-900)")
    parser.add_argument("--cache-prompt", action=argparse.BooleanOptionalAction, default=True,
                        help="allow llama-server KV prompt-prefix caching (default: enabled)")
    parser.add_argument("--server-log", type=Path, default=None,
                        help="optional read-only vanilla logs/latest.log path for recent event awareness")
    parser.add_argument("--roster-file", action="append", type=Path, default=[],
                        help="optional read-only whitelist.json or usercache.json path (repeatable)")
    parser.add_argument("--server-lore", type=Path, default=None,
                        help="optional read-only owner-maintained server-lore.json path")
    parser.add_argument("--mention-anywhere", action=argparse.BooleanOptionalAction, default=True,
                        help="reply whenever Oracle's name is mentioned in chat (default: enabled)")
    parser.add_argument("--room-chat", action=argparse.BooleanOptionalAction, default=True,
                        help="keep a tiny RAM-only buffer of recent public chat for context (default: enabled)")
    parser.add_argument("--event-reactions", action=argparse.BooleanOptionalAction, default=True,
                        help="react in character to player deaths and tough advancements from --server-log (default: enabled)")
    args = parser.parse_args()
    if args.conversation_ttl is not None and not 60 <= args.conversation_ttl <= 900:
        report(event="bridge_configuration_invalid", stage="arguments", error="ValueError")
        return 78
    if args.server_log is not None:
        try:
            probe_tailer = ServerLogTailer(args.server_log)
            probe_tailer.open_at_end()
            probe_tailer.close()
        except (OSError, ValueError) as error:
            report(event="bridge_configuration_invalid", stage="server_log", error=type(error).__name__)
            return 78
    if args.roster_file:
        try:
            PlayerRoster(args.roster_file)
        except (OSError, ValueError, UnicodeDecodeError) as error:
            report(event="bridge_configuration_invalid", stage="roster", error=type(error).__name__)
            return 78
    if args.server_lore is not None:
        try:
            load_server_lore(args.server_lore)
        except (OSError, ValueError, UnicodeDecodeError) as error:
            report(event="bridge_configuration_invalid", stage="server_lore", error=type(error).__name__)
            return 78
    try:
        password = read_credential(args.credential_file)
    except (OSError, ValueError) as error:
        report(event="bridge_configuration_invalid", stage="credential", error=type(error).__name__)
        return 78
    try:
        client = AmpClient(args.amp_url, None)
        if not client.origin.startswith("http://"):
            raise ValueError("expected loopback HTTP")
        inference = Inference(args.inference_socket, cache_prompt=args.cache_prompt)
    except (OSError, ValueError) as error:
        report(event="bridge_configuration_invalid", stage="endpoints", error=type(error).__name__)
        return 78

    async def run():
        task = asyncio.current_task()
        loop = asyncio.get_running_loop()
        loop.add_signal_handler(signal.SIGTERM, task.cancel)
        try:
            await run_bridge(client, inference, args.username, password, report,
                             repair_context=args.repair_context, online_count=args.online_count,
                             conversation_context=args.conversation_context,
                             conversation_ttl_s=args.conversation_ttl,
                             server_log_path=args.server_log,
                             mention_anywhere=args.mention_anywhere,
                             room_chat=args.room_chat,
                             roster_paths=tuple(args.roster_file),
                             server_lore_path=args.server_lore,
                             event_reactions=args.event_reactions)
        except asyncio.CancelledError:
            return 0
        except AmpError as error:
            report(event="bridge_configuration_invalid", reason=str(error))
            return 78
        finally:
            loop.remove_signal_handler(signal.SIGTERM)

    try:
        return asyncio.run(run())
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
