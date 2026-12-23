# Pedagogy, SQLite State Protocol & `pgvector` Graduation Guide

## 1. Relational Schema Design (Normalized SQLite)

`scripts/lab_tracker.py` maintains a 5-table relational database (`lab.db`) using Python's built-in `sqlite3` module (`PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, `PRAGMA user_version` migrations):

1. `labs`: Tracks `lab_id`, `title`, `curriculum_path`, `curriculum_sha256`, optional `obsidian_moc_path`, and timestamps.
2. `modules`: Tracks `code`, `title`, `objective`, `sort_order`, and rolled-up module `summary`.
3. `lessons`: Tracks `code` (e.g., `01.01`), `title`, `line_number`, `sort_order`, and `status` (`pending` | `in_progress` | `completed`).
4. `progress_entries`: Append-only table linked by `lesson_id` FK storing `covered_concepts`, `verification_evidence`, `gotchas`, and `completed_mode` (`interactive` | `batch` | `theory_only`). Supports re-drills without overwriting past attempts.
5. `env_facts`: Key-value store scoped by `(lab_id, key)` recording sanitized non-secret lab metadata (OS, VM tool, installed CLI versions).

### O(1) Boot Query Pattern
Instead of loading a `1,000+`-line `CURRICULUM.md`, `status` executes an indexed `JOIN`:
```sql
SELECT l.code, l.title, l.status, m.code AS module_code, m.title AS module_title, m.objective
FROM lessons l
JOIN modules m ON l.module_id = m.id
WHERE l.lab_id = ? AND l.status != 'completed'
ORDER BY l.sort_order ASC
LIMIT 1;
```

---

## 2. Dynamic Markdown Parsing & `sha256` Drift Upsert

The parser supports arbitrary user-authored Markdown curricula:
- **Modules**: `##` or `###` headings (`### 01. Title` or `## Phase 1: Title`). Optional `> **Core Objective...**` blockquotes immediately below become the module's `objective`.
- **Lessons**: `- [ ]` or `- [x]` checkboxes supporting:
  - Numbered items (`- [ ] 01.01 Ubuntu preflight`)
  - Obsidian wikilink aliases (`- [ ] [[SEL - 01.01 Ubuntu preflight|01.01 Ubuntu preflight]]`)
  - Plain text items (`- [ ] Learn Linux namespaces` -> deterministic code generated per module order)
- **Non-Destructive Upsert**: Whenever `CURRICULUM.md`'s `sha256` differs from `labs.curriculum_sha256`, `lab_tracker.py` parses the updated file and upserts modules/lessons inside a transaction without deleting existing `progress_entries`.

---

## 3. Git Replayability (`PROGRESS_LOG.jsonl` + `rebuild`)

To avoid committing binary SQLite files (`lab.db`) to Git:
1. Keep `lab.db`, `lab.db-wal`, and `lab.db-shm` in `.gitignore`.
2. Track `CURRICULUM.md` and `PROGRESS_LOG.jsonl` (clean append-only JSON Lines).
3. On a new machine, running `lab_tracker.py rebuild` replays `CURRICULUM.md` + `PROGRESS_LOG.jsonl` into a fresh `lab.db` deterministically.

---

## 4. Pre-Write Secret Sanitizer

Before persisting `covered_concepts`, `verification_evidence`, `gotchas`, or `env_facts`, `lab_tracker.py` scans strings for common credential patterns (`AGE-SECRET-KEY-`, PEM private key headers, AWS `AKIA...`, GitHub `ghp_`/`github_pat_`, JWTs `eyJ...`, `Bearer` tokens, and URI user:password strings) and replaces matches with `<REDACTED_SECRET>`, emitting a warning flag in JSON output.

---

## 5. Graduating to Remote PostgreSQL + `pgvector`

When moving to a centralized VPS knowledge base later:
1. **Never replace SQL state queries with vector search.** Keep exact progress (`labs`, `modules`, `lessons`) in PostgreSQL relational tables.
2. **Use `pgvector` strictly for semantic recall across labs** (`progress_entries` embeddings) with mandatory metadata filtering (`WHERE lab_id = $1 AND is_active = TRUE`) so old failed attempts or unrelated labs never pollute active troubleshooting.
3. Ingest `PROGRESS_LOG.jsonl` directly as the clean source stream for generating embeddings.

---

## 6. Micro-Step Turn Contract & Fresher Linux Command Standard

To prevent cognitive overload for junior developers learning Linux environments:
1. **Single-Micro-Step Turn Contract**: Each tutor response teaches exactly **one** unit (one sub-topic, one pedagogical layer, or one standalone command) and waits for a learner response before moving forward.
2. **Sub-Step Recovery Without Schema Churn**: Mid-lesson position can be persisted via `env_facts` using `lab_tracker.py set-fact --key "active_substep" --value "<lesson_code>:<step>"` (and cleared on `complete`), preserving backward compatibility across existing `lab.db` files and `PROGRESS_LOG.jsonl` replay logs.
3. **Command Formatting Contract**:
   - One standalone command per message (zero grouped commands).
   - No chained operators (`&&`, `||`, `;`, `|`, `$()`) or `.sh` setup scripts unless the active curriculum topic explicitly teaches pipes or Bash scripting.
   - Explicit long flags (`--all`, `--human-readable`, `--listening`, `--numeric`) over stacked short flags (`-la`, `-tulpn`), falling back to a single explained short flag only when a POSIX tool has no long equivalent.

---

## 7. Safety Guardrails, Output Coaching & Active Recall

1. **Blast-Radius Tagging (`[Read-Only]` vs `[State-Changing]`)**:
   - Every command taught must clearly declare whether it only inspects state (`[Read-Only]`) or modifies files, permissions, services, or firewall rules (`[State-Changing]`).
   - Any `[State-Changing]` or `sudo` step requires verifying target context (`env_facts`), explaining why elevated privilege is needed, and giving a pre-change backup, syntax validation (e.g., `sshd -t`), or rollback instruction (keeping an active SSH session open before restarts).
2. **Output-First Error Coaching (`Decode -> Nudge -> Next Step`)**:
   - When terminal output returns an error (`Permission denied`, `No such file`, `Connection refused`, non-zero exit code), locate 1–2 concrete clues in the user's pasted output, interpret what those clues indicate, and ask a brief diagnostic nudge before introducing the next single command.
3. **1-Line Feynman Active Recall & Analogy De-escalation**:
   - At Layer 5, prompt the learner for a 1-line "in your own words" explanation before offering the closure summary and waiting for `"i covered the lesson"`.
   - When the learner reports confusion (`"puriyala"`, `"why?"`) or repeats an error, drop one abstraction level using an everyday analogy plus one micro-example rather than repeating technical jargon.

---

## 8. Per-Lesson Markdown Notes, `LAB_CONFIG.json` & `obsidian-learning-notes` Interoperability

### 1. Backward-Compatible `LAB_CONFIG.json` Keys & Forward Schema v2
Two optional workspace-local fields configure per-lesson Markdown notes without hardcoding any vault or lab path:
- `notes_dir` (`string | null`): Target directory for separate per-lesson `.md` notes. Relative paths stay portable in `LAB_CONFIG.json` and resolve relative to the lab workspace root; absolute paths (e.g., an Obsidian vault subfolder) are supported directly.
- `notes_enabled` (`boolean`, default `true`): Distinguishes unconfigured (`notes_enabled: true, notes_dir: null` -> `needs_prompt: true`) from explicitly opted-out (`notes_enabled: false` -> `needs_prompt: false`, no nagging).

SQLite schema uses a non-destructive forward migration (`PRAGMA user_version` `1 -> 2`) adding nullable `lessons.note_stem TEXT` and forcing one `sync_curriculum` pass so existing `lab.db` files automatically backfill wikilink target stems without losing completed lessons or `progress_entries`.

Use `lab_tracker.py set-config --notes-dir "<path>"` (plus `--create-dir` to confirm creating missing absolute paths), `--obsidian-moc "<path>"`, or `--disable-notes` to update `LAB_CONFIG.json` atomically. When `obsidian_moc_path` is unset and `notes_dir` contains a single top-level Markdown note with YAML `type: MOC`, `notes_config.detected_moc_candidate` surfaces it dynamically so the agent can ask once before wiring checkbox syncing.

### 2. Dynamic Wikilink-Aware Note Naming & Re-Drill Preservation
- `parse_curriculum()` extracts sanitized single-segment `note_stem` values from Obsidian wikilinks (`[[PREFIX - 09.03 Title|09.03 Title]]` -> `PREFIX - 09.03 Title`).
- `resolve_lesson_note_path()` checks: (1) exact `<note_stem>.md` if present, (2) any existing `.md` in `notes_dir` matching the lesson code token with alphanumeric boundaries (avoiding `01.01` matching `01.010` or creating duplicate prefixes), (3) new `<note_stem>.md` when a wikilink target exists, or (4) fallback `<lesson_code>-<slug>.md` for plain items.
- On re-drills (`note_exists: true`), append a dated `## Re-Drill Session (YYYY-MM-DD)` section and bump `updated:` frontmatter rather than overwriting existing user edits.

### 3. Complete Teaching Capture vs `obsidian-learning-notes` Atomic Cap
- `obsidian-learning-notes` targets `< 40 line` atomic TILs and PARA auto-routing (`04_Resources/<domain>/`).
- Per-lesson lab notes intentionally capture **100% of taught content and mid-lesson Q&A** (Layers 1–5, every standalone command + flag breakdown, Break-It proof, errors decoded, gotchas, and Layer 5 Feynman Q&A) using `assets/LESSON_NOTE.template.md`, while still honoring `obsidian-learning-notes` hygiene: lowercase YAML frontmatter, workflow `tags`, zero conversational filler, Latin-script Thanglish/English clarity (no Tamil Unicode), `[[WikiLinks]]`, and mandatory secret redaction.
- Because `bin/context.sh` does not automatically sync `metadata.dependencies`, `interactive-lab-tutor` stays fully self-contained and uses `resolve_and_search_vault.py` only as an optional enhancement when `obsidian-learning-notes` is installed.

### 4. Deterministic Redaction, Module Rollups, Ephemeral State & Gotchas Query
- Passing `--note-path "<path>"` to `lab_tracker.py complete` runs `sanitize_text()` over the full `.md` note atomically (rewriting only when credentials match), records `note_path` inside `PROGRESS_LOG.jsonl` (backward-compatible extra key ignored safely by `cmd_rebuild`), and returns `note_redacted_secrets` in JSON output.
- Completing a module automatically rolls up **all** lessons in that module into `modules.summary` (capped concisely for $O(1)$ boot) rather than storing only the final lesson's concepts; `lab_tracker.py rebuild` refreshes rollups deterministically from `PROGRESS_LOG.jsonl`.
- `active_substep` (and any `set-fact --ephemeral` key) updates SQLite `env_facts` only without appending noisy transient events to Git-tracked `PROGRESS_LOG.jsonl`.
- Use `lab_tracker.py set-fact` with `artifact_*` and `caveat_*` keys to track durable lab folders/services and non-persistent reboot caveats across sessions, and `lab_tracker.py gotchas [--module <code>] [--limit <n>]` to pull real recorded pitfalls for spaced recall.
