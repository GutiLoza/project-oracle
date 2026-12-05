import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest

from oracle_minecraft.amp import ChatEvent
from oracle_minecraft.amp_pilot import (
    AmpClient, AmpError, PILOT_JOKE, PILOT_QUESTION, PROBE, prepare_session_lines, run_pilot, run_playtest,
)
from oracle_minecraft.engine import CHARACTER_DEADLINE_S, CHARACTER_NOTICE_S, DEADLINE_S, WAITING
from oracle_minecraft.inference import CharacterPrompt, DEPLOYED_MODEL_ID, Inference, InferenceError
from oracle_minecraft.reference import REPLIES, UNKNOWN_REPLIES


INSTANCE = "00000000-0000-0000-0000-000000000001"
LOGIN_TOKEN = 'demo "token" with \\ escapes'
LOGIN_PASSWORD = 'mock % password "only"'
SESSION = "synthetic-session"


class AmpPilotTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []
        self.events = []
        self.errors = []
        self.probe = PILOT_QUESTION
        self.replies = []
        self.deny_send = False
        self.drop_poll = None
        self.direct = False
        self.password_login = False
        self.polls = 0
        self.listener = await asyncio.start_server(self.serve_amp, "127.0.0.1", 0)
        self.addAsyncCleanup(self.close_listener)
        origin = f"http://127.0.0.1:{self.listener.sockets[0].getsockname()[1]}"
        self.client = AmpClient(origin, INSTANCE)

    async def close_listener(self):
        self.listener.close()
        await self.listener.wait_closed()

    async def serve_amp(self, reader, writer):
        try:
            lines = (await reader.readuntil(b"\r\n\r\n")).decode("ascii").splitlines()
            verb, path, _ = lines[0].split()
            self.assertEqual(verb, "POST")
            headers = dict(line.split(": ", 1) for line in lines[1:] if line)
            body = json.loads(await reader.readexactly(int(headers["Content-Length"])))
            self.calls.append(path.rsplit("/", 1)[-1])
            status = "200 OK"
            if path == "/API/Core/Login":
                self.assertNotIn("Authorization", headers)
                self.assertEqual(body["token"], "" if self.password_login else LOGIN_TOKEN)
                self.assertEqual(body["password"], LOGIN_PASSWORD if self.password_login else "")
                result = {"result": {"success": True, "sessionID": SESSION}}
            else:
                prefix = "" if self.direct or path.endswith("/Logout") else f"/API/ADSModule/Servers/{INSTANCE}"
                self.assertTrue(path.startswith(prefix + "/API/Core/"))
                self.assertEqual(headers["Authorization"], "Bearer " + SESSION)
                self.assertEqual(body["SESSIONID"], SESSION)
                if path.endswith("/GetUpdates"):
                    self.polls += 1
                    if self.polls == self.drop_poll:
                        self.drop_poll = None
                        return
                    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "7Z"
                    chat = {"Timestamp": stamp, "Source": "ProbePlayer", "Type": "Chat",
                            "Contents": self.probe}
                    console = {**chat, "Type": "Console"}
                    other = {**chat, "Source": "AnotherPlayer"}
                    # The first delta can contain past chat from a matching player.
                    result = {"ConsoleEntries": [chat] if self.polls == 1 else [console, other, chat]}
                elif path.endswith("/SendConsoleMessage"):
                    command, player, raw = body["message"].split(" ", 2)
                    self.assertEqual((command, player), ("tellraw", "ProbePlayer"))
                    self.replies.append(json.loads(raw)["text"])
                    status = "403 Forbidden" if self.deny_send else status
                    result = None
                elif path.endswith("/Logout"):
                    result = None
                else:
                    raise AssertionError("unexpected AMP API method")
            encoded = json.dumps(result).encode()
            writer.write(f"HTTP/1.1 {status}\r\nContent-Length: {len(encoded)}\r\n"
                         "Connection: close\r\n\r\n".encode() + encoded)
            await writer.drain()
        except Exception as error:
            self.errors.append(error)
        finally:
            writer.close()
            await writer.wait_closed()

    def report(self, **event):
        self.events.append(event)

    async def test_observe_authenticates_and_never_sends_a_console_command(self):
        self.probe = PROBE
        await self.client.login("oracle-fixture", LOGIN_TOKEN)
        self.assertTrue(await run_pilot(self.client, None, self.report, window_s=3))
        self.assertEqual(self.calls, ["Login", "GetUpdates", "GetUpdates"])
        self.assertEqual(self.events[-1]["event"], "amp_probe_seen")
        self.assertFalse(self.errors)

    async def test_reply_targets_only_the_selected_player_and_stops_on_ack(self):
        await self.client.login("oracle-fixture", LOGIN_TOKEN)
        self.assertTrue(await run_pilot(self.client, "ProbePlayer", self.report, window_s=3))
        self.assertEqual(self.calls, ["Login", "GetUpdates", "GetUpdates", "SendConsoleMessage"])
        self.assertEqual(self.events[-1]["event"], "amp_reply_acknowledged")
        self.assertEqual(self.replies, ["[Oracle] " + REPLIES["es"]["elytra"]])
        self.assertNotIn("ProbePlayer", json.dumps(self.events))
        self.assertFalse(self.errors)

    async def test_denied_console_send_is_never_retried(self):
        self.deny_send = True
        await self.client.login("oracle-fixture", LOGIN_TOKEN)
        with self.assertRaisesRegex(AmpError, "amp_auth_or_permission"):
            await run_pilot(self.client, "ProbePlayer", self.report, window_s=3)
        self.assertEqual(self.calls.count("SendConsoleMessage"), 1)
        self.assertFalse(self.errors)

    async def test_fresh_pilot_after_poll_disconnect_discards_initial_console_delta(self):
        self.drop_poll = 2
        await self.client.login("oracle-fixture", LOGIN_TOKEN)
        with self.assertRaisesRegex(AmpError, "http_transport"):
            await run_pilot(self.client, "ProbePlayer", self.report, window_s=3)
        self.assertEqual(self.calls, ["Login", "GetUpdates", "GetUpdates"])
        self.assertEqual(self.replies, [])
        await self.client.logout()

        self.polls = 0
        recovered = AmpClient(self.client.origin, INSTANCE)
        await recovered.login("oracle-fixture", LOGIN_TOKEN)
        self.assertTrue(await run_pilot(recovered, "ProbePlayer", self.report, window_s=3))
        await recovered.logout()
        self.assertEqual(self.calls[-5:], ["Login", "GetUpdates", "GetUpdates", "SendConsoleMessage", "Logout"])
        self.assertEqual(self.replies, ["[Oracle] " + REPLIES["es"]["elytra"]])
        self.assertFalse(self.errors)

    async def test_expired_send_never_reaches_amp(self):
        await self.client.login("oracle-fixture", LOGIN_TOKEN)
        with self.assertRaisesRegex(AmpError, "request_deadline"):
            await self.client.reply({"message": "synthetic"}, asyncio.get_running_loop().time() - 1)
        self.assertEqual(self.calls, ["Login"])

    async def test_direct_instance_can_observe_and_close_its_session(self):
        self.direct = True
        self.password_login = True
        self.probe = PROBE
        client = AmpClient(self.client.origin, None)
        await client.login("oracle-fixture", password=LOGIN_PASSWORD)
        self.assertTrue(await run_pilot(client, None, self.report, window_s=3))
        await client.logout()
        self.assertIsNone(client.session)
        self.assertEqual(self.calls, ["Login", "GetUpdates", "GetUpdates", "Logout"])

    async def test_full_model_stream_warns_once_then_sends_private_reply(self):
        self.probe = PILOT_JOKE
        joke = "La grava se cae sola. Hasta el suelo la esquiva."
        model_requests = []

        async def serve_model(reader, writer):
            try:
                head = (await reader.readuntil(b"\r\n\r\n")).decode("ascii").splitlines()
                self.assertIn("POST /v1/chat/completions", head[0])
                size = int(next(line.split(": ", 1)[1] for line in head if line.startswith("Content-Length: ")))
                model_requests.append(json.loads(await reader.readexactly(size)))
                await asyncio.sleep(3.15)
                chunks = [
                    {"model": DEPLOYED_MODEL_ID, "choices": [{"delta": {"content": joke}}]},
                    {"model": DEPLOYED_MODEL_ID, "choices": [{"delta": {}, "finish_reason": "stop"}]},
                ]
                data = b"".join(b"data: " + json.dumps(chunk).encode() + b"\n\n" for chunk in chunks)
                writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nConnection: close\r\n\r\n"
                             + data + b"data: [DONE]\n\n")
                await writer.drain()
            except Exception as error:
                self.errors.append(error)
            finally:
                writer.close()
                await writer.wait_closed()

        with TemporaryDirectory(prefix="oracle-", dir="/tmp") as temp:
            path = Path(temp) / "model.sock"
            server = await asyncio.start_unix_server(serve_model, path=str(path))
            path.chmod(0o600)
            amp_path = Path(temp) / "amp.sock"
            amp_server = await asyncio.start_unix_server(self.serve_amp, path=str(amp_path))
            amp_path.chmod(0o600)
            client = AmpClient("http://127.0.0.1:1", INSTANCE, amp_path)
            async with server, amp_server:
                await client.login("oracle-fixture", LOGIN_TOKEN)
                self.assertTrue(await run_pilot(client, "ProbePlayer", self.report,
                                                inference=Inference(path), window_s=8))

        self.assertFalse(self.errors)
        self.assertEqual(self.replies, ["[Oracle] " + WAITING["es"], "[Oracle] " + joke])
        self.assertEqual(len(model_requests), 1)
        self.assertEqual(model_requests[0]["model"], DEPLOYED_MODEL_ID)
        self.assertEqual(model_requests[0]["messages"][-1]["content"], "Contame un chiste corto sobre la grava.")
        self.assertNotIn("ProbePlayer", json.dumps(model_requests))
        acks = [event["elapsed_s"] for event in self.events if event["event"] == "amp_reply_acknowledged"]
        self.assertEqual(len(acks), 2)
        self.assertTrue(3.0 <= acks[0] <= acks[1] < 17.5, acks)

    async def test_model_unavailable_sends_one_reviewed_uncertainty_line(self):
        self.probe = PILOT_JOKE
        with TemporaryDirectory(prefix="oracle-", dir="/tmp") as temp:
            inference = Inference(Path(temp) / "missing.sock")
            await self.client.login("oracle-fixture", LOGIN_TOKEN)
            self.assertTrue(await run_pilot(self.client, "ProbePlayer", self.report,
                                            inference=inference, window_s=3))
        self.assertFalse(self.errors)
        self.assertEqual(len(self.replies), 1)
        self.assertIn(self.replies[0].removeprefix("[Oracle] "), UNKNOWN_REPLIES["es"])
        self.assertTrue(any(event["event"] == "backend_error" for event in self.events))

    async def test_unsafe_amp_socket_has_no_tcp_fallback(self):
        with TemporaryDirectory(prefix="oracle-", dir="/tmp") as temp:
            path = Path(temp) / "amp.sock"
            server = await asyncio.start_unix_server(self.serve_amp, path=str(path))
            path.chmod(0o666)
            client = AmpClient(self.client.origin, INSTANCE, path)
            async with server:
                with self.assertRaisesRegex(AmpError, "amp_socket_unavailable"):
                    await client.login("oracle-fixture", LOGIN_TOKEN)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.errors)


class AmpUrlTests(unittest.TestCase):
    def test_only_local_http_or_https_origin(self):
        for origin in ("http://private.example", "https://user@amp.example",
                       "https://amp.example/console", "https://amp.example/?session=demo"):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                AmpClient(origin, INSTANCE)
        self.assertEqual(AmpClient("https://amp.example/", INSTANCE).origin, "https://amp.example")


class AmpOverlapTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_players_share_one_slot_and_receive_separate_replies(self):
        events, deliveries, starts = [], [], []
        joke = "La grava se cae sola. Hasta el suelo la esquiva."

        class Client:
            polls = 0

            async def events(self, deadline):
                self.polls += 1
                if self.polls == 1:
                    return
                await asyncio.sleep(0.025)
                stamp = int(time.time() * 1000)
                yield ChatEvent("OtherPlayer", PILOT_JOKE, stamp)
                yield ChatEvent("FirstPlayer", PILOT_JOKE, stamp)
                yield ChatEvent("FirstPlayer", PILOT_JOKE, stamp)
                yield ChatEvent("SecondPlayer", PILOT_JOKE, stamp - 10)

            async def reply(self, payload, deadline):
                deliveries.append(payload["message"].split(" ", 2)[1])

        class Backend:
            active = False

            async def reply(self, route, deadline, on_first_token):
                if self.active:
                    raise AssertionError("two simultaneous model requests")
                self.active = True
                starts.append(route.value)
                try:
                    await asyncio.sleep(0.15)
                    return joke
                finally:
                    self.active = False

        def report(**record):
            events.append(record)

        self.assertTrue(await run_pilot(Client(), "FirstPlayer", report, inference=Backend(),
                                        overlap_player="SecondPlayer", window_s=2))
        self.assertEqual(starts, ["gravel", "gravel"])
        self.assertEqual(deliveries, ["FirstPlayer", "SecondPlayer"])
        replies = [e for e in events if e["event"] == "amp_reply_acknowledged"]
        self.assertEqual([e["player_number"] for e in replies], [1, 2])
        generations = [e for e in events if e["event"] == "generated"]
        self.assertGreater(generations[1]["queue_s"], 0.10)
        self.assertLess(replies[1]["elapsed_s"], 17.5)


class AmpPlaytestTests(unittest.IsolatedAsyncioTestCase):
    async def test_public_session_needs_no_player_setup_and_only_accepts_addressed_chat(self):
        deliveries, records = [], []

        class Client:
            polls = 0

            async def events(self, deadline):
                self.polls += 1
                stamp = int(time.time() * 1000)
                if self.polls == 1:
                    yield ChatEvent("EarlierPlayer", PILOT_JOKE, stamp)
                elif self.polls == 2:
                    yield ChatEvent("ChattingPlayer", "I saw Oracle yesterday.", stamp)
                    question = ChatEvent("NewPlayer", PILOT_QUESTION, stamp)
                    yield question
                    yield question
                    yield ChatEvent("AnotherPlayer", "Oracle, what do zombies drop?", stamp)
                    yield ChatEvent("OverLimit", PILOT_JOKE, stamp)

            async def reply(self, payload, deadline):
                _, target, body = payload["message"].split(" ", 2)
                deliveries.append((target, json.loads(body)["text"]))

        class Backend:
            async def session_lines(self, language, kind, count, deadline):
                return [] if kind == "notice" else [f"fallback {language} {number}" for number in range(2)]

            async def reply(self, prompt, deadline, on_first_token):
                return "Buscá un barco del End." if prompt.language == "es" else "They can drop rotten flesh."

        self.assertTrue(await run_playtest(Client(), None, lambda **record: records.append(record),
                                           inference=Backend(), character=True, public_replies=True, window_s=1))
        self.assertEqual(deliveries, [("@a", "[Oracle → NewPlayer] Buscá un barco del End."),
                                      ("@a", "[Oracle → AnotherPlayer] They can drop rotten flesh.")])
        listening = next(row for row in records if row["event"] == "amp_listening")
        self.assertEqual((listening["players"], listening["request_limit"]), ("all", 2))
        acknowledgments = [row["player_number"] for row in records if row["event"] == "amp_reply_acknowledged"]
        self.assertEqual(acknowledgments, [1, 2])
        self.assertEqual(records[-1], {"event": "amp_playtest_finished", "admitted": 2, "all_sent": True})
        self.assertNotIn("NewPlayer", json.dumps(records))

    async def test_public_character_replies_name_each_requester_and_keep_acknowledgments(self):
        records, deliveries = [], []
        spanish_reply = 'La grava se cae sola. Le dicen "independencia".'
        english_fallback = "I couldn't confirm it. My compass resigned."

        class Client:
            polls = 0

            async def events(self, deadline):
                self.polls += 1
                if self.polls == 2:
                    stamp = int(time.time() * 1000)
                    yield ChatEvent("Outsider", PILOT_JOKE, stamp)
                    yield ChatEvent("FirstPlayer", PILOT_JOKE, stamp)
                    yield ChatEvent("SecondPlayer", "Oracle, where is my house?", stamp)

            async def reply(self, payload, deadline):
                command, target, body = payload["message"].split(" ", 2)
                deliveries.append((command, target, json.loads(body)["text"], list(payload)))

        class Backend:
            async def session_lines(self, language, kind, count, deadline):
                if kind == "notice":
                    return []
                return [english_fallback, "No idea. The map took the day off."] if language == "en" else [
                    "No sé. La brújula se fue de franco.", "Ni idea. El mapa no volvió del End.",
                ]

            async def reply(self, prompt, deadline, on_first_token):
                return spanish_reply if prompt.language == "es" else None

        self.assertTrue(await run_playtest(Client(), ["FirstPlayer", "SecondPlayer"],
                                           lambda **record: records.append(record), inference=Backend(),
                                           character=True, public_replies=True, window_s=1))
        self.assertEqual(deliveries, [
            ("tellraw", "@a", "[Oracle → FirstPlayer] " + spanish_reply, ["message"]),
            ("tellraw", "@a", "[Oracle → SecondPlayer] " + english_fallback, ["message"]),
        ])
        self.assertEqual(next(row["audience"] for row in records if row["event"] == "amp_listening"), "public")
        acknowledgments = [entry for entry in records if entry["event"] == "amp_reply_acknowledged"]
        self.assertEqual([entry["player_number"] for entry in acknowledgments], [1, 2])
        self.assertNotIn("SecondPlayer", json.dumps(records))

    async def test_character_mode_generates_facts_and_unknowns_and_delivers_a_session_fallback(self):
        batches, prompts, delivered, records = [], [], [], []

        class Client:
            polls = 0

            async def events(self, deadline):
                self.polls += 1
                if self.polls == 2:
                    stamp = int(time.time() * 1000)
                    yield ChatEvent("FirstPlayer", PILOT_QUESTION, stamp)
                    yield ChatEvent("SecondPlayer", "Oracle, who took my shovel?", stamp)
                    yield ChatEvent("FirstPlayer", "Oracle, ¿y la pala?", stamp)

            async def reply(self, payload, deadline):
                _, player, content = payload["message"].split(" ", 2)
                delivered.append((player, json.loads(content)["text"]))

        class Backend:
            async def session_lines(self, language, kind, count, deadline):
                batches.append((language, kind, count))
                if (language, kind) == ("es", "notice"):
                    raise InferenceError("incomplete_generation")
                available = 2 if (language, kind) == ("es", "fallback") else count
                return [f"{language} {kind} fixture {number}" for number in range(available)]

            async def reply(self, prompt, deadline, on_first_token):
                prompts.append(prompt)
                if prompt.fact:
                    await asyncio.sleep(0.12)
                    return "Las encontrás dentro de un barco del End."
                return None

        self.assertTrue(await run_playtest(Client(), ["FirstPlayer", "SecondPlayer"],
                                           lambda **record: records.append(record),
                                           inference=Backend(), character=True, window_s=0.15))
        self.assertEqual(batches, [("es", "fallback", 6), ("en", "fallback", 6),
                                   ("es", "notice", 6), ("en", "notice", 6)])
        self.assertEqual(prompts, [
            CharacterPrompt("es", "¿dónde consigo élitras?",
                            "Las élitras están en marcos dentro de los barcos que aparecen junto a algunas ciudades del End."),
            CharacterPrompt("en", "who took my shovel?"),
        ])
        self.assertEqual(delivered, [("FirstPlayer", "[Oracle] Las encontrás dentro de un barco del End."),
                                     ("SecondPlayer", "[Oracle] en fallback fixture 0")])
        self.assertEqual(records[0]["event"], "amp_preparing_character")
        self.assertEqual(records[1], {"event": "amp_waiting_quips_skipped", "language": "es",
                                      "reason": "incomplete_generation"})
        listening = records[2]
        self.assertEqual(listening["mode"], "character")
        self.assertEqual(listening["request_limit"], 2)
        self.assertEqual((listening["notice_s"], listening["deadline_s"]), (CHARACTER_NOTICE_S, CHARACTER_DEADLINE_S))
        acks = [record["elapsed_s"] for record in records if record["event"] == "amp_reply_acknowledged"]
        self.assertEqual(len(acks), 2)
        self.assertTrue(all(0 <= elapsed < 2 for elapsed in acks), acks)
        abstained = next(record for record in records if record["event"] == "model_abstained")
        self.assertGreaterEqual(abstained["queue_s"], 0.10)
        self.assertNotIn("who took", json.dumps(records))

    async def test_character_stops_preparation_on_required_content_or_transport_failure(self):
        for kind, code in (("fallback", "incomplete_generation"), ("notice", "backend_http_or_transport")):
            with self.subTest(kind=kind, error=code):
                batches = []

                class Backend:
                    async def session_lines(self, language, requested_kind, count, deadline):
                        batches.append((language, requested_kind))
                        if requested_kind == kind:
                            raise InferenceError(code)
                        return [f"fallback {language}"]

                with self.assertRaisesRegex(AmpError, "character_session_preparation_failed"):
                    await prepare_session_lines(Backend(), lambda **record: None)
                expected = [("es", "fallback")]
                if kind == "notice":
                    expected.extend((("en", "fallback"), ("es", "notice")))
                self.assertEqual(batches, expected)

    async def test_character_queue_time_is_charged_before_private_timeout_delivery(self):
        records, calls, deliveries = [], [], []
        fact_reply = "Buscá un barco del End. Las élitras están en un marco."
        timeout_reply = "I couldn't confirm it. My compass has resigned."

        class Client:
            polls = 0

            async def events(self, deadline):
                self.polls += 1
                if self.polls == 2:
                    stamp = int(time.time() * 1000)
                    yield ChatEvent("FirstPlayer", PILOT_QUESTION, stamp)
                    yield ChatEvent("SecondPlayer", "Oracle, where is my house?", stamp)

            async def reply(client, payload, deadline):
                self.assertLess(asyncio.get_running_loop().time(), deadline)
                command, player, body = payload["message"].split(" ", 2)
                deliveries.append((command, player, json.loads(body)["text"]))

        class Backend:
            async def session_lines(self, language, kind, count, deadline):
                if kind == "notice":
                    return [WAITING[language]]
                if language == "en":
                    return [timeout_reply, "No idea. The map took the day off."]
                return ["No sé. La brújula se fue de franco.", "Ni idea. El mapa no volvió del End."]

            async def reply(self, prompt, deadline, on_first_token):
                calls.append(prompt.language)
                on_first_token()
                if prompt.language == "es":
                    await asyncio.sleep(18.6)
                    return fact_reply
                await asyncio.Future()

        self.assertTrue(await run_playtest(Client(), ["FirstPlayer", "SecondPlayer"],
                                           lambda **record: records.append(record), inference=Backend(),
                                           character=True, window_s=1))
        self.assertEqual(calls, ["es", "en"])
        self.assertEqual(deliveries, [("tellraw", "FirstPlayer", "[Oracle] " + fact_reply),
                                      ("tellraw", "SecondPlayer", "[Oracle] " + timeout_reply)])
        self.assertNotIn("notice", [record["event"] for record in records])
        timeout = next(record for record in records if record["event"] == "timeout")
        self.assertTrue(timeout["cancelled"] and timeout["sent"])
        self.assertGreaterEqual(timeout["queue_s"], 18.0)
        acknowledgments = [record for record in records if record["event"] == "amp_reply_acknowledged"]
        self.assertEqual([record["player_number"] for record in acknowledgments], [1, 2])
        self.assertTrue(19.4 <= acknowledgments[-1]["elapsed_s"] < CHARACTER_DEADLINE_S, acknowledgments)
        self.assertEqual(records[-1], {"event": "amp_playtest_finished", "admitted": 2, "all_sent": True})

    async def test_routes_two_languages_and_stops_at_the_request_limit(self):
        records, deliveries, languages = [], [], []
        jokes = {"es": "La grava se cae sola.", "en": "The gravel fell for it."}

        class Client:
            polls = 0

            async def events(self, deadline):
                self.polls += 1
                if self.polls == 1:
                    yield ChatEvent("FirstPlayer", PILOT_QUESTION, int(time.time() * 1000))
                    return
                stamp = int(time.time() * 1000)
                known = ChatEvent("FirstPlayer", PILOT_QUESTION, stamp)
                yield ChatEvent("OtherPlayer", PILOT_QUESTION, stamp)
                yield ChatEvent("FirstPlayer", "Hello everyone", stamp)
                yield known
                yield known
                yield ChatEvent("SecondPlayer", "Oracle, what do zombies drop?", stamp)
                yield ChatEvent("FirstPlayer", "Oracle, ¿quién robó mi cofre?", stamp)
                yield ChatEvent("SecondPlayer", "Oracle, where is my house?", stamp)
                yield ChatEvent("FirstPlayer", PILOT_JOKE, stamp)
                yield ChatEvent("SecondPlayer", "Oracle, tell me a joke about gravel", stamp)
                yield ChatEvent("SecondPlayer", PILOT_QUESTION, stamp)

            async def reply(self, payload, deadline):
                verb, player, content = payload["message"].split(" ", 2)
                deliveries.append((verb, player, json.loads(content)["text"], deadline))

        class Backend:
            async def reply(self, route, deadline, on_first_token):
                languages.append(route.language)
                return jokes[route.language]

        def report(**record):
            records.append(record)

        self.assertTrue(await run_playtest(Client(), ["FirstPlayer", "SecondPlayer"], report,
                                           inference=Backend(), window_s=2))
        self.assertEqual(languages, ["es", "en"])
        self.assertEqual([(verb, player) for verb, player, _, _ in deliveries],
                         [("tellraw", player) for player in ["FirstPlayer", "SecondPlayer"] * 3])
        replies = [text.removeprefix("[Oracle] ") for _, _, text, _ in deliveries]
        self.assertEqual(replies[:2], [REPLIES["es"]["elytra"], REPLIES["en"]["zombie"]])
        self.assertIn(replies[2], UNKNOWN_REPLIES["es"])
        self.assertIn(replies[3], UNKNOWN_REPLIES["en"])
        self.assertEqual(replies[4:], [jokes["es"], jokes["en"]])
        admitted = [record for record in records if record["event"] == "amp_playtest_admitted"]
        self.assertEqual([(record["kind"], record["language"]) for record in admitted], [
            ("reference", "es"), ("reference", "en"), ("unknown", "es"), ("unknown", "en"),
            ("joke", "es"), ("joke", "en"),
        ])
        acks = [record for record in records if record["event"] == "amp_reply_acknowledged"]
        self.assertTrue(all(0 <= record["elapsed_s"] < DEADLINE_S for record in acks))
        self.assertNotIn("FirstPlayer", json.dumps(records))
        self.assertNotIn("SecondPlayer", json.dumps(records))
        self.assertNotIn("cofre", json.dumps(records))
        self.assertEqual(records[-1], {"event": "amp_playtest_finished", "admitted": 6, "all_sent": True})

    async def test_admission_window_closes_without_canceling_an_accepted_check(self):
        records, deliveries = [], []

        class Client:
            polls = 0

            async def events(self, deadline):
                self.polls += 1
                if self.polls == 2:
                    yield ChatEvent("FirstPlayer", PILOT_JOKE, int(time.time() * 1000))

            async def reply(self, payload, deadline):
                deliveries.append(payload)

        class Backend:
            async def reply(self, route, deadline, on_first_token):
                await asyncio.sleep(0.12)
                return "La grava se cae sola."

        def report(**record):
            records.append(record)

        self.assertTrue(await run_playtest(Client(), ["FirstPlayer"], report, inference=Backend(), window_s=0.06))
        self.assertEqual(len(deliveries), 1)
        ack = next(record for record in records if record["event"] == "amp_reply_acknowledged")
        self.assertGreater(ack["elapsed_s"], 0.06)
        self.assertEqual(records[-1], {"event": "amp_playtest_finished", "admitted": 1, "all_sent": True})
