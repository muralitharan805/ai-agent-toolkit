"""Unit and integration tests for shared/interactive-lab-tutor (`lab_tracker.py` and context sync)."""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "shared" / "interactive-lab-tutor" / "skills" / "scripts" / "lab_tracker.py"
CONTEXT_SH = ROOT / "bin" / "context.sh"


def load_tracker_module():
    """Import lab_tracker.py directly for helper and CLI testing."""
    spec = importlib.util.spec_from_file_location("lab_tracker", SCRIPT_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["lab_tracker"] = module
    spec.loader.exec_module(module)
    return module


SAMPLE_CURRICULUM = """# Sample Tech Lab

## Track A — Foundations

### 01. Core setup

> **Core Objective (Why):** Verify runtime dependencies and establish an isolated workspace before experiments.

- [ ] [[SEL - 01.01 Preflight check|01.01 Preflight check]]
- [ ] [[SEL - 01.02 Install tools|01.02 Install tools]]
- [ ] 01.03 Negative test

### 02. Operations

> **Core Objective (Why):** Exercise state boundaries safely.

- [ ] Unnumbered first topic
- [ ] Unnumbered second topic
"""


class InteractiveLabTutorTests(unittest.TestCase):
    """Verify SQLite O(1) tracking, drift upsert, secret redaction, rebuild, and sync."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.curriculum = self.root / "CURRICULUM.md"
        self.curriculum.write_text(SAMPLE_CURRICULUM, encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *args: str, cwd: Path | None = None) -> tuple[int, dict]:
        proc = subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "--root", str(cwd or self.root), *args],
            capture_output=True,
            text=True,
        )
        return proc.returncode, json.loads(proc.stdout)

    def test_auto_init_on_status_and_multi_table_joins(self) -> None:
        code, data = self.run_cli("status")
        self.assertEqual(code, 0)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["lab_title"], "Sample Tech Lab")
        self.assertEqual(data["progress"]["total"], 5)
        self.assertEqual(data["current_lesson"]["code"], "01.01")
        self.assertIn("Verify runtime dependencies", data["current_lesson"]["module_objective"])
        # Track heading without direct lessons must not create an empty ghost module.
        self.assertEqual(len(data["active_module_lessons"]), 3)

        # Verify SQLite user_version and foreign key enforcement directly.
        conn = sqlite3.connect(str(self.root / "lab.db"))
        version = conn.execute("PRAGMA user_version;").fetchone()[0]
        conn.close()
        self.assertEqual(version, 2)

    def test_batch_complete_updates_curriculum_obsidian_and_module_summary(self) -> None:
        obsidian_moc = self.root / "ObsidianLab.md"
        obsidian_moc.write_text(SAMPLE_CURRICULUM, encoding="utf-8")
        (self.root / "LAB_CONFIG.json").write_text(
            json.dumps({"lab_id": "test-lab", "obsidian_moc_path": str(obsidian_moc)}),
            encoding="utf-8",
        )

        code, status_data = self.run_cli("status")
        self.assertEqual(code, 0)
        self.assertEqual(status_data["lab_id"], "test-lab")

        code, comp = self.run_cli(
            "complete",
            "--lessons",
            "01.01,01.02,01.03",
            "--concepts",
            "Preflight, tool install, negative check",
            "--evidence",
            "Verified checksum and permission denial",
            "--mode",
            "batch",
        )
        self.assertEqual(code, 0)
        self.assertTrue(comp["module_completed"])
        self.assertEqual(comp["completed_modules"], ["01"])
        self.assertEqual(comp["progress"]["completed"], 3)
        self.assertEqual(comp["current_lesson"]["code"], "02.01")
        self.assertEqual(comp["obsidian_checkboxes_updated"], 3)

        updated_md = self.curriculum.read_text(encoding="utf-8")
        self.assertIn("- [x] [[SEL - 01.01 Preflight check|01.01 Preflight check]]", updated_md)
        self.assertIn("- [x] 01.03 Negative test", updated_md)
        self.assertIn("- [x] 01.03 Negative test", obsidian_moc.read_text(encoding="utf-8"))

    def test_manual_curriculum_edit_triggers_upsert_without_losing_progress(self) -> None:
        self.run_cli("status")
        self.run_cli("complete", "--lessons", "01.01", "--concepts", "Initial check")

        # User appends a new topic manually to CURRICULUM.md.
        text = self.curriculum.read_text(encoding="utf-8")
        text += "- [ ] Added manual topic\n"
        self.curriculum.write_text(text, encoding="utf-8")

        code, data = self.run_cli("status")
        self.assertEqual(code, 0)
        self.assertTrue(data["sync"]["synced"])
        self.assertEqual(data["progress"]["total"], 6)
        self.assertEqual(data["progress"]["completed"], 1)
        self.assertEqual(data["current_lesson"]["code"], "01.02")

        code, hist = self.run_cli("history", "--lesson", "01.01")
        self.assertEqual(code, 0)
        self.assertEqual(len(hist["entries"]), 1)

    def test_secret_redaction_and_rebuild_from_jsonl(self) -> None:
        self.run_cli("status")
        fake_age = "AGE-SECRET-KEY-" + "1ABCDEFGHIJKLMNOPQRSTUVWXYZ234567890"
        fake_bearer = "Bearer " + "secret_token_example_1234567890"
        code, fact_res = self.run_cli("set-fact", "--key", "vm_token", "--value", fake_bearer)
        self.assertEqual(code, 0)
        self.assertEqual(fact_res["redacted_secrets"], 1)

        code, comp_res = self.run_cli(
            "complete",
            "--lessons",
            "01.01",
            "--concepts",
            f"Tested key {fake_age}",
            "--evidence",
            "postgres://admin:supersecretpw@localhost:5432/appdb",
        )
        self.assertEqual(code, 0)
        self.assertEqual(comp_res["redacted_secrets"], 2)

        log_text = (self.root / "PROGRESS_LOG.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("ABCDEFGHIJKLMNOPQRSTUVWXYZ", log_text)
        self.assertNotIn("supersecretpw", log_text)
        self.assertNotIn("secret_token_example", log_text)
        self.assertIn("<REDACTED_SECRET>", log_text)

        # Delete SQLite DB and verify full deterministic rebuild from CURRICULUM.md + PROGRESS_LOG.jsonl.
        (self.root / "lab.db").unlink()
        code, rebuilt = self.run_cli("rebuild")
        self.assertEqual(code, 0)
        self.assertEqual(rebuilt["progress"]["completed"], 1)
        self.assertEqual(rebuilt["env_facts"]["vm_token"], "Bearer <REDACTED_SECRET>")

    def test_large_1200_line_curriculum_o1_status_and_sync_integration(self) -> None:
        lines = ["# Mega Lab\n\n"]
        for m in range(1, 21):
            lines.append(f"### {m:02d}. Module {m}\n\n> **Core Objective (Why):** Objective {m}.\n\n")
            for l in range(1, 61):
                mark = "x" if m < 17 else " "
                lines.append(f"- [{mark}] {m:02d}.{l:02d} Topic {m}-{l}\n")
        mega_md = self.root / "CURRICULUM.md"
        mega_md.write_text("".join(lines), encoding="utf-8")
        self.assertGreater(len(mega_md.read_text(encoding="utf-8").splitlines()), 1200)

        code, status_res = self.run_cli("status")
        self.assertEqual(code, 0)
        self.assertEqual(status_res["progress"]["total"], 1200)
        self.assertEqual(status_res["current_lesson"]["code"], "17.01")
        # Only active module (60 lessons) returned instead of all 1,200 lessons.
        self.assertEqual(len(status_res["active_module_lessons"]), 60)

        # Verify bin/context.sh workspace sync works cleanly with zero symlinks.
        sync_target = self.root / "synced_ws"
        sync_target.mkdir()
        proc = subprocess.run(
            ["bash", str(CONTEXT_SH), "-w", "shared/interactive-lab-tutor", "--target", str(sync_target), "--tool", "antigravity"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
        synced_script = sync_target / ".agents" / "skills" / "interactive-lab-tutor" / "scripts" / "lab_tracker.py"
        synced_rule = sync_target / ".agents" / "rules" / "interactive-lab-tutor-rules.md"
        self.assertTrue(synced_script.is_file())
        self.assertTrue(synced_rule.is_file())
        self.assertFalse(synced_script.is_symlink())

    def test_notes_config_set_config_and_moc_candidate_detection(self) -> None:
        code, initial = self.run_cli("status")
        self.assertEqual(code, 0)
        self.assertTrue(initial["notes_config"]["needs_prompt"])
        self.assertFalse(initial["notes_config"]["configured"])
        self.assertNotIn("suggested_note_path", initial["current_lesson"])

        missing_abs = self.root / "external_vault" / "lab_notes"
        err_code, err_data = self.run_cli("set-config", "--notes-dir", str(missing_abs))
        self.assertEqual(err_code, 1)
        self.assertEqual(err_data["status"], "error")

        ok_code, created = self.run_cli("set-config", "--notes-dir", str(missing_abs), "--create-dir")
        self.assertEqual(ok_code, 0)
        self.assertTrue(missing_abs.is_dir())
        self.assertFalse(created["notes_config"]["needs_prompt"])

        # Add a single top-level MOC note inside notes_dir and verify dynamic detection.
        moc_file = missing_abs / "Custom Lab Hub.md"
        moc_file.write_text("---\ntype: MOC\n---\n\n# Custom Lab Hub\n", encoding="utf-8")
        _, moc_status = self.run_cli("status")
        self.assertFalse(moc_status["notes_config"]["moc_configured"])
        self.assertEqual(moc_status["notes_config"]["detected_moc_candidate"], str(moc_file.resolve()))

        wire_code, wired = self.run_cli("set-config", "--obsidian-moc", str(moc_file))
        self.assertEqual(wire_code, 0)
        self.assertTrue(wired["notes_config"]["moc_configured"])
        self.assertIsNone(wired["notes_config"]["detected_moc_candidate"])

        # Opt-out disables prompts persistently; relative notes_dir remains portable in LAB_CONFIG.json.
        self.run_cli("set-config", "--disable-notes")
        _, opt_out = self.run_cli("status")
        self.assertFalse(opt_out["notes_config"]["enabled"])
        self.assertFalse(opt_out["notes_config"]["needs_prompt"])

        self.run_cli("set-config", "--notes-dir", "notes")
        saved_cfg = json.loads((self.root / "LAB_CONFIG.json").read_text(encoding="utf-8"))
        self.assertEqual(saved_cfg["notes_dir"], "notes")
        self.assertTrue((self.root / "notes").is_dir())

    def test_wikilink_note_naming_code_boundary_reuse_and_note_redaction(self) -> None:
        notes_dir = self.root / "notes"
        notes_dir.mkdir()
        # Decoy note with overlapping prefix must NOT match lesson 01.01.
        (notes_dir / "SEL - 01.010 Decoy topic.md").write_text("# Decoy\n", encoding="utf-8")
        self.run_cli("set-config", "--notes-dir", "notes")

        _, s1 = self.run_cli("status")
        self.assertEqual(
            s1["current_lesson"]["suggested_note_path"],
            str((notes_dir / "SEL - 01.01 Preflight check.md").resolve()),
        )
        self.assertFalse(s1["current_lesson"]["note_exists"])

        note_0101 = notes_dir / "SEL - 01.01 Preflight check.md"
        note_0101.write_text("# SEL - 01.01\nAuth: Bearer secret_token_value_123456789\n", encoding="utf-8")
        code, done = self.run_cli(
            "complete",
            "--lessons",
            "01.01",
            "--concepts",
            "Preflight",
            "--gotchas",
            "Check PATH order first",
            "--note-path",
            str(note_0101),
        )
        self.assertEqual(code, 0)
        self.assertEqual(done["note_redacted_secrets"], 1)
        self.assertEqual(done["note_path"], "notes/SEL - 01.01 Preflight check.md")
        self.assertIn("<REDACTED_SECRET>", note_0101.read_text(encoding="utf-8"))

        # Existing note matching 01.02 under a different prefix is reused without duplicating.
        existing_0102 = notes_dir / "LEGACY - 01.02 Custom tools.md"
        existing_0102.write_text("# Existing\n", encoding="utf-8")
        _, s2 = self.run_cli("status")
        self.assertEqual(s2["current_lesson"]["suggested_note_path"], str(existing_0102.resolve()))
        self.assertTrue(s2["current_lesson"]["note_exists"])

        self.run_cli("complete", "--lessons", "01.02", "--concepts", "Tools")
        # Plain non-wikilink lesson falls back to code-slug naming.
        _, s3 = self.run_cli("status")
        self.assertEqual(
            s3["current_lesson"]["suggested_note_path"],
            str((notes_dir / "01.03-negative-test.md").resolve()),
        )

    def test_v1_to_v2_migration_preserves_progress_and_backfills_note_stem(self) -> None:
        # Simulate a legacy v1 database created before lessons.note_stem existed.
        v1_sql = """
        CREATE TABLE labs (
            lab_id TEXT PRIMARY KEY, title TEXT NOT NULL, curriculum_path TEXT NOT NULL,
            curriculum_sha256 TEXT NOT NULL, obsidian_moc_path TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE modules (
            id INTEGER PRIMARY KEY AUTOINCREMENT, lab_id TEXT NOT NULL, code TEXT NOT NULL,
            title TEXT NOT NULL, objective TEXT, sort_order INTEGER NOT NULL, summary TEXT, UNIQUE(lab_id, code)
        );
        CREATE TABLE lessons (
            id INTEGER PRIMARY KEY AUTOINCREMENT, lab_id TEXT NOT NULL, module_id INTEGER NOT NULL,
            code TEXT NOT NULL, title TEXT NOT NULL, line_number INTEGER NOT NULL, sort_order INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending', updated_at TEXT NOT NULL, UNIQUE(lab_id, code)
        );
        CREATE TABLE progress_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT, lesson_id INTEGER NOT NULL, covered_concepts TEXT NOT NULL,
            verification_evidence TEXT, gotchas TEXT, completed_mode TEXT NOT NULL DEFAULT 'interactive', created_at TEXT NOT NULL
        );
        CREATE TABLE env_facts (
            lab_id TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(lab_id, key)
        );
        """
        self.curriculum.write_text(
            SAMPLE_CURRICULUM.replace("- [ ] [[SEL - 01.01", "- [x] [[SEL - 01.01"),
            encoding="utf-8",
        )
        conn = sqlite3.connect(str(self.root / "lab.db"))
        conn.executescript(v1_sql)
        conn.execute("INSERT INTO labs VALUES ('mig-lab', 'Sample', ?, 'oldsha', NULL, '2026-01-01', '2026-01-01')", (str(self.curriculum),))
        conn.execute("INSERT INTO modules VALUES (1, 'mig-lab', '01', 'Core setup', NULL, 1, NULL)")
        conn.execute("INSERT INTO lessons VALUES (1, 'mig-lab', 1, '01.01', 'Preflight check', 7, 1, 'completed', '2026-01-01')")
        conn.execute("INSERT INTO progress_entries VALUES (1, 1, 'Old concept', 'ok', 'Old gotcha', 'interactive', '2026-01-01')")
        conn.execute("INSERT INTO env_facts VALUES ('mig-lab', 'os', 'Ubuntu 24.04', '2026-01-01')")
        conn.execute("PRAGMA user_version = 1;")
        conn.commit()
        conn.close()

        (self.root / "LAB_CONFIG.json").write_text(json.dumps({"lab_id": "mig-lab", "notes_dir": "notes"}), encoding="utf-8")
        code, migrated = self.run_cli("status")
        self.assertEqual(code, 0)
        self.assertEqual(migrated["progress"]["completed"], 1)
        self.assertEqual(migrated["env_facts"]["os"], "Ubuntu 24.04")
        self.assertEqual(migrated["current_lesson"]["code"], "01.02")
        self.assertEqual(migrated["current_lesson"]["note_stem"], "SEL - 01.02 Install tools")

        conn = sqlite3.connect(str(self.root / "lab.db"))
        self.assertEqual(conn.execute("PRAGMA user_version;").fetchone()[0], 2)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM progress_entries").fetchone()[0], 1)
        conn.close()

    def test_module_summary_rollup_ephemeral_substep_and_gotchas_query(self) -> None:
        self.run_cli("status")
        _, f_sub = self.run_cli("set-fact", "--key", "active_substep", "--value", "01.01:layer_3a")
        self.assertTrue(f_sub["ephemeral"])
        self.assertFalse(f_sub["persisted_to_log"])
        _, f_eph = self.run_cli("set-fact", "--key", "temp_note", "--value", "scratch", "--ephemeral")
        self.assertFalse(f_eph["persisted_to_log"])

        # Confirm active_substep persists in SQLite while staying out of PROGRESS_LOG.jsonl.
        _, st = self.run_cli("status")
        self.assertEqual(st["env_facts"]["active_substep"], "01.01:layer_3a")
        log_path = self.root / "PROGRESS_LOG.jsonl"
        self.assertFalse(log_path.exists())

        self.run_cli("complete", "--lessons", "01.01", "--concepts", "A", "--gotchas", "Watch PATH precedence")
        self.run_cli("complete", "--lessons", "01.02", "--concepts", "B", "--gotchas", "Verify checksums")
        _, done = self.run_cli("complete", "--lessons", "01.03", "--concepts", "C", "--gotchas", "Test negative path")
        self.assertTrue(done["module_completed"])
        summary = done["recent_modules_summary"][0]["summary"]
        self.assertIn("(3 lessons)", summary)
        self.assertIn("01.01 Preflight check", summary)
        self.assertIn("01.02 Install tools", summary)
        self.assertIn("01.03 Negative test", summary)

        g_code, gotchas_res = self.run_cli("gotchas", "--module", "01", "--limit", "2")
        self.assertEqual(g_code, 0)
        self.assertEqual(len(gotchas_res["gotchas"]), 2)
        self.assertEqual(gotchas_res["gotchas"][0]["lesson_code"], "01.03")

        # Rebuild refreshes module summary rollup deterministically.
        (self.root / "lab.db").unlink()
        _, rebuilt = self.run_cli("rebuild")
        self.assertIn("01.01 Preflight check", rebuilt["recent_modules_summary"][0]["summary"])


if __name__ == "__main__":
    unittest.main()
