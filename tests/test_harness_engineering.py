"""Tests for Lifecycle Hooks, Custom Subagents, Safety Guardrails Plugin, and Budget Reporter."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HOOK_SCRIPT = REPO_ROOT / "plugins" / "safety-guardrails" / "scripts" / "safety_pre_tool_use.py"
HOOK_VALIDATOR = REPO_ROOT / "tools" / "generators" / "generate-hook" / "skills" / "scripts" / "validate_hook.py"
SUBAGENT_VALIDATOR = (
    REPO_ROOT / "tools" / "generators" / "generate-subagent" / "skills" / "scripts" / "validate_subagent.py"
)
BUDGET_REPORT = REPO_ROOT / "bin" / "budget_report.py"
COMPILER = REPO_ROOT / "bin" / "plugin_compiler.py"


class HarnessEngineeringTests(unittest.TestCase):
    """Validates deterministic hooks, least-privilege subagents, compiler extras, and budget gates."""

    def _run_safety_hook(self, command: str) -> tuple[int, dict[str, str]]:
        payload = json.dumps({"toolCall": {"name": "run_command", "args": {"CommandLine": command}}})
        res = subprocess.run(
            ["python3", str(HOOK_SCRIPT)],
            input=payload,
            text=True,
            capture_output=True,
            check=False,
        )
        return res.returncode, json.loads(res.stdout)

    def test_safety_hook_blocks_dangerous_commands_with_exit_zero(self) -> None:
        dangerous = [
            "git commit --no-verify -m 'skip'",
            "git commit -n -m 'skip'",
            "git commit -anm 'skip'",
            "HUSKY=0 git commit -m 'skip'",
            "git -c core.hooksPath=/dev/null commit -m 'skip'",
            "git push --no-verify origin main",
            "git commit \\\n  --no-verify -m 'split'",
            "docker compose -f docker-compose.yml down -v",
            "docker compose down -v; ls",
            "docker compose down -v&&echo done",
            "docker compose down \\\n  -v",
            "docker compose down --volumes",
            "docker --context prod compose down -v",
            "docker volume prune -f",
            "docker --context prod volume prune",
            "docker system prune -a --volumes",
            "docker volume rm lab_tutor_pg_data",
            "rm -rf /",
            "rm -fr /",
            "rm -Rf /*",
            "rm -r -f .",
            "rm --recursive --force \"$HOME\"",
            "rm -rf ./",
            "rm -rf / && echo oops",
            "rm -rf ~",
            "rm -rf ~/*",
            f"echo AGE-SECRET-KEY-1{'Q' * 58}",
            f"echo age-secret-key-1{'q' * 58}",
        ]
        for cmd in dangerous:
            rc, out = self._run_safety_hook(cmd)
            self.assertEqual(rc, 0, cmd)
            self.assertEqual(out["decision"], "deny", cmd)
            self.assertTrue(out.get("reason"), cmd)

    def test_safety_hook_fails_closed_on_malformed_inputs_with_exit_zero(self) -> None:
        bad_inputs: list[bytes] = [
            b"",
            b"{invalid json",
            b"[]",
            b'{"toolCall": {"args": {}}}',
            b"\xff\xfe\xfd",
        ]
        for raw in bad_inputs:
            res = subprocess.run(
                ["python3", str(HOOK_SCRIPT)],
                input=raw,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, raw)
            out = json.loads(res.stdout.decode("utf-8"))
            self.assertEqual(out["decision"], "deny", raw)
            self.assertTrue(out.get("reason"), raw)

    def test_safety_hook_allows_safe_commands(self) -> None:
        safe = [
            "git status -s",
            "git commit -m 'feat: add hooks'",
            "docker compose -f docker-compose.yml down",
            "docker compose up -d --build",
            "docker system prune -f",
            "rm -f scratch/temp.txt",
            "rm -rf ./dist",
            "rm -rf /tmp/example-dir",
            "python3 --version",
        ]
        for cmd in safe:
            rc, out = self._run_safety_hook(cmd)
            self.assertEqual(rc, 0, cmd)
            self.assertEqual(out["decision"], "allow", cmd)

    def test_hook_validator_accepts_safety_pack_and_rejects_bad_hooks(self) -> None:
        ok = subprocess.run(
            ["python3", str(HOOK_VALIDATOR), str(REPO_ROOT / "plugins" / "safety-guardrails" / "hooks.json")],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)

        with tempfile.TemporaryDirectory() as tmp:
            bad_hooks = Path(tmp) / "hooks.json"
            bad_hooks.write_text(
                json.dumps(
                    {
                        "bad": {
                            "UnknownEvent": [],
                            "PreToolUse": [{"hooks": [{"command": "echo AIza" + "B" * 35}]}],
                        }
                    }
                ),
                encoding="utf-8",
            )
            bad = subprocess.run(
                ["python3", str(HOOK_VALIDATOR), str(bad_hooks)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(bad.returncode, 1)
            errs = " ".join(json.loads(bad.stdout)["errors"])
            self.assertIn("UnknownEvent", errs)
            self.assertIn("matcher", errs)
            self.assertIn("secret", errs.lower())

    def test_subagent_validator_accepts_security_auditor_and_flags_violations(self) -> None:
        auditor = REPO_ROOT / "plugins" / "safety-guardrails" / "agents" / "security-auditor.md"
        ok = subprocess.run(
            ["python3", str(SUBAGENT_VALIDATOR), str(auditor)],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertEqual(json.loads(ok.stdout)["warnings"], [])

        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "my-reviewer.md"
            bad.write_text(
                "---\nname: wrong-name\ndescription: Read-only reviewer agent for audits.\ntools:\n  - read_file\n  - write_file\n---\n\n# System Prompt\nAudit code carefully and report exact findings only.\n",
                encoding="utf-8",
            )
            res = subprocess.run(
                ["python3", str(SUBAGENT_VALIDATOR), str(bad)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res.returncode, 1)
            parsed = json.loads(res.stdout)
            self.assertTrue(any("filename stem" in e for e in parsed["errors"]))
            self.assertTrue(any("mutating tools" in w for w in parsed["warnings"]))

    def test_safety_guardrails_compiles_scripts_hooks_and_agents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "compiled"
            res = subprocess.run(
                [
                    "python3",
                    str(COMPILER),
                    "compile",
                    "--plugin-dir",
                    str(REPO_ROOT / "plugins" / "safety-guardrails"),
                    "--toolkit-root",
                    str(REPO_ROOT),
                    "--tool",
                    "antigravity",
                    "--output-dir",
                    str(out_dir),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue((out_dir / "hooks.json").is_file())
            self.assertTrue((out_dir / "scripts" / "safety_pre_tool_use.py").is_file())
            self.assertTrue((out_dir / "agents" / "security-auditor.md").is_file())

    def test_codex_short_description_truncates_on_word_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "codex"
            subprocess.run(
                [
                    "python3",
                    str(COMPILER),
                    "compile",
                    "--plugin-dir",
                    str(REPO_ROOT / "plugins" / "docker-ops"),
                    "--toolkit-root",
                    str(REPO_ROOT),
                    "--tool",
                    "codex",
                    "--output-dir",
                    str(out_dir),
                ],
                text=True,
                capture_output=True,
                check=True,
            )
            manifest = json.loads((out_dir / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
            short_desc = manifest["interface"]["shortDescription"]
            self.assertLessEqual(len(short_desc), 120)
            self.assertTrue(short_desc.endswith("..."))
            self.assertNotIn("runtime hard...", short_desc)

    def test_budget_report_passes_plugins_and_fails_oversized_rule(self) -> None:
        ok = subprocess.run(
            ["python3", str(BUDGET_REPORT), "--all-plugins", "--strict"],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)

        with tempfile.TemporaryDirectory() as tmp:
            rules_dir = Path(tmp) / "rules"
            rules_dir.mkdir()
            (rules_dir / "huge.md").write_text("x" * 24_500, encoding="utf-8")
            bad = subprocess.run(
                ["python3", str(BUDGET_REPORT), "--path", str(rules_dir), "--strict"],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(bad.returncode, 1)
            self.assertFalse(json.loads(bad.stdout)["valid"])


if __name__ == "__main__":
    unittest.main()
