# Vault Discovery & Smart 3-Way Routing Guide

## 1. Cross-Workspace Vault Resolution Order

When invoked outside the Obsidian vault, `scripts/resolve_and_search_vault.py` resolves the vault path deterministically in this priority order:

1. Explicit `--vault <path>` CLI argument or user-specified path.
2. `OBSIDIAN_VAULT_PATH` environment variable.
3. Current working directory or any parent directory containing `.obsidian/`.
4. Obsidian's native global registry file:
   - **Linux**: `~/.config/obsidian/obsidian.json`
   - **macOS**: `~/Library/Application Support/obsidian/obsidian.json`
   - **Windows**: `%APPDATA%\obsidian\obsidian.json`
   Reads `vaults.<id>.path`, preferring `"open": true` or the most recent `"ts"` timestamp.
5. Shallow fallback scan under `~/Documents`, `~/Obsidian`, and `~/notes` (max depth 3) for directories containing `.obsidian/`.

If multiple active vaults exist and intent is unclear, ask the user once which vault to target.

---

## 2. PARA & MOC Structure Detection

Inspect the discovered vault's top-level layout:
- **PARA + MOC Vault** (`01_Inbox/`, `02_Projects/`, `03_Areas/`, `04_Resources/`, `05_Archive/`):
  - Reusable technical knowledge $\rightarrow$ `04_Resources/<domain>/`
  - Project-specific implementation details or decisions $\rightarrow$ `02_Projects/<project>/` (link back to `04_Resources/` for general concepts)
  - Daily quick TILs $\rightarrow$ configured daily notes directory (from `.obsidian/daily-notes.json`, e.g., `01_Inbox/daily_notes/YYYY-MM-DD.md`)
  - Ambiguous multi-project/resource candidates $\rightarrow$ `01_Inbox/_AI_Review.md` (if present) or direct question
- **Non-PARA / Flat Vault**:
  - Respect existing domain folders, MOCs, and `.obsidian/daily-notes.json` settings rather than inventing new top-level PARA directories without user request.

---

## 3. Smart 3-Way Decision Matrix

### Route A — Update Existing Note (Preferred)
Choose Route A when:
- An active note in `04_Resources/` or `02_Projects/` already covers the topic, tool, or command family (e.g., adding a new `ss` flag to an existing network-debugging note, or a new `namei` tip to an existing filesystem-hierarchy note).
- **Execution**:
  - Read the relevant section of the target note first.
  - Insert a crisp subsection or row without duplicating existing explanations.
  - Update the `updated:` YAML frontmatter field to today's ISO date (`YYYY-MM-DD`).

### Route B — Create New Resource / Project Note
Choose Route B when:
- No existing note covers the concept well, AND the learning is genuinely reusable across future tasks.
- **Directory Placement (Rule of 3)**:
  - Keep active notes at depth $\le 3$ (`04_Resources/<domain>/<Note Title>.md`).
  - Never create depth $\ge 4$ subdirectories (`04_Resources/software_development/databases/sql/queries/`).
  - If `<domain>/` does not exist yet under `04_Resources/`, check `04_Resources/resources-moc.md` or `04_Resources/software_development/software-development-moc.md` to confirm whether it belongs inside an existing domain folder first.
- **MOC Registration**:
  - Add a bullet linking the new note inside `<domain>-moc.md` (if present) or the parent domain MOC.
  - If a note lacks a parent MOC and the topic has fewer than 5 notes, link to the broad parent MOC (`resources-moc.md` or `software-development-moc.md`).

### Route C — Daily Note 4-Line TIL Block
Choose Route C when:
- The learning is a small one-off flag, quick troubleshooting symptom, or fleeting insight that does not justify a standalone file or an immediate edit to a permanent note.
- **Execution**:
  - Resolve today's file using `.obsidian/daily-notes.json` (`folder` + `format`, defaulting to `01_Inbox/daily_notes/YYYY-MM-DD.md` if `.obsidian/daily-notes.json` is absent).
  - If today's daily note does not exist yet and a daily template exists (`04_Resources/templates/Daily Note Template.md` or configured `template`), scaffold it first; otherwise create with minimal valid frontmatter (`type: daily`, `created: YYYY-MM-DD`, `tags: [daily]`, `status: draft`).
  - Append the 4-line TIL block from `assets/daily-til-block-template.md` without modifying existing entries.

### Fallback — Ambiguous / Destructive Gate
- Pause and ask (or log to `01_Inbox/_AI_Review.md`) ONLY when:
  1. Two distinct destinations are equally valid (e.g. project-specific hack vs reusable library pattern) and user preference changes placement.
  2. Cleaning/merging requires deleting or overwriting existing user-authored notes.
