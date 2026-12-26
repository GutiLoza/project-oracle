#!/usr/bin/env python3
"""Deterministic mission pool rotator for Misiones + OracleCompanion.

Selects N active missions from a curated JSON pool (default: 2 of 10 per day in
America/New_York), renders them into Misiones's `quests.yml` while preserving
permanent quests verbatim, and updates OracleCompanion's `config.yml` `quests:`
block so Oracle speaks the matching Spanish accept/complete lines for the
cycle-suffixed quest IDs.

Zero external dependencies (Python 3.9+ stdlib only).
"""

from __future__ import annotations

import argparse
from datetime import date, datetime
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlparse
import urllib.request
from zoneinfo import ZoneInfo


QUEST_ID_RE = re.compile(r"^[a-z0-9_-]+$")
VALID_TYPES = frozenset({"MINE", "CRAFT", "KILL", "LOCATION", "RAID", "DELIVER"})
RELOAD_COMMANDS = ("misionadmin reload", "oraclecompanion reload")


def yaml_quote(value: str) -> str:
    """Safely double-quote a single-line YAML string."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    return f'"{escaped}"'


def load_pool(path: Path) -> dict:
    pool = json.loads(path.read_text(encoding="utf-8"))
    missions = pool.get("missions")
    if not isinstance(missions, list) or not missions:
        raise ValueError("mission pool must contain a non-empty 'missions' list")
    seen: set[str] = set()
    for m in missions:
        mid = m.get("id", "")
        if not QUEST_ID_RE.fullmatch(mid):
            raise ValueError(f"invalid mission id: {mid!r}")
        if mid in seen:
            raise ValueError(f"duplicate mission id: {mid!r}")
        seen.add(mid)
        objs = m.get("objectives") or []
        if not objs:
            raise ValueError(f"mission {mid!r} must have at least one objective")
        for obj in objs:
            if obj.get("type") not in VALID_TYPES:
                raise ValueError(f"mission {mid!r} has invalid objective type: {obj.get('type')!r}")
            if int(obj.get("amount", 0)) < 1:
                raise ValueError(f"mission {mid!r} objective amount must be >= 1")
        if not m.get("oracle_accepted") or not m.get("oracle_completed"):
            raise ValueError(f"mission {mid!r} missing oracle_accepted or oracle_completed")
    return pool


def select_active_missions(pool: dict, target_date: date) -> list[dict]:
    """Deterministically pick `active_count` missions for `target_date`."""
    missions = pool["missions"]
    active_count = max(1, min(int(pool.get("active_count", 2)), len(missions)))
    cycle_days = max(1, int(pool.get("cycle_days", 1)))
    epoch = date.fromisoformat(pool.get("epoch_date", "2026-12-14"))

    cycle_index = (target_date - epoch).days // cycle_days
    start = (cycle_index * active_count) % len(missions)
    suffix = target_date.strftime("%Y%m%d")

    selected = []
    for offset in range(active_count):
        base = missions[(start + offset) % len(missions)]
        entry = dict(base)
        entry["active_id"] = f"{base['id']}_{suffix}"
        selected.append(entry)
    return selected


def render_quest_yaml(mission: dict, *, data_version: int) -> str:
    """Render one mission block at 2-space indentation under `quests:`."""
    lines = [
        f"  {mission['active_id']}:",
        f"    name: {yaml_quote(mission['name'])}",
        f"    description: {yaml_quote(mission['description'])}",
        "    repeatable: false",
        "    objectives:",
    ]
    for idx, obj in enumerate(mission["objectives"], start=1):
        lines.extend([
            f"      '{idx}':",
            f"        type: {obj['type']}",
            f"        target: {obj['target']}",
            f"        amount: {int(obj['amount'])}",
            f"        world: {yaml_quote(obj.get('world', ''))}",
            f"        x: {float(obj.get('x', 0.0))}",
            f"        y: {float(obj.get('y', 0.0))}",
            f"        z: {float(obj.get('z', 0.0))}",
        ])
    lines.extend([
        "    reward:",
        f"      xp: {int(mission.get('xp', 0))}",
        f"      money: {int(mission.get('money', 0))}",
        "      commands: []",
    ])
    rewards = mission.get("rewards") or []
    if rewards:
        lines.append("      items:")
        for item in rewards:
            lines.extend([
                "      - ==: org.bukkit.inventory.ItemStack",
                f"        DataVersion: {data_version}",
                f"        id: {item['id']}",
                f"        count: {int(item['count'])}",
                "        schema_version: 1",
            ])
    else:
        lines.append("      items: []")
    return "\n".join(lines) + "\n"


def extract_preserved_quest_blocks(quests_yml: str, pool_base_ids: set[str], preserve_ids: set[str]) -> list[str]:
    """Keep top-level `quests:` children that are NOT managed by the rotation pool."""
    lines = quests_yml.splitlines(keepends=True)
    in_quests = False
    blocks: list[tuple[str, list[str]]] = []
    current_id: str | None = None
    current_lines: list[str] = []

    def flush():
        nonlocal current_id, current_lines
        if current_id is not None:
            blocks.append((current_id, current_lines))
        current_id = None
        current_lines = []

    for line in lines:
        if not in_quests:
            if line.rstrip() == "quests:":
                in_quests = True
            continue
        if line and not line[0].isspace() and not line.startswith("#"):
            flush()
            break
        m = re.match(r"^  ([a-zA-Z0-9_-]+):\s*$", line)
        if m:
            flush()
            current_id = m.group(1)
            current_lines = [line]
        elif current_id is not None:
            current_lines.append(line)
    flush()

    kept: list[str] = []
    for qid, qlines in blocks:
        if qid in preserve_ids:
            kept.append("".join(qlines).rstrip("\n") + "\n")
            continue
        is_managed = qid in pool_base_ids or any(
            qid.startswith(f"{base}_") and re.fullmatch(r"\d{8}", qid[len(base) + 1:])
            for base in pool_base_ids
        )
        if not is_managed:
            kept.append("".join(qlines).rstrip("\n") + "\n")
    return kept


def build_quests_yml(existing_quests_yml: str, pool: dict, selected: list[dict]) -> str:
    pool_base_ids = {m["id"] for m in pool["missions"]} | set(pool.get("retired_quest_ids") or [])
    preserve_ids = set(pool.get("preserve_quest_ids") or [])
    data_version = int(pool.get("item_data_version", 5023))

    kept = extract_preserved_quest_blocks(existing_quests_yml, pool_base_ids, preserve_ids)
    rendered = [render_quest_yaml(m, data_version=data_version) for m in selected]
    return "quests:\n" + "".join(kept) + "".join(rendered)


def build_companion_config_yml(existing_config_yml: str, selected: list[dict]) -> str:
    """Replace the `quests:` section in OracleCompanion's config.yml with active entries."""
    lines = existing_config_yml.splitlines(keepends=True)
    out: list[str] = []
    in_quests = False

    for line in lines:
        if not in_quests:
            if line.rstrip() == "quests:":
                in_quests = True
                continue
            out.append(line)
        else:
            # A non-indented non-comment line ends the `quests:` section.
            if line.strip() and not line[0].isspace() and not line.lstrip().startswith("#"):
                in_quests = False
                out.append(line)

    if out and not out[-1].endswith("\n"):
        out[-1] += "\n"
    if out and out[-1].strip():
        out.append("\n")

    out.append("quests:\n")
    for m in selected:
        out.append(f"  {m['active_id']}:\n")
        out.append(f"    accepted: {yaml_quote(m['oracle_accepted'])}\n")
        out.append(f"    completed: {yaml_quote(m['oracle_completed'])}\n")
    return "".join(out)


def atomic_write(path: Path, content: str) -> None:
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def read_systemd_credential(name: str) -> str:
    cred_dir = os.environ.get("CREDENTIALS_DIRECTORY")
    if not cred_dir:
        raise RuntimeError("CREDENTIALS_DIRECTORY is not set")
    cred_path = Path(cred_dir) / name
    return cred_path.read_text(encoding="utf-8").strip()


def validate_loopback_amp_url(amp_url: str) -> str:
    parsed = urlparse(amp_url)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or not parsed.port:
        raise ValueError("amp_url must be an http://127.0.0.1:<port> loopback URL")
    return amp_url.rstrip("/")


def amp_post(base_url: str, method: str, payload: dict, *, session_id: str | None = None, timeout_s: float = 10.0):
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    body_payload = dict(payload)
    if session_id:
        headers["Authorization"] = f"Bearer {session_id}"
        body_payload["SESSIONID"] = session_id
    req = urllib.request.Request(
        f"{base_url}/API/Core/{method}",
        data=json.dumps(body_payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = resp.read().decode("utf-8", errors="replace").strip()
    data = json.loads(raw) if raw else None
    if isinstance(data, dict) and set(data) == {"result"}:
        data = data["result"]
    if isinstance(data, dict) and ("Title" in data or data.get("success") is False):
        raise RuntimeError(f"AMP {method} rejected")
    return data


def reload_plugins_via_amp(amp_url: str, username: str, password: str, commands=RELOAD_COMMANDS) -> None:
    base_url = validate_loopback_amp_url(amp_url)
    login = amp_post(base_url, "Login", {
        "username": username,
        "password": password,
        "token": "",
        "rememberMe": False,
    })
    if not isinstance(login, dict) or login.get("success") is not True or not login.get("sessionID"):
        raise RuntimeError("AMP login failed")
    session_id = login["sessionID"]
    try:
        for cmd in commands:
            amp_post(base_url, "SendConsoleMessage", {"message": cmd}, session_id=session_id)
    finally:
        try:
            amp_post(base_url, "Logout", {}, session_id=session_id)
        except Exception:
            pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rotate active Misiones quests from a JSON pool.")
    parser.add_argument("--pool", required=True, type=Path, help="Path to mission-pool.json")
    parser.add_argument("--quests-yml", required=True, type=Path, help="Path to plugins/Misiones/quests.yml")
    parser.add_argument("--companion-config", type=Path, help="Optional path to plugins/OracleCompanion/config.yml")
    parser.add_argument("--date", help="Override rotation date (YYYY-MM-DD); defaults to today in pool timezone")
    parser.add_argument("--amp-url", help="Optional loopback AMP URL (http://127.0.0.1:<port>) to reload plugins")
    parser.add_argument("--amp-user", help="AMP username (required with --amp-url)")
    parser.add_argument("--amp-password-credential", default="amp_password",
                        help="systemd credential name under CREDENTIALS_DIRECTORY (default: amp_password)")
    parser.add_argument("--dry-run", action="store_true", help="Print selected missions without writing files")
    args = parser.parse_args(argv)

    pool = load_pool(args.pool)
    if args.date:
        target_date = date.fromisoformat(args.date)
    else:
        tz = ZoneInfo(pool.get("timezone", "America/New_York"))
        target_date = datetime.now(tz).date()

    selected = select_active_missions(pool, target_date)
    existing_quests = args.quests_yml.read_text(encoding="utf-8") if args.quests_yml.exists() else "quests:\n"
    new_quests = build_quests_yml(existing_quests, pool, selected)

    new_companion = None
    if args.companion_config and args.companion_config.exists():
        existing_companion = args.companion_config.read_text(encoding="utf-8")
        new_companion = build_companion_config_yml(existing_companion, selected)

    active_ids = [m["active_id"] for m in selected]
    if args.dry_run:
        print(f"DRY_RUN date={target_date.isoformat()} active={','.join(active_ids)}")
        print("--- quests.yml ---")
        print(new_quests)
        if new_companion is not None:
            print("--- OracleCompanion/config.yml ---")
            print(new_companion)
        return 0

    atomic_write(args.quests_yml, new_quests)
    if new_companion is not None and args.companion_config is not None:
        atomic_write(args.companion_config, new_companion)

    reloaded = False
    if args.amp_url:
        if not args.amp_user:
            raise ValueError("--amp-user is required when --amp-url is set")
        password = read_systemd_credential(args.amp_password_credential)
        reload_plugins_via_amp(args.amp_url, args.amp_user, password)
        reloaded = True

    print(f"ROTATED date={target_date.isoformat()} active={','.join(active_ids)} reloaded={str(reloaded).lower()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
