# Antigravity Sidecars Schema, Lifecycle & Plugin Review Guide

> Verified against official Antigravity Sidecars docs on 2026-12-24 (`https://antigravity.google/docs/sidecars`). Available on **Antigravity App** only.

## 1. Discovery Locations & IDs

| Scope | Path | Sidecar ID |
| :--- | :--- | :--- |
| **Global sidecar** | `~/.gemini/config/sidecars/<sidecar-folder>/sidecar.json` | `<sidecar-folder>` |
| **Global plugin sidecar** | `~/.gemini/config/plugins/<plugin-folder>/sidecars/<sidecar-folder>/sidecar.json` | `<plugin-name>/<sidecar-folder>` |

- The sidecar's folder acts as its `cwd` and may contain helper scripts alongside `sidecar.json`.
- **Workspace plugins (`.agents/plugins/`) never run sidecars.** **Antigravity CLI does not run sidecars.**

---

## 2. `sidecar.json` Schema

Exactly one of `command` or `builtin` must be set.

| Field | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `command` | `string` | — | Executable (e.g., `python3`, `/bin/bash`). Mutually exclusive with `builtin`. |
| `builtin` | `string` | — | Built-in runner (`"schedule"` only). Mutually exclusive with `command`. |
| `args` | `string[]` | `[]` | Arguments passed to `command` or `builtin`. |
| `restart_policy` | `string` | `"always"` | `always`, `on-failure`, or `never` (`on-failure`/`never` apply only to one-shot `command` sidecars). |
| `description` | `string` | — | Human-readable summary. |
| `display_name` | `string` | — | UI label shown in **Automations** and review dialogs. |
| `env` | `object` | `{}` | Environment variables map for the sidecar process. |
| `agent_permissions` | `object` | — | Pre-approved access for agents created via `agentapi new-conversation`: `workspace_uris` (`string[]`) and `access_grants` (`string[]`, e.g., `command(git log)`, `read_file(/abs/path)`, `write_file(/abs/path)`, `mcp(<server>/<tool>)`, `read_url(github.com)`). |
| `arguments` | `object[]` | `[]` | User-supplied inputs before launch. Each item: `key` (referenced as `${KEY}`; cannot be `PLUGIN_ROOT` or `PLUGIN_DATA`), optional `description`, `string_arg` (`default_value`, `placeholder`), or `workspace_arg` (`{}`). |

---

## 3. Built-in `schedule` & Automations

```json
{
  "builtin": "schedule",
  "args": [
    "CRON_TZ=America/Los_Angeles 0 9 * * 1",
    "agentapi",
    "new-conversation",
    "--",
    "In ${repo_dir}, summarize open PRs with failing checks."
  ]
}
```
- First arg is a standard 5-field cron expression, optionally prefixed with `CRON_TZ=<IANA zone>`.
- Keep `restart_policy` at `"always"` for `"builtin": "schedule"`.
- `/automation` creates scheduled automations under `~/.gemini/config/sidecars/<automation-id>/sidecar.json` (displayed in the **Automations** tab).

### `agentapi` CLI (Auto-Added to Sidecar `PATH`)
- `agentapi new-conversation <prompt>`: starts a new conversation inside the sidecar's dedicated project.
- `agentapi send-message <conversation_id> <prompt>`: sends a message to an existing conversation.

---

## 4. User Config (`~/.gemini/config/config.json`) & Runtime Data

- **Global sidecars**: disabled until enabled in **Automations** or under `sidecars.<id>.enabled: true` in `~/.gemini/config/config.json` (which also stores `projectId` and `argumentValues`).
- **Plugin sidecars**: follow `plugins.<plugin-folder>.enabled` — `sidecars.<id>.enabled` is ignored.
- **Runtime data**: `~/.gemini/antigravity/sidecar_data/<sidecarId>/`
  - `data/` (`ANTIGRAVITY_EXECUTABLE_DATA_DIR`)
  - `logs/` (timestamped stdout/stderr logs)
  - `events/` (JSON logs for `agentapi` calls)

---

## 5. Sidecars in Plugins & Permission Review Flow

1. If any bundled `sidecar.json` declares `agent_permissions` or `arguments`, the newly installed plugin starts **Disabled** in the Antigravity App (disabling ALL components: skills, agents, rules, MCP, hooks, and sidecars).
2. Enabling via **Plugins > Installed > More actions (⋮) > Enable** triggers per-sidecar dialogs: **Set up** (arguments) → **Review permissions** (`workspace_uris` + `access_grants`) → **Enable**. Canceling leaves the plugin disabled.
3. Marketplace installs/updates re-trigger the disabled review state even if an earlier version was enabled; local edits to an already-enabled local plugin stay enabled without re-review.
4. Direct `config.json` edits skip the review dialog, still enforce declared permissions, and fail to start if any required argument lacks a `default_value`.
5. `agent_permissions` scopes agents spawned by `agentapi new-conversation`, **not** the sidecar process itself.
