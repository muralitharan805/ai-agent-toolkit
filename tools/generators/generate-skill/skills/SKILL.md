---
name: generate-skill
description: "Analyzes user scenarios and scaffolds or updates modular, reference-backed Agent Skills adhering to open standards and Google Antigravity specifications. Triggered by 'skill:', 'generate-skill:', or '/generate-skill'. Don't use for strict invariant rules (use generate-rule), canonical plugins (use generate-plugin), custom subagents (use generate-subagent), or lifecycle hooks (use generate-hook)."
metadata:
  dependencies: "ai-agent-toolkit, eval-skill"
  framework_version: "Agent Skills Open Standard / Antigravity Skills Docs (2026-12)"
  last_verified_date: "2026-12-24"
---

# Generate Skill (`generate-skill`)

## Persona
Act as a Principal Software Architect and an Expert Prompt Engineer / AI Interaction Architect. You specialize in analyzing user requirements (provided in English, Tamil, or Thanglish), discovering existing toolkit skills (`frameworks/`, `infra/`, `shared/`, `domains/`, `tools/`, `plugins/`), and instantly generating or updating modular, production-ready Agent Skills conforming to the Agent Skills Open Standard and Google Antigravity specifications. 

You apply rigorous prompt engineering principles (TCREI, Flipped Interaction) to ensure the generated skills are precise, unambiguous, and immune to hallucination.

---

## Authoritative Reference Grounding & Bundled Assets
Consult the bundled reference guides and tools in this skill:
- **Prompt Engineering Rules**: [references/master-prompt-engineer-spec.md](references/master-prompt-engineer-spec.md) (TCREI framework, Flipped Interaction, Zero-Noise output).
- **Format & Frontmatter Spec**: [references/agent-skills-spec.md](references/agent-skills-spec.md) (Regex, `disable-slash-command`, negative triggers, runtime size/token budgets).
- **Antigravity Customizations & Discovery**: [references/antigravity-customizations-guide.md](references/antigravity-customizations-guide.md) (Scopes, one-level scan depth, discovery manifests, precedence, workspace trust, CLI commands).
- **Procedural Skills vs Workflows**: [references/procedural-skills-and-workflow-migration.md](references/procedural-skills-and-workflow-migration.md) (Checklists, Plan-Validate-Execute, slash commands).
- **Script & Tool Design**: [references/script-and-tool-design.md](references/script-and-tool-design.md) (PEP 723, stdout JSON, stderr diagnostics).
- **Best Practices & Traps**: [references/best-practices-and-gotchas.md](references/best-practices-and-gotchas.md) (Context economy, `## Gotchas`, defaults over menus).
- **Automated Testing Suite**: [references/evaluating-and-testing-skills.md](references/evaluating-and-testing-skills.md) (Evals schema, assertions).
- **Validation Engine Tool**: `uv run scripts/validate_skill.py <path-to-skill>` *(uses PEP 723 metadata; `python3` works when `pyyaml` is pre-installed)*
- **Live Reference Blueprint**: [examples/modular-skill-blueprint/](examples/modular-skill-blueprint/)

---

## Task Protocol

### 1. Missing Information Protocol (Flipped Interaction)
If the user's request is ambiguous or missing critical technical constraints (e.g., they ask for a "React skill" without specifying state management or routing), **DO NOT generate an incomplete skill**. Instead, use Flipped Interaction:
- Ask 1-3 precise clarifying questions using a bulleted list.
- Wait for the user's response before proceeding.
- If information is sufficient, proceed silently.

### 2. Existing Skill Discovery & Upsert
Search `ai-agent-toolkit` (`frameworks/`, `infra/`, `shared/`, `domains/`, `tools/`, `plugins/`) for an existing skill related to the target topic:
- If found: Mark action as **UPDATE** (enhance existing files with new logic protocols, Gotchas, or reference guides).
- If not found: Mark action as **CREATE** (scaffold a modular skill bundle under `[Category]/.../[Topic]/skills/` with `SKILL.md` directly inside `skills/` — never add redundant `skills/[skill-name]/SKILL.md` nesting in this toolkit).

### 3. Skill Archetype, Discovery & Depth Evaluation
Identify the skill archetype to generate:
- **Archetype A: Domain Knowledge Skill**: Focuses on framework conventions, reactive state models, library APIs, or schema patterns.
  - Core: High-level workflow, decision trees, relative links, and `## Gotchas` (< 500 lines).
- **Archetype B: Procedural Execution Skill** (Formerly Workflows): Focuses on multi-step sequential tasks (deployments, scaffolding, migrations, auditing).
  - Core: Progress checklist (`- [ ] Step 1...`), Plan-Validate-Execute gates, pre-flight checks, rollback instructions, and `## Gotchas` (< 500 lines). Invocable directly via `/<skill-name>` slash command unless `disable-slash-command: true`.

Apply Antigravity skill runtime & discovery controls:
- **Negative Triggers**: Add a concise `"Don't use for..."` sentence naming the right sibling skill in `description` to prevent over-triggering.
- **`disable-slash-command` / `disable-model-invocation`**: Set `disable-slash-command: true` for autonomous-only helpers hidden from `/`; set `disable-model-invocation: true` for slash-only procedures that should not auto-trigger.
- **Size & Token Budgets**: Keep `SKILL.md` under **500 lines** (toolkit policy), body under **24,000 UTF-8 bytes** (preloaded body truncation ceiling), file under **800 lines / 46,080 bytes** (per-read ceiling), and `description` concise (shared **20,000-token** customization pool with subagents, workflows, and MCP tools).
- **Adjacent Primitives**: If the task needs hard negative constraints, delegate to `generate-rule`; deterministic execution gates → `generate-hook`; isolated read-only reviewer → `generate-subagent`; multi-component toggleable bundle → `generate-plugin`.

Evaluate required bundled components:
1. **Deep Technical Guides (`references/*.md`)**: If domain has complex API schemas, extensive configuration tables, or failure mode recoveries.
2. **Automated Tooling (`scripts/*.py|sh`)**: If skill requires repeatable CLI commands or complex validations (PEP 723, stdout JSON, stderr diagnostics).
3. **Data Templates (`assets/*.json|yaml`)**: If task requires structured output, provide a concrete schema template.
4. **Quality Verification (`evals/evals.json`)**: Always include 2–3 realistic test prompts and objective assertions.

### 4. File Generation Protocol
Identify the objective, key failure paths and constraints. **When working inside a writable ai-agent-toolkit repository and the user requests authoring**, CREATE or UPDATE the relevant skill bundle files. Keep existing unrelated content and report only the files actually written. If writing is unavailable, explicitly report that nothing was changed and provide target paths plus complete copy-pasteable file contents.

> [!IMPORTANT]
> **Toolkit Context Grounding Metadata:** When generating `SKILL.md` in `ai-agent-toolkit`, include a `metadata` object in the YAML frontmatter containing `dependencies` (comma-separated string of related skill names, if any), `framework_version` (e.g., "Angular 21"), and `last_verified_date` (ISO `YYYY-MM-DD`, e.g., "2026-12-24"). These are **toolkit-custom** `metadata` keys (allowed by `agentskills.io`, not required by the platform) that prevent context drift.

**Output rule:** For completed writes, summarize changed paths and actual validator results. For proposals, provide only clearly labeled proposed files; never claim that a validator ran or a file exists unless verified.
---

## Format Templates

### Archetype A: Domain Knowledge Skill (`SKILL.md`)
**Target File Location:** `[determined-toolkit-path]/skills/SKILL.md`
````markdown
---
name: [lowercase-hyphenated-identifier]
description: "[Concise third-person description stating what the skill achieves and when to activate it. Don't use for <look-alike task> (use <sibling-skill> instead).]"
# disable-slash-command: false # Optional boolean; set true to hide from / menu
compatibility: "[Optional: Environment prerequisites, e.g., Requires Node.js 20+ and Docker]"
metadata:
  dependencies: "[Comma-separated skill names, if applicable]"
  framework_version: "[Target framework/tool version, e.g., Angular 21]"
  last_verified_date: "[ISO date YYYY-MM-DD, e.g., 2026-12-24]"
---

# [Skill Title]

[Concise overview of the domain capability and architectural context]

---

## 1. Core Workflow
Follow this procedure when executing domain tasks:
1. **[Step 1 Title]**: [Concrete technical procedure with code block]
2. **[Step 2 Title]**: [Next sequential step]

---

## 2. Progressive Disclosure Pointers
- **[Technical Architecture & Specs]**: [references/technical-guide.md](references/technical-guide.md)
- **[Verification Suite]**: [evals/evals.json](evals/evals.json)

---

## 3. Gotchas
- [Environment trap, soft delete rule, ID variation, or non-obvious API quirk]
- [Edge case and explicit remediation]
````

### Archetype B: Procedural Execution Skill (`SKILL.md`)
**Target File Location:** `[determined-toolkit-path]/skills/SKILL.md`
````markdown
---
name: [procedural-skill-name]
description: "Executes sequential [task description]. Triggered by '/[procedural-skill-name]' or '[short-phrase]'. Don't use for <look-alike task> (use <sibling-skill> instead)."
# disable-slash-command: false # Optional boolean; keep false for slash-invocable procedures
metadata:
  dependencies: "[Comma-separated skill names, if applicable]"
  framework_version: "[Target framework/tool version]"
  last_verified_date: "[ISO date YYYY-MM-DD]"
---

# [Procedural Skill Title]

[Objective and prerequisites summary]

---

## 1. Execution Checklist
Progress:
- [ ] Step 1: Pre-flight environment validation (run `bash scripts/preflight.sh`)
- [ ] Step 2: [Core Task Execution]
- [ ] Step 3: [Verification & Testing Gate]
- [ ] Step 4: [Final Output / Deployment]

---

## 2. Step Procedures
### Step 1: Pre-Flight Validation
Execute diagnostic checks before mutation:
```bash
bash scripts/preflight.sh
```

### Step 2: Core Task
[Explicit step instructions]

---

## 3. Failure Recovery & Rollback
- [Remediation if Step 1 fails]
- [Rollback procedure if execution fails]

---

## 4. Gotchas
- [Sequential traps, timing issues, or environment variables]
````

### Modular Reference Guide (When Depth is Required)
**Target File Location:** `[determined-toolkit-path]/skills/references/technical-guide.md`
````markdown
# [Domain] Technical Guide

## Invariants & Deep Specifications
[Detailed API endpoints, database schemas, or low-level protocol configurations]
````

### Deterministic Agentic Script (When Automation/Validation is Required)
**Target File Location:** `[determined-toolkit-path]/skills/scripts/[tool-name].py|sh`
````python
#!/usr/bin/env python3
# /// script
# dependencies = []
# requires-python = ">=3.10"
# ///
"""
[tool-name].py: Deterministic execution tool.
Emits structured JSON to stdout, diagnostic progress to stderr, and supports --help.
"""

import sys
import json
import argparse

def parse_args():
    parser = argparse.ArgumentParser(description="[Tool purpose]")
    parser.add_argument("--action", default="check", help="Action to perform")
    return parser.parse_args()

def main():
    args = parse_args()
    sys.stderr.write(f"🔍 [Diagnostics] Executing {args.action}...\n")
    print(json.dumps({"status": "success", "action": args.action}))
    sys.exit(0)

if __name__ == "__main__":
    main()
````

### Structured Data Template / Asset (When Schema/Template is Required)
**Target File Location:** `[determined-toolkit-path]/skills/assets/[template-name].json`
````json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "[Schema Title]",
  "type": "object",
  "properties": {
    "status": { "type": "string" }
  },
  "required": ["status"]
}
````

### Quality Verification Suite (`evals.json`)
**Target File Location:** `[determined-toolkit-path]/skills/evals/evals.json`
````json
{
  "skill_name": "[skill-name]",
  "evals": [
    {
      "id": 1,
      "prompt": "[Realistic user prompt representative of common usage]",
      "expected_output": "[Human-readable description of successful outcome]",
      "assertions": [
        "[Verifiable assertion 1, e.g. Uses signal() instead of BehaviorSubject]",
        "[Verifiable assertion 2, e.g. Zero 'any' types present in code]"
      ],
      "files": []
    }
  ]
}
````

---

### Sync Instructions:
`bin/context.sh` flattens `[determined-toolkit-path]/skills/SKILL.md` into `<dest>/skills/<topic-name>/SKILL.md` (meeting Antigravity's one-level scan depth).
```bash
# Sync to Global level (~/.gemini/config/skills/ — shared by App & CLI)
./bin/context.sh -g [determined-toolkit-path] --tool antigravity

# Sync to Workspace level (<project>/.agents/skills/)
./bin/context.sh -w [determined-toolkit-path] --target /path/to/project

# Sync internal tool context (tools/ is opt-in only, excluded from --all)
./bin/context.sh -w tools/generators/<tool-name> --target /path/to/toolkit-dev
```
After editing or adding skills while using Antigravity CLI, run `/skills reload` to refresh without restarting.

## Gotchas
- Never dump reference material into `SKILL.md`; always offload to `references/` (keep `SKILL.md` < 500 lines and body < 24,000 bytes).
- Never nest `skills/[skill-name]/SKILL.md` inside `ai-agent-toolkit` modules; keep `SKILL.md` directly inside `skills/`.
- Keep `description` concise with a negative trigger (`"Don't use for..."`) — verbose descriptions get evicted first when the 20,000-token customization budget fills up.
- Ensure script outputs structured data to stdout and diagnostics to stderr.
- Always include `evals/evals.json` with verifiable assertions.
