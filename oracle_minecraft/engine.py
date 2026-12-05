"""Bound player-triggered work and enforce a deadline from chat arrival."""

import asyncio
from dataclasses import dataclass
import random

from .conversation import CLARIFICATION
from .inference import CharacterPrompt, InferenceError
from .player_events import PlayerEventPrompt
from .reference import FACTS, REPLIES, UNKNOWN_REPLIES, normalize_question
from .routing import COMPASS_QUESTION, REPAIR_FOLLOWUP, addressed_question, explicit_item_question, route_question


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


@dataclass
class Generation:
    active: asyncio.Event
    backend_started: float = None
    first_token: float = None
    finished: float = None


class Oracle:
    def __init__(self, inference, send, report, choose=random.choice,
                 notice_s=None, deadline_s=None, delivery_margin_s=DELIVERY_MARGIN_S,
                 session_lines=None, send_generated=None, repair_context=False):
        self.inference = inference
        self.send = send
        self.send_generated = send_generated
        self.repair_context = repair_context
        self.report = report
        self.choose = choose
        default_notice, default_deadline = (
            (CHARACTER_NOTICE_S, CHARACTER_DEADLINE_S) if session_lines is not None else (NOTICE_S, DEADLINE_S)
        )
        self.notice_s = default_notice if notice_s is None else notice_s
        self.deadline_s = default_deadline if deadline_s is None else deadline_s
        self.delivery_margin_s = delivery_margin_s
        self.session_lines = session_lines
        self.pending = {}
        self.slot = asyncio.Lock()
        self.closed = False

    def submit(self, player, message, started, *, repair_item=None, repair_token=None, event_prompt=None,
               conversation=None):
        if self.closed:
            return
        question = addressed_question(message)
        if not question:
            return

        route = event_prompt if event_prompt is not None else route_question(question)
        if event_prompt is not None:
            if event_prompt.observed is None:
                self.deliver(player, "player_event_unavailable", event_prompt.uncertainty, started)
                return
        elif self.session_lines is not None:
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
            fact = FACTS[route.language].get(topic, "")
            if conversation is not None and conversation.followup and conversation.previous is None:
                self.deliver(player, "conversation_clarification", CLARIFICATION[route.language], started)
                return
            route = CharacterPrompt(route.language, question, fact, repair_subject, repair_token, conversation)
        elif route.kind == "reference":
            self.deliver(player, "reference", REPLIES[route.language][route.value], started)
            return
        elif route.kind == "unknown":
            self.fallback(player, route.language, "unknown", started)
            return

        if player in self.pending or len(self.pending) >= MAX_PENDING:
            self.fallback(player, route.language, "busy", started, event_prompt=event_prompt)
        else:
            task = asyncio.create_task(self.serve(player, route, started))
            self.pending[player] = task
            task.add_done_callback(lambda _: self.pending.pop(player))

    def deliver(self, player, event, text, started, *, prompt=None, **metrics):
        elapsed = asyncio.get_running_loop().time() - started
        sent = False
        if not self.closed and elapsed < self.deadline_s:
            deadline = started + self.deadline_s
            if isinstance(prompt, CharacterPrompt) and self.send_generated is not None:
                sent = self.send_generated(player, text, deadline, prompt)
            else:
                sent = self.send(player, text, deadline)
        self.report(event=event, elapsed_s=round(elapsed, 4), sent=bool(sent), **metrics)

    def fallback(self, player, language, event, started, *, event_prompt=None, **metrics):
        if event_prompt is not None:
            self.deliver(player, event, event_prompt.uncertainty, started, **metrics)
        else:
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
        event_prompt = route if isinstance(route, PlayerEventPrompt) else None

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

        checking = asyncio.create_task(check())
        notice = asyncio.create_task(waiting_notice())
        try:
            await asyncio.wait({checking}, timeout=max(0, work_deadline - loop.time()))
            if not checking.done() or loop.time() >= work_deadline:
                raise asyncio.TimeoutError
            reply = checking.result()
            if reply:
                self.deliver(player, "generated", reply, started, prompt=route, **metrics())
            else:
                self.fallback(player, route.language, "model_abstained", started, event_prompt=event_prompt, **metrics())
        except asyncio.TimeoutError:
            timings = metrics()
            if job.backend_started is None:
                timings["queue_s"] = round(loop.time() - started, 4)
            self.fallback(player, route.language, "timeout", started, event_prompt=event_prompt,
                          cancelled=not checking.done(), **timings)
        except (InferenceError, OSError, ValueError) as error:
            code = str(error) if isinstance(error, InferenceError) else type(error).__name__
            self.fallback(player, route.language, "backend_error", started, event_prompt=event_prompt,
                          error=code, **metrics())
        finally:
            notice.cancel()
            checking.cancel()
            await asyncio.gather(checking, notice, return_exceptions=True)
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
