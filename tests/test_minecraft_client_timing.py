import json
import unittest

from benchmarks.scripts.minecraft_client_timing import PILOT_JOKE, timing_rows
from oracle_minecraft.engine import WAITING
from oracle_minecraft.reference import UNKNOWN_REPLIES


def line(clock, text):
    return f"[{clock}] [Render thread/INFO]: [CHAT] {text}\n"


class MinecraftClientTimingTests(unittest.TestCase):
    def test_ignores_the_other_players_echo_in_an_overlap(self):
        rows = list(timing_rows([
            line("12:00:00", f"<SyntheticPlayer> {PILOT_JOKE}"),
            line("12:00:01", f"<SecondPlayer> {PILOT_JOKE}"),
            line("12:00:03", "[Oracle] " + WAITING["es"]),
            line("12:00:07", "[Oracle] una respuesta sintética"),
        ], player="SyntheticPlayer"))
        self.assertEqual(rows, [{"outcome": "reply", "notice_s": 3, "final_s": 7}])

    def test_uses_one_client_clock_across_midnight_and_reports_no_chat_text(self):
        rows = list(timing_rows([
            line("23:59:58", f"<SyntheticPlayer> {PILOT_JOKE}"),
            line("00:00:01", "[Oracle] " + WAITING["es"]),
            line("00:00:05", "[Oracle] una respuesta sintética"),
        ]))
        self.assertEqual(rows, [{"outcome": "reply", "notice_s": 3, "final_s": 7}])
        self.assertNotIn("SyntheticPlayer", json.dumps(rows))
        self.assertNotIn("sintética", json.dumps(rows))

    def test_separates_overlapping_unanswered_and_fallback_cases(self):
        probe = f"<SyntheticPlayer> {PILOT_JOKE}"
        fallback = "[Oracle] " + UNKNOWN_REPLIES["es"][0]
        self.assertEqual(list(timing_rows([
            line("12:00:00", probe),
            line("12:00:02", probe),
            line("12:00:05", fallback),
            line("12:00:15", probe),
            line("12:00:36", "unrelated"),
            line("12:00:37", probe),
            line("12:00:41", fallback),
            line("12:00:44", probe),
        ])), [
            {"outcome": "ambiguous"},
            {"outcome": "no_reply_within_window"},
            {"outcome": "fallback", "notice_s": None, "final_s": 4},
            {"outcome": "capture_ended_before_reply"},
        ])
