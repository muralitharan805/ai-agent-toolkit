---
name: generate-sidecar
description: "Scaffolds and validates Antigravity App background sidecars and scheduled automations (sidecar.json) using command or builtin schedule with agentapi, arguments, and scoped agent_permissions. Triggered by 'sidecar:', 'automation:', 'generate-sidecar:', or '/generate-sidecar'. Don't use for skills (use generate-skill), rules (use generate-rule), hooks (use generate-hook), subagents (use generate-subagent), or plugin manifests (use generate-plugin)."
compatibility: "Antigravity App only (global ~/.gemini/config/sidecars/ or global plugins ~/.gemini/config/plugins/<name>/sidecars/). Not executed by Antigravity CLI or workspace .agents/plugins/."
metadata:
  dependencies: "generate-plugin, ai-agent-toolkit"
  framework_version: "Antigravity Sidecars Docs (2026-12)"
  last_verified_date: "2026-12-24"
---

# Generate Sidecar (`generate-sidecar`)

Creates persistent background workers and scheduled **Automations** (`sidecar.json`) managed by the **Antigravity App** lifecycle (auto-launch, restart policy, dedicated `agentapi` project, logs, and permission review).

---

## 1. Execution Checklist

Progress:
- [ ] Step 1: Confirm target surface is **Antigravity App** (global sidecar `~/.gemini/config/sidecars/<id>/` or global plugin `~/.gemini/config/plugins/<plugin>/sidecars/<id>/`) — **never** workspace `.agents/plugins/` or CLI-only setups!
- [ ] Step 2: Choose execution mode:
  - One-off/persistent process → `"command"` + `"args"` + `"restart_policy"` (`always` | `on-failure` | `never`)
  - Recurring cron / Automation → `"builtin": "schedule"` + `args: ["[CRON_TZ=<zone> ]<5-field-cron>", ...]` (keep `restart_policy: "always"`)
- [ ] Step 3: Declare minimal `arguments` (never named `PLUGIN_ROOT` or `PLUGIN_DATA`) and tightly scoped `agent_permissions` (`workspace_uris`, `access_grants`) when invoking `agentapi new-conversation`
- [ ] Step 4: Scaffold `sidecar.json` from [assets/sidecar.json.template](assets/sidecar.json.template) (plus helper script if using `command`)
- [ ] Step 5: Validate strictly via `scripts/validate_sidecar.py --strict` (must exit `0`) and confirm the review/enable flow for `arguments` / `agent_permissions`

---

## 2. References, Assets & Validator
- **Complete Schema, `schedule`, `agentapi`, Runtime Data & Plugin Review Flow:** [references/sidecar-schema-and-lifecycle.md](references/sidecar-schema-and-lifecycle.md)
- **Starter Scheduled Automation Template:** [assets/sidecar.json.template](assets/sidecar.json.template)
- **Sidecar Validator CLI:** [scripts/validate_sidecar.py](scripts/validate_sidecar.py)
- **Evaluation Suite:** [evals/evals.json](evals/evals.json)

```bash
uv run tools/generators/generate-sidecar/skills/scripts/validate_sidecar.py --strict <path-to-sidecar.json>
```

---

## 3. Gotchas
- **App-Only & Global-Plugins-Only:** Antigravity CLI does **not** run sidecars, and workspace plugins (`.agents/plugins/`) **never** run sidecars. Worse: if a workspace plugin bundles a sidecar needing review, the entire workspace plugin stays disabled and isn't listed under **Plugins > Installed**.
- **Review Hold Disables the Whole Plugin:** Declaring `agent_permissions` or `arguments` in any bundled `sidecar.json` keeps a newly installed plugin **Disabled** (disabling its skills, agents, rules, MCP, and hooks too!) until the user completes the **Set up** / **Review permissions** dialogs.
- **`agent_permissions` Scopes Agents, NOT the Sidecar Process:** It governs conversations started via `agentapi new-conversation`, not what the sidecar binary itself can do.
- **Mutual Exclusion & `schedule` Restart Policy:** Set **exactly one** of `command` or `builtin` (currently only `"schedule"`). For `"builtin": "schedule"`, keep `restart_policy` at `"always"` — `on-failure` and `never` apply only to one-shot `command` sidecars.
- **Reserved Argument Keys:** `arguments[].key` cannot be `PLUGIN_ROOT` or `PLUGIN_DATA`.
- **Direct `config.json` Edits Skip Review Dialog:** Editing `~/.gemini/config/config.json` skips the UI dialog, still enforces permissions, and fails to start if a required argument has no `default_value`. For plugin sidecars, Antigravity ignores `sidecars.<id>.enabled` — they follow the plugin's enabled state.
- **Sidecar `cwd` & Persistent Data:** The sidecar runs with `cwd` set to its own folder; store persistent state in `ANTIGRAVITY_EXECUTABLE_DATA_DIR` (`~/.gemini/antigravity/sidecar_data/<sidecarId>/data/`), not inside the read-only plugin directory.
