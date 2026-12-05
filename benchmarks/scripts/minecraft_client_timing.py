"""Report timing for the fixed Oracle pilot question in a Minecraft Java client log."""

import argparse
import json
from pathlib import Path
import re
import sys

# Preserve direct execution from the project root or another working directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from oracle_minecraft.amp_pilot import PILOT_JOKE
from oracle_minecraft.chat import PLAYER_NAME
from oracle_minecraft.engine import DEADLINE_S, WAITING
from oracle_minecraft.reference import REPLIES, UNKNOWN_REPLIES


CLOCK = re.compile(r"^\[(\d{2}):(\d{2}):(\d{2})\]")
PROBE = re.compile(r"<([A-Za-z0-9_]{1,16})> " + re.escape(PILOT_JOKE), re.IGNORECASE)
FALLBACK = {*UNKNOWN_REPLIES["es"], *UNKNOWN_REPLIES["en"]}


def timing_rows(lines, player=None):
    """Associate only unambiguous, sequential synthetic requests and Oracle replies."""
    started = notice = previous = None
    ambiguous = False
    day = 0
    for line in lines:
        stamp = CLOCK.match(line)
        if not stamp:
            continue
        hour, minute, second = map(int, stamp.groups())
        tick = hour * 3600 + minute * 60 + second
        if previous is not None and previous - tick > 12 * 3600:
            day += 86400
        previous = tick
        current = day + tick
        _, marker, message = line.rstrip("\n\r").partition("[CHAT] ")
        if not marker:
            continue
        if started is not None and current - started > DEADLINE_S + 1:
            yield {"outcome": "ambiguous" if ambiguous else "no_reply_within_window"}
            started = None
        probe = PROBE.fullmatch(message)
        if probe and (player is None or player.casefold() == probe[1].casefold()):
            ambiguous = started is not None
            started, notice = current, None
            continue
        if started is None or current < started or not message.startswith("[Oracle] "):
            continue
        reply = message.removeprefix("[Oracle] ")
        if reply in WAITING.values():
            if notice is not None:
                ambiguous = True
            notice = current - started
            continue
        if ambiguous:
            yield {"outcome": "ambiguous"}
        else:
            outcome = "reply"
            if reply in FALLBACK:
                outcome = "fallback"
            elif reply in (REPLIES["en"]["timeout"], REPLIES["es"]["timeout"]):
                outcome = "timeout"
            yield {"outcome": outcome, "notice_s": notice, "final_s": current - started}
        started = None
    if started is not None:
        yield {"outcome": "ambiguous" if ambiguous else "capture_ended_before_reply"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--player", help="match only the local player's own probe")
    args = parser.parse_args()
    if args.player is not None and not PLAYER_NAME.fullmatch(args.player):
        parser.error("--player must be a valid Java username")
    with args.log.open(encoding="utf-8", errors="replace") as captured:
        for row in timing_rows(captured, args.player):
            print(json.dumps(row))


if __name__ == "__main__":
    main()
