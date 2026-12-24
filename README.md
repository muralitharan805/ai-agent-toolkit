# 🤖 AI Agent Toolkit (`ai-agent-toolkit`)

[![CI](https://github.com/muralitharan805/ai-agent-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/muralitharan805/ai-agent-toolkit/actions/workflows/ci.yml)

[![Open Standard: agentskills.io](https://img.shields.io/badge/Standard-agentskills.io-blue.svg)](https://agentskills.io)
[![Target: Google Antigravity IDE](https://img.shields.io/badge/IDE-Google%20Antigravity-orange.svg)](https://deepmind.google)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

An open-source source-of-truth for **Agent Skills** (adhering to the [`agentskills.io`](https://agentskills.io) open standard), reusable engineering context, and agent-specific rules. It is designed to author once, validate locally, and synchronize selected skills into supported coding-agent environments.

Instead of hand-crafting agent instructions and context repeatedly inside every repo—only for them to drift, become outdated, or get lost across teams—**`ai-agent-toolkit`** allows developers and teams to scaffold, generate, validate, and synchronize battle-tested agent context directly into any project workspace (`.agents/`) or user global environment (`~/.gemini/`).

---

## 📑 Table of Contents

1. [Local Context Manager (GUI)](#local-context-manager-gui)
2. [Why This Toolkit Exists](#-why-this-toolkit-exists)
3. [Core Concepts: The 6 Antigravity Primitives](#-core-concepts-the-6-antigravity-primitives)
4. [The 5-Pillar Modular Agent Skill Architecture](#-the-5-pillar-modular-agent-skill-architecture)
5. [Antigravity Rules & Activation Trigger Strategies](#-antigravity-rules--activation-trigger-strategies)
6. [Repository Directory Layout](#-repository-directory-layout)
7. [Built-in AI Generators & Developer Tooling](#-built-in-ai-generators--developer-tooling)
8. [Tool-Aware Context CLI (`context.sh`)](#-tool-aware-context-cli-contextsh)
9. [Quickstart Guide for New Users](#-quickstart-guide-for-new-users)
10. [End-to-End Walkthrough: Angular Reactive Forms](#-end-to-end-walkthrough-angular-reactive-forms)
11. [Supporting Documentation](#-supporting-documentation)
12. [How to Contribute to the Open-Source Toolkit](#-how-to-contribute-to-the-open-source-toolkit)

---

## Local Context Manager (GUI)

Context Manager is a local browser UI for getting reusable toolkit context into
your projects. Browse Skills and Rules, preview a diff, and install, update, or
remove context for Codex, Antigravity, and Claude Code. The GUI also shows what's installed
for each project or global agent and exports skill ZIPs for ChatGPT and Gemini.

From the repository root, with Python 3.11+, Bash, and PyYAML installed:

```bash
python3 apps/context-manager/server.py
```

Open [Context Manager](http://127.0.0.1:8765/) and enter the local access code
printed in your terminal. See the
[Context Manager overview](docs/CONTEXT_MANAGER.md) for features and architecture,
or the [GUI usage guide](apps/context-manager/README.md) for step-by-step setup.

## 🎯 Why This Toolkit Exists

Every engineering team adopting AI coding assistants faces the same operational bottlenecks:
- **Context Drift**: Prompts and conventions written in one repo rarely propagate to new repositories.
- **Token Inefficiency**: Dumping massive instruction sets into system prompts wastes LLM context windows and degrades instruction adherence.
- **Unverified Quality**: Without explicit eval cases and deterministic checks, it is difficult to know whether agent instructions improve outcomes or merely look convincing.
- **No Standard Format**: Instructions are fragmented across ad-hoc markdown files, legacy workflows, and unversioned IDE settings.

**`ai-agent-toolkit`** solves this by establishing a single source of truth grounded in the official [`agentskills.io`](https://agentskills.io) open standard.

---

## 🧠 Core Concepts: The 6 Antigravity Primitives

In modern agentic coding (specifically Google Antigravity), customization spans **6 complementary primitives** — all authored once inside this repository and deployed via `bin/context.sh`:

```mermaid
graph TD
    A[Agent Customization] --> B[Skills: How To Do X Well]
    A --> C[Rules: Non-Negotiable Boundaries]
    A --> D[Subagents: Isolated Roles]
    A --> E[Hooks: Deterministic Gates]
    A --> F[Sidecars: Background Automations]
    A --> G[Plugins: Toggleable Bundles]
```

| Primitive | Primary Purpose | Source Location | Key Limits / Notes |
| :--- | :--- | :--- | :--- |
| **Agent Skill** | Procedural & domain expertise | `<topic>/skills/SKILL.md` | 5-pillar bundle; < 500 lines (toolkit), 24,000 B preloaded body, 800 lines / 46,080 B per-read. |
| **Agent Rule** | Hard invariants & constraints | `<topic>/rules/<name>.md` | 6,000–8,000 chars target; **24,000 UTF-8 B** limit after `@[label](path)` includes. |
| **Custom Subagent** | Isolated worker / read-only auditor | `plugins/<name>/agents/<agent>.md` (or `<agent>/agent.md`) | Explicit least-privilege `tools:`, `mainAgent: false` for helpers; misspelled tool names can hang. |
| **Lifecycle Hook** | Deterministic block, redact, inject, stop | `plugins/<name>/hooks.json` | Native camelCase protojson; exit `0` + `{"decision": "deny"}` (user/workspace failures fail open). |
| **Sidecar** | Persistent worker / `CRON_TZ` automation | `plugins/<name>/sidecars/<id>/sidecar.json` | **Antigravity App + global plugin only** (`-g`); never runs in `.agents/plugins/` or CLI. |
| **Canonical Plugin** | Single toggleable multi-target bundle | `plugins/<name>/plugin.json` | Selector-based (`skills[]`/`rules[]`, zero duplicate `SKILL.md`), compiled by `bin/plugin_compiler.py`. |

> [!NOTE]
> **Workflows**: Antigravity currently documents legacy workflows as deprecated but says they continue to work for now ([official migration guide](https://antigravity.google/docs/migration/workflows-to-skills)). This toolkit prefers **Procedural Skills** for new multi-step processes; `context.sh` still supports existing Antigravity workflows.

---

## 🏛️ The 5-Pillar Modular Agent Skill Architecture

Every production-grade Skill in this repository follows the **5-Pillar Modular Bundle Architecture** aligned with the [`agentskills.io`](https://agentskills.io) open specification.

```text
[skill-name]/
├── SKILL.md                          # Pillar 1: Core Instruction & Progressive Disclosure (< 500 lines)
├── references/                       # Pillar 2: Authoritative References & Deep Domain Guides
│   ├── api-specification.md
│   └── domain-patterns.md
├── scripts/                          # Pillar 3: Agentic Execution Scripts & Automation Tools
│   └── tool_runner.py                # Executable CLI tool (PEP 723, JSON stdout, diagnostic stderr)
├── assets/                           # Pillar 4: Output Templates, Schemas & Starter Boilerplates
│   ├── template.json
│   └── output-schema.json
└── evals/                            # Pillar 5: Optional evaluation definitions
    ├── evals.json                    # Test prompts and assertions (not executed automatically)
    └── grading.json                  # Optional generated local report (not a measured skill-lift benchmark)
```

### Deep Dive into the 5 Pillars

#### 1. Pillar 1: Core Instruction (`SKILL.md`)
The entry point for the agent. It enforces a **3-Tier Progressive Disclosure** model:
- **Tier 1 (Frontmatter)**: `name` (kebab-case matching the folder) and `description` (1–1,024 characters; concise third-person with optional `"Don't use for..."` negative trigger). Supports optional `disable-slash-command` (hide from `/` menu) and `disable-model-invocation` (slash-only) booleans. Every active skill's `name`, path, and `description` share a **20,000-token** customization budget with subagents, workflows, and MCP tools.
- **Tier 2 (Body)**: Under 500 lines (toolkit policy), under **24,000 UTF-8 bytes** (preloaded body truncation limit), and under **800 lines / 46,080 bytes** (per-read ceiling). Focuses on execution checklists, relative links to `references/`, and a mandatory `## Gotchas` section.

#### 2. Pillar 2: Authoritative References (`references/`)
Tier 3 deep-dive documentation loaded into the agent's context **only when specifically needed**:
- Deep architectural specifications and edge runtime restrictions (e.g. Cloudflare V8 worker limitations).
- Migration runbooks and comprehensive API guides.
- Keeps `SKILL.md` lean and token-efficient.

#### 3. Pillar 3: Agentic Execution Scripts (`scripts/`)
Executable tools that agents can run autonomously in the environment:
- **Agentic Standard**: Emits structured machine-readable JSON to `stdout`, logs human diagnostics to `stderr`, and supports `--help`.
- **Portability**: Python scripts use inline PEP 723 dependency metadata (`# /// script ... ///`). Prefer `uv run <script.py>` so declared dependencies are resolved automatically; plain `python3` works only when required dependencies are already installed.
- **Black-Box Principle**: Agents execute scripts with flags rather than reading hundreds of lines of implementation code into context.

#### 4. Pillar 4: Assets & Starter Templates (`assets/`)
Production-grade blueprints, schema definitions, and scaffolding templates:
- JSON Schemas (Draft 2020-12) for validating structured outputs.
- Starter template files (HTML, SCSS, JSON, TS) so the agent never starts from a blank page.

#### 5. Pillar 5: Evaluation Definitions (`evals/`)
Defines realistic prompts and assertions that can be used by deterministic graders today and by a full agent-eval harness later:
- `evals/evals.json`: Real-world user prompts paired with objective assertions and optional expected files.
- `evals/grading.json`: Generated by `eval-skill` or `run_evals.py`. The current local runner reports only assertions it can deterministically verify; semantic assertions remain `not_evaluated` instead of being auto-passed.
- Comparative baseline-vs-equipped skill lift is **not** reported until a real agent execution harness performs both runs.


---

## ⚡ Antigravity Rules & Activation Trigger Strategies

Antigravity Rules live as Markdown files in `.agents/rules/*.md`, `AGENTS.md`, or `GEMINI.md` (Workspace + parent walk up to `.git`/`.jj` root) and `~/.gemini/AGENTS.md`, `~/.gemini/GEMINI.md`, `~/.gemini/config/{AGENTS,GEMINI}.md`, or `~/.gemini/config/rules/*.md` (Global). Rules inside `rules/` are scanned **one level deep** (register nested files in `rules.json`) and must declare a valid snake_case `trigger` (invalid/camelCase triggers are silently discarded):

```yaml
---
description: "Enforces strict enterprise standards for Angular Reactive Forms with zero any types."
trigger: model_decision
---
```

### The 4 Trigger Strategies Explained

```mermaid
graph LR
    UserPrompt[User Prompt] --> TriggerCheck{Antigravity Rule Parser}
    TriggerCheck -->|always_on| Context[Injected Into System Context Every Turn]
    TriggerCheck -->|model_decision| CondList[Listed in Conditional Catalog; Read On Demand]
    TriggerCheck -->|glob| FileMatch{Does Active/Touched File Match Pattern?}
    FileMatch -->|Yes| Context
    FileMatch -->|No| Ignored[Skipped]
    TriggerCheck -->|manual| ManualCheck{Did User Type @rule.md?}
    ManualCheck -->|Yes| Context
    ManualCheck -->|No| Ignored
```

| Trigger | YAML Frontmatter | Token Impact | Recommended Use Case |
| :--- | :--- | :--- | :--- |
| **`always_on`** | `trigger: always_on` | **Heavy** (Loads full file on every turn) | Universal workspace invariants only (e.g. Clean Code Standards, Package Manager enforcement). |
| **`model_decision`** | `trigger: model_decision`<br>`description: "..."` | **Optimal** (~30 tokens for catalog entry; loads file only when relevant) | **Recommended Default** for specialized domain knowledge, prompt generation, database schemas, and architectural patterns. |
| **`glob`** | `trigger: glob`<br>`globs: "**/*.scss, src/**"` | **Targeted** (Loads only when matching files are active) | Language-specific syntax rules, styling guidelines, or test file constraints. |
| **`manual`** | `trigger: manual` | **Zero Baseline** (Loads only on explicit `@` mention; not supported in Antigravity CLI) | Rare, high-friction operational runbooks (e.g. major migration or audit checklists). |

> [!TIP]
> **Token Budget Best Practice**: Never default to `always_on` for specialized rules. Using `model_decision` or `glob` keeps your active context window lightweight and prevents token bloat!

---

## 📂 Repository Directory Layout

The repository separates **consumer context** from **toolkit authoring tools**:

```text
ai-agent-toolkit/
├── frameworks/             # Framework-specific consumer context
├── infra/                  # Infrastructure and platform consumer context
├── domains/                # Domain-specific consumer context
├── shared/                 # Cross-cutting consumer context
│
├── tools/                           # Toolkit authoring & packaging tools (opt-in)
│   ├── generators/                  # 11 authoring, validation, eval & audit tools
│   │   ├── generate-agent-suite/    # 6-primitive orchestrator + verify_suite.py
│   │   ├── generate-skill/
│   │   ├── generate-rule/
│   │   ├── generate-subagent/
│   │   ├── generate-hook/
│   │   ├── generate-sidecar/
│   │   ├── generate-plugin/
│   │   ├── generate-prompt/
│   │   ├── eval-skill/
│   │   ├── consolidate-agent-toolkit/
│   │   └── audit-agent-toolkit/
│   └── packagers/
│       └── export-skills/           # ChatGPT & Gemini dual-mode exporter
│
├── plugins/                         # Canonical selector-based bundles (zero duplicate SKILL.md)
│   ├── agent-suite-builder/         # Bundles the 10-skill suite orchestrator & validators
│   ├── docker-ops/
│   ├── interactive-lab-tutor/
│   ├── safety-guardrails/
│   └── vps-cicd/
│
├── apps/
│   └── context-manager/             # Local browser GUI (skills, rules & plugin builder)
│
├── bin/
│   ├── context.sh                   # Primary tool-aware sync/compile/export/cleanup CLI
│   ├── plugin_compiler.py           # Canonical plugin validator & multi-target compiler
│   ├── budget_report.py             # Active-rule byte & 20k token budget reporter
│   └── toolkit_manifest.py          # Ownership manifest + safe cleanup helper
│
├── tests/
├── docs/reference-specs/            # Attributed Agent Skills docs + official reference links
└── .github/workflows/
```

`frameworks/`, `infra/`, `domains/`, and `shared/` are the consumer catalog. Both `tools/` and `plugins/` are intentionally excluded from default workspace sync and `--all`. Select them explicitly when needed.

---

## 🛠️ Built-in AI Generators & Developer Tooling

Authoring utilities live under `tools/generators/<tool>/skills/` and can be deployed together via the canonical **`plugins/agent-suite-builder`** plugin. Use `uv run` so PEP 723 dependencies resolve automatically (`python3` also works when `pyyaml` is pre-installed):

```bash
# Strict validators for all 6 primitives
uv run tools/generators/generate-skill/skills/scripts/validate_skill.py --strict <skill-path>
uv run tools/generators/generate-rule/skills/scripts/validate_rule.py --strict <rule-path>
uv run tools/generators/generate-subagent/skills/scripts/validate_subagent.py --strict <agent-path>
uv run tools/generators/generate-hook/skills/scripts/validate_hook.py --strict <hooks.json>
uv run tools/generators/generate-sidecar/skills/scripts/validate_sidecar.py --strict <sidecar.json>
uv run tools/generators/generate-plugin/skills/scripts/validate_plugin.py --strict <plugin-dir>

# Verify an entire module, all generators, or a compiled plugin (all 6 primitives)
uv run tools/generators/generate-agent-suite/skills/scripts/verify_suite.py --strict tools/generators

# Check eval schema & deterministic checks (semantic assertions remain not_evaluated)
uv run tools/generators/eval-skill/skills/scripts/run_evals.py <skill-path> --dry-run

# Check active-rule byte & 20,000-token budgets across all plugins
python3 bin/budget_report.py --all-plugins --strict

# Install the full 10-skill suite orchestrator plugin into a toolkit-dev workspace
./bin/context.sh -w plugins/agent-suite-builder --tool antigravity --target .
```

The authoring tools are not part of normal consumer sync. Ordinary users can clone this repository and run `context.sh` directly; installing `agent-suite-builder` is **optional** and only needed when authoring or updating toolkit context.

---

## 🔄 Tool-Aware Context CLI (`context.sh`)

`bin/context.sh` is the primary context lifecycle command. It resolves selected toolkit directories, routes supported context types to the selected AI tool, records ownership, and can safely clean up what it installed.

```bash
./bin/context.sh -w [selectors...] [--tool antigravity|codex|cursor|claude] [--target <project>]
./bin/context.sh -g [selectors...] --tool antigravity
```

Antigravity is the default tool.

### Workspace Routing

| Tool | Workspace destination | Supported context |
| :--- | :--- | :--- |
| `antigravity` | `<project>/.agents/` | Skills, rules, workflows, compiled plugins (`.agents/plugins/<name>/`) |
| `codex` | `<project>/.agents/skills/`, `<project>/AGENTS.md`, `.codex/plugins/<name>/` | Skills, instructions, and compiled plugins (hooks omitted) |
| `cursor` | `<project>/.agents/skills/` | Skills |
| `claude` | `<project>/.claude/skills/`, `<project>/CLAUDE.md`, `.claude/plugins/<name>/` | Skills and compiled plugins (rules merged into `CLAUDE.md` envelope) |

Unsupported context types are reported and skipped instead of being copied into an incorrect directory.

Rules combined into `AGENTS.md` or `GEMINI.md` must come from a `rules/` directory
under a toolkit category. To migrate an older install that used rules from an
external folder, move the bundle into the toolkit, run `--clean` without a
selector for the affected tool and scope, then sync the desired bundles again.

```bash
# Antigravity is the default
./bin/context.sh -w frameworks/angular --target ~/projects/app

# Codex workspace skills and instructions
./bin/context.sh -w angular/angular-enterprise-forms \
  --tool codex \
  --target ~/projects/app

# Claude workspace skills
./bin/context.sh -w angular/angular-enterprise-forms \
  --tool claude \
  --target ~/projects/app
```

### Shared workspace skills

Antigravity, Codex, and [Cursor](https://cursor.com/docs/skills) discover skills in the same `.agents/skills/` directory. To register all three tools as owners of a skill in one workspace, run:

```bash
for tool in antigravity codex cursor; do
  ./bin/context.sh -w shared/thanglish-mentor-persona \
    --tool "$tool" --target ~/projects/my-app
done
```

Each tool gets its own manifest claim on the shared skill. Antigravity also installs the module's Antigravity rule.

### Global Routing

Global sync supports **Antigravity, Codex, and Claude Code**. Cursor uses workspace sync.

```bash
./bin/context.sh -g shared/security-baseline --tool antigravity
```

Antigravity global context uses the configured Gemini/Antigravity directories. Selected rules are combined inside the toolkit-owned block in `~/.gemini/GEMINI.md`:

```text
<!-- AGENT_TOOLKIT_START -->
...toolkit-managed combined rules...
<!-- AGENT_TOOLKIT_END -->
```

Content outside those markers remains user-owned and is preserved.

For Codex, global sync installs skills into `~/.agents/skills/` and combines selected rule bodies in the same toolkit-managed block in `${CODEX_HOME:-$HOME/.codex}/AGENTS.md`. The rule bodies become global instructions. Antigravity trigger metadata is stripped. With no selectors, the command uses the same curated shared modules as Antigravity.

```bash
./bin/context.sh -g --tool codex
./bin/context.sh -g shared/thanglish-mentor-persona --tool codex
./bin/context.sh -g --tool codex --clean
```

Codex workspace sync uses the same managed block in the project root `AGENTS.md`. In either scope, selected rule bodies become instructions for that scope, with Antigravity activation triggers removed. Canonical plugins compile to `.codex/plugins/<name>/` (hooks are not emitted in Codex plugin roots); Antigravity workflows remain unsupported in Codex.

Codex cleanup removes the selected skill claims and managed instructions. Pass a selector with `--clean` to remove only that module. Sync and cleanup reject malformed toolkit block markers before changing installed context. Start a new Codex session to load updated instructions.

Claude Code global sync installs personal skills under `~/.claude/skills/`
or `$CLAUDE_CONFIG_DIR/skills/` when configured. The same curated default
selectors apply. Claude Code sync installs skills and tracks ownership in its
own manifest.

```bash
./bin/context.sh -g shared/pnpm-package-management --tool claude
```

### Directory, Parent, Nested, and Glob Selectors

Selectors may point to a whole parent, a nested child, or a glob. Quote globs so your shell does not expand them before `context.sh` receives them.

```bash
# Parent: recursively discover all Angular context modules
./bin/context.sh -w frameworks/angular --target ~/projects/app

# Shorthand nested path (resolved under catalog roots)
./bin/context.sh -w angular/angular-enterprise-forms --target ~/projects/app

# Glob children
./bin/context.sh -w 'angular/*' --target ~/projects/app

# Multiple areas
./bin/context.sh -w infra/docker infra/postgres shared/security-baseline \
  --target ~/projects/api
```

`--all` syncs only the consumer catalog roots: `frameworks/`, `infra/`, `domains/`, and `shared/`. It never includes the internal `tools/` root.

### Safe Ownership and `MANIFEST_HELPER`

`bin/context.sh` is the installer/router. `bin/toolkit_manifest.py` is the ownership ledger used before and after filesystem changes.

For an Antigravity, Codex, or Cursor workspace the manifest is stored under `<project>/.agents/.toolkit-manifest.json`; for a Claude workspace it is stored under `<project>/.claude/.toolkit-manifest.json`.

Each managed entry records the source, exact target, context kind, scope, last sync tool, **all tools currently using the context** (`tools`), and installed hash:

```json
{
  "version": 2,
  "managed": {
    "skills/angular-enterprise-forms": {
      "source": "frameworks/angular/angular-enterprise-forms/skills",
      "target": "skills/angular-enterprise-forms",
      "kind": "skill",
      "scope": "workspace",
      "tool": "codex",
      "tools": ["antigravity", "codex"],
      "hash": "..."
    }
  }
}
```

This provides the safety boundary:

- Existing content not present in the manifest is treated as user-owned and is not overwritten by default.
- Toolkit-managed content with local modifications is preserved by default.
- `--force` explicitly allows replacement during sync.
- Cleanup considers only manifest-owned paths **claimed by the selected tool**. For shared `.agents/skills/`, Antigravity, Codex, and Cursor claims are recorded independently in `tools`.
- Cleanup from one tool releases only its claim when another tool still uses the skill. The physical shared skill is removed only when the last tool cleans it (and local modifications are not protected by the normal cleanup mode).
- Codex workspace cleanup releases skill claims and reconciles the managed block in `AGENTS.md`. Antigravity rule files under `.agents/rules/` are preserved.
- The legacy `tool` field is the most recent sync tool for compatibility; check the `tools` array to see every owner. Older manifests with one `tool` are upgraded when context is re-synced; for already-shared projects, re-sync once with **each** tool to register all claims.
- Antigravity global rule sources are tracked as a manifest aggregate so selective cleanup can rebuild the combined toolkit block correctly.
- `GEMINI.md` is not treated as a toolkit-owned file; only the tagged toolkit block is managed.

### Cleanup

Remove the selected tool's ownership in one workspace (Antigravity by default; specify `--tool codex` for Codex):

```bash
./bin/context.sh -w --target ~/projects/app --clean
```

Remove only context that originated under a selector:

```bash
./bin/context.sh -w frameworks/angular --target ~/projects/app --clean
```

If a toolkit-managed target was edited locally, normal cleanup preserves it. To explicitly discard those local changes too:

```bash
./bin/context.sh -w --target ~/projects/app --force-clean
```

For Antigravity global cleanup:

```bash
./bin/context.sh -g --tool antigravity --clean
```

This removes manifest-owned global context and only the toolkit marker block from `GEMINI.md`; unrelated user content remains.

### Packaging & Exporting for External LLMs (ChatGPT & Gemini)

The toolkit provides a first-class **Dual-Mode Export Pipeline** to package skills for external platforms:
- **ZIP archives (`dist/skills/`)**: Platform-specific skill packages with `SKILL.md` and available reference files. The exporter folds bundled rule constraints into `SKILL.md` by default. Skill scripts and authored assets stay in the source bundle.
- **Copy-Paste System Prompts (`dist/prompts/`)**: Pre-formatted, XML-structured system instructions (`<role>`, `<instructions>`, `<constraints>`, `<knowledge_references>`) with an automated **Character Budget Guard** checking against ChatGPT's 8,000 character limit.

**Thanglish Mentor Persona** is a sample export in these commands. Replace its
selector with the context you want to install.

```bash
# Export single module in Dual-Mode (both zip archives and system prompts)
./bin/context.sh -e shared/thanglish-mentor-persona --tool both

# Shortcut to export raw system prompt and copy directly to clipboard
./bin/context.sh -P shared/thanglish-mentor-persona -c

# Export prompt only for ChatGPT
./bin/context.sh -e 'shared/*' --tool chatgpt --mode prompt

# Export zip archives only
./bin/context.sh -e frameworks/angular --mode zip
```

- **ChatGPT:** In an eligible workspace, open **Plugins → Skills → Create →
  Upload from your computer**, then choose the `chatgpt-*.zip` file.
  [ChatGPT Skills guide](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)
- **Gemini:** Open **Customize → Skills → Create → Upload**, select the
  `gemini-*.zip` file, then review and create the skill. Gemini expects
  `SKILL.md` at the archive root.
  [Gemini Skills guide](https://support.google.com/gemini/answer/17094296?co=GENIE.Platform%3DDesktop&hl=en)

> [!NOTE]
> All build artifacts are written to `dist/` and are automatically ignored by git (`.gitignore`) to keep repository diffs clean.

---

## 🚀 Quickstart Guide for New Users

### 1. Clone the repository

```bash
# Clone the repository
git clone https://github.com/muralitharan805/ai-agent-toolkit.git
cd ai-agent-toolkit
```

### 2. Load existing context into your project (recommended)

From the cloned toolkit directory, run the **existing** `bin/context.sh` to install a preset. You do **not** need a `setup.sh`, package manager, or generator skill to consume the catalog.

**Important:** `--target` is your actual app/project directory, not the cloned toolkit directory unless you intentionally want to install context there.

#### Instant stack presets

Quickly sync battle-tested production stacks directly into your target project:

```bash
# Angular SPA preset (Angular 19 Signals + Cloudflare Pages + Shared Standards)
./bin/context.sh -p angular-spa --target ~/projects/my-angular-app

# NestJS API preset (NestJS 11 Clean Architecture + Postgres + Redis + Shared)
./bin/context.sh -p nestjs-api --target ~/projects/my-nest-backend

# Fullstack App preset (Angular + NestJS + Docker + DBs + Shared)
./bin/context.sh -p fullstack-app --target ~/projects/my-fullstack-app
```

#### Multi-IDE targeted synchronization

Sync specific context modules to your preferred AI coding assistant:

```bash
# Google Antigravity IDE (Workspace .agents/)
./bin/context.sh -w frameworks/angular --target ~/projects/my-angular-app

# Claude Code (Workspace .claude/)
./bin/context.sh -w frameworks/nestjs --tool claude --target ~/projects/my-nest-backend

# OpenAI Codex (Workspace .agents/skills/)
./bin/context.sh -w frameworks/angular --tool codex --target ~/projects/my-angular-app

# Antigravity Global Machine Defaults (~/.gemini/GEMINI.md)
./bin/context.sh -g --tool antigravity

# External LLM Export (ChatGPT & Google Gemini Skills / Prompts)
./bin/context.sh -e shared/thanglish-mentor-persona --tool both
./bin/context.sh -P shared/thanglish-mentor-persona -c
```

The toolkit repository remains the source of truth; the manifest tracks only what the toolkit installs into each destination. After syncing, open your target app in the selected AI coding tool and work with the installed skills. Antigravity installs skills and applicable rules. Codex installs skills and adds selected rule bodies to `AGENTS.md`. Cursor and Claude workspace sync installs skills.

### 3. Optional: install authoring tools via `agent-suite-builder` plugin

This step is **not required** to consume existing context. To create/update Skills, Rules, Subagents, Hooks, Sidecars, and Plugins inside `ai-agent-toolkit` from chat, install the canonical **`plugins/agent-suite-builder`** plugin (bundles all 10 orchestrator/generator/audit skills with zero duplicate `SKILL.md` files):

```bash
# Compile & install into this workspace (.agents/plugins/agent-suite-builder/)
./bin/context.sh -w plugins/agent-suite-builder --tool antigravity --target .

# Optional: validate & install globally with the official Antigravity CLI (compiled output only!)
agy plugin validate --strict .agents/plugins/agent-suite-builder
agy plugin install .agents/plugins/agent-suite-builder
```

> [!TIP]
> **Sidecars require global deployment:** If a plugin bundles `sidecars/`, deploy it with `./bin/context.sh -g plugins/<name> --tool antigravity` (Antigravity App only — workspace `.agents/plugins/` and CLI never execute sidecars).
> **Cross-repo authoring tip:** When invoking `agent-suite-builder` from another project, mount `ai-agent-toolkit` (`agy --add-dir /path/to/ai-agent-toolkit`) or add a local-only personal rule in `~/.gemini/config/rules/` pointing to your checkout so generated files stay inside this repo.

For Codex or Claude Code, compile the same canonical plugin with `--tool codex` or `--tool claude`.

#### Author context with Claude Code

From the writable toolkit checkout, install the authoring suite into that checkout:

```bash
./bin/context.sh -w \
  tools/generators/generate-agent-suite \
  tools/generators/generate-skill \
  tools/generators/generate-rule \
  shared/ai-agent-toolkit \
  --tool claude --target .
```

Open Claude Code in the same repository and invoke the installed skill by name:

```text
/generate-agent-suite Create or update context for PostgreSQL query design and indexing.
```

The authoring suite creates or updates the source bundles in the repo. Use the
GUI or CLI to distribute the finished context to consuming projects.

---

## 💡 End-to-End Walkthrough: Angular Reactive Forms

This optional **maintainer-authoring** walkthrough demonstrates the lifecycle from modifying toolkit context to syncing into a consuming project. For an existing context, skip authoring and run `context.sh` directly as shown above.

### Step 1: Scaffold Context with `generate-agent-suite`
After completing the optional authoring-skill installation above, invoke the orchestrator **inside the writable toolkit repository** to create or update a skill/rule bundle. The `angular-enterprise-forms` module already exists, so this example asks the agent to **review/update** it rather than claim to scaffold a missing module:
```bash
# In your AI coding chat:
/generate-agent-suite "Review and improve the existing Angular enterprise forms skill for ControlValueAccessor, typed forms, and custom async validators; update existing toolkit files, then validate"
```
The generator will:
1. Classify the requirement into **Procedural Execution** or **Domain Knowledge**.
2. Update the existing `frameworks/angular/angular-enterprise-forms/` module (or create a new canonical bundle only if none exists and the user requested it).
3. Include explicit negative constraints (zero `any`, no untyped `FormGroup`, mandatory typed interfaces) and write files when filesystem access is available; otherwise provide proposed edits without claiming they were applied.

### Step 2: Validate the Generated Context Locally
Before synchronizing, run the strict validation gate:
```bash
uv run tools/generators/generate-agent-suite/skills/scripts/verify_suite.py --strict \
  frameworks/angular/angular-enterprise-forms
```
Only report **actual** validator output and exit status. The presence of `evals.json` cases does not mean agent evaluations were executed; the separate eval runner is used for deterministic checks.

### Step 3: Synchronize into Your Target Project
Sync the validated context into your active Angular application:
```bash
./bin/context.sh -w frameworks/angular/angular-enterprise-forms --target ~/projects/my-angular-app
```
`bin/context.sh` will:
- Copy the modular skill into `~/projects/my-angular-app/.agents/skills/angular-enterprise-forms/`.
- Copy rule boundaries into `~/projects/my-angular-app/.agents/rules/`.
- Compute and record SHA-256 hashes in `~/projects/my-angular-app/.agents/.toolkit-manifest.json`.

### Step 4: AI Agent Pair Programming
Open `~/projects/my-angular-app` in **Antigravity** (the target used above); for Claude Code or Codex, explicitly sync with their respective `--tool` option first. Ask the agent:
> *"Implement a multi-step checkout form with dynamic address validation"*

The local skills are available for the supported agent to discover and apply. Review the agent's resulting code and run application tests; installing context alone does not guarantee implementation quality.

### Step 5: Safe Removal
When finished or cleaning up:
```bash
./bin/context.sh -w frameworks/angular/angular-enterprise-forms --target ~/projects/my-angular-app --clean
```
Any custom modifications you made in `.agents/` remain protected and will not be deleted!

---

## 📚 Supporting Documentation

Explore detailed architectural and operational guides:

- 🏛️ **[Architecture Guide](docs/ARCHITECTURE.md)**: Deep dive into the 5-pillar standard, multi-IDE routing, and the SHA-256 state engine.
- ✅ **[Release Verification](docs/RELEASE_VERIFICATION.md)**: Tested consumer sync lifecycle and manual Antigravity, Codex, Claude smoke-test checklist.
- 🤝 **[Contributing Guidelines](CONTRIBUTING.md)**: Standards for authoring skills, rules, and submitting pull requests.
- 🛡️ **[Security Policy](SECURITY.md)**: Responsible disclosure, safe filesystem boundaries, and isolation practices.

---

## 🤝 How to Contribute to the Open-Source Toolkit

We welcome contributions from open-source developers! Follow these steps to contribute a new Skill or Rule:

### Adding a New Skill
1. **Deduplication Check**: Inspect `frameworks/`, `infra/`, or `shared/` to ensure a similar skill does not already exist. If it does, enhance the existing bundle.
2. **Scaffold the Bundle**:
   - Create or update `[category]/[topic]/skills/` containing `SKILL.md` and sibling `references/`, `scripts/`, `assets/`, and `evals/` directories.
   - Scaffold the 5 pillars: `SKILL.md`, `references/`, `scripts/`, `assets/`, and `evals/evals.json`.
3. **Automated Validation**:
   ```bash
   uv run tools/generators/generate-skill/skills/scripts/validate_skill.py --strict [path-to-skill]
   ```
   Require successful validation (exit code 0), resolve errors and warnings; don't treat catalog eval definitions as executed agent tests.
4. **Eval Schema Dry-Run (not a live agent benchmark)**:
   ```bash
   uv run tools/generators/eval-skill/skills/scripts/run_evals.py [path-to-skill] --dry-run
   ```

### Adding a New Rule
1. Create `[category]/[topic]/rules/[rule-name].md`.
2. Target 6,000–8,000 characters for maintainability (toolkit recommendation); Antigravity enforces a 24,000 UTF-8-byte per-rule limit after expanding inline includes.
3. Specify an efficient trigger: `model_decision` (for on-demand guidance) or `glob` with a quoted comma-separated string such as `globs: "**/*.ts, **/*.tsx"`. Reserve `always_on` for universal invariants.
4. Validate with:
   ```bash
   uv run tools/generators/generate-rule/skills/scripts/validate_rule.py --strict [path-to-rule.md]
   ```

### Submission
Submit a Pull Request adhering to Conventional Commits:
```bash
git checkout -b feat/add-kubernetes-operator-skill
git commit -m "feat(infra): add kubernetes operator 5-pillar skill"
```

---

## 📄 License

Original toolkit code and documentation are licensed under the [MIT License](LICENSE), except where otherwise indicated. Third-party reference snapshots under [`docs/reference-specs/`](docs/reference-specs/README.md) retain their upstream licenses (including **CC BY 4.0** for Agent Skills documentation) and are **not** relicensed under MIT. The linked reference index also records provenance checks still needed before public release.

Built with ❤️ for the global AI Agent and Open Source developer community.

---

### 👨‍💻 Maintainer & Engineering Lab
Architected by **[Muralitharan K](https://linkedin.com/in/muralitharan805)** | Software Lab: **[SeyaliCraft](https://seyalicraft.com)**
