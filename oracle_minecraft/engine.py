"""Bound player-triggered work and enforce a deadline from chat arrival."""

import asyncio
from dataclasses import dataclass
import random

from .conversation import CLARIFICATION
from .inference import CharacterPrompt, InferenceError, PRIVATE_STATE
from .knowledge import DEFAULT_FACTS
from .reference import FACTS, REPLIES, UNKNOWN_REPLIES, normalize_question
from .routing import (COMPASS_QUESTION, REPAIR_FOLLOWUP, addressed_question, explicit_item_question,
                      online_count_language, route_question, unverified_attestation_language)


NOTICE_S = 3.0
DEADLINE_S = 17.5
CHARACTER_NOTICE_S = 9.0
CHARACTER_DEADLINE_S = 20.0
DELIVERY_MARGIN_S = 0.05
MAX_PENDING = 2
WAITING = {
    "en": "Hang on. The crystal ball is still buffering.",
    "es": "Bancá. Estoy desempolvando la bola de cristal.",
}
UNVERIFIED_STATE = {
    "en": "I can't verify that from chat.",
    "es": "No puedo confirmar eso desde el chat.",
}


@dataclass
class Generation:
    active: asyncio.Event
    backend_started: float = None
    first_token: float = None
    finished: float = None


class Oracle:
    def __init__(self, inference, send, report, choose=random.choice,
                 notice_s=None, deadline_s=None, delivery_margin_s=DELIVERY_MARGIN_S,
                 session_lines=None, send_tracked_reply=None, repair_context=False, public_chat=False,
                 fact_index=None, player_roster=None):
        self.inference = inference
        self.send = send
        self.send_tracked_reply = send_tracked_reply
        self.repair_context = repair_context
        self.public_chat = public_chat
        self.fact_index = DEFAULT_FACTS if fact_index is None else fact_index
        self.player_roster = player_roster
        self.report = report
        self.choose = choose
        default_notice, default_deadline = (
            (CHARACTER_NOTICE_S, CHARACTER_DEADLINE_S) if public_chat or session_lines is not None else (NOTICE_S, DEADLINE_S)
        )
        self.notice_s = default_notice if notice_s is None else notice_s
        self.deadline_s = default_deadline if deadline_s is None else deadline_s
        self.delivery_margin_s = delivery_margin_s
        self.session_lines = session_lines
        self.pending = {}
        self.slot = asyncio.Lock()
        self.closed = False

    def submit(self, player, message, started, *, repair_item=None, repair_token=None, event_prompt=None,
               begin_conversation=None, question_override=None, language_override=None, indirect_mention=False,
               room_chat=(), server_events="", npc_interact=False, event_reaction=""):
        """Handle a request, returning an admission decision for NPC interactions and event reactions."""
        if self.closed:
            return False if (npc_interact or event_reaction) else None
        question = question_override if question_override is not None else addressed_question(message)
        if not question:
            return False if (npc_interact or event_reaction) else None

        if event_reaction:
            lang = language_override if language_override in ("es", "en") else "es"
            if self.pending or self.slot.locked():
                elapsed = asyncio.get_running_loop().time() - started
                self.report(event="event_reaction_busy", reaction=event_reaction,
                            elapsed_s=round(elapsed, 4), sent=False)
                return False
            fact = event_prompt if isinstance(event_prompt, str) else ""
            route = CharacterPrompt(
                lang, question, fact=fact,
                speaker=player,
                event_reaction=event_reaction,
            )
            task = asyncio.create_task(self.serve(player, route, started))
            self.pending[player] = task
            task.add_done_callback(lambda _: self.pending.pop(player))
            return True

        if npc_interact:
            lang = language_override if language_override in ("es", "en") else "es"
            if player in self.pending or len(self.pending) >= MAX_PENDING:
                elapsed = asyncio.get_running_loop().time() - started
                self.report(event="npc_interact_busy", elapsed_s=round(elapsed, 4), sent=False)
                return False
            conversation = begin_conversation() if begin_conversation is not None else None
            route = CharacterPrompt(
                lang, question, conversation=conversation,
                speaker=player if room_chat else "",
                room_chat=room_chat,
                server_events=server_events,
                npc_interact=True,
            )
            task = asyncio.create_task(self.serve(player, route, started))
            self.pending[player] = task
            task.add_done_callback(lambda _: self.pending.pop(player))
            return True

        if event_prompt is not None:
            if event_prompt.observed is None:
                self.deliver(player, "player_event_unavailable", event_prompt.uncertainty, started)
                return
            if (event_prompt.observed.kind != "death" or not self.public_chat
                    or player in self.pending or len(self.pending) >= MAX_PENDING):
                self.deliver(player, "player_event_observed", event_prompt.reply(), started)
                return
            conversation = begin_conversation() if begin_conversation is not None else None
            route = CharacterPrompt(event_prompt.language, question, event_prompt.fact(), conversation=conversation)
            task = asyncio.create_task(self.serve(player, route, started))
            self.pending[player] = task
            task.add_done_callback(lambda _: self.pending.pop(player))
            return

        if self.public_chat and (language := online_count_language(question)):
            self.deliver(player, "online_status_unavailable", UNVERIFIED_STATE[language], started)
            return

        if self.player_roster is not None and self.public_chat:
            roster_reply = self.player_roster.list_reply(question)
            if roster_reply is not None:
                _lang, text = roster_reply
                self.deliver(player, "roster_list", text, started)
                return

        route = route_question(question)
        if route.kind == "reference" and (self.public_chat or self.session_lines is None):
            # The publisher records context only after AMP acknowledges delivery.
            conversation = begin_conversation() if begin_conversation is not None else None
            tracked = None
            if repair_token is not None or conversation is not None:
                tracked = CharacterPrompt(route.language, question, repair_token=repair_token,
                                          conversation=conversation, reviewed_topic=route.value if conversation is not None else "")
            self.deliver(player, "reference", REPLIES[route.language][route.value], started, prompt=tracked)
            return
        character = self.public_chat or self.session_lines is not None
        lore_topic, lore_fact = (
            self.fact_index.lookup_lore(question, route.language)
            if character and self.public_chat and route.kind != "joke"
            else ("", "")
        )
        unverified_language = (
            unverified_attestation_language(question, allow_server_state_question=bool(lore_fact))
            if character else None
        )
        if unverified_language:
            self.deliver(player, "server_state_unverified", UNVERIFIED_STATE[unverified_language], started)
            return
        if not character and route.kind == "unknown":
            self.fallback(player, route.language, "unknown", started)
            return
        if player in self.pending or len(self.pending) >= MAX_PENDING:
            self.fallback(player, route.language, "busy", started)
            return

        if character:
            conversation = begin_conversation() if begin_conversation is not None else None
            topic = route.value if route.kind == "reference" else ""
            repair_subject = None
            if not topic:
                normalized = normalize_question(question)
                item, action = explicit_item_question(question)
                if item:
                    topic = "elytra" if (item, action) == ("elytra", "acquisition") else f"{item}_{action}"
                elif COMPASS_QUESTION.fullmatch(normalized):
                    topic = "compass"
                elif self.repair_context and REPAIR_FOLLOWUP.fullmatch(normalized):
                    repair_subject = repair_item or ""
                    if repair_subject:
                        topic = f"{repair_subject}_repair"
            if conversation is not None and conversation.followup:
                if conversation.previous is None:
                    self.deliver(player, "conversation_clarification", CLARIFICATION[route.language], started)
                    return
                if not topic and repair_subject is None:
                    topic = conversation.previous.reviewed_topic
            fact = FACTS[route.language].get(topic, "")
            if not fact and topic:
                fact = self.fact_index.card(topic, route.language)
            if not fact and lore_fact and repair_subject is None:
                topic, fact = lore_topic, lore_fact
            if not fact and self.player_roster is not None and self.public_chat and repair_subject is None and route.kind != "joke":
                roster_fact = self.player_roster.player_fact(question, route.language)
                if roster_fact:
                    fact = roster_fact
            if not fact and self.public_chat and repair_subject is None and route.kind != "joke" and not PRIVATE_STATE.search(question):
                matched_topic, matched_fact = self.fact_index.lookup(question, route.language)
                if matched_fact:
                    topic, fact = matched_topic, matched_fact
            route = CharacterPrompt(
                route.language, question, fact, repair_subject, repair_token, conversation,
                reviewed_topic=topic if conversation is not None and fact else "",
                speaker=player if (room_chat or indirect_mention) else "",
                room_chat=room_chat,
                server_events=server_events,
                indirect_mention=indirect_mention,
            )
        task = asyncio.create_task(self.serve(player, route, started))
        self.pending[player] = task
        task.add_done_callback(lambda _: self.pending.pop(player))

    def deliver(self, player, event, text, started, *, prompt=None, **metrics):
        elapsed = asyncio.get_running_loop().time() - started
        sent = False
        if not self.closed and elapsed < self.deadline_s:
            deadline = started + self.deadline_s
            if isinstance(prompt, CharacterPrompt) and self.send_tracked_reply is not None:
                sent = self.send_tracked_reply(player, text, deadline, prompt)
            else:
                sent = self.send(player, text, deadline)
        self.report(event=event, elapsed_s=round(elapsed, 4), sent=bool(sent), **metrics)

    def fallback(self, player, language, event, started, **metrics):
        self.situation(player, language, "fallback", event, started, **metrics)

    def situation(self, player, language, kind, event, started, **metrics):
        if self.session_lines is not None:
            lines = self.session_lines[language, kind]
            if not lines:
                elapsed = asyncio.get_running_loop().time() - started
                self.report(event=event, elapsed_s=round(elapsed, 4), sent=False,
                            session_lines_exhausted=True, **metrics)
                return
            text = lines.popleft()
        elif event == "notice":
            text = WAITING[language]
        elif event == "timeout":
            text = REPLIES[language]["timeout"]
        else:
            text = self.choose(UNKNOWN_REPLIES[language])
        self.deliver(player, event, text, started, **metrics)

    async def serve(self, player, route, started):
        loop = asyncio.get_running_loop()
        job = Generation(asyncio.Event())
        work_deadline = started + self.deadline_s - self.delivery_margin_s

        async def check():
            async with self.slot:
                if loop.time() >= work_deadline:
                    raise asyncio.TimeoutError
                job.backend_started = loop.time()
                job.active.set()

                def first_token():
                    job.first_token = loop.time()

                try:
                    return await self.inference.reply(route, work_deadline, first_token)
                finally:
                    job.finished = loop.time()

        async def waiting_notice():
            notice_at = started + self.notice_s
            if self.session_lines is None:
                await job.active.wait()
            await asyncio.sleep(max(0, notice_at - loop.time()))
            if self.session_lines is not None and (
                job.backend_started is None or job.backend_started > notice_at or job.first_token is not None
                or not self.session_lines.get((route.language, "notice"))
            ):
                return
            if not checking.done() and loop.time() < work_deadline:
                self.situation(player, route.language, "notice", "notice", started, **metrics())

        def metrics():
            return {
                "queue_s": None if job.backend_started is None else round(job.backend_started - started, 4),
                "ttft_s": None if job.first_token is None else round(job.first_token - job.backend_started, 4),
                "backend_s": None if job.finished is None else round(job.finished - job.backend_started, 4),
            }

        is_event_reaction = isinstance(route, CharacterPrompt) and bool(route.event_reaction)
        checking = asyncio.create_task(check())
        notice = None if (self.public_chat or is_event_reaction) else asyncio.create_task(waiting_notice())
        try:
            await asyncio.wait({checking}, timeout=max(0, work_deadline - loop.time()))
            if not checking.done() or loop.time() >= work_deadline:
                raise asyncio.TimeoutError
            reply = checking.result()
            if reply:
                self.deliver(player, "generated", reply, started, prompt=route, **metrics())
            elif is_event_reaction:
                self.report(event="event_reaction_dropped", reaction=route.event_reaction,
                            reason="model_abstained", elapsed_s=round(loop.time() - started, 4),
                            sent=False, **metrics())
            else:
                self.fallback(player, route.language, "model_abstained", started, **metrics())
        except asyncio.TimeoutError:
            timings = metrics()
            if job.backend_started is None:
                timings["queue_s"] = round(loop.time() - started, 4)
            if is_event_reaction:
                self.report(event="event_reaction_dropped", reaction=route.event_reaction,
                            reason="timeout", elapsed_s=round(loop.time() - started, 4),
                            sent=False, cancelled=not checking.done(), **timings)
            else:
                self.fallback(player, route.language, "timeout", started, cancelled=not checking.done(), **timings)
        except (InferenceError, OSError, ValueError) as error:
            code = str(error) if isinstance(error, InferenceError) else type(error).__name__
            if is_event_reaction:
                self.report(event="event_reaction_dropped", reaction=route.event_reaction,
                            reason="backend_error", error=code,
                            elapsed_s=round(loop.time() - started, 4), sent=False, **metrics())
            else:
                self.fallback(player, route.language, "backend_error", started, error=code, **metrics())
        finally:
            checking.cancel()
            if notice is not None:
                notice.cancel()
            await asyncio.gather(*(task for task in (checking, notice) if task is not None), return_exceptions=True)
            if job.backend_started is not None:
                self.report(event="backend_finished", **metrics())

    async def close(self):
        if self.closed:
            return
        self.closed = True
        tasks = list(self.pending.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
