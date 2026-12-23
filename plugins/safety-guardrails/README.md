# Safety Guardrails Plugin (`safety-guardrails`)

Deterministic **Harness Engineering** plugin bundling:
1. **`PreToolUse` Command Safety Hook (`hooks.json` + `scripts/safety_pre_tool_use.py`):**
   - Blocks `git commit --no-verify`
   - Blocks `docker compose down -v` / `--volumes` and `docker volume prune`
   - Blocks destructive `rm -rf` targeting `/`, `~`, or `.`
   - Blocks raw `AGE-SECRET-KEY-` literals inside shell commands
2. **Read-Only `security-auditor` Subagent (`agents/security-auditor.md`):**
   - Least-privilege tool allowlist (`read_file` + `send_message` only — cannot mutate files or execute commands).

## Install
```bash
# Workspace (Antigravity)
./bin/context.sh -w plugins/safety-guardrails --tool antigravity --target /path/to/project

# Global (Antigravity)
./bin/context.sh -g plugins/safety-guardrails --tool antigravity
```

> **Cross-Agent Note:** `hooks.json` targets Antigravity's strict camelCase protojson contract (`decision: "deny"`, exit `0`). When compiled for Claude Code (`hooks/hooks.json`), adapt `scripts/safety_pre_tool_use.py` to Claude Code's stdin/stdout hook schema before enabling it.
