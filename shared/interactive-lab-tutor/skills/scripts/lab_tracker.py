#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

"""
lab_tracker.py: Zero-dependency SQLite state engine for interactive lab curricula.
Automatically initializes and synchronizes lab.db from any Markdown checklist
curriculum, answers O(1) JOIN queries, sanitizes secrets before persistence,
and projects progress back to CURRICULUM.md, PROGRESS_LOG.jsonl, and optional
Obsidian MOC files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 2
EPHEMERAL_FACT_KEYS = frozenset({"active_substep"})
FRONTMATTER_RE = re.compile(r"\A---\s*\r?\n(.*?)\r?\n---", re.DOTALL)
MOC_TYPE_RE = re.compile(r"^\s*type\s*:\s*['\"]?moc['\"]?\s*$", re.IGNORECASE | re.MULTILINE)
INVALID_FILENAME_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
MAX_MODULE_SUMMARY_CHARS = 450

TASK_RE = re.compile(r"^(\s*[-*]\s+)\[([ xX])\]\s+(.+?)\s*$")
HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
MODULE_CODE_RE = re.compile(r"^(?:Phase|Module)?\s*(\d+(?:\.\d+)?)\s*[-.:)]?\s+(.+)$", re.IGNORECASE)
LESSON_CODE_RE = re.compile(r"^([A-Za-z]?\d+(?:\.\d+)+)\s*[-.:)]?\s+(.+)$")
WIKILINK_RE = re.compile(r"^\[\[([^\]|]+)(?:\|([^\]]+))?\]\]$")
OBJECTIVE_PREFIX_RE = re.compile(r"^(?:\*\*Core Objective(?:\s*\(Why\))?:\*\*|Core Objective(?:\s*\(Why\))?:|Objective:)\s*", re.IGNORECASE)

SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"AGE-SECRET-KEY-[A-Z0-9]{20,}"), "<REDACTED_SECRET>"),
    (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"), "<REDACTED_SECRET>"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "<REDACTED_SECRET>"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"), "<REDACTED_SECRET>"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "<REDACTED_SECRET>"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "<REDACTED_SECRET>"),
    (re.compile(r"(?i)(\bBearer\s+)[A-Za-z0-9._-]{16,}"), r"\1<REDACTED_SECRET>"),
    (re.compile(r"(?i)((?:postgres(?:ql)?|mysql|redis|mongodb(?:\+srv)?):\/\/[^:\s]+:)([^@\s]+)(@)"), r"\1<REDACTED_SECRET>\3"),
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS labs (
    lab_id            TEXT PRIMARY KEY,
    title             TEXT NOT NULL,
    curriculum_path   TEXT NOT NULL,
    curriculum_sha256 TEXT NOT NULL,
    obsidian_moc_path TEXT,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS modules (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    lab_id     TEXT NOT NULL REFERENCES labs(lab_id) ON DELETE CASCADE,
    code       TEXT NOT NULL,
    title      TEXT NOT NULL,
    objective  TEXT,
    sort_order INTEGER NOT NULL,
    summary    TEXT,
    UNIQUE (lab_id, code)
);

CREATE TABLE IF NOT EXISTS lessons (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    lab_id      TEXT NOT NULL REFERENCES labs(lab_id) ON DELETE CASCADE,
    module_id   INTEGER NOT NULL REFERENCES modules(id) ON DELETE CASCADE,
    code        TEXT NOT NULL,
    title       TEXT NOT NULL,
    note_stem   TEXT,
    line_number INTEGER NOT NULL,
    sort_order  INTEGER NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'in_progress', 'completed')),
    updated_at  TEXT NOT NULL,
    UNIQUE (lab_id, code)
);

CREATE TABLE IF NOT EXISTS progress_entries (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    lesson_id             INTEGER NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
    covered_concepts      TEXT NOT NULL,
    verification_evidence TEXT,
    gotchas               TEXT,
    completed_mode        TEXT NOT NULL DEFAULT 'interactive'
                          CHECK (completed_mode IN ('interactive', 'batch', 'theory_only')),
    created_at            TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS env_facts (
    lab_id     TEXT NOT NULL REFERENCES labs(lab_id) ON DELETE CASCADE,
    key        TEXT NOT NULL,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (lab_id, key)
);

CREATE INDEX IF NOT EXISTS idx_lessons_next
    ON lessons(lab_id, status, sort_order);

CREATE INDEX IF NOT EXISTS idx_progress_lesson
    ON progress_entries(lesson_id, id);
"""


@dataclass(frozen=True)
class LabPaths:
    """Resolved paths and identifier for a lab workspace."""

    root: Path
    lab_id: str
    curriculum_path: Path
    db_path: Path
    log_path: Path
    obsidian_moc_path: Path | None
    config_path: Path
    config_exists: bool
    notes_dir: Path | None
    notes_enabled: bool


@dataclass
class ParsedLesson:
    """Single checklist lesson parsed from Markdown."""

    code: str
    title: str
    line_number: int
    sort_order: int
    completed: bool
    note_stem: str | None = None


@dataclass
class ParsedModule:
    """Curriculum module containing one or more lessons."""

    code: str
    title: str
    objective: str | None
    sort_order: int
    lessons: list[ParsedLesson]


def utc_now() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sanitize_text(value: str | None) -> tuple[str, int]:
    """Redact credential patterns from text before persistence."""
    if not value:
        return "", 0
    redactions = 0
    cleaned = value
    for pattern, replacement in SECRET_PATTERNS:
        cleaned, count = pattern.subn(replacement, cleaned)
        redactions += count
    return cleaned, redactions


def atomic_write_text(target: Path, content: str) -> None:
    """Write text atomically using a sibling temporary file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def resolve_paths(args: argparse.Namespace) -> LabPaths:
    """Resolve workspace configuration and file paths without hardcoded destinations."""
    root = Path(getattr(args, "root", None) or os.getcwd()).expanduser().resolve()
    config_path = root / "LAB_CONFIG.json"
    config: dict[str, Any] = {}
    if config_path.is_file():
        config = json.loads(config_path.read_text(encoding="utf-8"))

    lab_id = str(getattr(args, "lab_id", None) or config.get("lab_id") or root.name or "default-lab")
    curr_raw = getattr(args, "curriculum", None) or config.get("curriculum_path") or "CURRICULUM.md"
    db_raw = getattr(args, "db", None) or config.get("db_path") or "lab.db"
    log_raw = config.get("progress_log_path") or "PROGRESS_LOG.jsonl"
    moc_raw = config.get("obsidian_moc_path")
    notes_raw = config.get("notes_dir")
    notes_enabled_raw = config.get("notes_enabled", True)
    notes_enabled = bool(notes_enabled_raw) if isinstance(notes_enabled_raw, bool) else True

    curriculum_path = _resolve_configured_path(root, str(curr_raw))
    db_path = _resolve_configured_path(root, str(db_raw))
    log_path = _resolve_configured_path(root, str(log_raw))

    moc_path: Path | None = None
    if isinstance(moc_raw, str) and moc_raw.strip():
        moc_path = _resolve_configured_path(root, moc_raw.strip())

    notes_dir: Path | None = None
    if isinstance(notes_raw, str) and notes_raw.strip():
        notes_dir = _resolve_configured_path(root, notes_raw.strip())

    return LabPaths(
        root=root,
        lab_id=lab_id,
        curriculum_path=curriculum_path,
        db_path=db_path,
        log_path=log_path,
        obsidian_moc_path=moc_path,
        config_path=config_path,
        config_exists=config_path.is_file(),
        notes_dir=notes_dir,
        notes_enabled=notes_enabled,
    )


def _resolve_configured_path(root: Path, raw_value: str) -> Path:
    """Resolve a workspace-relative or absolute path without hardcoding locations."""
    candidate = Path(raw_value).expanduser()
    return candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()


def slugify_title(title: str, max_length: int = 60) -> str:
    """Convert a lesson title into a deterministic filesystem-safe slug."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    if not cleaned:
        return "lesson"
    return cleaned[:max_length].rstrip("-") or "lesson"


def sanitize_note_stem(raw_target: str) -> str | None:
    """Convert an Obsidian wikilink target into a safe single-segment note stem."""
    leaf = raw_target.strip().replace("\\", "/").split("/")[-1].strip()
    if leaf.lower().endswith(".md"):
        leaf = leaf[:-3]
    cleaned = INVALID_FILENAME_CHARS_RE.sub("-", leaf).strip(" .")
    if not cleaned or cleaned in (".", ".."):
        return None
    return cleaned


def resolve_lesson_note_path(notes_dir: Path, lesson: dict[str, object]) -> tuple[Path, bool]:
    """Resolve existing lesson note (by stem or code boundary) or compute canonical target path."""
    code = str(lesson.get("code", "")).strip()
    title = str(lesson.get("title", "")).strip()
    raw_stem = lesson.get("note_stem")
    note_stem = sanitize_note_stem(str(raw_stem)) if raw_stem else None
    safe_code = re.sub(r"[^A-Za-z0-9._-]+", "-", code).strip("-") or "lesson"

    if note_stem:
        exact_candidate = notes_dir / f"{note_stem}.md"
        if exact_candidate.is_file():
            return exact_candidate, True

    if notes_dir.is_dir():
        code_re = re.compile(rf"(?<![A-Za-z0-9]){re.escape(code)}(?![A-Za-z0-9])") if code else None
        for entry in sorted(notes_dir.iterdir()):
            if not entry.is_file() or entry.suffix.lower() != ".md":
                continue
            if code_re and code_re.search(entry.stem):
                return entry, True

    if note_stem:
        return notes_dir / f"{note_stem}.md", False
    return notes_dir / f"{safe_code}-{slugify_title(title)}.md", False


def detect_moc_candidate(notes_dir: Path | None) -> Path | None:
    """Detect a single top-level MOC note inside notes_dir via YAML frontmatter type: MOC."""
    if not notes_dir or not notes_dir.is_dir():
        return None
    candidates: list[Path] = []
    for entry in sorted(notes_dir.iterdir()):
        if not entry.is_file() or entry.suffix.lower() != ".md":
            continue
        try:
            with entry.open("r", encoding="utf-8", errors="ignore") as handle:
                head = handle.read(1024)
        except OSError:
            continue
        fm_match = FRONTMATTER_RE.match(head)
        if fm_match and MOC_TYPE_RE.search(fm_match.group(1)):
            candidates.append(entry)
    return candidates[0] if len(candidates) == 1 else None


def build_notes_config_payload(paths: LabPaths) -> dict[str, object]:
    """Build JSON payload describing lesson note and MOC configuration status."""
    configured = (paths.notes_dir is not None) or (not paths.notes_enabled)
    moc_configured = paths.obsidian_moc_path is not None
    detected_moc = None if moc_configured else detect_moc_candidate(paths.notes_dir)
    return {
        "enabled": paths.notes_enabled,
        "configured": configured,
        "needs_prompt": paths.notes_enabled and paths.notes_dir is None,
        "notes_dir": str(paths.notes_dir) if paths.notes_dir else None,
        "dir_exists": bool(paths.notes_dir and paths.notes_dir.is_dir()),
        "moc_configured": moc_configured,
        "obsidian_moc_path": str(paths.obsidian_moc_path) if paths.obsidian_moc_path else None,
        "detected_moc_candidate": str(detected_moc) if detected_moc else None,
        "config_path": str(paths.config_path),
        "config_exists": paths.config_exists,
    }


def attach_notes_metadata(state: dict[str, object], paths: LabPaths) -> None:
    """Attach notes configuration and suggested active lesson note path to status output."""
    notes_cfg = build_notes_config_payload(paths)
    state["notes_config"] = notes_cfg
    current = state.get("current_lesson")
    if not paths.notes_enabled or not paths.notes_dir or not isinstance(current, dict):
        return
    if not str(current.get("code", "")).strip():
        return
    note_path, exists = resolve_lesson_note_path(paths.notes_dir, current)
    current["suggested_note_path"] = str(note_path)
    current["note_exists"] = exists


def sanitize_markdown_file(note_path: Path) -> int:
    """Redact any secret patterns in an existing Markdown note atomically."""
    raw_content = note_path.read_text(encoding="utf-8")
    cleaned, redactions = sanitize_text(raw_content)
    if redactions > 0:
        atomic_write_text(note_path, cleaned)
    return redactions


def format_note_reference(note_path: Path, paths: LabPaths) -> str:
    """Store workspace-relative note paths when inside root to keep logs portable."""
    try:
        return str(note_path.relative_to(paths.root))
    except ValueError:
        return str(note_path)


def open_db(db_path: Path) -> sqlite3.Connection:
    """Open SQLite database with foreign keys enabled and ensure schema version."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    ensure_schema(conn)
    return conn


def ensure_schema(conn: sqlite3.Connection) -> None:
    """Initialize tables and run non-destructive forward migrations based on user_version."""
    current_version = int(conn.execute("PRAGMA user_version;").fetchone()[0])
    if current_version < 1:
        with conn:
            conn.executescript(SCHEMA_SQL)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION};")
        return
    if current_version < 2:
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(lessons);").fetchall()}
        with conn:
            if "note_stem" not in cols:
                conn.execute("ALTER TABLE lessons ADD COLUMN note_stem TEXT;")
            # Force next sync_curriculum call to backfill note_stem from CURRICULUM.md.
            conn.execute("UPDATE labs SET curriculum_sha256 = '';")
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION};")


def extract_wikilink_parts(raw_text: str) -> tuple[str | None, str]:
    """Return (sanitized wikilink target stem, display text) from a task item."""
    match = WIKILINK_RE.match(raw_text.strip())
    if not match:
        return None, raw_text.strip()
    target_stem = sanitize_note_stem(match.group(1))
    display_text = (match.group(2) or match.group(1)).strip()
    return target_stem, display_text


def strip_wikilink(raw_text: str) -> str:
    """Extract clean display text from an Obsidian wikilink if present."""
    _, display_text = extract_wikilink_parts(raw_text)
    return display_text


def split_module_heading(raw_heading: str, fallback_index: int) -> tuple[str, str]:
    """Extract module code and title from a Markdown heading."""
    match = MODULE_CODE_RE.match(raw_heading.strip())
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return f"M{fallback_index:02d}", raw_heading.strip()


def split_lesson_text(raw_task: str, module_code: str, lesson_index: int) -> tuple[str, str]:
    """Extract lesson code and title from a checklist item."""
    clean = strip_wikilink(raw_task)
    match = LESSON_CODE_RE.match(clean)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return f"{module_code}.{lesson_index:02d}", clean


def parse_curriculum(markdown_text: str, default_title: str) -> tuple[str, list[ParsedModule]]:
    """Parse any Markdown checklist file into modules and lessons dynamically."""
    lab_title = default_title
    modules: list[ParsedModule] = []
    pending_heading: str | None = None
    pending_objective: list[str] = []
    active_module: ParsedModule | None = None
    in_fence = False
    global_order = 0

    for line_no, raw_line in enumerate(markdown_text.splitlines(), start=1):
        stripped = raw_line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        heading_match = HEADING_RE.match(stripped)
        if heading_match:
            level = len(heading_match.group(1))
            text = heading_match.group(2).strip()
            if level == 1 and lab_title == default_title:
                lab_title = text
            elif level in (2, 3):
                pending_heading = text
                pending_objective = []
                active_module = None
            continue

        if pending_heading and stripped.startswith(">") and active_module is None:
            quote = stripped.lstrip(">").strip()
            quote = OBJECTIVE_PREFIX_RE.sub("", quote).strip()
            if quote and not quote.startswith("[!"):
                pending_objective.append(quote)
            continue

        task_match = TASK_RE.match(raw_line)
        if not task_match:
            continue

        if active_module is None:
            heading_text = pending_heading or "General Lab"
            mod_code, mod_title = split_module_heading(heading_text, len(modules) + 1)
            objective_text = " ".join(pending_objective).strip() or None
            active_module = ParsedModule(
                code=mod_code,
                title=mod_title,
                objective=objective_text,
                sort_order=len(modules) + 1,
                lessons=[],
            )
            modules.append(active_module)
            pending_heading = None
            pending_objective = []

        global_order += 1
        completed = task_match.group(2).lower() == "x"
        note_stem, _ = extract_wikilink_parts(task_match.group(3))
        lesson_code, lesson_title = split_lesson_text(
            task_match.group(3), active_module.code, len(active_module.lessons) + 1
        )
        active_module.lessons.append(
            ParsedLesson(
                code=lesson_code,
                title=lesson_title,
                line_number=line_no,
                sort_order=global_order,
                completed=completed,
                note_stem=note_stem,
            )
        )

    return lab_title, modules


def sync_curriculum(conn: sqlite3.Connection, paths: LabPaths, force: bool = False) -> dict[str, Any]:
    """Synchronize CURRICULUM.md into SQLite when new or when sha256 changes."""
    if not paths.curriculum_path.is_file():
        return {"synced": False, "reason": "missing_curriculum"}

    raw_bytes = paths.curriculum_path.read_bytes()
    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    existing_lab = conn.execute(
        "SELECT curriculum_sha256 FROM labs WHERE lab_id = ?", (paths.lab_id,)
    ).fetchone()

    if existing_lab and not force and existing_lab["curriculum_sha256"] == sha256:
        return {"synced": False, "reason": "unchanged", "sha256": sha256}

    markdown_text = raw_bytes.decode("utf-8")
    lab_title, modules = parse_curriculum(markdown_text, paths.lab_id)
    now = utc_now()
    moc_str = str(paths.obsidian_moc_path) if paths.obsidian_moc_path else None

    with conn:
        conn.execute(
            """
            INSERT INTO labs (lab_id, title, curriculum_path, curriculum_sha256, obsidian_moc_path, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(lab_id) DO UPDATE SET
                title = excluded.title,
                curriculum_path = excluded.curriculum_path,
                curriculum_sha256 = excluded.curriculum_sha256,
                obsidian_moc_path = COALESCE(excluded.obsidian_moc_path, labs.obsidian_moc_path),
                updated_at = excluded.updated_at
            """,
            (paths.lab_id, lab_title, str(paths.curriculum_path), sha256, moc_str, now, now),
        )

        seen_module_codes: list[str] = []
        seen_lesson_codes: list[str] = []

        for mod in modules:
            seen_module_codes.append(mod.code)
            conn.execute(
                """
                INSERT INTO modules (lab_id, code, title, objective, sort_order)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(lab_id, code) DO UPDATE SET
                    title = excluded.title,
                    objective = excluded.objective,
                    sort_order = excluded.sort_order
                """,
                (paths.lab_id, mod.code, mod.title, mod.objective, mod.sort_order),
            )
            mod_id = int(
                conn.execute(
                    "SELECT id FROM modules WHERE lab_id = ? AND code = ?", (paths.lab_id, mod.code)
                ).fetchone()["id"]
            )
            for lesson in mod.lessons:
                seen_lesson_codes.append(lesson.code)
                status = "completed" if lesson.completed else "pending"
                conn.execute(
                    """
                    INSERT INTO lessons (lab_id, module_id, code, title, note_stem, line_number, sort_order, status, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(lab_id, code) DO UPDATE SET
                        module_id = excluded.module_id,
                        title = excluded.title,
                        note_stem = excluded.note_stem,
                        line_number = excluded.line_number,
                        sort_order = excluded.sort_order,
                        status = CASE
                            WHEN excluded.status = 'completed' THEN 'completed'
                            WHEN lessons.status = 'completed' THEN 'pending'
                            ELSE lessons.status
                        END,
                        updated_at = excluded.updated_at
                    """,
                    (
                        paths.lab_id,
                        mod_id,
                        lesson.code,
                        lesson.title,
                        lesson.note_stem,
                        lesson.line_number,
                        lesson.sort_order,
                        status,
                        now,
                    ),
                )

        if seen_lesson_codes:
            placeholders = ",".join("?" for _ in seen_lesson_codes)
            conn.execute(
                f"DELETE FROM lessons WHERE lab_id = ? AND code NOT IN ({placeholders})",
                (paths.lab_id, *seen_lesson_codes),
            )
        if seen_module_codes:
            placeholders = ",".join("?" for _ in seen_module_codes)
            conn.execute(
                f"DELETE FROM modules WHERE lab_id = ? AND code NOT IN ({placeholders})",
                (paths.lab_id, *seen_module_codes),
            )

    return {
        "synced": True,
        "sha256": sha256,
        "modules_count": len(modules),
        "lessons_count": len(seen_lesson_codes),
    }


def query_status(conn: sqlite3.Connection, lab_id: str) -> dict[str, Any]:
    """Return compact O(1) JSON payload describing active lesson and progress."""
    lab_row = conn.execute("SELECT title, curriculum_path FROM labs WHERE lab_id = ?", (lab_id,)).fetchone()
    if not lab_row:
        return {"status": "needs_curriculum", "lab_id": lab_id}

    counts = conn.execute(
        """
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed
        FROM lessons
        WHERE lab_id = ?
        """,
        (lab_id,),
    ).fetchone()
    total = int(counts["total"] or 0)
    completed = int(counts["completed"] or 0)

    next_row = conn.execute(
        """
        SELECT l.code, l.title, l.note_stem, l.status, l.line_number, l.module_id,
               m.code AS module_code, m.title AS module_title, m.objective AS module_objective
        FROM lessons l
        JOIN modules m ON l.module_id = m.id
        WHERE l.lab_id = ? AND l.status != 'completed'
        ORDER BY l.sort_order ASC
        LIMIT 1
        """,
        (lab_id,),
    ).fetchone()

    active_module_lessons: list[dict[str, Any]] = []
    current_lesson: dict[str, Any] | None = None
    if next_row:
        current_lesson = {
            "code": next_row["code"],
            "title": next_row["title"],
            "note_stem": next_row["note_stem"],
            "status": next_row["status"],
            "line_number": next_row["line_number"],
            "module_code": next_row["module_code"],
            "module_title": next_row["module_title"],
            "module_objective": next_row["module_objective"],
        }
        mod_lessons = conn.execute(
            "SELECT code, title, status FROM lessons WHERE module_id = ? ORDER BY sort_order ASC",
            (next_row["module_id"],),
        ).fetchall()
        active_module_lessons = [dict(row) for row in mod_lessons]

    facts_rows = conn.execute(
        "SELECT key, value FROM env_facts WHERE lab_id = ? ORDER BY key ASC", (lab_id,)
    ).fetchall()
    env_facts = {row["key"]: row["value"] for row in facts_rows}

    recent_modules = conn.execute(
        """
        SELECT m.code, m.title, m.summary
        FROM modules m
        WHERE m.lab_id = ? AND m.summary IS NOT NULL
        ORDER BY m.sort_order DESC
        LIMIT 3
        """,
        (lab_id,),
    ).fetchall()

    return {
        "status": "ok" if current_lesson else "all_completed",
        "lab_id": lab_id,
        "lab_title": lab_row["title"],
        "progress": {
            "completed": completed,
            "total": total,
            "percent": round((completed / total) * 100, 1) if total else 0.0,
        },
        "current_lesson": current_lesson,
        "active_module_lessons": active_module_lessons,
        "env_facts": env_facts,
        "recent_modules_summary": [dict(row) for row in recent_modules],
    }


def flip_markdown_checkboxes(md_path: Path, updates: list[tuple[str, str, int]]) -> int:
    """Update [ ] to [x] for completed lessons in a Markdown file atomically."""
    if not md_path.is_file() or not updates:
        return 0
    lines = md_path.read_text(encoding="utf-8").splitlines(keepends=True)
    changed = 0

    for code, title, hint_line in updates:
        target_idx: int | None = None
        if 1 <= hint_line <= len(lines):
            candidate = lines[hint_line - 1]
            if TASK_RE.match(candidate.rstrip("\r\n")) and (code in candidate or title in candidate):
                target_idx = hint_line - 1

        if target_idx is None:
            code_re = re.compile(rf"(?<!\d){re.escape(code)}(?!\d)")
            for idx, line in enumerate(lines):
                if TASK_RE.match(line.rstrip("\r\n")) and code_re.search(line):
                    target_idx = idx
                    break
        if target_idx is None:
            for idx, line in enumerate(lines):
                if TASK_RE.match(line.rstrip("\r\n")) and title in line:
                    target_idx = idx
                    break

        if target_idx is not None:
            updated_line = re.sub(r"^(\s*[-*]\s+)\[ \]", r"\1[x]", lines[target_idx], count=1)
            if updated_line != lines[target_idx]:
                lines[target_idx] = updated_line
                changed += 1

    if changed:
        atomic_write_text(md_path, "".join(lines))
    return changed


def build_module_summary(conn: sqlite3.Connection, mod_info: sqlite3.Row) -> str:
    """Roll up all lessons in a completed module into a compact O(1) summary."""
    lesson_rows = conn.execute(
        "SELECT code, title FROM lessons WHERE module_id = ? ORDER BY sort_order ASC",
        (mod_info["id"],),
    ).fetchall()
    items = [f"{r['code']} {r['title']}" for r in lesson_rows]
    count = len(items)
    joined = "; ".join(items) if items else "completed"
    prefix = f"Completed {mod_info['code']} {mod_info['title']} ({count} lessons): "
    summary = prefix + joined
    if len(summary) > MAX_MODULE_SUMMARY_CHARS:
        return summary[: MAX_MODULE_SUMMARY_CHARS - 3].rstrip() + "..."
    return summary


def append_jsonl(log_path: Path, records: list[dict[str, Any]]) -> None:
    """Append replayable JSONL audit entries cleanly."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=True) + "\n")


def cmd_init(args: argparse.Namespace, paths: LabPaths) -> dict[str, Any]:
    """Initialize SQLite schema and sync CURRICULUM.md."""
    if not paths.curriculum_path.is_file():
        return {"status": "error", "error": f"Curriculum file not found: {paths.curriculum_path}"}
    conn = open_db(paths.db_path)
    try:
        sync_info = sync_curriculum(conn, paths, force=True)
        state = query_status(conn, paths.lab_id)
        state["sync"] = sync_info
        attach_notes_metadata(state, paths)
        return state
    finally:
        conn.close()


def cmd_status(args: argparse.Namespace, paths: LabPaths) -> dict[str, Any]:
    """Auto-initialize or sync CURRICULUM.md on hash drift, then return O(1) state."""
    if not paths.curriculum_path.is_file() and not paths.db_path.is_file():
        return {
            "status": "needs_curriculum",
            "lab_id": paths.lab_id,
            "expected_curriculum": str(paths.curriculum_path),
            "notes_config": build_notes_config_payload(paths),
        }
    conn = open_db(paths.db_path)
    try:
        sync_info = sync_curriculum(conn, paths, force=False)
        state = query_status(conn, paths.lab_id)
        state["sync"] = sync_info
        attach_notes_metadata(state, paths)
        return state
    finally:
        conn.close()


def cmd_complete(args: argparse.Namespace, paths: LabPaths) -> dict[str, Any]:
    """Mark one or more lessons completed after sanitizing inputs and projecting to Markdown."""
    lesson_codes = [c.strip() for c in args.lessons.split(",") if c.strip()]
    if not lesson_codes:
        return {"status": "error", "error": "At least one lesson code must be supplied."}

    concepts, r1 = sanitize_text(args.concepts)
    evidence, r2 = sanitize_text(args.evidence)
    gotchas, r3 = sanitize_text(args.gotchas)
    mod_summary, r4 = sanitize_text(args.module_summary)
    note_redactions = 0
    note_ref: str | None = None
    note_raw = str(getattr(args, "note_path", "") or "").strip()
    if note_raw:
        resolved_note = _resolve_configured_path(paths.root, note_raw)
        if not resolved_note.is_file():
            return {"status": "error", "error": f"Lesson note file not found: {resolved_note}"}
        note_redactions = sanitize_markdown_file(resolved_note)
        note_ref = format_note_reference(resolved_note, paths)
    redacted_count = r1 + r2 + r3 + r4 + note_redactions

    conn = open_db(paths.db_path)
    try:
        sync_curriculum(conn, paths, force=False)
        rows_to_mark: list[sqlite3.Row] = []
        missing: list[str] = []
        for code in lesson_codes:
            row = conn.execute(
                "SELECT id, module_id, code, title, line_number FROM lessons WHERE lab_id = ? AND code = ?",
                (paths.lab_id, code),
            ).fetchone()
            if not row:
                missing.append(code)
            else:
                rows_to_mark.append(row)

        if missing:
            return {"status": "error", "error": f"Unknown lesson code(s): {', '.join(missing)}"}

        now = utc_now()
        jsonl_records: list[dict[str, Any]] = []
        md_updates: list[tuple[str, str, int]] = []
        affected_modules: set[int] = set()

        with conn:
            for row in rows_to_mark:
                affected_modules.add(int(row["module_id"]))
                conn.execute(
                    "UPDATE lessons SET status = 'completed', updated_at = ? WHERE id = ?",
                    (now, row["id"]),
                )
                conn.execute(
                    """
                    INSERT INTO progress_entries (lesson_id, covered_concepts, verification_evidence, gotchas, completed_mode, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (row["id"], concepts, evidence or None, gotchas or None, args.mode, now),
                )
                md_updates.append((row["code"], row["title"], int(row["line_number"])))
                jsonl_records.append(
                    {
                        "event": "complete",
                        "lab_id": paths.lab_id,
                        "lesson_code": row["code"],
                        "lesson_title": row["title"],
                        "covered_concepts": concepts,
                        "verification_evidence": evidence or None,
                        "gotchas": gotchas or None,
                        "completed_mode": args.mode,
                        "note_path": note_ref,
                        "timestamp": now,
                    }
                )

            completed_modules: list[str] = []
            for mod_id in sorted(affected_modules):
                remaining = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM lessons WHERE module_id = ? AND status != 'completed'",
                    (mod_id,),
                ).fetchone()["cnt"]
                if int(remaining) == 0:
                    mod_info = conn.execute(
                        "SELECT id, code, title FROM modules WHERE id = ?", (mod_id,)
                    ).fetchone()
                    summary_text = mod_summary or build_module_summary(conn, mod_info)
                    conn.execute("UPDATE modules SET summary = ? WHERE id = ?", (summary_text, mod_id))
                    completed_modules.append(mod_info["code"])

        append_jsonl(paths.log_path, jsonl_records)
        flip_markdown_checkboxes(paths.curriculum_path, md_updates)
        obsidian_updated = 0
        if paths.obsidian_moc_path and paths.obsidian_moc_path.is_file():
            obsidian_updated = flip_markdown_checkboxes(
                paths.obsidian_moc_path, [(c, t, 0) for c, t, _ in md_updates]
            )

        # Refresh stored sha256 after flipping checkboxes so next status does not treat it as external drift.
        sync_curriculum(conn, paths, force=True)
        state = query_status(conn, paths.lab_id)
        state["completed_lessons"] = [r["code"] for r in rows_to_mark]
        state["module_completed"] = len(completed_modules) > 0
        state["completed_modules"] = completed_modules
        state["obsidian_checkboxes_updated"] = obsidian_updated
        state["note_path"] = note_ref
        state["note_redacted_secrets"] = note_redactions
        state["redacted_secrets"] = redacted_count
        attach_notes_metadata(state, paths)
        return state
    finally:
        conn.close()


def _load_existing_config(config_path: Path, paths: LabPaths) -> dict[str, object]:
    """Load LAB_CONFIG.json if present, or seed default portable fields."""
    if config_path.is_file():
        loaded = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError(f"Expected JSON object in {config_path}")
        return {str(key): val for key, val in loaded.items()}
    return {
        "lab_id": paths.lab_id,
        "curriculum_path": format_note_reference(paths.curriculum_path, paths),
        "db_path": format_note_reference(paths.db_path, paths),
        "progress_log_path": format_note_reference(paths.log_path, paths),
        "obsidian_moc_path": format_note_reference(paths.obsidian_moc_path, paths) if paths.obsidian_moc_path else None,
        "notes_dir": None,
        "notes_enabled": True,
    }


def _apply_notes_dir_update(config: dict[str, object], paths: LabPaths, args: argparse.Namespace) -> Path:
    """Validate and store notes_dir while keeping relative paths portable."""
    cleaned = str(args.notes_dir).strip()
    if not cleaned:
        raise ValueError("--notes-dir must not be empty")
    candidate = Path(cleaned).expanduser()
    resolved = candidate.resolve() if candidate.is_absolute() else (paths.root / candidate).resolve()
    if not resolved.exists():
        if not candidate.is_absolute() or bool(args.create_dir):
            resolved.mkdir(parents=True, exist_ok=True)
        else:
            raise ValueError(f"Absolute notes directory does not exist: {resolved} (pass --create-dir to create it)")
    elif not resolved.is_dir():
        raise ValueError(f"notes_dir path is not a directory: {resolved}")
    config["notes_dir"] = str(candidate) if not candidate.is_absolute() else str(resolved)
    config["notes_enabled"] = True
    return resolved


def cmd_set_config(args: argparse.Namespace, paths: LabPaths) -> dict[str, object]:
    """Create or update LAB_CONFIG.json with lesson notes and MOC settings."""
    if args.enable_notes and args.disable_notes:
        return {"status": "error", "error": "Pass only one of --enable-notes or --disable-notes."}
    config = _load_existing_config(paths.config_path, paths)
    if args.lab_id:
        config["lab_id"] = str(args.lab_id).strip()
    if args.notes_dir is not None:
        _apply_notes_dir_update(config, paths, args)
    if args.obsidian_moc is not None:
        moc_clean = str(args.obsidian_moc).strip()
        if not moc_clean:
            config["obsidian_moc_path"] = None
        else:
            moc_candidate = Path(moc_clean).expanduser()
            moc_resolved = moc_candidate.resolve() if moc_candidate.is_absolute() else (paths.root / moc_candidate).resolve()
            if not moc_resolved.is_file():
                return {"status": "error", "error": f"Obsidian MOC file not found: {moc_resolved}"}
            config["obsidian_moc_path"] = str(moc_candidate) if not moc_candidate.is_absolute() else str(moc_resolved)
    if args.disable_notes:
        config["notes_enabled"] = False
    if args.enable_notes:
        config["notes_enabled"] = True

    atomic_write_text(paths.config_path, json.dumps(config, indent=2) + "\n")
    updated_paths = resolve_paths(args)
    return {
        "status": "ok",
        "lab_id": updated_paths.lab_id,
        "config_path": str(updated_paths.config_path),
        "notes_config": build_notes_config_payload(updated_paths),
        "config": config,
    }


def cmd_set_fact(args: argparse.Namespace, paths: LabPaths) -> dict[str, Any]:
    """Store sanitized non-secret environment metadata (transient keys stay SQLite-only)."""
    clean_key, r1 = sanitize_text(args.key.strip())
    clean_val, r2 = sanitize_text(args.value.strip())
    is_ephemeral = bool(getattr(args, "ephemeral", False)) or clean_key in EPHEMERAL_FACT_KEYS
    now = utc_now()

    conn = open_db(paths.db_path)
    try:
        if not conn.execute("SELECT 1 FROM labs WHERE lab_id = ?", (paths.lab_id,)).fetchone():
            sync_curriculum(conn, paths, force=True)
        with conn:
            conn.execute(
                """
                INSERT INTO env_facts (lab_id, key, value, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(lab_id, key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (paths.lab_id, clean_key, clean_val, now),
            )
        if not is_ephemeral:
            append_jsonl(
                paths.log_path,
                [{"event": "set_fact", "lab_id": paths.lab_id, "key": clean_key, "value": clean_val, "timestamp": now}],
            )
        return {
            "status": "ok",
            "lab_id": paths.lab_id,
            "key": clean_key,
            "value": clean_val,
            "ephemeral": is_ephemeral,
            "persisted_to_log": not is_ephemeral,
            "redacted_secrets": r1 + r2,
        }
    finally:
        conn.close()


def cmd_gotchas(args: argparse.Namespace, paths: LabPaths) -> dict[str, object]:
    """Query recorded lesson gotchas for spaced recall without loading full logs."""
    conn = open_db(paths.db_path)
    try:
        query = """
            SELECT l.code AS lesson_code, l.title AS lesson_title, m.code AS module_code,
                   p.gotchas, p.created_at
            FROM progress_entries p
            JOIN lessons l ON p.lesson_id = l.id
            JOIN modules m ON l.module_id = m.id
            WHERE l.lab_id = ? AND TRIM(COALESCE(p.gotchas, '')) != ''
        """
        params: list[object] = [paths.lab_id]
        if args.module:
            query += " AND m.code = ?"
            params.append(args.module.strip())
        query += " ORDER BY p.id DESC LIMIT ?"
        params.append(int(args.limit))
        rows = conn.execute(query, params).fetchall()
        return {"status": "ok", "lab_id": paths.lab_id, "gotchas": [dict(r) for r in rows]}
    finally:
        conn.close()


def cmd_history(args: argparse.Namespace, paths: LabPaths) -> dict[str, Any]:
    """Query historical lesson progress entries by module or lesson code."""
    conn = open_db(paths.db_path)
    try:
        query = """
            SELECT l.code AS lesson_code, l.title AS lesson_title, m.code AS module_code,
                   p.covered_concepts, p.verification_evidence, p.gotchas,
                   p.completed_mode, p.created_at
            FROM progress_entries p
            JOIN lessons l ON p.lesson_id = l.id
            JOIN modules m ON l.module_id = m.id
            WHERE l.lab_id = ?
        """
        params: list[Any] = [paths.lab_id]
        if args.module:
            query += " AND m.code = ?"
            params.append(args.module.strip())
        if args.lesson:
            query += " AND l.code = ?"
            params.append(args.lesson.strip())
        query += " ORDER BY p.id DESC LIMIT ?"
        params.append(int(args.limit))
        rows = conn.execute(query, params).fetchall()
        return {"status": "ok", "lab_id": paths.lab_id, "entries": [dict(r) for r in rows]}
    finally:
        conn.close()


def cmd_rebuild(args: argparse.Namespace, paths: LabPaths) -> dict[str, Any]:
    """Deterministically rebuild SQLite lab.db from CURRICULUM.md and PROGRESS_LOG.jsonl."""
    if not paths.curriculum_path.is_file():
        return {"status": "error", "error": f"Curriculum file not found: {paths.curriculum_path}"}

    if paths.db_path.exists():
        paths.db_path.unlink()
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{paths.db_path}{suffix}")
        if sidecar.exists():
            sidecar.unlink()

    conn = open_db(paths.db_path)
    try:
        sync_curriculum(conn, paths, force=True)
        replayed = 0
        if paths.log_path.is_file():
            with conn:
                for raw_line in paths.log_path.read_text(encoding="utf-8").splitlines():
                    if not raw_line.strip():
                        continue
                    rec = json.loads(raw_line)
                    if rec.get("lab_id") not in (None, paths.lab_id):
                        continue
                    event = rec.get("event", "complete")
                    if event == "set_fact":
                        conn.execute(
                            """
                            INSERT INTO env_facts (lab_id, key, value, updated_at)
                            VALUES (?, ?, ?, ?)
                            ON CONFLICT(lab_id, key) DO UPDATE SET
                                value = excluded.value,
                                updated_at = excluded.updated_at
                            """,
                            (paths.lab_id, rec["key"], rec["value"], rec.get("timestamp") or utc_now()),
                        )
                        replayed += 1
                    elif event == "complete":
                        lesson_row = conn.execute(
                            "SELECT id FROM lessons WHERE lab_id = ? AND code = ?",
                            (paths.lab_id, rec["lesson_code"]),
                        ).fetchone()
                        if lesson_row:
                            ts = rec.get("timestamp") or utc_now()
                            conn.execute(
                                "UPDATE lessons SET status = 'completed', updated_at = ? WHERE id = ?",
                                (ts, lesson_row["id"]),
                            )
                            conn.execute(
                                """
                                INSERT INTO progress_entries (lesson_id, covered_concepts, verification_evidence, gotchas, completed_mode, created_at)
                                VALUES (?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    lesson_row["id"],
                                    rec.get("covered_concepts", ""),
                                    rec.get("verification_evidence"),
                                    rec.get("gotchas"),
                                    rec.get("completed_mode", "interactive"),
                                    ts,
                                ),
                            )
                            replayed += 1
            completed_mods = conn.execute(
                """
                SELECT m.id, m.code, m.title
                FROM modules m
                WHERE m.lab_id = ?
                  AND NOT EXISTS (
                      SELECT 1 FROM lessons l WHERE l.module_id = m.id AND l.status != 'completed'
                  )
                """,
                (paths.lab_id,),
            ).fetchall()
            for mod in completed_mods:
                summary_text = build_module_summary(conn, mod)
                conn.execute("UPDATE modules SET summary = ? WHERE id = ?", (summary_text, mod["id"]))
        state = query_status(conn, paths.lab_id)
        state["replayed_events"] = replayed
        attach_notes_metadata(state, paths)
        return state
    finally:
        conn.close()


def build_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser with help examples."""
    parser = argparse.ArgumentParser(
        description="Zero-dependency SQLite tracker for interactive lab curricula.",
        epilog=(
            "Examples:\n"
            "  python3 lab_tracker.py status\n"
            "  python3 lab_tracker.py complete --lessons 01.01 --concepts 'OS check' --evidence 'passed'\n"
            "  python3 lab_tracker.py set-fact --key os --value 'Ubuntu 24.04'"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--root", help="Lab workspace root directory (default: cwd)")
    parser.add_argument("--lab-id", help="Override lab_id (default: LAB_CONFIG.json or folder name)")
    parser.add_argument("--curriculum", help="Path to Markdown curriculum file (default: CURRICULUM.md)")
    parser.add_argument("--db", help="Path to SQLite database file (default: lab.db)")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="Initialize SQLite schema and parse curriculum")
    sub.add_parser("status", help="Auto-sync curriculum and return O(1) active lesson JSON")

    p_complete = sub.add_parser("complete", help="Mark one or more lessons completed")
    p_complete.add_argument("--lessons", required=True, help="Comma-separated lesson codes (e.g. 01.01,01.02)")
    p_complete.add_argument("--concepts", required=True, help="Concise summary of covered sub-topics")
    p_complete.add_argument("--evidence", default="", help="Verification command or negative test result")
    p_complete.add_argument("--gotchas", default="", help="Key pitfall or gotcha learned")
    p_complete.add_argument("--mode", default="interactive", choices=["interactive", "batch", "theory_only"])
    p_complete.add_argument("--module-summary", default="", help="Optional summary when finishing a module")
    p_complete.add_argument("--note-path", default="", help="Optional saved lesson Markdown note to redact-check and log")

    p_cfg = sub.add_parser("set-config", help="Create or update LAB_CONFIG.json (e.g. lesson notes directory)")
    p_cfg.add_argument("--notes-dir", default=None, help="Directory for per-lesson Markdown notes (relative or absolute)")
    p_cfg.add_argument("--create-dir", action="store_true", help="Create missing absolute --notes-dir path if needed")
    p_cfg.add_argument("--obsidian-moc", default=None, help="Optional Obsidian MOC file path (empty string clears)")
    p_cfg.add_argument("--disable-notes", action="store_true", help="Disable per-lesson note prompts and writes")
    p_cfg.add_argument("--enable-notes", action="store_true", help="Enable per-lesson note prompts and writes")

    p_fact = sub.add_parser("set-fact", help="Record non-secret environment fact")
    p_fact.add_argument("--key", required=True)
    p_fact.add_argument("--value", required=True)
    p_fact.add_argument("--ephemeral", action="store_true", help="Store in SQLite only without appending to PROGRESS_LOG.jsonl")

    p_gotchas = sub.add_parser("gotchas", help="Query recorded lesson gotchas for spaced recall")
    p_gotchas.add_argument("--module", help="Filter by module code")
    p_gotchas.add_argument("--limit", type=int, default=15)

    p_history = sub.add_parser("history", help="Query completed lesson entries")
    p_history.add_argument("--module", help="Filter by module code")
    p_history.add_argument("--lesson", help="Filter by lesson code")
    p_history.add_argument("--limit", type=int, default=10)

    sub.add_parser("rebuild", help="Rebuild lab.db from CURRICULUM.md and PROGRESS_LOG.jsonl")
    return parser


def main() -> None:
    """CLI entrypoint emitting structured JSON to stdout."""
    parser = build_parser()
    args = parser.parse_args()
    paths = resolve_paths(args)

    handlers = {
        "init": cmd_init,
        "status": cmd_status,
        "complete": cmd_complete,
        "set-config": cmd_set_config,
        "set-fact": cmd_set_fact,
        "gotchas": cmd_gotchas,
        "history": cmd_history,
        "rebuild": cmd_rebuild,
    }
    try:
        result = handlers[args.command](args, paths)
    except Exception as exc:
        sys.stderr.write(f"[lab_tracker] Error: {exc}\n")
        print(json.dumps({"status": "error", "error": str(exc)}, indent=2))
        sys.exit(1)

    print(json.dumps(result, indent=2))
    sys.exit(1 if result.get("status") == "error" else 0)


if __name__ == "__main__":
    main()
