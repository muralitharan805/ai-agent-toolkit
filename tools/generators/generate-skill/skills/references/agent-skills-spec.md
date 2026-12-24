# Agent Skills Format Specification

> Grounded in the official open standard for Agent Skills (agentskills.io) and Google Antigravity docs (verified 2026-12-24).

## Directory Structure

An Agent Skill is a directory bundle containing, at minimum, a `SKILL.md` file:

```
<skill-name>/
├── SKILL.md          # Required: metadata + instructions (< 500 lines)
├── references/       # Optional: granular documentation loaded on demand
├── scripts/          # Optional: executable tools and automations
├── assets/           # Optional: templates, schemas, and static resources
└── evals/            # Optional: test cases and assertions (evals.json)
```

**Platform format vs toolkit convention:** `SKILL.md` is the required file. The supporting directories are optional, not mandatory parts of the Antigravity skill format. Antigravity's examples also use `examples/` for implementations and `resources/` for templates or other resources. This toolkit prefers the more specific `references/`, `scripts/`, `assets/`, and `evals/` organization for consistent authoring and validation. Add only folders that the skill actually needs.

---

## `SKILL.md` Frontmatter Specification

Every `SKILL.md` must begin with YAML frontmatter bounded by `---`:

```yaml
---
name: skill-name
description: A third-person imperative description detailing what the skill does and when the agent should activate it.
---
```

### Frontmatter Schema

| Field | Type | Required | Constraints & Description |
| :--- | :--- | :---: | :--- |
| `name` | string | **Toolkit: Yes**; Antigravity: No | Antigravity defaults `name` to the folder name when omitted. This toolkit requires an explicit name for deterministic validation, using 1–64 lowercase alphanumeric characters and single hyphens (`^[a-z0-9]+(-[a-z0-9]+)*$`), matching the folder name. |
| `description` | string | **Yes** | Required for skill discovery. Keep concise (counts toward the 20,000-token customization budget on every turn). This toolkit enforces 1–1024 characters, third-person phrasing stating *what* the skill achieves, *when* to activate it, and an optional negative trigger (`"Don't use for..."`). |
| `disable-slash-command` | boolean | No | Default `false`. When `true`, hides the skill from the `/` slash command menu and disables `/<skill-name>` invocation while keeping autonomous discovery active. |
| `disable-model-invocation` | boolean | No | Default `false`. When `true` (documented in Build Plugins docs), prevents automatic model invocation so the skill runs only via explicit `/<skill-name>`. |
| `compatibility`| string | No | 1–500 chars. Environment prerequisites (e.g., `Requires Node.js 20+, Docker, and pnpm`). |
| `license` | string | No | License identifier (e.g., `Apache-2.0`, `MIT`). |
| `metadata` | object | No | Key-value map of string metadata (e.g., `author`, `version`). |
| `allowed-tools`| string | No | Space-separated pre-approved tool execution list. |

### Frontmatter Rules

These are **toolkit authoring and validation requirements**, which can be stricter than Antigravity's accepted skill format. In the Antigravity documentation supplied for this review, `name` is optional and defaults to the folder name; `description` is required. The existing `validate_skill.py` intentionally requires `name`, so do not remove it from toolkit-authored skills.

- **Name Directory Match (toolkit policy)**: The `name` field in YAML frontmatter MUST be present and exactly match the skill directory name.
- **Trigger-Rich Description**: The `description` field is the primary discovery mechanism for LLMs. It must include domain keywords and explicit activation cues:
  - Good: `Extracts tables and unstructured data from PDF files, fills PDF forms, and validates signatures. Use when parsing PDF invoices or when the user mentions document extraction.`
  - Bad: `Helps with PDFs.`

---

## The 3-Tier Progressive Disclosure Model

To optimize model context economy and prevent prompt bloating, this toolkit **recommends** a 3-tier authoring model. The 500-line target and supporting-folder organization below are toolkit conventions, not minimum requirements for an Antigravity skill:

1. **Tier 1: Metadata (~100 tokens)**:
   - Only `name` and `description` are loaded into system context at conversation startup.
   - Used exclusively by the agent to evaluate whether a user's prompt warrants activating the skill.

2. **Tier 2: Core Instructions (< 500 lines / < 5,000 tokens)**:
   - The body of `SKILL.md` is loaded ONLY when the skill is activated.
   - Contains high-level procedures, decision trees, Gotchas, and pointers to Tier 3.

3. **Tier 3: Specialized Resources (Loaded on Demand)**:
   - Granular technical files under `references/`, executable scripts in `scripts/`, or schemas in `assets/`.
   - The agent reads these files ONLY when the task reaches that specific branch or sub-step.
   - Instruction pattern in `SKILL.md`: `If configuring OAuth2 providers, read references/oauth-providers.md`.

---

## Negative Triggers (Preventing Over-Triggering)

When overlapping keywords exist across skills, add a brief negative trigger at the end of `description`:

```yaml
---
name: database-migrations
description: >-
  Creates, validates, and applies PostgreSQL schema migrations using Prisma.
  Use when adding tables, altering columns, or writing migration scripts.
  Don't use for ad-hoc read queries, seed data, or ORM query debugging
  (use the database-query skill instead).
---
```

- Call out common look-alike tasks that share vocabulary.
- Name the right sibling skill directly in parentheses.
- Keep the exclusion to one concise sentence so it protects trigger accuracy without inflating the 20,000-token budget.

---

## Size Limits & Token Budgets

> Verified against official Antigravity Agent Skills docs (2026-12-24).

| Limit | Threshold | Behavior |
| :--- | :--- | :--- |
| **Per-read file ceiling** | 800 lines or 46,080 bytes (45 KiB) | Each on-demand read returns at most 800 lines or 46,080 bytes; larger files require extra reads and risk missed instructions. |
| **Preloaded body limit** | 24,000 UTF-8 bytes | Preloaded/inlined `SKILL.md` body (after YAML frontmatter) is truncated from the bottom at 24,000 bytes. Plugin validation warns above 24,000 bytes. |
| **Aggregate customization budget** | 20,000 tokens | Shared across active user skills (`name` + path + `description`), custom subagents, workflows, and MCP tools (separate from the 20,000-token rules budget). Built-in skills are excluded. Largest items are evicted first (reduced to name-only entries without descriptions). |
| **Recommended standard bounds** | `name`: 64 chars, `description`: 1,024 chars, body: < 500 lines | Agent Skills open standard bounds for cross-tool portability and single-read loading. |

---

## Surface Locations & Cross-Tool Notes

| Surface | Skill Locations |
| :--- | :--- |
| **Workspace (all surfaces)** | `<workspace-root>/.agents/skills/<skill-folder>/` (walks parent folders up to `.git` or non-colocated `.jj` root) |
| **Antigravity App (global)** | `~/.gemini/config/skills/<skill-folder>/` (wins over `~/.agents/skills/`) and `~/.agents/skills/<skill-folder>/` |
| **Antigravity CLI (global)** | Same as App, plus `~/.gemini/antigravity-cli/skills/` and `~/.gemini/skills/` (CLI-only, highest priority, immune to manifest `exclude`) |
| **Antigravity IDE (global)** | `~/.gemini/config/skills/<skill-folder>/` (legacy `~/.gemini/antigravity/skills/` still supported) |
| **Remote Agents** | Repository `.agents/skills/` and uploaded personal skills only (local-only machine skills do not load remotely) |

Versioned skill packages (`skills/<package>/<version>/SKILL.md`, SemVer directory name) resolve the `stable` channel if defined, or the highest SemVer version otherwise.

---

## File Reference Conventions
- Always use relative markdown links from the skill root: `[OAuth Guide](references/oauth-providers.md)`.
- Never use machine-specific absolute paths in skill instructions.
- Keep `references/` files one level deep and link them directly from `SKILL.md` with a note on when to read each file.
