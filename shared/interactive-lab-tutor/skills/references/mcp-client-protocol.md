# MCP-First Client Protocol (`lab-tutor-mcp`)

Authoritative contract for operating `interactive-lab-tutor` as a **thin client** over **`lab-tutor-mcp`** (`Streamable HTTP` on `/mcp`, PostgreSQL + `pgvector`) while preserving `scripts/lab_tracker.py` (SQLite) strictly for offline workspaces.

---

## 1. Backend Selection Rule (Single Source of Truth)

| Session State | Active Backend | Hard Rule |
| :--- | :--- | :--- |
| **`lab_boot` / `lab_recall` MCP tools available** | **MCP Mode (`lab-tutor-mcp`)** | Use MCP tools for **all** reads, checkpoints, completions, facts, and curriculum proposals. Do **NOT** dual-write to local `lab.db` / `PROGRESS_LOG.jsonl`. |
| **MCP tools unavailable / offline lab** | **SQLite Fallback (`scripts/lab_tracker.py`)** | Use `lab_tracker.py` exactly as documented in [pedagogy-and-state-protocol.md](pedagogy-and-state-protocol.md). |

*(To mirror VPS data locally for Obsidian/Git backup, use the companion REST endpoint `GET /api/v1/export/:labId` on demand — never dual-write inside the agent turn.)*

---

## 2. Exact `lab-tutor-mcp` Tool Surface (10 Tools + 1 Prompt)

| Tool / Prompt | Purpose | Key Parameters |
| :--- | :--- | :--- |
| `lab_list` | List all registered labs and exact completion counts | `{}` |
| `lab_boot` | O(1) SQL session boot (no vector search) | `{ lab_id, module_hint? }` |
| `lab_recall` | Hybrid RRF search (`tsvector` + `pgvector`) | `{ lab_id, query, scope?: "current_lab" \| "all_labs", include_upcoming?: true, limit?: 6 }` |
| `lab_get_note` | Fetch full canonical Markdown note on demand | `{ lab_id, lesson_code }` |
| `lab_get_gotchas` | Pull recorded debugging pitfalls for spaced recall | `{ lab_id, module_code?, limit?: 10 }` |
| `lab_checkpoint` | Save ephemeral cross-device `active_substep` cursor | `{ lab_id, substep }` |
| `lab_set_fact` | Store durable `artifact_*`, `caveat_*`, OS/VM facts | `{ lab_id, key, value, ephemeral?: false }` |
| `lab_complete_lesson` | Atomic redaction + completion + note upsert/append + async embedding queue | `{ lab_id, lesson_codes[], concepts, evidence?, gotchas?, note_md?, append_redrill?, mode, source_client }` |
| `lab_propose_curriculum_update` | Step 1 of 2-step gate: read-only preview for new lab or new topics | `{ lab_id, is_new_lab?, lab_title?, rationale, modules?: [...], add_lessons?: [...], source_client? }` |
| `lab_apply_curriculum_update` | Step 2 of 2-step gate: commit approved proposal | `{ proposal_id, confirmed: true }` |
| Prompt `lab_tutor_start` | Injects centralized tutoring + attribution contract | `{ lab_id }` |

> Pass the accurate `source_client` (`"antigravity"`, `"chatgpt"`, or `"gemini"`) on writes so multi-client history stays auditable.

---

## 3. Retrieve-Before-Answer Doubt & Recall Workflow

Whenever the user asks a doubt, requests a hands-on example, or asks to recall something they studied:

1. **Rewrite Query First:** Translate Thanglish or conversational phrasing into concise **English technical keywords** (e.g., `"nodejs project la sops age secrets encrypt"` → `"sops age secrets encrypt decrypt nodejs"`).
2. **Call `lab_recall` Before Answering:** Default to `scope: "all_labs"` for cross-topic hands-on doubts (or `"current_lab"` when scoped strictly to the active lab). Never pretend to remember stored notes from model weights alone.
3. **Inspect `coverage_status` & `search_mode`:**
   - **`covered`**: Answer grounded in `studied_matches` (+ `cross_lab_matches` if any). Note `search_mode: "fts_only"` transparently if vector embeddings temporarily fell back to `tsvector`.
   - **`partial`**: Ground known pieces in stored notes, explicitly highlight `missing_subtopics_hint`, and cover the gap inside `[AI Extension / General Knowledge]`.
   - **`upcoming`**: Return **only** lesson title and `module_objective` — **NEVER** reveal Break-It answers, solution commands, or spoil future lab steps.
   - **`not_in_curriculum`**: State clearly that nothing matching was found in stored notes, answer inside `[AI Extension / General Knowledge]`, and offer to add the topic via the 2-step curriculum gate.
4. **Enforce the Strict Attribution Seam:** Always separate your answer into two labeled sections:
   - **`[From Your Stored Lab Notes]`** — Cite exact `lab_id`, `lesson_code`, `heading`, and relevant `env_facts` / gotchas returned by `lab_recall` (use `lab_get_note` only if full note detail is required).
   - **`[AI Extension / General Knowledge]`** — Add new examples, deeper theory, or missing sub-topics clearly marked as general model knowledge.

---

## 4. Two-Step Curriculum Mutation Gate (Zero Silent Edits)

For **both** creating a brand-new lab (e.g., `"1. java basic, 2. java oops"`) and adding missing topics discovered during a doubt:

1. Call **`lab_propose_curriculum_update`** (read-only preview) and show `diff_preview` + `proposal_id` to the user.
2. **Wait for explicit user approval** (`"yes"`, `"approve"`, `"add it"`).
3. Only after approval, call **`lab_apply_curriculum_update({ proposal_id, confirmed: true })`**.

---

## 5. Server-Side Secret Redaction & Re-Drill Semantics

- `lab-tutor-mcp` executes `SecretRedactorService` before DB persistence **and** before calling the embedding provider (`redacted_secrets` returned in tool output). Still warn the user to rotate any real key pasted into chat.
- Re-drills pass `append_redrill: true` (default) to `lab_complete_lesson` so prior canonical Markdown notes are preserved and appended with a dated `## Re-Drill Session (YYYY-MM-DD)` section rather than overwritten.
- Never call or expect remote shell/bash/filesystem execution tools from `lab-tutor-mcp`.
