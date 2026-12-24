# Distillation, Sanitization & Bilingual Note Rules

## 1. Anti-Bloat Distillation Standard

Never copy-paste raw AI chat transcripts into Obsidian. Transform the explanation into a **high-retrieval knowledge asset** (target 15–40 lines for atomic notes; 4 lines for Daily TILs):

1. **Trigger / Problem**: Why did this question arise? (1–2 lines)
2. **Core Mechanism**: How does it work under the hood, or what is the decisive rule? (2–4 lines in crisp prose)
3. **Working Example**: Exact runnable command, query, or typed snippet (generalized—no temporary machine-specific paths unless project-scoped).
4. **Gotcha / Comparison**: Common trap, edge case, or `X vs Y` distinction (1–3 bullets).

---

## 2. AI Artifact Stripping Checklist

Before writing any distilled note, remove all LLM/UI copy-paste noise:
- Conversational greetings, filler, and sign-offs (`"Sure! Here is..."`, `"Hope this helps!"`, `"Would you like me to..."`).
- Chat citation/UI debris (e.g., `command-line interface+1`, interactive calculator widget labels, broken single-number H1 headings like `# **600**`).
- Tracking query parameters on URLs (`?utm_source=chatgpt.com`, `?utm_source=...`). Clean URLs down to the canonical reference URL.
- Unrequested duplicate sections already documented in linked vault notes (`Link Over Duplicate`).

---

## 3. Zero-Secret Gate (Mandatory)

Inspect both the raw user prompt/paste and the generated draft for sensitive values before writing to disk:
- **Block & Redact**: AWS keys (`AKIA...`), private key headers (`-----BEGIN ... PRIVATE KEY-----`), JWTs (`eyJ...`), bearer tokens, database passwords, `.env` credential strings, and live API secrets.
- **Action**: Replace raw values with `<REDACTED_TOKEN>` or environment variable placeholders (`$API_TOKEN`), warn the user immediately to rotate the credential if it was real, and never persist raw secrets in permanent notes or Daily Notes.

---

## 4. Bilingual Clarity Rules (English & Latin-Script Thanglish)

- Match the clarity style requested by the user:
  - Technical definitions, commands, flags, API names, and architectural concepts (`Change Detection`, `Pipefail`, `umask`, `Index Scan`, `Inode`) MUST stay in **standard English**.
  - Optional intuition explanations may mix natural conversational Thanglish (Tamil written strictly in **English/Latin script**).
  - **Forbidden**: Tamil Unicode characters (`\u0B80`–`\u0BFF`) unless explicitly requested by the user, or phonetic translations of technical jargon.

---

## 5. YAML Frontmatter & WikiLink Hygiene

Every newly created permanent note MUST start with valid YAML frontmatter compatible with Obsidian Properties UI (lowercase alphanumeric keys without spaces):

```yaml
---
type: knowledge
created: YYYY-MM-DD
updated: YYYY-MM-DD
tags: [knowledge, atomic]
status: active
---
```

- Reserve `tags` strictly for lifecycle/workflow states (`knowledge`, `atomic`, `resource`, `daily`, `review`, `active`, `draft`).
- Avoid topic-tag clutter (`#linux`, `#docker`, `#sql`); express topic relationships with `[[WikiLinks]]` and parent MOC hubs.
- Always include at least one outgoing `[[WikiLink]]` to the parent MOC or a related note so the file is never an orphan or dead-end note.
