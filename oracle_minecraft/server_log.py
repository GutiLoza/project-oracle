"""Read-only, rotation-safe tailer for Official Vanilla Java logs/latest.log."""

import os
from pathlib import Path
import re
import stat

from .player_events import PlayerEvent


MAX_READ_BYTES = 65_536
MAX_LINE_BUFFER = 4_096

LOG_PREFIX = re.compile(r"^\[[0-9]{2}:[0-9]{2}:[0-9]{2}\] \[Server thread/INFO\]: (?P<body>[^\r\n]+)$")
JOIN_LINE = re.compile(r"^(?P<player>[A-Za-z0-9_]{1,16}) joined the game$")
LEAVE_LINE = re.compile(r"^(?P<player>[A-Za-z0-9_]{1,16}) left the game$")
ADVANCEMENT_TIERS = {
    "made the advancement": "task",
    "reached the goal": "goal",
    "completed the challenge": "challenge",
}
ADVANCEMENT_LINE = re.compile(
    r"^(?P<player>[A-Za-z0-9_]{1,16}) has (?P<verb>made the advancement|completed the challenge|reached the goal) "
    r"\[(?P<adv>[^\r\n\[\]]{1,64})\]$"
)
DEATH_LINE = re.compile(
    r"^(?P<player>[A-Za-z0-9_]{1,16}) (?P<cause>"
    r"(?:was (?:slain|shot|blown up|killed|fireballed|pummeled|impaled|skewered|"
    r"obliterated|squashed|stung|poked|pricked|burnt|burned|doomed|struck)"
    r"|fell (?:from|off|out|while|too)"
    r"|hit the ground"
    r"|tried to swim in lava"
    r"|burned to death"
    r"|went up in flames"
    r"|walked into (?:fire|a cactus|danger)"
    r"|discovered the floor was lava"
    r"|drowned"
    r"|suffocated in a wall"
    r"|starved to death"
    r"|froze to death"
    r"|withered away"
    r"|died"
    r"|blew up"
    r"|experienced kinetic energy"
    r"|didn't want to live)"
    r"[^\r\n]{0,120})$"
)
CUSTOM_ITEM_SUFFIX = re.compile(r" using \[.*\]$")
# Citizens2 console right-click hook (`bukkit:help oracle_npc_interact:<p>`). Matched strictly
# BEFORE stripping SYSTEM_CHAT_PREFIX so neither player chat (`<Name>`) nor broadcast messages
# (`System chat: ...`) nor player `/help` (`Name issued server command: ...`) can spoof a click.
NPC_INTERACT_LINE = re.compile(
    r"^(?:\x1b\[[0-9;]*m|§[0-9A-FK-ORa-fk-or])*No help for oracle_npc_interact:"
    r"(?P<player>[A-Za-z0-9_]{1,16})(?:\x1b\[[0-9;]*m)?$"
)
# Newer server builds log broadcast messages (joins, leaves, deaths, advancements) with this
# fixed prefix. Player chat keeps its "<Name>" prefix, so it can never reach the exact-line patterns.
SYSTEM_CHAT_PREFIX = "System chat: "


def parse_vanilla_log_line(line, epoch_ms):
    """Parse one complete vanilla Java INFO line, rejecting all player chat prefixes."""
    text = line.rstrip("\r\n")
    match = LOG_PREFIX.fullmatch(text)
    if not match:
        return None
    body = match["body"]
    interacted = NPC_INTERACT_LINE.fullmatch(body)
    if interacted:
        return PlayerEvent("npc_interact", interacted["player"], epoch_ms)
    if body.startswith(SYSTEM_CHAT_PREFIX):
        body = body[len(SYSTEM_CHAT_PREFIX):]
    if not body or body[0] in "<[*/ ":
        return None
    joined = JOIN_LINE.fullmatch(body)
    if joined:
        return PlayerEvent("join", joined["player"], epoch_ms)
    left = LEAVE_LINE.fullmatch(body)
    if left:
        return PlayerEvent("leave", left["player"], epoch_ms)
    adv = ADVANCEMENT_LINE.fullmatch(body)
    if adv:
        title = " ".join(adv["adv"].replace("§", "").split())[:64]
        if title:
            return PlayerEvent(
                "advancement", adv["player"], epoch_ms,
                detail=title, tier=ADVANCEMENT_TIERS[adv["verb"]],
            )
    # Strip player-renamed weapon brackets ("[Custom Item]") before length check so
    # anvil-renamed items can never inject untrusted instructions into death context.
    sanitized_body = CUSTOM_ITEM_SUFFIX.sub("", body)
    died = DEATH_LINE.fullmatch(sanitized_body)
    if died:
        cause = " ".join(died["cause"].replace("§", "").split())[:96]
        if cause:
            return PlayerEvent("death", died["player"], epoch_ms, detail=cause)
    return None


class ServerLogTailer:
    """Tail newly appended lines from latest.log without replaying pre-start history."""

    def __init__(self, path):
        self.path = Path(path)
        self._fd = None
        self._identity = None
        self._offset = 0
        self._partial = b""

    def open_at_end(self):
        self.close()
        fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise ValueError("server log must be a regular file")
            self._fd = fd
            self._identity = (st.st_dev, st.st_ino)
            self._offset = st.st_size
            self._partial = b""
        except BaseException:
            os.close(fd)
            raise

    def _reopen_from_start_if_rotated(self):
        st = os.stat(self.path, follow_symlinks=False)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError("server log is no longer a regular file")
        if self._fd is None or (st.st_dev, st.st_ino) != self._identity or st.st_size < self._offset:
            self.close()
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            st_new = os.fstat(fd)
            self._fd = fd
            self._identity = (st_new.st_dev, st_new.st_ino)
            self._offset = 0
            self._partial = b""

    def poll(self, now_ms):
        self._reopen_from_start_if_rotated()
        chunk = os.pread(self._fd, MAX_READ_BYTES, self._offset)
        if not chunk:
            return ()
        self._offset += len(chunk)
        data = self._partial + chunk
        *lines, remainder = data.split(b"\n")
        self._partial = remainder if len(remainder) <= MAX_LINE_BUFFER else b""
        events = []
        for raw in lines:
            try:
                decoded = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
            event = parse_vanilla_log_line(decoded, now_ms)
            if event is not None:
                events.append(event)
        return tuple(events)

    def close(self):
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
        self._identity = None
        self._partial = b""
