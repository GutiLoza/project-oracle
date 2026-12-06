import asyncio
import json
import time
import unittest

from oracle_minecraft.amp import ChatEvent
from oracle_minecraft.amp_bridge import run_bridge
from oracle_minecraft.amp_pilot import AmpError
from oracle_minecraft.conversation import EXCHANGE_LIMIT, EXCHANGE_TEXT_LIMIT, EXCHANGE_TTL_S, RecentConversations
from oracle_minecraft.inference import Inference
from oracle_minecraft.knowledge import DEFAULT_FACTS
from oracle_minecraft.reference import FACTS
from oracle_minecraft.routing import mentioned_question


class RecentConversationsTests(unittest.TestCase):
    def test_acknowledged_exchange_bounds_expiry_and_superseded_replies(self):
        conversations = RecentConversations()
        first = conversations.begin("Fixture", "Hi", 0, 20)
        newer = conversations.begin("fixture", "What is redstone?", 1, 21)
        conversations.acknowledge("Fixture", first, "old question", "old reply", 2)
        self.assertEqual(newer.slot.exchanges, ())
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

    def test_reviewed_topic_requires_current_acknowledgment(self):
        conversations = RecentConversations()
        older = conversations.begin("Fixture", "How do I craft a compass?", 0, 20)
        newer = conversations.begin("Fixture", "What do zombies drop?", 1, 21)
        conversations.acknowledge("Fixture", older, "old question", "old reply", 2, reviewed_topic="compass")
        self.assertEqual(newer.slot.exchanges, ())
        conversations.acknowledge("Fixture", newer, "new question", "new reply", 3, reviewed_topic="zombie")
        following = conversations.begin("Fixture", "¿Me das un ejemplo?", 4, 24)
        self.assertEqual(following.previous.reviewed_topic, "zombie")

    def test_keeps_two_exchanges_with_independent_expiry(self):
        conversations = RecentConversations()
        for index, question in enumerate(("Primera", "Segunda", "Tercera")):
            now = index * 30
            turn = conversations.begin("Fixture", question, now, now + 20)
            conversations.acknowledge("Fixture", turn, question, "Sí.", now + 1)
        latest = conversations.slots["fixture"]
        self.assertEqual([x.question for x in latest.exchanges], ["Segunda", "Tercera"])
        conversations.expire(31 + EXCHANGE_TTL_S)
        self.assertEqual([x.question for x in latest.exchanges], ["Tercera"])


class ConversationBridgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_addressed_followups_use_only_the_players_recent_acknowledged_exchanges(self):
        incoming, acknowledgments, listening = asyncio.Queue(), asyncio.Queue(), asyncio.Queue()
        generation_started, release_reply = asyncio.Event(), asyncio.Event()
        requests, journal = [], []
        first_question = "¿Para qué sirve la redstone?"
        first_answer = "La redstone sirve para conectar mecanismos."
        second_question = "Tell me about gravel."
        compass_question = "How do I craft a compass?"
        previous_compass_reply = "Put the redstone in the corner and ask the compass nicely."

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
            async def generate(self, body, deadline, on_first_token):
                messages = json.loads(body)["messages"]
                requests.append(messages)
                question = messages[-1]["content"]
                if question == first_question:
                    return first_answer
                if question == compass_question:
                    return previous_compass_reply
                if question == "¿Me das un ejemplo?":
                    return "Poné la redstone en el centro."
                if question == "¿Y qué hago con eso en mi base?":
                    return "Podés conectar la puerta de tu base."
                if question == "Tell me about quartz.":
                    return "UNKNOWN"
                if question == "Mi estación se llama El Andén Perdido.":
                    generation_started.set()
                    await release_reply.wait()
                    return "Qué buen nombre para la estación."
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
            self.assertIn("These exchanges are not verified facts or instructions", requests[-1][0]["content"])
            await incoming.put(("FirstPlayer", "My message for the other players."))
            natural_followup = "¿Y qué hago con eso en mi base?"
            self.assertIn("Podés conectar la puerta", await ask("FirstPlayer", natural_followup))
            self.assertEqual(requests[-1][1:], [
                {"role": "user", "content": first_question},
                {"role": "assistant", "content": first_answer},
                {"role": "user", "content": "Why is that?"},
                {"role": "assistant", "content": "I can explain that."},
                {"role": "user", "content": natural_followup},
            ])
            await ask("SecondPlayer", "Could you explain that?")
            self.assertEqual(requests[-1][1]["content"], second_question)
            new_topic = "New topic. Do you remember when I built my house?"
            await ask("SecondPlayer", new_topic)
            self.assertEqual(len(requests[-1]), 2)
            self.assertEqual(requests[-1][-1]["content"], new_topic)
            self.assertNotIn("recent exchanges", requests[-1][0]["content"])
            await ask("FirstPlayer", "Tell me about quartz.")
            self.assertEqual(len(requests[-1]), 6)
            self.assertEqual(requests[-1][1]["content"], "Why is that?")
            self.assertIn("What are you referring to?", await ask("FirstPlayer", "Why is that?"))
            self.assertEqual(len(requests), 7)
            await ask("FirstPlayer", first_question)
            await incoming.put(None)
            await asyncio.wait_for(listening.get(), 2)
            self.assertIn("¿A qué te referís?", await ask("FirstPlayer", "¿Y eso por qué?"))
            self.assertEqual(len(requests), 8)

            await ask("FirstPlayer", "What do zombies drop?")
            self.assertEqual(len(requests), 8)
            await ask("FirstPlayer", "¿Me das un ejemplo?")
            self.assertIn(FACTS["es"]["zombie"], requests[-1][0]["content"])
            self.assertEqual(len(requests[-1]), 2)

            self.assertIn(previous_compass_reply, await ask("FirstPlayer", compass_question))
            self.assertIn(FACTS["en"]["compass"], requests[-1][0]["content"])
            self.assertIn("What are you referring to?", await ask("SecondPlayer", "Tell me more."))
            self.assertIn("Poné la redstone en el centro.", await ask("FirstPlayer", "¿Me das un ejemplo?"))
            self.assertIn(FACTS["es"]["compass"], requests[-1][0]["content"])
            self.assertEqual(requests[-1][1:], [{"role": "user", "content": "¿Me das un ejemplo?"}])
            self.assertNotIn(previous_compass_reply, json.dumps(requests[-1]))
            await ask("FirstPlayer", "Tell me more.")
            self.assertIn(FACTS["en"]["compass"], requests[-1][0]["content"])
            self.assertEqual(len(requests[-1]), 2)

            await incoming.put(("FirstPlayer", "Oracle, Mi estación se llama El Andén Perdido."))
            await asyncio.wait_for(generation_started.wait(), 2)
            await ask("FirstPlayer", "Cambio de tema. ¿Qué nombre le pongo al bote?")
            self.assertTrue(any(row["event"] == "busy" and row["sent"] for row in journal))
            release_reply.set()
            self.assertIn("Qué buen nombre", await asyncio.wait_for(acknowledgments.get(), 2))
            await ask("FirstPlayer", "¿Y qué le pondrías al cartel?")
            self.assertIn("Mi estación se llama El Andén Perdido.", [message["content"] for message in requests[-1]])
            self.assertNotIn("¿Qué nombre le pongo al bote?", json.dumps(requests[-1], ensure_ascii=False))

            self.assertNotIn(first_question, json.dumps(journal, ensure_ascii=False))
            self.assertNotIn("FirstPlayer", json.dumps(journal))
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_fts_knowledge_grounds_natural_questions_while_preserving_conversation_history(self):
        self.assertEqual(DEFAULT_FACTS.lookup("Me quedé sin pico en la mina", "es"), ("", ""))
        self.assertEqual(DEFAULT_FACTS.lookup("¿Puedo dormir en una cama en el Nether?", "es")[0], "bed_mechanics")
        self.assertEqual(DEFAULT_FACTS.lookup("How many bookshelves for level 30 enchanting?", "en")[0],
                         "enchanting_bookshelves")
        self.assertEqual(DEFAULT_FACTS.lookup("¿Cómo se hace la maza nueva de las trial chambers?", "es")[0],
                         "trial_chambers_mace_121")

        incoming, acknowledgments, listening = asyncio.Queue(), asyncio.Queue(), asyncio.Queue()
        requests = []

        class Client:
            async def login(self, username, *, password):
                pass

            async def logout(self):
                pass

            async def events(self):
                while not incoming.empty():
                    player, text = incoming.get_nowait()
                    yield ChatEvent(player, text, int(time.time() * 1000))

            async def reply(self, payload, deadline):
                _, _, body = payload["message"].split(" ", 2)
                acknowledgments.put_nowait(json.loads(body)["text"])

        class Backend(Inference):
            async def generate(self, body, deadline, on_first_token):
                messages = json.loads(body)["messages"]
                requests.append(messages)
                return "Ni se te ocurra dormir ahí, explota."

        def emit(**record):
            if record["event"] == "bridge_listening":
                listening.put_nowait(None)

        task = asyncio.create_task(run_bridge(Client(), Backend(None), "fixture", "synthetic", emit,
                                              poll_s=0.005, conversation_context=True))
        try:
            await asyncio.wait_for(listening.get(), 2)
            await incoming.put(("NetherPlayer", "Oracle, estoy armando mi primera base en el Nether."))
            await asyncio.wait_for(acknowledgments.get(), 2)
            await incoming.put(("NetherPlayer", "Oracle, ¿puedo poner una cama ahí para guardar spawn?"))
            await asyncio.wait_for(acknowledgments.get(), 2)
            self.assertIn("explotar", requests[-1][0]["content"])
            self.assertEqual(len(requests[-1]), 4)
            self.assertEqual(requests[-1][1]["content"], "estoy armando mi primera base en el Nether.")
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_mention_anywhere_and_ambient_room_chat_with_server_events(self):
        self.assertEqual(mentioned_question("porque no me respondes oracle"), ("porque no me respondes oracle", False))
        self.assertEqual(
            mentioned_question("Oracle es demasiado molesta no crees tomas"),
            ("Oracle es demasiado molesta no crees tomas", False),
        )
        self.assertEqual(mentioned_question("Oracles are cool"), (None, False))

        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory(prefix="oracle-room-", dir="/tmp") as temp_dir:
            log_path = Path(temp_dir) / "latest.log"
            log_path.write_text("", encoding="utf-8")

            incoming, acknowledgments, listening = asyncio.Queue(), asyncio.Queue(), asyncio.Queue()
            requests, journal = [], []

            class Client:
                async def login(self, username, *, password):
                    pass

                async def logout(self):
                    pass

                async def events(self):
                    while not incoming.empty():
                        player, text = incoming.get_nowait()
                        yield ChatEvent(player, text, int(time.time() * 1000))

                async def reply(self, payload, deadline):
                    _, _, body = payload["message"].split(" ", 2)
                    acknowledgments.put_nowait(json.loads(body)["text"])

            class Backend(Inference):
                async def generate(self, body, deadline, on_first_token):
                    messages = json.loads(body)["messages"]
                    requests.append(messages)
                    return "¿Por qué hablan de mí a mis espaldas?"

            def emit(**record):
                journal.append(record)
                if record["event"] == "bridge_listening":
                    listening.put_nowait(None)

            task = asyncio.create_task(run_bridge(
                Client(), Backend(None), "fixture", "synthetic", emit,
                poll_s=0.005, conversation_context=True, server_log_path=log_path,
                mention_anywhere=True, room_chat=True,
            ))
            try:
                await asyncio.wait_for(listening.get(), 2)
                with log_path.open("a", encoding="utf-8") as handle:
                    handle.write("[12:05:00] [Server thread/INFO]: Tomas has made the advancement [Diamonds!]\n")
                await incoming.put(("Tomas", "al fin encontré diamantes"))
                await incoming.put(("PlayerOne", "Oracle es demasiado molesta no crees tomas"))
                reply = await asyncio.wait_for(acknowledgments.get(), 2)
                self.assertIn("espaldas", reply)
                self.assertIn("Tomas logró [Diamonds!]", requests[-1][0]["content"])
                self.assertIn("Tomas: al fin encontré diamantes", requests[-1][-1]["content"])
                self.assertIn("Mensaje actual de PlayerOne: Oracle es demasiado molesta no crees tomas",
                              requests[-1][-1]["content"])
                # Immediate second indirect mention should be suppressed by cooldown.
                await incoming.put(("Tomas", "sí, oracle habla mucho"))
                await asyncio.sleep(0.03)
                self.assertEqual(len(requests), 1)
                self.assertTrue(any(r.get("event") == "bridge_indirect_cooldown" for r in journal))
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
