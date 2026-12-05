"""Shared Minecraft Java chat validation and command formatting."""

import json
import re


PLAYER_NAME = re.compile(r"[a-zA-Z0-9_]{1,16}")


def tellraw(player, text, *, public=False):
    if not PLAYER_NAME.fullmatch(player):
        raise ValueError("invalid Minecraft player name")
    target = "@a" if public else player
    label = f"[Oracle → {player}]" if public else "[Oracle]"
    payload = json.dumps({"text": f"{label} {text}"}, ensure_ascii=False, separators=(",", ":"))
    return f"tellraw {target} {payload}"
