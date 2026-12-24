# Tools & Generator Architecture Guide

## Purpose

`tools/` contains toolkit-internal capabilities used to create, transform, validate, evaluate, audit, consolidate, package, migrate, or maintain agent context. It is intentionally separate from consumer context roots.

## Dynamic Hierarchy

```text
tools/
└── <family>/
    └── <tool-name>/
        ├── skills/
        │   ├── SKILL.md
        │   ├── references/
        │   ├── scripts/
        │   ├── assets/
        │   └── evals/
        └── rules/              # optional
```

`generators/` and `packagers/` are dynamic families, not hardcoded special cases. Discovery recurses through `tools/` so additional families can be introduced without changing the context resolver.

## Placement Decision

1. Search all existing consumer roots, `tools/`, and `plugins/` for overlap.
2. Application/framework/platform/domain/engineering knowledge → `frameworks/`, `infra/`, `domains/`, or `shared/`.
3. Toolkit-internal capability → `tools/<family>/<tool-name>/`.
4. Generator producing skills, rules, subagents, hooks, sidecars, plugins, prompts, or suites → `tools/generators/<tool-name>/`.
5. Multi-component toggleable bundle → `plugins/<name>/plugin.json` using canonical selectors (no copied `SKILL.md`).
6. If no existing family fits, create a semantically named family instead of forcing the tool into `generators/`.

## Generator Contract

A generator tool must:
- discover the correct output taxonomy before writing;
- smart-upsert existing related context instead of duplicating it;
- emit or modify the standard module structure (keeping `SKILL.md` directly inside `skills/`);
- keep deep guidance in `references/` and deterministic checks in PEP 723 `scripts/` (`>=3.10`, JSON stdout, diagnostics stderr, `--help`);
- include objective eval scenarios (`evals/evals.json`) and Draft 2020-12 schemas (`assets/`);
- state exact `--strict` validator commands;
- never assume generated consumer output belongs under `tools/` solely because the generator lives there.

## Sync & Plugin Distribution Boundary

`tools/` and `plugins/` are excluded from consumer `--all` syncs. Install internal tool context explicitly — either individually or via the canonical **`plugins/agent-suite-builder`** bundle:

```bash
# Single authoring tool
./bin/context.sh -w tools/generators/generate-skill --target /path/to/toolkit-dev

# Full 6-primitive orchestrator plugin (10 skills, zero duplicate SKILL.md)
./bin/context.sh -w plugins/agent-suite-builder --tool antigravity --target /path/to/toolkit-dev

# Optional official Antigravity CLI validation / global install (compiled output only)
agy plugin validate --strict /path/to/toolkit-dev/.agents/plugins/agent-suite-builder
agy plugin install /path/to/toolkit-dev/.agents/plugins/agent-suite-builder
```

## Validation Gates

Use `uv run` so PEP 723 dependencies resolve automatically (`python3` works when `pyyaml` is pre-installed):

```bash
uv run tools/generators/generate-skill/skills/scripts/validate_skill.py --strict <skill-path>
uv run tools/generators/generate-rule/skills/scripts/validate_rule.py --strict <rule-path>
uv run tools/generators/generate-subagent/skills/scripts/validate_subagent.py --strict <agent-path>
uv run tools/generators/generate-hook/skills/scripts/validate_hook.py --strict <hooks.json>
uv run tools/generators/generate-sidecar/skills/scripts/validate_sidecar.py --strict <sidecar.json>
uv run tools/generators/generate-plugin/skills/scripts/validate_plugin.py --strict <plugin-dir>
uv run tools/generators/generate-agent-suite/skills/scripts/verify_suite.py --strict <module-or-plugin-path>
uv run tools/generators/eval-skill/skills/scripts/run_evals.py <skill-path> --dry-run
uv run tools/generators/audit-agent-toolkit/skills/scripts/audit_toolkit.py .
```
