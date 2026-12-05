import asyncio
import json
import time
import unittest

from oracle_minecraft.amp_bridge import run_bridge
from oracle_minecraft.amp_pilot import AmpClient, AmpError
from oracle_minecraft.inference import Inference
from oracle_minecraft.player_events import EVENT_LIMIT, EVENT_TTL_MS, PlayerEvent, RecentPlayerEvents, UNCERTAINTY


EVENT_TYPES = {"FixtureJoin": "join", "FixtureLeave": "leave", "Chat": "join"}


def row(kind, player, contents="", *, epoch_ms=None):
    timestamp = int(time.time() * 1000) if epoch_ms is None else epoch_ms
    return {"Type": kind, "Source": player, "Contents": contents, "Timestamp": f"/Date({timestamp})/"}


class RecentPlayerEventTests(unittest.TestCase):
    def test_buffer_bounds_and_uses_only_fresh_events_from_this_session(self):
        started = 10_000_000
        now = started + EVENT_TTL_MS
        buffer = RecentPlayerEvents(started)
        for event in (PlayerEvent("join", "PriorSession", started - 1),
                      PlayerEvent("join", "Expired", started),
                      PlayerEvent("join", "Future", now + 1)):
            buffer.record(event, now)
        self.assertIsNone(buffer.prompt("Who joined recently?", now).observed)
        for offset in range(EVENT_LIMIT + 2, 0, -1):
            event = PlayerEvent("join", f"Player_{offset}", now - EVENT_LIMIT - 2 + offset)
            buffer.record(event, now)
            buffer.record(event, now)
        self.assertEqual(len(buffer.events), EVENT_LIMIT)
        self.assertEqual(buffer.prompt("Who joined recently?", now).observed.player, f"Player_{EVENT_LIMIT + 2}")
        self.assertIsNone(buffer.prompt("Did Player_1 join recently?", now).observed)
        self.assertIsNone(buffer.prompt("Did Player_10 leave recently?", now).observed)
        buffer.expire(now + EVENT_TTL_MS)
        self.assertEqual(len(buffer.events), 0)


class EventBridgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_simulated_amp_events_are_scoped_to_the_question_and_session(self):
        deltas, listening, replies = asyncio.Queue(), asyncio.Queue(), asyncio.Queue()
        model_inputs, journal = [], []
        test_case = self

        class Client(AmpClient):
            async def login(self, username, *, password):
                self.backlog = True

            async def call(self, method, data, *, deadline=None):
                test_case.assertEqual((method, data), ("GetUpdates", {}))
                if self.backlog:
                    self.backlog = False
                    return {"ConsoleEntries": [row("FixtureJoin", "BacklogPlayer")]}
                if deltas.empty():
                    return {"ConsoleEntries": []}
                entries = deltas.get_nowait()
                if entries is None:
                    raise AmpError("http_transport")
                return {"ConsoleEntries": entries}

            async def reply(self, payload, deadline):
                test_case.assertGreater(deadline, asyncio.get_running_loop().time())
                verb, target, body = payload["message"].split(" ", 2)
                test_case.assertEqual((verb, target), ("tellraw", "@a"))
                replies.put_nowait(json.loads(body)["text"])

        class Backend(Inference):
            async def session_lines(self, language, kind, count, deadline):
                return [f"fixture {language} {number}" for number in range(count)]

            async def generate(self, body, deadline, on_first_token):
                user_input = json.loads(body)["messages"][-1]["content"]
                model_inputs.append(user_input)
                if user_input.startswith("InventedPlayer"):
                    return "OtherPlayer joined the server recently."
                return user_input.splitlines()[0] if "\n" in user_input else "I like a good joke."

        def emit(**record):
            journal.append(record)
            if record["event"] == "bridge_listening":
                listening.put_nowait(None)

        async def ask(question, expected, *, events=()):
            await deltas.put([*events, row("Chat", "FixturePlayer", f"Oracle, {question}")])
            self.assertEqual(await asyncio.wait_for(replies.get(), 2), f"[Oracle → FixturePlayer] {expected}")

        client = Client("http://127.0.0.1:8000", None)
        task = asyncio.create_task(run_bridge(client, Backend(None), "fixture", "synthetic",
                                              emit, repair_context=True, reconnect_s=0.005, poll_s=0.005,
                                              player_event_types=EVENT_TYPES))
        try:
            await asyncio.wait_for(listening.get(), 2)
            await ask("Did BacklogPlayer join recently?", UNCERTAINTY["en"])
            await ask("Did Spoof join recently?", UNCERTAINTY["en"], events=(
                row("Chat", "Spoof", "Spoof joined the game"), row("Chat", "Spoof"),
                row("Console", "Spoof", "Spoof joined the game"), row("FixtureJoin", "@a"),
            ))
            self.assertEqual(model_inputs, [])
            await ask("Did al_ex join recently?", "Al_ex joined the server recently.", events=(
                row("FixtureJoin", "Alex"), row("FixtureJoin", "Al_ex"), row("FixtureLeave", "OtherPlayer"),
                row("Chat", "FixturePlayer", "Who joined recently?"),
            ))
            self.assertIn("Al_ex", model_inputs[-1])
            self.assertNotIn("Alex", model_inputs[-1])
            self.assertNotIn("OtherPlayer", model_inputs[-1])
            await ask("¿Quién salió hace poco?", "OtherPlayer se desconectó hace poco.")
            await ask("Who died recently?", UNCERTAINTY["en"])
            await ask("tell me a joke", "I like a good joke.")
            await ask("Did InventedPlayer join recently?", UNCERTAINTY["en"], events=(
                row("FixtureJoin", "InventedPlayer"),
            ))
            self.assertEqual(len(model_inputs), 4)
            await deltas.put(None)
            await asyncio.wait_for(listening.get(), 2)
            await ask("Who left recently?", UNCERTAINTY["en"])
            self.assertEqual(len(model_inputs), 4)
            self.assertNotIn("FixturePlayer", json.dumps(journal))
            self.assertNotIn("OtherPlayer", json.dumps(journal))
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
