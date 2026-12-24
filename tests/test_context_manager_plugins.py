"""Integration tests for Context Manager Plugin Builder, catalog, budget gauge, and multi-agent sync."""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_PATH = REPO_ROOT / "apps" / "context-manager" / "server.py"

SPEC = importlib.util.spec_from_file_location("context_manager_server_plugins", SERVER_PATH)
assert SPEC is not None and SPEC.loader is not None
cm = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = cm
SPEC.loader.exec_module(cm)


class ContextManagerPluginsTests(unittest.TestCase):
    """Covers /api/plugins*, live budget metrics, conflict protection, and plugin preview/sync."""

    def test_plugins_catalog_and_rules_catalog_return_live_metadata(self) -> None:
        plugins = cm.plugins_catalog()
        by_name = {p["name"]: p for p in plugins}
        self.assertIn("docker-ops", by_name)
        self.assertIn("safety-guardrails", by_name)
        self.assertTrue(by_name["docker-ops"]["valid"])
        self.assertEqual(len(by_name["docker-ops"]["skills"]), 4)
        self.assertGreater(by_name["docker-ops"]["budget"]["estimated_tokens"], 0)
        self.assertTrue(by_name["safety-guardrails"]["hasHooks"])
        self.assertIn("security-auditor", by_name["safety-guardrails"]["agents"])

        rules = cm.list_rule_files()
        self.assertTrue(any(r["id"].endswith("docker-production-containerization-rules.md") for r in rules))

    def test_stage_and_inspect_plugin_validates_selectors_and_name(self) -> None:
        ok = cm.stage_and_inspect_plugin(
            {
                "name": "demo-bundle",
                "displayName": "Demo Bundle",
                "version": "1.0.0",
                "description": "Valid test bundle.",
                "skills": ["infra/docker/compose-architect"],
                "rules": ["infra/sops-age/rules/sops-age-rules.md"],
            }
        )
        self.assertTrue(ok["valid"])
        self.assertEqual(ok["skills"], ["compose-architect"])
        self.assertEqual(ok["budget"]["rule_count"], 1)

        bad = cm.stage_and_inspect_plugin(
            {
                "name": "bad-bundle",
                "version": "1.0.0",
                "description": "Invalid selector test.",
                "skills": ["../outside"],
                "rules": [],
            }
        )
        self.assertFalse(bad["valid"])
        self.assertTrue(any(".." in err for err in bad["errors"]))

        with self.assertRaisesRegex(ValueError, "kebab-case"):
            cm.stage_and_inspect_plugin({"name": "Bad_Name", "description": "x", "skills": ["infra/sops-age"]})

    def test_create_plugin_atomic_write_and_http_conflict_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_root = Path(tmp) / "toolkit"
            (fake_root / "infra" / "sops-age" / "skills").mkdir(parents=True)
            (fake_root / "infra" / "sops-age" / "skills" / "SKILL.md").write_text(
                "---\nname: sops-age\ndescription: test\n---\n# Test\n", encoding="utf-8"
            )
            (fake_root / "infra" / "sops-age" / "rules").mkdir(parents=True)
            (fake_root / "infra" / "sops-age" / "rules" / "sops-age-rules.md").write_text(
                "---\ndescription: test\ntrigger: model_decision\n---\n# Rule\n", encoding="utf-8"
            )
            state_file = Path(tmp) / "projects.json"
            with mock.patch.object(cm, "ROOT", fake_root):
                server = ThreadingHTTPServer(("127.0.0.1", 0), cm.Handler)
                server.token = "test-token-123"
                server.pair_origin = None
                server.pair_token = None
                server.manager = cm.Manager(state_file)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    base = f"http://127.0.0.1:{server.server_port}/api/"
                    headers = {
                        "Content-Type": "application/json",
                        "X-Context-Token": server.token,
                    }

                    def post(endpoint: str, body: dict[str, object]) -> dict[str, object]:
                        req = Request(base + endpoint, data=json.dumps(body).encode(), headers=headers)
                        with urlopen(req) as resp:
                            return json.loads(resp.read().decode())

                    payload = {
                        "name": "sec-pack",
                        "displayName": "Sec Pack",
                        "version": "1.0.0",
                        "description": "Security bundle.",
                        "skills": ["infra/sops-age"],
                        "rules": ["infra/sops-age/rules/sops-age-rules.md"],
                    }
                    # Unauthenticated request rejected.
                    with self.assertRaises(HTTPError) as unauth:
                        urlopen(Request(base + "plugins/preview", data=json.dumps(payload).encode()))
                    self.assertEqual(unauth.exception.code, 403)

                    preview = post("plugins/preview", payload)
                    self.assertTrue(preview["valid"])
                    self.assertFalse(preview["exists"])
                    self.assertFalse((fake_root / "plugins" / "sec-pack").exists())

                    saved = post("plugins/create", payload)
                    self.assertEqual(saved["status"], "saved")
                    self.assertTrue((fake_root / "plugins" / "sec-pack" / "plugin.json").is_file())

                    # Duplicate without overwrite returns HTTP 409.
                    with self.assertRaises(HTTPError) as conflict:
                        post("plugins/create", payload)
                    self.assertEqual(conflict.exception.code, 409)

                    # Overwrite succeeds cleanly and preserves non-form fields (e.g. hooks).
                    manifest_file = fake_root / "plugins" / "sec-pack" / "plugin.json"
                    raw = json.loads(manifest_file.read_text(encoding="utf-8"))
                    raw["hooks"] = "hooks.json"
                    manifest_file.write_text(json.dumps(raw, indent=2), encoding="utf-8")
                    (fake_root / "plugins" / "sec-pack" / "hooks.json").write_text('{"h":{}}', encoding="utf-8")

                    diff_preview = post(
                        "plugins/preview",
                        {**payload, "version": "1.1.0", "skills": [], "rules": ["infra/sops-age/rules/sops-age-rules.md"]},
                    )
                    self.assertEqual(diff_preview["removedSkills"], ["infra/sops-age"])
                    self.assertTrue(diff_preview["valid"])

                    updated = post("plugins/create", {**payload, "version": "1.1.0", "overwrite": True})
                    self.assertEqual(updated["plugin"]["version"], "1.1.0")
                    self.assertEqual(json.loads(manifest_file.read_text(encoding="utf-8"))["hooks"], "hooks.json")
                finally:
                    server.shutdown()
                    server.server_close()

    def test_preview_and_sync_plugin_across_antigravity_claude_and_codex(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = Path(tmp) / "target-app"
            project_dir.mkdir()
            (project_dir / "CLAUDE.md").write_text("# Keep Claude\n", encoding="utf-8")
            (project_dir / "AGENTS.md").write_text("# Keep Codex\n", encoding="utf-8")

            manager = cm.Manager(Path(tmp) / "projects.json")
            project = manager.register({"path": str(project_dir), "name": "target-app"})

            for tool, expected_manifest, rule_file in (
                ("antigravity", project_dir / ".agents/plugins/docker-ops/plugin.json", None),
                ("claude", project_dir / ".claude/plugins/docker-ops/.claude-plugin/plugin.json", project_dir / "CLAUDE.md"),
                ("codex", project_dir / ".codex/plugins/docker-ops/.codex-plugin/plugin.json", project_dir / "AGENTS.md"),
            ):
                preview = manager.preview({"project": project["id"], "tool": tool, "selector": "plugins/docker-ops"})
                self.assertFalse(expected_manifest.exists(), f"Preview must be read-only for {tool}")
                self.assertTrue(preview["changes"], f"Expected file changes for {tool}")
                manager.sync({"token": preview["token"]})
                self.assertTrue(expected_manifest.is_file(), f"Missing emitted manifest for {tool}")
                if rule_file is not None:
                    text = rule_file.read_text(encoding="utf-8")
                    self.assertIn("<!-- AGENT_TOOLKIT_START -->", text)
                    self.assertIn("Keep", text)


if __name__ == "__main__":
    unittest.main()
