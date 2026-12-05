import asyncio
import json
import time
import unittest

from oracle_minecraft.amp import ChatEvent
from oracle_minecraft.amp_bridge import run_bridge
from oracle_minecraft.amp_pilot import AmpError
from oracle_minecraft.conversation import EXCHANGE_LIMIT, EXCHANGE_TEXT_LIMIT, EXCHANGE_TTL_S, RecentConversations
from oracle_minecraft.inference import Inference


class RecentConversationsTests(unittest.TestCase):
    def test_acknowledged_exchange_bounds_expiry_and_superseded_replies(self):
        conversations = RecentConversations()
        first = conversations.begin("Fixture", "Hi", 0, 20)
        newer = conversations.begin("fixture", "What is redstone?", 1, 21)
        conversations.acknowledge("Fixture", first, "old question", "old reply", 2)
        self.assertIsNone(newer.slot.exchange)
        conversations.acknowledge("FIXTURE", newer, "q" * 300, "r" * 300, 3)
        following = conversations.begin("Fixture", "Why is that?", 4, 24)
        self.assertEqual(len(following.previous.question), EXCHANGE_TEXT_LIMIT)
        self.assertEqual(len(following.previous.reply), EXCHANGE_TEXT_LIMIT)
        conversations.acknowledge("Fixture", following, "Why is that?", "This is why.", 5)
        self.assertIsNone(conversations.begin("Fixture", "Why is that?", 5 + EXCHANGE_TTL_S, 400).previous)
        for player in range(EXCHANGE_LIMIT):
            conversations.begin(f"Player{player}", "Hi", 306, 326)
        self.assertEqual(len(conversations.slots), EXCHANGE_LIMIT)
        self.assertNotIn("fixture", conversations.slots)


class ConversationBridgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_addressed_followups_use_only_the_players_latest_acknowledged_exchange(self):
        incoming, acknowledgments, listening = asyncio.Queue(), asyncio.Queue(), asyncio.Queue()
        requests, journal = [], []
        first_question = "¿Para qué sirve la redstone?"
        first_answer = "La redstone sirve para conectar mecanismos."
        second_question = "Tell me about gravel."

        class Client:
            async def login(self, username, *, password):
                pass

            async def logout(self):
                pass

            async def events(self):
                while not incoming.empty():
                    entry = incoming.get_nowait()
                    if entry is None:
                        raise AmpError("http_transport")
                    player, text = entry
                    yield ChatEvent(player, text, int(time.time() * 1000))

            async def reply(self, payload, deadline):
                _, _, body = payload["message"].split(" ", 2)
                acknowledgments.put_nowait(json.loads(body)["text"])

        class Backend(Inference):
            async def session_lines(self, language, kind, count, deadline):
                return [f"fallback {language} {number}" for number in range(count)]

            async def generate(self, body, deadline, on_first_token):
                messages = json.loads(body)["messages"]
                requests.append(messages)
                question = messages[-1]["content"]
                if question == first_question:
                    return first_answer
                if question == "Tell me about quartz.":
                    return "UNKNOWN"
                return "I can explain that."

        def emit(**record):
            journal.append(record)
            if record["event"] == "bridge_listening":
                listening.put_nowait(None)

        async def ask(player, question):
            await incoming.put((player, f"Oracle, {question}"))
            return await asyncio.wait_for(acknowledgments.get(), 2)

        task = asyncio.create_task(run_bridge(Client(), Backend(None), "fixture", "synthetic", emit,
                                              poll_s=0.005, reconnect_s=0.005, conversation_context=True))
        try:
            await asyncio.wait_for(listening.get(), 2)
            self.assertIn(first_answer, await ask("FirstPlayer", first_question))
            await incoming.put(("SecondPlayer", "Why is that?"))
            self.assertIn("What are you referring to?", await ask("SecondPlayer", "Why is that?"))
            self.assertEqual(len(requests), 1)
            await ask("SecondPlayer", second_question)
            self.assertIn("I can explain that.", await ask("FirstPlayer", "Why is that?"))
            self.assertEqual(requests[-1][1:], [
                {"role": "user", "content": first_question},
                {"role": "assistant", "content": first_answer},
                {"role": "user", "content": "Why is that?"},
            ])
            self.assertNotIn(first_answer, requests[-1][0]["content"])
            await ask("SecondPlayer", "Could you explain that?")
            self.assertEqual(requests[-1][1]["content"], second_question)
            await ask("FirstPlayer", "Tell me about quartz.")
            self.assertEqual(len(requests[-1]), 2)
            self.assertIn("What are you referring to?", await ask("FirstPlayer", "Why is that?"))
            self.assertEqual(len(requests), 5)
            await ask("FirstPlayer", first_question)
            await incoming.put(None)
            await asyncio.wait_for(listening.get(), 2)
            self.assertIn("¿A qué te referís?", await ask("FirstPlayer", "¿Y eso por qué?"))
            self.assertEqual(len(requests), 6)
            self.assertNotIn(first_question, json.dumps(journal, ensure_ascii=False))
            self.assertNotIn("FirstPlayer", json.dumps(journal))
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
