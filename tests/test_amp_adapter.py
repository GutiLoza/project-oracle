import asyncio
import json
import unittest

from oracle_minecraft.amp import AmpAdapter, amp_epoch_ms, parse_chat_event
from oracle_minecraft.reference import REPLIES, UNKNOWN_REPLIES


START_MS = 1_800_000_000_000


class AmpTimestampTests(unittest.TestCase):
    def test_http_iso_utc_has_same_epoch_as_websocket(self):
        self.assertEqual(amp_epoch_ms("2026-12-03T00:00:00.1234567Z"),
                         amp_epoch_ms("/Date(1796256000123)/"))
        self.assertEqual(amp_epoch_ms("2026-12-03T00:00:00.1Z"), 1_796_256_000_100)
        self.assertIsNone(amp_epoch_ms("2026-02-30T00:00:00.1234567Z"))
        self.assertIsNone(amp_epoch_ms("2026-12-03T00:00:00.1234567"))


def frame(message="Oracle, prueba", *, player="Player", epoch_ms=START_MS,
          kind="Chat", envelope="ConsoleEntry", event_id=None):
    return json.dumps({
        "Message": envelope,
        "Id": event_id,
        "Parameters": {
            "Type": kind,
            "Source": player,
            "SourceId": "synthetic",
            "Contents": message,
            "Timestamp": f"/Date({epoch_ms})/",
        },
    }).encode()


class AmpAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now_ms = START_MS
        self.sent = []
        self.events = []
        self.oracle_called_model = asyncio.Event()
        self.model_cancelled = asyncio.Event()

        class Backend:
            async def reply(backend, route, deadline, on_first_token):
                self.oracle_called_model.set()
                try:
                    await asyncio.Future()
                finally:
                    self.model_cancelled.set()

        def publish(payload, deadline):
            self.sent.append((payload, deadline, asyncio.get_running_loop().time()))
            return True

        self.adapter = AmpAdapter(Backend(), publish, lambda **event: self.events.append(event),
                                  wall_clock=lambda: self.now_ms / 1000)
        self.addAsyncCleanup(self.adapter.close)

    async def test_rejects_untrusted_shapes(self):
        for raw in (
            None, "{", b"[" * 4_000, frame() + b" " * 16_384, frame("Oracle,\nprueba"),
            frame(player="@a"), frame(player="Player @a"), frame(epoch_ms="invalid"),
            frame(kind="Console"), frame(envelope="Unknown"),
        ):
            with self.subTest(raw=repr(raw)[:60]):
                self.assertIsNone(parse_chat_event(raw))
                self.adapter.submit(raw)
        self.adapter.submit(frame("Could Oracle help?"))
        self.assertEqual(self.sent, [])

    async def test_replays_reviewed_replies_in_both_languages_and_deduplicates(self):
        self.adapter.submit(frame("Oracle, ¿dónde consigo élitras?", event_id="one"))
        self.adapter.submit(frame("Oracle, ¿dónde consigo élitras?", event_id="two"))
        self.adapter.submit(frame("Oracle, what do zombies drop?", player="AnotherPlayer"))
        self.adapter.submit(frame())
        self.assertEqual(len(self.sent), 3)
        expected = [("Player", REPLIES["es"]["elytra"]),
                    ("AnotherPlayer", REPLIES["en"]["zombie"]), ("Player", None)]
        for (payload, deadline, emitted), (player, reply) in zip(self.sent, expected):
            command, target, body = payload["message"].split(" ", 2)
            self.assertEqual((command, target), ("tellraw", player))
            self.assertEqual(list(payload), ["message"])
            text = json.loads(body)["text"].removeprefix("[Oracle] ")
            if reply:
                self.assertEqual(text, reply)
            else:
                self.assertIn(text, UNKNOWN_REPLIES["es"])
            self.assertAlmostEqual(deadline - emitted, 17.5, delta=0.05)
        self.assertFalse(self.oracle_called_model.is_set())
        self.assertIn({"event": "amp_duplicate"}, self.events)

    async def test_ignores_backlog_future_and_expired_chat(self):
        self.now_ms += 19_000
        for when in (START_MS - 1, START_MS + 1, self.now_ms + 1):
            self.adapter.submit(frame(epoch_ms=when))
        self.assertEqual(self.sent, [])
        self.assertEqual(self.events, [{"event": "amp_timestamp_rejected"}] * 3)

    async def test_amp_intake_age_is_charged_to_the_model_deadline(self):
        self.now_ms += 16_750
        self.adapter.submit(frame("Oracle, tell me a joke about gravel"))
        await asyncio.wait_for(self.model_cancelled.wait(), 1)
        timeout = next(event for event in self.events if event["event"] == "timeout")
        self.assertTrue(timeout["sent"])
        self.assertTrue(timeout["cancelled"])
        self.assertLessEqual(timeout["elapsed_s"], 17.5)
        self.assertGreaterEqual(timeout["elapsed_s"], 16.95)
        self.assertTrue(self.oracle_called_model.is_set())
        self.assertTrue(all(emitted < deadline for _, deadline, emitted in self.sent))

    async def test_amp_overflow_and_queued_timeout_leave_the_slot_usable(self):
        release = asyncio.Event()
        requests = []

        class Backend:
            async def reply(backend, route, deadline, on_first_token):
                requests.append(route)
                if len(requests) == 1:
                    self.oracle_called_model.set()
                    await release.wait()
                return "La grava se cae sola. Hasta el suelo la esquiva."

        self.adapter.oracle.inference = Backend()
        self.now_ms += 16_750
        prompt = "Oracle, contame un chiste sobre grava"
        self.adapter.submit(frame(prompt, player="Active", epoch_ms=self.now_ms))
        await asyncio.wait_for(self.oracle_called_model.wait(), 1)
        self.adapter.submit(frame(prompt, player="Queued", epoch_ms=START_MS))
        queued = self.adapter.oracle.pending["Queued"]
        self.adapter.submit(frame(prompt, player="Overflow", epoch_ms=self.now_ms))
        self.adapter.submit(frame("Oracle, ¿dónde consigo élitras?", player="Reference", epoch_ms=self.now_ms))
        await asyncio.wait_for(queued, 2)
        self.assertEqual(len(requests), 1)
        timeout = next(event for event in self.events if event["event"] == "timeout")
        self.assertTrue(timeout["cancelled"])
        self.assertGreaterEqual(timeout["queue_s"], 16.75)
        self.assertLess(timeout["elapsed_s"], 17.5)

        active = self.adapter.oracle.pending["Active"]
        release.set()
        await asyncio.wait_for(active, 1)
        self.adapter.submit(frame(prompt, player="Recovery", epoch_ms=self.now_ms))
        await asyncio.wait_for(self.adapter.oracle.pending["Recovery"], 1)
        self.assertEqual(len(requests), 2)

        replies = {}
        for payload, deadline, emitted in self.sent:
            _, player, body = payload["message"].split(" ", 2)
            self.assertNotIn(player, replies)
            replies[player] = json.loads(body)["text"].removeprefix("[Oracle] ")
            self.assertLess(emitted, deadline)
        self.assertEqual(list(replies), ["Overflow", "Reference", "Queued", "Active", "Recovery"])
        self.assertIn(replies["Overflow"], UNKNOWN_REPLIES["es"])
        self.assertEqual(replies["Reference"], REPLIES["es"]["elytra"])
        self.assertEqual(replies["Queued"], REPLIES["es"]["timeout"])
        self.assertEqual(replies["Recovery"], replies["Active"])
