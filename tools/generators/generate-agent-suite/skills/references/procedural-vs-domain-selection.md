# Procedural vs Domain Skill Selection Guide

> Source checked 2026-12-24: `https://antigravity.google/docs/migration/workflows-to-skills`. Legacy workflows remain functional for now with no verified fixed removal date; author all new multi-step tasks as **Procedural Skills**.

## 1. Overview
Within **Skills**, there are two distinct archetypes:
1. **Archetype A: Domain Knowledge Skills** (APIs, reactive models, patterns, Gotchas)
2. **Archetype B: Procedural Execution Skills** (Checklists, scripts, pre-flight gates, rollback)

> **When a Skill isn't the right primitive:**
> - Non-negotiable constraints / prohibitions → **`generate-rule`**
> - Deterministic blocking / redaction / stop enforcement → **`generate-hook`**
> - Isolated read-only reviewer / parallel specialist → **`generate-subagent`**
> - Persistent daemon or scheduled `CRON_TZ` automation (App + global only) → **`generate-sidecar`**

---

## 2. Comparison Table

| Attribute | Archetype A: Domain Knowledge Skill | Archetype B: Procedural Execution Skill |
| :--- | :--- | :--- |
| **Primary Focus** | "How to write code according to patterns & APIs" | "How to execute a multi-step sequential operation" |
| **Typical Triggers** | Framework APIs, reactive models, state management, schema setup | Scaffolding, deployments, audits, test runs, migrations |
| **Core Structure in `SKILL.md`** | Core API patterns, decision trees, progressive disclosure pointers | Progress checklist (`- [ ] Step 1...`), Plan-Validate-Execute gates |
| **Key Bundled Assets** | `references/*.md`, `evals/evals.json` | `scripts/*.sh|py`, `assets/*.json` |
| **Slash Command Invocation** | Auto-triggered or `/<skill-name>` (hide with `disable-slash-command: true` if helper-only) | `/<skill-name>` (force manual-only with `disable-model-invocation: true` if high-risk) |

---

## 3. Checklist for Archetype B (Procedural Execution)
1. **Pre-flight Check**: Validate CLI prerequisites (`docker`, `wrangler`, `node` versions).
2. **Sequential Checklist**:
   ```markdown
   - [ ] Step 1: Pre-flight Environment Validation
   - [ ] Step 2: Build & Asset Compilation
   - [ ] Step 3: Local Dry-Run Preview
   - [ ] Step 4: Production Deployment / Execution
   - [ ] Step 5: Post-Deployment Smoke Verification
   ```
3. **Plan-Validate-Execute Gates**: Verify deterministically before mutating actions.
4. **Rollback Runbook**: Explicit remediation if any step fails.
5. **Idempotency**: Running multiple times must not corrupt state.

---

## 4. Checklist for Archetype A (Domain Knowledge)
1. Keep `SKILL.md` concise (< 500 lines; body < 24,000 bytes).
2. Offload comprehensive API specs to `references/[topic].md`.
3. Emphasize `## Gotchas` (edge cases, silent failure modes).
4. Provide zero-`any` production-grade code snippets.
5. Include `evals/evals.json` with verifiable assertions.
