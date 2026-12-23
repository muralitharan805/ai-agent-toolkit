---
name: obsidian-learning-notes
description: "Distills messy AI explanations, Q&A learnings, and debugging discoveries into clean bilingual Obsidian notes and routes them to the right vault location. Triggered by '/obsidian-learning-notes', 'save this learning to obsidian', 'distill to obsidian', or requests to store AI answers cleanly in Obsidian."
compatibility: "Designed for Obsidian v1.7+ vaults (PARA + MOC or standard Markdown) across Linux, macOS, and Windows workspaces."
metadata:
  dependencies: "thanglish-mentor-persona"
  framework_version: "Obsidian v1.7+ & Agent Skills Standard"
  last_verified_date: "2026-12-13"
---

# Obsidian Learning Notes (`obsidian-learning-notes`)

Turn any messy AI explanation, terminal debugging session, or Q&A discovery from **any workspace** into a clean, non-redundant Obsidian note stored in the exact right place in the user's vault—without copy-paste bloat, duplicate files, or secret leaks.

---

## 1. Execution Checklist

Progress:
- [ ] Step 1: Discover vault root, MOCs, and existing matching notes (`scripts/resolve_and_search_vault.py`)
- [ ] Step 2: Distill and sanitize the messy explanation (strip AI filler, UI noise, tracking URLs, and secrets)
- [ ] Step 3: Route via the Smart 3-Way Router (Update Existing -> New Resource Note -> Daily TIL / Review)
- [ ] Step 4: Write clean Markdown with valid YAML frontmatter (`assets/`) and bilingual clarity, updating parent MOCs
- [ ] Step 5: Verify link integrity, depth limits (Rule of 3), zero secrets, and report exact written paths

---

## 2. Step Procedures

### Step 1: Discover Vault & Search Before Create
Never guess where notes live or create a duplicate file blindly. Resolve the user's Obsidian vault and search existing notes and MOCs first:

```bash
python3 scripts/resolve_and_search_vault.py --query "<topic keywords>" --domain "<optional-domain>"
```

If multiple vaults exist or none can be auto-detected, ask once for the target vault path (or check `$OBSIDIAN_VAULT_PATH`), then proceed. Inspect the top matching notes and MOCs returned in `stdout` JSON before deciding where to write.

### Step 2: Distill & Sanitize Messy AI Input
Apply [references/distillation-and-sanitization-rules.md](references/distillation-and-sanitization-rules.md):
1. **Zero Secret Gate**: Scan the input for API keys, JWTs, private keys, DB passwords, or bearer tokens. If found, redact immediately, warn the user to rotate, and never persist raw secrets.
2. **Strip AI Noise**: Remove conversational intros/outros, chat UI citation fragments, interactive widget labels, and tracking query parameters (`?utm_source=...`).
3. **Distill to Atomic Signal**: Extract only four essentials—**Trigger/Problem**, **Core Mechanism (2–4 crisp lines)**, **Working Example**, and **Gotcha/Comparison**. Generalize ephemeral local paths unless project-scoped.
4. **Bilingual Clarity**: Preserve natural English or Latin-script Thanglish intuition while keeping all technical terms in standard English. Never emit Tamil Unicode script unless explicitly requested.

### Step 3: Route via Smart 3-Way Router
Use [references/vault-discovery-and-routing.md](references/vault-discovery-and-routing.md) to pick the single best destination:

| Signal / Scope | Confidence | Action | Target |
|---|---|---|---|
| Existing topic note covers the subject or its parent domain | High | **Update Existing** — enrich with a concise subsection; preserve existing notes | Matching note in `04_Resources/` or `02_Projects/` |
| Reusable cross-project concept, no matching note yet | High | **Create Resource Note** using [assets/ai-learning-note-template.md](assets/ai-learning-note-template.md) + link in parent MOC | `04_Resources/<domain>/<Topic>.md` (Depth $\le 3$) |
| Small one-off flag, quick command, or fleeting TIL | High | **Append 4-line TIL** using [assets/daily-til-block-template.md](assets/daily-til-block-template.md) | Daily note from `.obsidian/daily-notes.json` (e.g. `01_Inbox/daily_notes/YYYY-MM-DD.md`) |
| Ambiguous fit (e.g., project-specific vs reusable) or destructive merge needed | Medium / Low | **Do Not Guess** — log proposal in `01_Inbox/_AI_Review.md` (if present) or show candidate paths and ask user | `01_Inbox/_AI_Review.md` or user confirmation |

### Step 4: Write Cleanly & Weave Links
- **Write Directly on High Confidence**: Create or update the target note directly without unnecessary back-and-forth; pause for confirmation only when destination is ambiguous or existing content would be removed/replaced.
- **YAML Frontmatter Hygiene**: Include lowercase alphanumeric keys (`type`, `created`, `updated`, `tags`, `status`). Reserve `tags` for workflow states (`[knowledge, atomic]`, `[resource]`) rather than topic-tag spam; connect concepts with `[[WikiLinks]]`.
- **Update Parent MOC**: Whenever creating a new note in `04_Resources/<domain>/`, add its link under the right section of `<domain>-moc.md` (or the domain's main MOC) so zero orphan or dead-end notes are introduced.
- **Keep Hierarchy Flat (Rule of 3)**: Never create directories at depth $\ge 4$ inside active PARA folders (`04_Resources/<domain>/<subtopic>/...`). Add files flat in `<domain>/` and group via MOC headings.

### Step 5: Verify & Report
Before finishing:
- Confirm every `[[WikiLink]]` written or updated resolves to a real note (or is intentionally marked as a link to create next).
- Re-check zero secrets and clean Markdown fencing.
- Report concisely: destination path(s), whether a note was **created**, **updated**, or **appended to Daily Note**, and any MOC updated.

---

## 3. Progressive Disclosure Pointers
- **Vault Discovery & Routing Rules**: [references/vault-discovery-and-routing.md](references/vault-discovery-and-routing.md)
- **Distillation, Sanitization & Bilingual Rules**: [references/distillation-and-sanitization-rules.md](references/distillation-and-sanitization-rules.md)
- **Compact Permanent Note Template**: [assets/ai-learning-note-template.md](assets/ai-learning-note-template.md)
- **Daily Note 4-Line TIL Block**: [assets/daily-til-block-template.md](assets/daily-til-block-template.md)
- **Vault Search & Discovery Script**: [scripts/resolve_and_search_vault.py](scripts/resolve_and_search_vault.py)
- **Evaluation Suite**: [evals/evals.json](evals/evals.json)

---

## 4. Gotchas
- **Cross-Workspace Path Blindness**: When invoked from an app repo (e.g. a backend or frontend project), `cwd` is NOT the Obsidian vault. Always run `scripts/resolve_and_search_vault.py` first instead of writing `.md` notes inside the code repo.
- **Collector's Fallacy**: Copying a 200-line AI response verbatim recreates messy dumps. Distill to < 40 lines of actionable signal unless deep reference tables are genuinely required.
- **Daily Note Mutability**: Never delete, truncate, or rewrite existing user entries inside Daily Notes; append new TIL blocks cleanly at the end or under a dedicated learning heading.
- **Relative Link Breakage**: When updating an existing note or MOC outside `cwd`, verify link paths match the vault's convention (`[[Note Name]]` or `[[04_Resources/domain/Note Name|Label]]`).
- **Rule of 3 Violation**: Creating `04_Resources/software_development/linux/cli/` (depth 4) breaks flat vault ergonomics; keep notes at depth $\le 3$ and organize via MOC sections.
