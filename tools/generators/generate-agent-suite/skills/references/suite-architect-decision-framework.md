# Suite Architect Decision Framework (6-Primitive Orchestrator)

> Verified against official Antigravity customization docs on 2026-12-24. All generated artifacts are authored inside `ai-agent-toolkit` and deployed via `bin/context.sh`.

## 1. 6-Primitive Decision Matrix

| Identified Requirement | Primitive | Target Path in `ai-agent-toolkit` | Delegated Child Engine |
| :--- | :--- | :--- | :--- |
| Deep API specs, coding patterns, schemas, Gotchas | **Domain Skill** | `<cat>/<topic>/skills/SKILL.md` (+ `references/`, `evals/`) | `generate-skill` |
| Multi-step sequential task (deploy, scaffold, migrate, audit) | **Procedural Skill** | `<cat>/<topic>/skills/SKILL.md` (+ `scripts/`, `assets/`, `evals/`) | `generate-skill` |
| Non-negotiable constraints, security mandates, glob checks | **Rule** | `<cat>/<topic>/rules/<rule-name>.md` (or root `AGENTS.md`/`GEMINI.md`) | `generate-rule` |
| Isolated background worker or strictly read-only auditor (when built-ins / `/boost` / `/swarm` / `/teamwork` aren't right) | **Subagent** | `plugins/<name>/agents/<agent>.md` (or `<agent>/agent.md`) | `generate-subagent` |
| Deterministic safety/lint/redact/stop gate (`exit 0` + camelCase protojson) | **Hook** | `plugins/<name>/hooks.json` (+ `./scripts/*.py|mjs`) | `generate-hook` |
| Persistent background worker or scheduled `CRON_TZ` automation with `agentapi` (**App + global only**) | **Sidecar** | `plugins/<name>/sidecars/<id>/sidecar.json` | `generate-sidecar` |
| Toggleable bundle of multiple skills, rules, agents, hooks, MCP, or sidecars | **Canonical Plugin** | `plugins/<name>/plugin.json` (`skills[]` / `rules[]` selectors — zero duplicate `SKILL.md`!) | `generate-plugin` |

*Supporting tools:* `consolidate-agent-toolkit` (`scan_duplicates.py`), `eval-skill` (`run_evals.py`), `audit-agent-toolkit` (`audit_toolkit.py`).

### Dual-Path Child Reference Rule
- Source repo: `tools/generators/<engine>/skills/SKILL.md`
- Compiled plugin: sibling `../<engine>/SKILL.md`

---

## 2. Authoritative Repository Taxonomy

```text
ai-agent-toolkit/
├── frameworks/        # Framework modules (<fw>/<topic>/{skills,rules}/)
├── infra/             # Platform/infra modules (<tool>/<topic>/{skills,rules}/)
├── domains/           # Reviewed public extensions only (private domains gitignored)
├── shared/            # Cross-cutting engineering standards (<concern>/{skills,rules}/)
├── tools/             # Internal authoring families (opt-in only; excluded from --all)
│   └── <family>/<tool-name>/{skills,rules}/
└── plugins/           # Canonical selector-based bundles (<name>/plugin.json + optional agents/, hooks.json, sidecars/, mcp.json)
```

**Strict layout rules:**
- Always place `SKILL.md` directly inside `skills/` (never `skills/<skill-name>/SKILL.md` inside `ai-agent-toolkit` source).
- Never duplicate canonical `SKILL.md` files inside `plugins/<name>/skills/`.

---

## 3. Repo-First Deployment Matrix (`bin/context.sh`)

| Created Artifacts | Deployment Command | Destination | Notes |
| :--- | :--- | :--- | :--- |
| Skill / Rule module | `./bin/context.sh -w <cat>/<topic> --target <project>` | `<project>/.agents/{skills,rules}/` | Flattens `skills/SKILL.md` to `skills/<topic>/SKILL.md`. |
| Plugin (Skills, Rules, Subagents, Hooks, MCP) | `./bin/context.sh -w plugins/<name> --tool antigravity --target <project>` | `<project>/.agents/plugins/<name>/` | Also supports `--tool claude` and `--tool codex`. |
| Plugin bundling a **Sidecar** | `./bin/context.sh -g plugins/<name> --tool antigravity` | `~/.gemini/config/plugins/<name>/` | **Required!** Sidecars never run in `.agents/plugins/` or CLI. Review hold applies if `arguments`/`agent_permissions` declared. |
| Internal tool (`tools/`) | `./bin/context.sh -w tools/generators/<tool> --target <toolkit-dev>` | `<toolkit-dev>/.agents/skills/<tool>/` | Opt-in only; excluded from `--all`. |

---

## 4. Ingesting Multilingual Requests (English, Tamil, Thanglish)

Extract concrete technical requirements regardless of phrasing:
- **Prompt:** `"NestJS la Redis cache module add pannanum, mutation aana auto-clear aaganum, PR review ku read-only auditor venum."`
- **Extraction:**
  1. Domain Skill (`infra/redis/caching-strategies/skills/`)
  2. Rule (`infra/redis/caching-strategies/rules/cache-invariants.md`, `trigger: model_decision`)
  3. Subagent (`plugins/redis-cache-ops/agents/cache-auditor.md`, `read_file` + `send_message`)
  4. Plugin (`plugins/redis-cache-ops/plugin.json` selecting the skill + rule!)

---

## 5. Smart Upsert Discovery Protocol

Before creating any file:
```bash
uv run tools/generators/consolidate-agent-toolkit/skills/scripts/scan_duplicates.py .
find frameworks/ infra/ shared/ domains/ tools/ plugins/ -iname "*[keyword]*"
```
- Overlapping topic exists → **UPDATE** (merge unique Gotchas, rules, assets, evals).
- No match exists → **CREATE** under the proper taxonomy root.
