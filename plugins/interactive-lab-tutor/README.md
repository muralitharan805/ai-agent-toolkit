# Interactive Lab Tutor Plugin (`interactive-lab-tutor`)

Canonical thin-client plugin connecting **Antigravity**, **Claude Code**, and **OpenAI Codex** to **`lab-tutor-mcp`** (remote Streamable HTTP MCP server backed by PostgreSQL + `pgvector`), while keeping `scripts/lab_tracker.py` (local SQLite) available for offline labs.

> **Zero Secrets in Git:** `mcp.json` intentionally contains **only the MCP URL** — never commit Bearer tokens, API keys, or OAuth secrets.

---

## 1. Sync Into a Learning Workspace (Workspace-Only Recommended)

Do **not** install `-g` globally unless you want tutoring rules active across coding repos.

```bash
# Antigravity (.agents/plugins/interactive-lab-tutor/)
./bin/context.sh -w plugins/interactive-lab-tutor --tool antigravity --target /path/to/learning-workspace

# Claude Code (.claude/plugins/interactive-lab-tutor/ + CLAUDE.md rule envelope)
./bin/context.sh -w plugins/interactive-lab-tutor --tool claude --target /path/to/learning-workspace

# OpenAI Codex (.codex/plugins/interactive-lab-tutor/ + AGENTS.md rule envelope)
./bin/context.sh -w plugins/interactive-lab-tutor --tool codex --target /path/to/learning-workspace
```

---

## 2. Connecting `lab-tutor-mcp` (M2 Local vs. M3 Production)

| Stage | Endpoint URL | Authentication | Notes |
| :--- | :--- | :--- | :--- |
| **M2 — Local Dev** | `http://127.0.0.1:3100/mcp` *(default in `mcp.json`)* | Admin Bearer token (`MCP_ADMIN_TOKEN`) | Supply the token locally via your client's private MCP settings or env — never commit it to Git. |
| **M3 — VPS Production** | `https://mcp.<your-domain>/mcp` | Self-hosted OAuth 2.1 + PKCE (`RFC 9728`) | URL-only config triggers automatic browser OAuth login via `/.well-known/oauth-protected-resource`. |

- **ChatGPT (Remote MCP Connector) & Gemini (Connected Apps / CLI):** Point directly at `https://mcp.<your-domain>/mcp` after M3 OAuth 2.1 deploy. Server `instructions` + the `lab_tutor_start` prompt supply the centralized tutoring contract.
- **Offline Fallback:** If `lab-tutor-mcp` tools are not connected in a session, `interactive-lab-tutor` automatically falls back to `scripts/lab_tracker.py` (SQLite `lab.db`). Never dual-write to both stores in the same session.

---

## 3. Compiled Multi-Target Files
- **Antigravity:** `.agents/plugins/interactive-lab-tutor/{plugin.json, mcp_config.json, rules/AGENTS.md, skills/interactive-lab-tutor/}`
- **Claude Code:** `.claude/plugins/interactive-lab-tutor/{.claude-plugin/plugin.json, .mcp.json, skills/interactive-lab-tutor/}` + tagged `CLAUDE.md` rule block
- **Codex:** `.codex/plugins/interactive-lab-tutor/{.codex-plugin/plugin.json, .mcp.json, skills/interactive-lab-tutor/}` + tagged `AGENTS.md` rule block
