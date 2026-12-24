# Real-World Suite Scenarios & Architectural Blueprints

All generated files live inside **`ai-agent-toolkit`** and deploy via **`bin/context.sh`**.

## Scenario 1: Enterprise Caching (Skill + Rule)
**Prompt (Thanglish):** *"NestJS app-la Redis cache module add pannanum, mutation ACTIONS aana auto-invalidate aaganum."*

```text
=== AGENT SUITE ANALYSIS & DISCOVERY ===
Scenario: NestJS Redis caching with hit/miss logging and mutation invalidation.
Repo Source Path: infra/redis/caching-strategies
Action Plan:
  - Skill (Domain): CREATE `infra/redis/caching-strategies/skills/SKILL.md` (+ references/, evals/)
  - Rule: CREATE `infra/redis/caching-strategies/rules/cache-invariants.md` (trigger: model_decision)
  - Subagent: SKIPPED (No isolated review role requested.)
  - Hook: SKIPPED (Runtime cache behavior, not an agent-loop gate.)
  - Sidecar (App + global only): SKIPPED (No background cron or automation needed.)
  - Plugin (Canonical Selector): SKIPPED (Single module sync suffices.)
  - Workflow: DEPRECATED (Routed into Procedural Skill)
Verification Command: uv run tools/generators/generate-agent-suite/skills/scripts/verify_suite.py --strict infra/redis/caching-strategies
Sync Command: ./bin/context.sh -w infra/redis/caching-strategies --target /path/to/project
========================================
```

---

## Scenario 2: Cloud Deployment Pipeline (Procedural Skill Only)
**Prompt (English):** *"Create an automated pipeline to deploy our Angular CSR app to Cloudflare Pages using Wrangler CLI."*

- **Repo Source Path:** `frameworks/angular/cloudflare-angular-spa-deployment`
- **Skill (Procedural):** CREATE `frameworks/angular/cloudflare-angular-spa-deployment/skills/SKILL.md` (+ `scripts/preflight.sh`, rollback runbook)
- **Rule / Subagent / Hook / Sidecar / Plugin:** SKIPPED (pure sequential deployment skill).
- **Sync:** `./bin/context.sh -w frameworks/angular/cloudflare-angular-spa-deployment --target /path/to/project`

---

## Scenario 3: Safety Gate + Read-Only Auditor (Hook + Subagent + Plugin)
**Prompt (Thanglish):** *"Repo-la `git push --force` block pannanum, PR review ku read-only security auditor venum — rendu serthu oru toggleable plugin-a venum."*

- **Repo Source Path:** `plugins/repo-safety-pack`
- **Hook:** CREATE `plugins/repo-safety-pack/hooks.json` + `./scripts/guard_git.py` (`PreToolUse`, exit `0` + `deny`)
- **Subagent:** CREATE `plugins/repo-safety-pack/agents/security-auditor.md` (`read_file`, `send_message`, `mainAgent: false`)
- **Plugin:** CREATE `plugins/repo-safety-pack/plugin.json`
- **Verify:** `uv run tools/generators/generate-agent-suite/skills/scripts/verify_suite.py --strict plugins/repo-safety-pack`
- **Sync:** `./bin/context.sh -w plugins/repo-safety-pack --tool antigravity --target /path/to/project`

---

## Scenario 4: Scheduled Weekly PR Triage (Sidecar + Plugin — Global App Only!)
**Prompt (English):** *"Every Monday at 9 AM UTC, inspect open PRs with failing CI checks and summarize them."*

- **Repo Source Path:** `plugins/weekly-pr-triage`
- **Sidecar:** CREATE `plugins/weekly-pr-triage/sidecars/pr-check/sidecar.json` (`builtin: "schedule"`, `CRON_TZ=UTC 0 9 * * 1`, `agentapi new-conversation`, `workspace_arg`, scoped `access_grants`)
- **Plugin:** CREATE `plugins/weekly-pr-triage/plugin.json`
- **Verify:** `uv run tools/generators/generate-agent-suite/skills/scripts/verify_suite.py --strict plugins/weekly-pr-triage`
- **Sync (MUST be global!):** `./bin/context.sh -g plugins/weekly-pr-triage --tool antigravity` *(Antigravity App only — never runs inside `.agents/plugins/` or CLI; starts Disabled until reviewed.)*
