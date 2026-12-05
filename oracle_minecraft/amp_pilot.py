"""Run a bounded, foreground Oracle chat check against one AMP instance."""

import argparse
import asyncio
from collections import deque
import getpass
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import warnings
from urllib.parse import urlsplit
from uuid import UUID

from .amp import AmpAdapter, parse_chat_fields, parse_player_event
from .chat import PLAYER_NAME, tellraw
from .engine import DEADLINE_S
from .inference import Inference, InferenceError
from .local_socket import require_private_socket
from .routing import addressed_question, route_question


POLL_S = 0.5
REQUEST_S = 2.0
PILOT_S = 90.0
PAIR_ADMISSION_S = 2.0
PLAYTEST_S = 180.0
PLAYTEST_REQUESTS = 6
PLAYTEST_PLAYERS = 3
SESSION_LINE_BATCH_S = 45.0
PROBE = "Oracle, prueba"
PILOT_QUESTION = "Oracle, ¿dónde consigo élitras?"
PILOT_JOKE = "Oracle, contame un chiste sobre grava"
SESSION_ID = re.compile(r"[a-zA-Z0-9._~-]{1,256}")


class AmpError(Exception):
    pass


def amp_origin(value):
    parts = urlsplit(value)
    if (
        parts.scheme not in ("https", "http")
        or not parts.hostname
        or parts.username is not None
        or parts.port == 0
        or parts.path not in ("", "/")
        or parts.query
        or parts.fragment
    ):
        raise ValueError("AMP URL must be an origin with no credentials or path")
    if parts.scheme == "http" and parts.hostname not in ("127.0.0.1", "::1"):
        raise ValueError("AMP requires HTTPS or a local loopback connection")
    return value.rstrip("/")


class AmpClient:
    def __init__(self, origin, instance_id, socket_path=None):
        self.origin = amp_origin(origin)
        if socket_path and urlsplit(self.origin).hostname not in ("127.0.0.1", "::1"):
            raise ValueError("--amp-socket requires a numeric loopback AMP origin")
        self.socket_path = socket_path
        self.instance = f"/API/ADSModule/Servers/{UUID(str(instance_id))}" if instance_id else ""
        self.session = None

    def post(self, method, data, *, instance, expires):
        transport = []
        if self.socket_path:
            try:
                require_private_socket(self.socket_path)
            except (OSError, ValueError) as error:
                raise AmpError("amp_socket_unavailable") from error
            transport = ["--unix-socket", str(self.socket_path)]
        remaining = min(REQUEST_S, expires - time.monotonic())
        if remaining <= 0.001:
            raise AmpError("request_deadline")
        url = self.origin + (self.instance if instance else "") + "/API/Core/" + method
        headers = ["Content-Type: application/json", "Accept: application/json"]
        if self.session:
            headers.append("Authorization: Bearer " + self.session)
            data = {**data, "SESSIONID": self.session}
        # Carry the credential and JSON body on stdin, outside shell history and argv.
        config = "".join(f"header = {json.dumps(value)}\n" for value in headers)
        config += "data-binary = " + json.dumps(json.dumps(data)) + "\n"
        try:
            result = subprocess.run(
                ["curl", "-q", "--silent", "--globoff", "--noproxy", "*", *transport, "--config", "-",
                 "--proto", "=http,https", "--max-time", f"{remaining:.3f}",
                 "--max-filesize", "524288", "--write-out", "\\n%{http_code}", "--url", url],
                input=config.encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=remaining,
            )
        except subprocess.TimeoutExpired as error:
            raise AmpError("request_deadline") from error
        except OSError as error:
            raise AmpError("curl_unavailable") from error
        if result.returncode:
            raise AmpError("request_deadline" if result.returncode == 28 else "http_transport")
        body, _, status = result.stdout.rpartition(b"\n")
        if status in (b"401", b"403"):
            raise AmpError("amp_auth_or_permission")
        if status not in (b"200", b"204"):
            raise AmpError("amp_http_status")
        try:
            reply = json.loads(body) if body.strip() else None
        except (UnicodeError, ValueError, RecursionError) as error:
            raise AmpError("amp_invalid_response") from error
        if isinstance(reply, dict) and set(reply) == {"result"}:
            reply = reply["result"]
        if isinstance(reply, dict) and ("Title" in reply or reply.get("success") is False):
            raise AmpError("amp_request_rejected")
        return reply

    async def call(self, method, data, *, instance=True, deadline=None):
        # asyncio's loop deadline and time.monotonic may have different origins.
        if deadline is None:
            remaining = REQUEST_S
        else:
            remaining = deadline - asyncio.get_running_loop().time()
        return await asyncio.to_thread(
            self.post, method, data, instance=instance, expires=time.monotonic() + remaining,
        )

    async def login(self, username, token="", *, password=""):
        if bool(token) == bool(password):
            raise AmpError("exactly_one_amp_credential_required")
        result = await self.call("Login", {
            "username": username, "password": password, "token": token, "rememberMe": False,
        }, instance=False)
        if not isinstance(result, dict) or result.get("success") is not True:
            raise AmpError("amp_login_failed")
        session = result.get("sessionID")
        if not isinstance(session, str) or not SESSION_ID.fullmatch(session):
            raise AmpError("amp_invalid_session")
        self.session = session

    async def events(self, deadline=None, *, player_event_types=None):
        result = await self.call("GetUpdates", {}, deadline=deadline)
        if not isinstance(result, dict) or not isinstance(result.get("ConsoleEntries"), list):
            raise AmpError("amp_console_schema")
        for fields in result["ConsoleEntries"]:
            event = parse_chat_fields(fields)
            if event is None and player_event_types is not None:
                event = parse_player_event(fields, player_event_types)
            if event:
                yield event

    async def online_count(self, deadline):
        result = await self.call("GetStatus", {}, deadline=deadline)
        metrics = result.get("Metrics") if isinstance(result, dict) else None
        active = metrics.get("Active Users") if isinstance(metrics, dict) else None
        if not isinstance(active, dict):
            return None
        count, capacity = active.get("RawValue"), active.get("MaxValue")
        if (type(count) in (int, float) and type(capacity) in (int, float)
                and 0 < capacity < float("inf") and 0 <= count <= capacity and count == int(count)):
            return int(count)
        return None

    async def reply(self, payload, deadline):
        result = await self.call("SendConsoleMessage", payload, deadline=deadline)
        if result is not None:
            raise AmpError("amp_console_ack_schema")

    async def logout(self):
        if self.session:
            try:
                await self.call("Logout", {}, instance=False)
            finally:
                self.session = None


async def forward_reply(client, outbox, report, *, final_count=1, player_numbers=None, limit=None,
                        deadline_s=DEADLINE_S):
    loop = asyncio.get_running_loop()
    if limit is None:
        limit = loop.time() + deadline_s + (PAIR_ADMISSION_S if player_numbers else 0)
    all_sent = True
    while final_count != 0:
        try:
            item = await asyncio.wait_for(outbox.get(), max(0, limit - loop.time()))
        except asyncio.TimeoutError as error:
            raise AmpError("pilot_reply_deadline") from error
        if item is None:
            break
        if isinstance(item, bool):
            all_sent = all_sent and item
            if final_count is not None:
                final_count -= 1
            continue
        payload, deadline, requester = item
        await client.reply(payload, deadline)
        fields = {}
        if player_numbers:
            player = requester if requester is not None else payload["message"].split(" ", 2)[1]
            fields["player_number"] = player_numbers[player.casefold()]
        report(event="amp_reply_acknowledged", elapsed_s=round(loop.time() - (deadline - deadline_s), 4), **fields)
    return all_sent


async def run_pilot(client, reply_player, report, *, inference=None, overlap_player=None, window_s=PILOT_S):
    """Poll one session for a probe, one reply, or one bounded pair."""
    if inference is not None and not reply_player:
        raise AmpError("pilot_requires_reply_player")
    if overlap_player and (inference is None or overlap_player.casefold() == reply_player.casefold()):
        raise AmpError("pilot_pair_requires_model_and_distinct_players")
    loop = asyncio.get_running_loop()
    ends = loop.time() + window_s
    expected, kind = (PILOT_JOKE, "joke") if inference else (PILOT_QUESTION, "reference")
    if not reply_player:
        expected = PROBE
    elif route_question(addressed_question(expected)).kind != kind:
        raise AmpError("pilot_question_misconfigured")
    async for _ in client.events(ends):
        pass
    remaining_players = {reply_player.casefold()} if reply_player else set()
    if overlap_player:
        remaining_players.add(overlap_player.casefold())
    outbox = asyncio.Queue(maxsize=3 * max(1, len(remaining_players)))
    player_numbers = {}
    forward = None
    first_admission = None
    first_chat_ms = None

    def publish(payload, deadline):
        outbox.put_nowait((payload, deadline, None))
        return True

    def report_reply(**record):
        report(**record)
        if "sent" in record and record["event"] != "notice":
            outbox.put_nowait(record["sent"])

    adapter = AmpAdapter(inference, publish, report_reply)
    mode = "overlap" if overlap_player else "model" if inference else "reply" if reply_player else "observe"
    report(event="amp_listening", mode=mode)
    try:
        while loop.time() < ends:
            async for event in client.events(ends):
                if event.contents.casefold() != expected.casefold():
                    continue
                if reply_player:
                    player = event.player.casefold()
                    if player not in remaining_players or loop.time() >= ends:
                        continue
                    if first_chat_ms is not None and abs(event.epoch_ms - first_chat_ms) > PAIR_ADMISSION_S * 1000:
                        continue
                    if forward and forward.done():
                        return forward.result()
                    if not adapter.submit_event(event):
                        continue
                    if not overlap_player:
                        return await forward_reply(client, outbox, report)
                    remaining_players.remove(player)
                    player_numbers[player] = len(player_numbers) + 1
                    now = loop.time()
                    if first_admission is None:
                        first_admission = now
                        first_chat_ms = event.epoch_ms
                        ends = min(ends, now + PAIR_ADMISSION_S)
                        forward = asyncio.create_task(forward_reply(
                            client, outbox, report, final_count=2, player_numbers=player_numbers,
                        ))
                    report(event="amp_pair_admitted", player_number=player_numbers[player],
                           gap_s=round(abs(event.epoch_ms - first_chat_ms) / 1000, 3))
                    if not remaining_players:
                        return await forward
                elif adapter.started_ms <= event.epoch_ms <= time.time() * 1000:
                    report(event="amp_probe_seen", age_s=round(time.time() - event.epoch_ms / 1000, 3))
                    return True
            if forward and forward.done():
                return forward.result()
            await asyncio.sleep(min(POLL_S, max(0, ends - loop.time())))
        report(event="amp_pair_incomplete" if first_admission is not None else "amp_pilot_elapsed")
        return False
    finally:
        await adapter.close()
        if forward:
            forward.cancel()
            await asyncio.gather(forward, return_exceptions=True)


async def prepare_session_lines(inference, report):
    report(event="amp_preparing_character")
    loop = asyncio.get_running_loop()
    session_lines = {}
    languages = ("es", "en")
    # Establish final-reply coverage in both languages before spending time on notices.
    for kind in ("fallback", "notice"):
        for language in languages:
            reason = "no_usable_lines"
            try:
                lines = await inference.session_lines(
                    language, kind, PLAYTEST_REQUESTS, loop.time() + SESSION_LINE_BATCH_S,
                )
            except InferenceError as error:
                reason = str(error)
                if kind != "notice" or reason not in {"incomplete_generation", "oversized_reply"}:
                    raise AmpError("character_session_preparation_failed") from error
                lines = []
            except (OSError, asyncio.TimeoutError) as error:
                raise AmpError("character_session_preparation_failed") from error
            if kind == "fallback" and (not lines or len({line.casefold() for line in lines}) != len(lines)):
                raise AmpError("character_session_lines_repeated")
            if kind == "notice":
                terminal = {line.casefold() for line in session_lines[language, "fallback"]}
                lines = [line for line in lines if line.casefold() not in terminal]
                if not lines:
                    report(event="amp_waiting_quips_skipped", language=language, reason=reason)
            session_lines[language, kind] = deque(lines)
    return session_lines


async def run_playtest(client, players, report, *, inference, window_s=PLAYTEST_S, character=False,
                       public_replies=False):
    """Admit addressed questions from selected players or everyone in a public session."""
    all_players = players is None
    if all_players and not (character and public_replies):
        raise AmpError("unrestricted_session_requires_public_character_mode")
    session_lines = await prepare_session_lines(inference, report) if character else None
    request_limit = PLAYTEST_REQUESTS
    if session_lines is not None:
        request_limit = min(request_limit, *(len(session_lines[lang, "fallback"]) for lang in ("es", "en")))
    loop = asyncio.get_running_loop()
    ends = loop.time() + window_s
    player_numbers = {player.casefold(): number for number, player in enumerate(players or (), 1)}
    outbox = asyncio.Queue(maxsize=3 * request_limit + 1)
    accepted = 0

    def publish(payload, deadline, *, requester=None):
        outbox.put_nowait((payload, deadline, requester))
        return True

    def send_public(player, text, deadline):
        return publish({"message": tellraw(player, text, public=True)}, deadline, requester=player)

    def report_reply(**record):
        report(**record)
        if "sent" in record and record["event"] != "notice":
            outbox.put_nowait(record["sent"])

    async for _ in client.events(ends):
        pass
    adapter = AmpAdapter(inference, publish, report_reply, session_lines=session_lines,
                         send_reply=send_public if public_replies else None)
    forward = asyncio.create_task(forward_reply(
        client, outbox, report, final_count=None, player_numbers=player_numbers,
        limit=ends + adapter.oracle.deadline_s, deadline_s=adapter.oracle.deadline_s,
    ))
    report(event="amp_listening", mode="character" if character else "playtest", request_limit=request_limit,
           audience="public" if public_replies else "private",
           players="all" if all_players else "selected",
           notice_s=adapter.oracle.notice_s, deadline_s=adapter.oracle.deadline_s)
    try:
        while accepted < request_limit and loop.time() < ends:
            if forward.done():
                return forward.result()
            try:
                async for event in client.events(ends):
                    if loop.time() >= ends:
                        break
                    if forward.done():
                        return forward.result()
                    player = event.player.casefold()
                    if not all_players and player not in player_numbers:
                        continue
                    if not adapter.submit_event(event):
                        continue
                    player_number = player_numbers.setdefault(player, len(player_numbers) + 1)
                    accepted += 1
                    route = route_question(addressed_question(event.contents))
                    report(event="amp_playtest_admitted", number=accepted, player_number=player_number,
                           kind=route.kind, language=route.language)
                    if accepted == request_limit:
                        break
            except AmpError as error:
                if str(error) != "request_deadline" or loop.time() + 0.01 < ends:
                    raise
                break
            if accepted < request_limit:
                await asyncio.sleep(min(POLL_S, max(0, ends - loop.time())))

        await asyncio.gather(*adapter.oracle.pending.values())
        outbox.put_nowait(None)
        all_sent = await forward
        report(event="amp_playtest_finished", admitted=accepted, all_sent=all_sent)
        return accepted > 0 and all_sent
    finally:
        await adapter.close()
        forward.cancel()
        await asyncio.gather(forward, return_exceptions=True)


def report(**event):
    print(json.dumps({"oracle": event}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--amp-url", required=True, help="HTTPS or local loopback AMP origin")
    parser.add_argument("--amp-socket", type=Path, help="connect to AMP through a private local SSH socket")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--instance-id", type=UUID, help="Minecraft instance ID for the controller proxy")
    target.add_argument("--direct-instance", action="store_true", help="connect directly to the Minecraft instance")
    parser.add_argument("--username", required=True, help="approved AMP service account")
    parser.add_argument("--password", action="store_true", help="prompt for a password instead of a service token")
    parser.add_argument("--reply-player", help="enable one reviewed reply to this Java player")
    parser.add_argument("--overlap-player", help="admit one overlapping request from a second Java player")
    parser.add_argument("--playtest-player", action="append", default=[],
                        help="allow this Java player in a bounded mixed-question playtest (repeat up to three times)")
    parser.add_argument("--character-playtest", action="store_true",
                        help="generate every reply, including one-use waiting and failure quips")
    parser.add_argument("--public-replies", action="store_true",
                        help="show character replies to all players with the requester named")
    parser.add_argument("--public-session", action="store_true",
                        help="open a bounded public character session for any player who addresses Oracle")
    parser.add_argument("--inference-socket", type=Path, help="use the private model socket for generated replies")
    args = parser.parse_args()
    try:
        client = AmpClient(args.amp_url, args.instance_id, args.amp_socket)
        if args.amp_socket:
            require_private_socket(args.amp_socket)
    except OSError:
        parser.error("an accessible private AMP socket is required")
    except ValueError as error:
        parser.error(str(error))
    if args.reply_player is not None and not PLAYER_NAME.fullmatch(args.reply_player):
        parser.error("--reply-player must be a valid Java username")
    if args.overlap_player and (
        not args.reply_player or not args.inference_socket
        or not PLAYER_NAME.fullmatch(args.overlap_player)
        or args.overlap_player.casefold() == args.reply_player.casefold()
    ):
        parser.error("--overlap-player requires a distinct Java username, --reply-player, and --inference-socket")
    players = args.playtest_player
    if args.public_session and (players or args.reply_player or args.overlap_player):
        parser.error("--public-session cannot be combined with player selection")
    if args.public_session and not args.inference_socket:
        parser.error("--public-session requires --inference-socket")
    if args.public_replies and not (args.character_playtest or args.public_session):
        parser.error("--public-replies requires --character-playtest")
    if args.character_playtest and not (players or args.public_session):
        parser.error("--character-playtest requires --playtest-player")
    if players and (
        args.reply_player or args.overlap_player or not args.inference_socket
        or len(players) > PLAYTEST_PLAYERS
        or any(not PLAYER_NAME.fullmatch(player) for player in players)
        or len({player.casefold() for player in players}) != len(players)
    ):
        parser.error("--playtest-player requires up to three distinct Java usernames and --inference-socket, "
                     "and cannot be combined with --reply-player or --overlap-player")
    inference = None
    if args.inference_socket:
        if not (args.reply_player or players or args.public_session):
            parser.error("--inference-socket requires --reply-player, --playtest-player, or --public-session")
        try:
            inference = Inference(args.inference_socket)
            inference.verify_socket()
        except (OSError, InferenceError):
            parser.error("a readable persona and a private, owned inference socket are required")
    if not sys.stdin.isatty():
        parser.error("run this foreground check from an interactive terminal")
    credential_name = "password" if args.password else "service login token"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            credential = getpass.getpass(f"AMP {credential_name}: ")
    except (getpass.GetPassWarning, EOFError):
        parser.error("a terminal with hidden input is required")
    if not credential:
        parser.error(f"an AMP {credential_name} is required")

    async def run():
        if args.password:
            await client.login(args.username, password=credential)
        else:
            await client.login(args.username, credential)
        try:
            if args.public_session:
                return await run_playtest(client, None, report, inference=inference,
                                          character=True, public_replies=True)
            if players:
                return await run_playtest(client, players, report, inference=inference,
                                          character=args.character_playtest, public_replies=args.public_replies)
            return await run_pilot(client, args.reply_player, report, inference=inference,
                                   overlap_player=args.overlap_player)
        finally:
            try:
                await client.logout()
            except AmpError as error:
                report(event="amp_logout_failed", error=str(error))

    try:
        return 0 if asyncio.run(run()) else 1
    except AmpError as error:
        report(event="amp_pilot_failed", error=str(error))
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
