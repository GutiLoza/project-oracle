"""Run Oracle's public Minecraft bridge with bounded work and AMP reconnects."""

import argparse
import asyncio
from collections import deque
from dataclasses import dataclass
import os
from pathlib import Path
import signal
import stat
import time

from .amp import AMP_DELIVERY_MARGIN_S, AmpAdapter
from .amp_pilot import AmpClient, AmpError, PLAYTEST_REQUESTS, POLL_S, SESSION_LINE_BATCH_S, report
from .chat import tellraw
from .conversation import RecentConversations
from .engine import MAX_PENDING
from .inference import Inference, InferenceError
from .player_events import PlayerEvent, RecentPlayerEvents
from .routing import addressed_question, detect_language, explicit_item_question


LANGUAGES = ("es", "en")
OUTBOX_LIMIT = 16
RECONNECT_MAX_S = 30
REFILL_RETRY_S = 30
REPAIR_CONTEXT_LIMIT = 14
REPAIR_CONTEXT_TTL_S = 300
ONLINE_COUNT_TTL_S = 5
ONLINE_COUNT_QUERY_S = 1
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


async def refill(inference, pools, language):
    loop = asyncio.get_running_loop()
    pool = pools[language, "fallback"]
    candidates = await inference.session_lines(
        language, "fallback", PLAYTEST_REQUESTS - len(pool), loop.time() + SESSION_LINE_BATCH_S,
    )
    seen = {text.casefold() for text in pool}
    for text in candidates:
        if text.casefold() not in seen and len(pool) < PLAYTEST_REQUESTS:
            seen.add(text.casefold())
            pool.append(text)


async def serve_session(client, inference, pools, emit, *, poll_s=POLL_S, repair_context=False,
                        online_count_source=None, player_event_types=None, conversation_context=False):
    """Drain the backlog and serve fresh chat with an optional online count source."""
    loop = asyncio.get_running_loop()
    session_started = loop.time()
    async for _ in client.events():
        pass
    event_options = {"player_event_types": player_event_types} if player_event_types is not None else {}
    recent_events = RecentPlayerEvents(int(time.time() * 1000)) if event_options else None
    recent_conversations = RecentConversations() if conversation_context else None
    outbox = asyncio.Queue(maxsize=OUTBOX_LIMIT)
    pending_languages = {}
    repair_items = {}
    refill_task = None
    refill_after = 0.0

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
                recent_conversations.acknowledge(player, prompt.conversation, prompt.question, text, acknowledged_at)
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

    adapter = AmpAdapter(inference, None, emit, session_lines=pools, send_reply=send,
                         send_generated=send if repair_context or conversation_context else None,
                         send_online_count=send_online_count if online_count_source is not None else None,
                         recent_events=recent_events, recent_conversations=recent_conversations,
                         repair_context=repair_context)
    publisher = asyncio.create_task(publish())
    emit(event="bridge_listening", audience="public", deadline_s=adapter.oracle.deadline_s)
    try:
        while True:
            if publisher.done():
                publisher.result()
            if refill_task is not None and refill_task.done():
                try:
                    refill_task.result()
                except (InferenceError, OSError, asyncio.TimeoutError):
                    emit(event="bridge_fallback_refill_failed")
                refill_task = None
            async for event in client.events(**event_options):
                if publisher.done():
                    publisher.result()
                if isinstance(event, PlayerEvent):
                    if recent_events is not None:
                        recent_events.record(event, int(time.time() * 1000))
                    continue
                question = addressed_question(event.contents)
                if not question:
                    continue
                language = detect_language(question)
                reserved = sum(active_language == language for active_language in pending_languages.values())
                if len(pools[language, "fallback"]) <= reserved or outbox.qsize() >= OUTBOX_LIMIT - 2 * MAX_PENDING:
                    emit(event="bridge_request_not_admitted")
                    continue
                if refill_task is not None:
                    refill_task.cancel()
                    await asyncio.gather(refill_task, return_exceptions=True)
                    refill_task = None
                player_key = event.player.casefold()
                now = loop.time()
                context = repair_items.get(player_key)
                if context is not None and context.expires <= now:
                    repair_items.pop(player_key, None)
                    context = None
                explicit_item, _ = explicit_item_question(question) if repair_context else (None, None)
                if explicit_item:
                    # The new question supersedes the old item even if generation later abstains.
                    context = RepairContext(None, now + adapter.oracle.deadline_s)
                if adapter.submit_event(event, repair_item=context.item if context else None, repair_token=context):
                    if explicit_item:
                        repair_items.pop(player_key, None)
                        if len(repair_items) >= REPAIR_CONTEXT_LIMIT:
                            repair_items.pop(next(iter(repair_items)))
                        repair_items[player_key] = context
                    task = adapter.oracle.pending.get(event.player)
                    if task is not None and task not in pending_languages:
                        pending_languages[task] = language
                        task.add_done_callback(pending_languages.pop)
                    emit(event="bridge_admitted", language=language)

            if refill_task is None and not adapter.oracle.pending and loop.time() >= refill_after:
                language = min(LANGUAGES, key=lambda value: len(pools[value, "fallback"]))
                if len(pools[language, "fallback"]) <= MAX_PENDING:
                    refill_task = asyncio.create_task(refill(inference, pools, language))
                    refill_after = loop.time() + REFILL_RETRY_S
            await asyncio.sleep(poll_s)
            now = loop.time()
            repair_items = {player: entry for player, entry in repair_items.items() if entry.expires > now}
            if recent_events is not None:
                recent_events.expire(int(time.time() * 1000))
            if recent_conversations is not None:
                recent_conversations.expire(now)
    finally:
        publisher.cancel()
        if refill_task is not None:
            refill_task.cancel()
            await asyncio.gather(refill_task, return_exceptions=True)
        await adapter.close()
        await asyncio.gather(publisher, return_exceptions=True)


async def run_bridge(client, inference, username, password, emit, *, reconnect_s=1.0, poll_s=POLL_S,
                     repair_context=False, online_count_source=None, online_count=False, player_event_types=None,
                     conversation_context=False):
    """Reconnect without replaying console history or in-flight sends."""
    pools = {(language, kind): deque() for language in LANGUAGES for kind in ("fallback", "notice")}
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
        stage = "fallback_preparation"
        try:
            for language in LANGUAGES:
                if not pools[language, "fallback"]:
                    await refill(inference, pools, language)
            stage = "amp_login"
            await client.login(username, password=password)
            listening_since = loop.time()
            stage = "amp_session"
            await serve_session(client, inference, pools, emit, poll_s=poll_s, repair_context=repair_context,
                                online_count_source=online_count_source, player_event_types=player_event_types,
                                conversation_context=conversation_context)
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
    args = parser.parse_args()
    try:
        password = read_credential(args.credential_file)
    except (OSError, ValueError) as error:
        report(event="bridge_configuration_invalid", stage="credential", error=type(error).__name__)
        return 78
    try:
        client = AmpClient(args.amp_url, None)
        if not client.origin.startswith("http://"):
            raise ValueError("expected loopback HTTP")
        inference = Inference(args.inference_socket)
    except (OSError, ValueError) as error:
        report(event="bridge_configuration_invalid", stage="endpoints", error=type(error).__name__)
        return 78

    async def run():
        task = asyncio.current_task()
        loop = asyncio.get_running_loop()
        loop.add_signal_handler(signal.SIGTERM, task.cancel)
        try:
            await run_bridge(client, inference, args.username, password, report,
                             repair_context=args.repair_context, online_count=args.online_count)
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
