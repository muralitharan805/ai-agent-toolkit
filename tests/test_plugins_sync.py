"""End-to-end tests for canonical plugin validation, compilation, and context.sh sync."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTEXT_SH = REPO_ROOT / "bin" / "context.sh"
COMPILER = REPO_ROOT / "bin" / "plugin_compiler.py"
VALIDATOR = REPO_ROOT / "tools" / "generators" / "generate-plugin" / "skills" / "scripts" / "validate_plugin.py"


def _write_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _make_fake_toolkit(root: Path) -> tuple[Path, Path]:
    """Create a realistic minimal toolkit tree with one canonical selector-based plugin."""
    bin_dir = root / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    for script_name in ("context.sh", "toolkit_manifest.py", "plugin_compiler.py"):
        src = REPO_ROOT / "bin" / script_name
        dst = bin_dir / script_name
        dst.write_bytes(src.read_bytes())
        dst.chmod(src.stat().st_mode)

    _write_file(
        root / "infra" / "docker" / "compose-architect" / "skills" / "SKILL.md",
        "---\nname: compose-architect\ndescription: \"Docker compose\"\n---\n# Compose\n",
    )
    _write_file(
        root / "infra" / "sops-age" / "skills" / "SKILL.md",
        "---\nname: sops-age\ndescription: \"sops age\"\n---\n# SOPS\n",
    )
    _write_file(
        root / "infra" / "sops-age" / "rules" / "sops-age-rules.md",
        "---\ndescription: \"sops rule\"\ntrigger: model_decision\n---\n# SOPS Rule\n\n## Constraints\n- Never commit plaintext.\n",
    )

    plugin_dir = root / "plugins" / "docker-ops"
    _write_file(
        plugin_dir / "plugin.json",
        json.dumps(
            {
                "$schema": "https://antigravity.google/schemas/v1/plugin.json",
                "name": "docker-ops",
                "displayName": "Docker Ops",
                "version": "1.0.0",
                "description": "Docker and sops+age plugin bundle.",
                "skills": [
                    "infra/docker/compose-architect",
                    "infra/sops-age",
                ],
                "rules": [
                    "infra/sops-age/rules/sops-age-rules.md",
                ],
                "mcp": "mcp.json",
                "hooks": "hooks.json",
            },
            indent=2,
        ),
    )
    _write_file(
        plugin_dir / "mcp.json",
        json.dumps({"mcpServers": {"demo": {"url": "https://mcp.example.com/mcp"}}}),
    )
    _write_file(
        plugin_dir / "hooks.json",
        json.dumps({"hooks": {}}),
    )
    return root, plugin_dir


class CanonicalPluginSyncTest(unittest.TestCase):
    """Verifies plugin compilation, multi-tool emission, rule envelopes, cleanup, and validation."""

    def _run_context(self, toolkit_root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        return subprocess.run(
            ["bash", str(toolkit_root / "bin" / "context.sh"), *args],
            cwd=toolkit_root,
            env=env,
            text=True,
            capture_output=True,
            check=check,
        )

    def test_antigravity_workspace_plugin_compile_and_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            toolkit_root, _ = _make_fake_toolkit(Path(tmp) / "toolkit")
            target = Path(tmp) / "app"

            res = self._run_context(
                toolkit_root, "-w", "plugins/docker-ops", "--tool", "antigravity", "--target", str(target)
            )
            self.assertIn("Auto-discovered by Antigravity", res.stdout)

            p_root = target / ".agents" / "plugins" / "docker-ops"
            manifest = json.loads((p_root / "plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["name"], "docker-ops")
            for internal_key in ("skills", "rules", "mcp", "hooks"):
                self.assertNotIn(internal_key, manifest)

            self.assertTrue((p_root / "skills" / "compose-architect" / "SKILL.md").is_file())
            self.assertTrue((p_root / "skills" / "sops-age" / "SKILL.md").is_file())
            self.assertFalse((p_root / "rules" / "AGENTS.md").exists())
            rules_text = (p_root / "rules" / "sops-age-rules.md").read_text(encoding="utf-8")
            self.assertIn("# SOPS Rule", rules_text)
            self.assertIn("trigger: model_decision", rules_text)
            self.assertTrue((p_root / "mcp_config.json").is_file())
            self.assertTrue((p_root / "hooks.json").is_file())

            # Clean removes managed plugin cleanly.
            self._run_context(
                toolkit_root, "-w", "plugins/docker-ops", "--tool", "antigravity", "--target", str(target), "--clean"
            )
            self.assertFalse(p_root.exists())

    def test_claude_plugin_emit_writes_claude_md_rule_envelope_and_preserves_user_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            toolkit_root, _ = _make_fake_toolkit(Path(tmp) / "toolkit")
            target = Path(tmp) / "app"
            claude_md = target / "CLAUDE.md"
            _write_file(claude_md, "# Existing Project Notes\n\nKeep this untouched.\n")

            res = self._run_context(
                toolkit_root, "-w", "plugins/docker-ops", "--tool", "claude", "--target", str(target)
            )
            self.assertIn("claude --plugin-dir", res.stdout)

            p_root = target / ".claude" / "plugins" / "docker-ops"
            c_manifest = json.loads((p_root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(c_manifest["name"], "docker-ops")
            self.assertTrue((p_root / "skills" / "compose-architect" / "SKILL.md").is_file())
            self.assertTrue((p_root / ".mcp.json").is_file())
            self.assertTrue((p_root / "hooks" / "hooks.json").is_file())
            self.assertFalse((target / ".agents").exists())

            content = claude_md.read_text(encoding="utf-8")
            self.assertIn("Keep this untouched.", content)
            self.assertIn("<!-- AGENT_TOOLKIT_START -->", content)
            self.assertIn("# SOPS Rule", content)
            self.assertIn("<!-- AGENT_TOOLKIT_END -->", content)

            # Full clean removes plugin and clears envelope while keeping user text.
            self._run_context(toolkit_root, "-w", "--tool", "claude", "--target", str(target), "--clean")
            self.assertFalse(p_root.exists())
            after = claude_md.read_text(encoding="utf-8")
            self.assertIn("Keep this untouched.", after)
            self.assertNotIn("AGENT_TOOLKIT_START", after)

    def test_codex_plugin_emit_isolates_codex_dir_and_writes_agents_md_envelope(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            toolkit_root, _ = _make_fake_toolkit(Path(tmp) / "toolkit")
            target = Path(tmp) / "app"
            agents_md = target / "AGENTS.md"
            _write_file(agents_md, "# Team Repo Rules\n\nPreserve me.\n")

            res = self._run_context(
                toolkit_root, "-w", "plugins/docker-ops", "--tool", "codex", "--target", str(target)
            )
            self.assertIn(".codex-plugin/plugin.json", res.stdout)

            p_root = target / ".codex" / "plugins" / "docker-ops"
            x_manifest = json.loads((p_root / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(x_manifest["skills"], "./skills/")
            self.assertEqual(x_manifest["mcpServers"], "./.mcp.json")
            self.assertTrue((p_root / "skills" / "sops-age" / "SKILL.md").is_file())
            self.assertTrue((p_root / ".mcp.json").is_file())
            self.assertFalse((target / ".agents" / "plugins").exists())

            content = agents_md.read_text(encoding="utf-8")
            self.assertIn("Preserve me.", content)
            self.assertIn("<!-- AGENT_TOOLKIT_START -->", content)
            self.assertIn("# SOPS Rule", content)

            # Clean removes Codex plugin and clears envelope while preserving user text.
            self._run_context(toolkit_root, "-w", "--tool", "codex", "--target", str(target), "--clean")
            self.assertFalse(p_root.exists())
            after = agents_md.read_text(encoding="utf-8")
            self.assertIn("Preserve me.", after)
            self.assertNotIn("AGENT_TOOLKIT_START", after)

    def test_antigravity_rule_globs_arrays_normalized_and_collisions_avoided(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            toolkit_root, plugin_dir = _make_fake_toolkit(Path(tmp) / "toolkit")
            _write_file(
                toolkit_root / "infra" / "tf" / "rules" / "shared.md",
                '---\ntrigger: glob\nglobs: ["**/*.tf", "**/*.tfvars"]\ndescription: "TF rule"\n---\n# TF Rule\n',
            )
            _write_file(
                toolkit_root / "infra" / "yaml" / "rules" / "shared.md",
                "---\ntrigger: glob\nglobs:\n  - \"**/*.yml\"\n  - \"**/*.yaml\"\ndescription: \"YAML rule\"\n---\n# YAML Rule\n",
            )
            manifest = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
            manifest["rules"].extend(
                [
                    "infra/tf/rules/shared.md",
                    "infra/yaml/rules/shared.md",
                ]
            )
            _write_file(plugin_dir / "plugin.json", json.dumps(manifest, indent=2))

            target = Path(tmp) / "app"
            self._run_context(
                toolkit_root, "-w", "plugins/docker-ops", "--tool", "antigravity", "--target", str(target)
            )
            rules_dir = target / ".agents" / "plugins" / "docker-ops" / "rules"
            self.assertEqual(sorted(p.name for p in rules_dir.glob("*.md")), ["shared.md", "sops-age-rules.md", "yaml-shared.md"])
            self.assertIn('globs: "**/*.tf, **/*.tfvars"', (rules_dir / "shared.md").read_text(encoding="utf-8"))
            self.assertIn('globs: "**/*.yml, **/*.yaml"', (rules_dir / "yaml-shared.md").read_text(encoding="utf-8"))

    def test_validate_plugin_warns_on_always_on_rule_without_failing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            toolkit_root, plugin_dir = _make_fake_toolkit(Path(tmp) / "toolkit")
            _write_file(
                toolkit_root / "shared" / "demo" / "rules" / "global-always.md",
                '---\ntrigger: always_on\ndescription: "Always rule"\n---\n# Always\n',
            )
            manifest = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
            manifest["rules"].append("shared/demo/rules/global-always.md")
            _write_file(plugin_dir / "plugin.json", json.dumps(manifest, indent=2))

            res = subprocess.run(
                ["python3", str(VALIDATOR), str(plugin_dir), "--toolkit-root", str(toolkit_root)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            self.assertTrue(payload["valid"])
            self.assertTrue(any("always_on" in w for w in payload["warnings"]))

    def test_modified_plugin_is_preserved_without_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            toolkit_root, _ = _make_fake_toolkit(Path(tmp) / "toolkit")
            target = Path(tmp) / "app"
            self._run_context(
                toolkit_root, "-w", "plugins/docker-ops", "--tool", "antigravity", "--target", str(target)
            )
            p_readme = target / ".agents" / "plugins" / "docker-ops" / "skills" / "sops-age" / "SKILL.md"
            p_readme.write_text(p_readme.read_text(encoding="utf-8") + "\n# local tweak\n", encoding="utf-8")

            res = self._run_context(
                toolkit_root, "-w", "plugins/docker-ops", "--tool", "antigravity", "--target", str(target)
            )
            self.assertIn("Local modifications detected", res.stdout)
            self.assertIn("local tweak", p_readme.read_text(encoding="utf-8"))

    def test_validate_plugin_rejects_secrets_and_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            toolkit_root, plugin_dir = _make_fake_toolkit(Path(tmp) / "toolkit")
            ok = subprocess.run(
                ["python3", str(VALIDATOR), str(plugin_dir), "--toolkit-root", str(toolkit_root)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)

            bad_dir = toolkit_root / "plugins" / "bad-plugin"
            _write_file(
                bad_dir / "plugin.json",
                json.dumps(
                    {
                        "name": "bad-plugin",
                        "version": "1.0.0",
                        "skills": ["../outside"],
                        "rules": ["../../etc/passwd"],
                        "mcp": "mcp.json",
                    }
                ),
            )
            _write_file(
                bad_dir / "mcp.json",
                json.dumps({"mcpServers": {"bad": {"env": {"KEY": "AIza" + "A" * 35}}}}),
            )
            bad = subprocess.run(
                ["python3", str(VALIDATOR), str(bad_dir), "--toolkit-root", str(toolkit_root)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(bad.returncode, 1)
            payload = json.loads(bad.stdout)
            joined = " ".join(payload["errors"])
            self.assertIn("..", joined)
            self.assertIn("google-api-key", joined)

    def test_existing_saas_startup_researcher_plugin_remains_valid_and_compilable(self) -> None:
        plugin_dir = REPO_ROOT / "shared" / "idea-validation-and-competitor-intelligence" / "plugins" / "saas-startup-researcher"
        with tempfile.TemporaryDirectory() as tmp:
            res = subprocess.run(
                [
                    "python3",
                    str(COMPILER),
                    "compile",
                    "--plugin-dir",
                    str(plugin_dir),
                    "--toolkit-root",
                    str(REPO_ROOT),
                    "--tool",
                    "antigravity",
                    "--output-dir",
                    str(Path(tmp) / "out"),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue((Path(tmp) / "out" / "plugin.json").is_file())
            self.assertTrue((Path(tmp) / "out" / "agents" / "saas-startup-researcher.md").is_file())


if __name__ == "__main__":
    unittest.main()
