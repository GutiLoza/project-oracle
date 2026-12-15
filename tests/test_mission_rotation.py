import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import rotate_missions as rm  # noqa: E402


SAMPLE_EXISTING_QUESTS = """quests:
  misiondia1:
    name: <gold>Mision Dia 1
    description: <blue>craftea una armadura de cuero
    repeatable: false
    objectives:
      '1':
        type: CRAFT
        target: leather_helmet
        amount: 1
        world: ''
        x: 0.0
        y: 0.0
        z: 0.0
    reward:
      xp: 0
      money: 0
      commands: []
      items: []
  escudo:
    name: <blue>mision secundaria
    description: <aqua>craftea un escudo
    repeatable: false
    objectives:
      '1':
        type: CRAFT
        target: shield
        amount: 1
        world: ''
        x: 0.0
        y: 0.0
        z: 0.0
    reward:
      xp: 0
      money: 0
      commands: []
      items: []
  guardia_del_castillo:
    name: <gold>Guardia del castillo
    description: <gray>old manual entry
    repeatable: false
    objectives:
      '1':
        type: KILL
        target: zombie
        amount: 5
        world: ''
        x: 0.0
        y: 0.0
        z: 0.0
    reward:
      xp: 0
      money: 0
      commands: []
      items: []
"""


class MissionRotationTests(unittest.TestCase):
    def setUp(self):
        self.pool_path = REPO_ROOT / "configs" / "missions" / "mission-pool.json"
        self.pool = rm.load_pool(self.pool_path)

    def test_pool_has_ten_valid_unique_missions(self):
        self.assertEqual(len(self.pool["missions"]), 10)
        ids = [m["id"] for m in self.pool["missions"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_five_day_cycle_covers_all_ten_missions_without_duplicates(self):
        seen_base_ids = []
        start = datetime.date(2026, 12, 14)
        for day_offset in range(5):
            day = start + datetime.timedelta(days=day_offset)
            selected = rm.select_active_missions(self.pool, day)
            self.assertEqual(len(selected), 2)
            self.assertNotEqual(selected[0]["id"], selected[1]["id"])
            for entry in selected:
                self.assertTrue(entry["active_id"].endswith(day.strftime("_%Y%m%d")))
                seen_base_ids.append(entry["id"])
        self.assertEqual(len(seen_base_ids), 10)
        self.assertEqual(len(set(seen_base_ids)), 10)

    def test_build_quests_yml_preserves_permanent_and_replaces_managed(self):
        day1 = datetime.date(2026, 12, 14)
        day2 = datetime.date(2026, 12, 15)

        out1 = rm.build_quests_yml(
            SAMPLE_EXISTING_QUESTS, self.pool, rm.select_active_missions(self.pool, day1)
        )
        self.assertIn("  misiondia1:\n", out1)
        self.assertIn("  escudo:\n", out1)
        self.assertNotIn("  guardia_del_castillo:\n", out1)
        self.assertIn("  guardia_del_castillo_20261214:\n", out1)
        self.assertIn("  turno_en_la_mina_20261214:\n", out1)
        self.assertIn("DataVersion: 5023", out1)

        out2 = rm.build_quests_yml(
            out1, self.pool, rm.select_active_missions(self.pool, day2)
        )
        self.assertIn("  misiondia1:\n", out2)
        self.assertIn("  escudo:\n", out2)
        self.assertNotIn("guardia_del_castillo_20261214", out2)
        self.assertIn("  caza_de_esqueletos_20261215:\n", out2)
        self.assertIn("  vena_de_hierro_20261215:\n", out2)

        # Day 5 includes multi-objective ultima_guardia
        day5 = datetime.date(2026, 12, 18)
        out5 = rm.build_quests_yml(
            out2, self.pool, rm.select_active_missions(self.pool, day5)
        )
        self.assertIn("  piedra_del_portal_20261218:\n", out5)
        self.assertIn("  ultima_guardia_20261218:\n", out5)
        self.assertIn("      '2':\n", out5)

    def test_build_companion_config_updates_only_quests_block(self):
        companion_src = (
            REPO_ROOT / "oracle_companion" / "src" / "main" / "resources" / "config.yml"
        ).read_text(encoding="utf-8")
        selected = rm.select_active_missions(self.pool, datetime.date(2026, 12, 14))
        updated = rm.build_companion_config_yml(companion_src, selected)

        self.assertIn("oracle-npc-id: 0", updated)
        self.assertIn('prefix: "<light_purple>[Oracle]</light_purple> <white>"', updated)
        self.assertNotIn("  guardia_del_castillo:\n", updated)
        self.assertIn("  guardia_del_castillo_20261214:\n", updated)
        self.assertIn("  turno_en_la_mina_20261214:\n", updated)

    def test_cli_atomic_write_and_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            quests_file = tmp_path / "quests.yml"
            companion_file = tmp_path / "config.yml"
            quests_file.write_text(SAMPLE_EXISTING_QUESTS, encoding="utf-8")
            companion_file.write_text(
                (REPO_ROOT / "oracle_companion" / "src" / "main" / "resources" / "config.yml").read_text(
                    encoding="utf-8"
                ),
                encoding="utf-8",
            )

            rc = rm.main([
                "--pool", str(self.pool_path),
                "--quests-yml", str(quests_file),
                "--companion-config", str(companion_file),
                "--date", "2026-12-14",
                "--dry-run",
            ])
            self.assertEqual(rc, 0)
            self.assertIn("old manual entry", quests_file.read_text(encoding="utf-8"))

            rc = rm.main([
                "--pool", str(self.pool_path),
                "--quests-yml", str(quests_file),
                "--companion-config", str(companion_file),
                "--date", "2026-12-14",
            ])
            self.assertEqual(rc, 0)
            self.assertIn("guardia_del_castillo_20261214:", quests_file.read_text(encoding="utf-8"))
            self.assertIn("guardia_del_castillo_20261214:", companion_file.read_text(encoding="utf-8"))

    def test_validate_loopback_amp_url_rejects_non_loopback(self):
        with self.assertRaises(ValueError):
            rm.validate_loopback_amp_url("http://10.0.0.5:8080")
        with self.assertRaises(ValueError):
            rm.validate_loopback_amp_url("https://127.0.0.1:8080")
        self.assertEqual(rm.validate_loopback_amp_url("http://127.0.0.1:8080/"), "http://127.0.0.1:8080")

    def test_amp_reload_sends_login_commands_and_logout(self):
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                calls.append((self.path, body))
                if self.path == "/API/Core/Login":
                    resp = {"success": True, "sessionID": "test-session-123"}
                else:
                    resp = None
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                if resp is not None:
                    self.wfile.write(json.dumps(resp).encode("utf-8"))

        server = HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                cred_dir = Path(tmp) / "creds"
                cred_dir.mkdir()
                (cred_dir / "amp_password").write_text("secret-pass\n", encoding="utf-8")
                quests_file = Path(tmp) / "quests.yml"
                quests_file.write_text(SAMPLE_EXISTING_QUESTS, encoding="utf-8")

                old_cred = os.environ.get("CREDENTIALS_DIRECTORY")
                os.environ["CREDENTIALS_DIRECTORY"] = str(cred_dir)
                try:
                    rc = rm.main([
                        "--pool", str(self.pool_path),
                        "--quests-yml", str(quests_file),
                        "--date", "2026-12-15",
                        "--amp-url", f"http://127.0.0.1:{port}",
                        "--amp-user", "oracle-bot",
                        "--amp-password-credential", "amp_password",
                    ])
                finally:
                    if old_cred is None:
                        os.environ.pop("CREDENTIALS_DIRECTORY", None)
                    else:
                        os.environ["CREDENTIALS_DIRECTORY"] = old_cred
                self.assertEqual(rc, 0)
        finally:
            server.shutdown()
            server.server_close()

        self.assertEqual([c[0] for c in calls], [
            "/API/Core/Login",
            "/API/Core/SendConsoleMessage",
            "/API/Core/SendConsoleMessage",
            "/API/Core/Logout",
        ])
        self.assertEqual(calls[1][1]["message"], "misionadmin reload")
        self.assertEqual(calls[2][1]["message"], "oraclecompanion reload")


if __name__ == "__main__":
    unittest.main()
