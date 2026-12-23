---
name: sops-age
description: "Guides end-to-end encrypted secrets management with sops and age across both bare-metal Linux (workstations, VPS hosts, systemd Option A/B) and Docker Compose v2 environments, including passphrase-wrapped dev keys, .sops.yaml, .gitattributes, sops exec-file FIFO delivery, BuildKit secret mounts, *_FILE entrypoint wrappers, systemd-to-dockerd supervision, atomic rotation, GitLeaks compatibility, and zero-leak hardening. Triggered by 'sops:', 'age:', 'secrets-encryption:', or '/sops-age'."
compatibility: "Designed for sops v3.9+, age v1.2+, Linux (systemd >= 250 for Option B), Docker Compose v2, GitHub Actions, and GitLeaks companion workflows."
metadata:
  dependencies: "code-quality-and-devex, compose-architect, container-hardener, environment-configuration"
  framework_version: "sops v3.9+ / age v1.2+ / Docker Compose v2 / systemd"
  last_verified_date: "2026-12-23"
---

# `sops` + `age` Secrets Management (`sops-age`)

Procedural blueprint for encrypting secrets in Git with **`sops` + `age`** and delivering them strictly in memory or read-only `tmpfs` on **bare-metal Linux (`systemd` / CLI)** and **Docker Compose v2** — without plaintext on disk, image layers, `docker inspect`, or `/proc/<pid>/environ` surprises.

---

## 1. Execution Checklist

Progress:
- [ ] Phase 1: Install `sops` & `age`; generate separated keys (passphrase-wrapped dev, `0400 root:root` prod, offline recovery) outside AI workspaces
- [ ] Phase 2: Create scoped `.sops.yaml` ([assets/.sops.yaml.template](assets/.sops.yaml.template)), `.gitattributes` ([assets/gitattributes.sops.template](assets/gitattributes.sops.template)), `.gitignore`, and `.dockerignore`
- [ ] Phase 3: Encrypt `secrets/*.enc.env` using `--filename-override` + atomic `.new` → `mv` swap, delete plaintext staging file, and scaffold **both** developer & ops guides (`secrets/README.md` from [assets/secrets.README.template.md](assets/secrets.README.template.md) + `secrets/OPS_VPS_AND_CICD.md` from [assets/secrets.ops-vps-cicd.template.md](assets/secrets.ops-vps-cicd.template.md))
- [ ] Phase 4: Wire runtime delivery — **Bare-Metal** (`exec-file` FIFO / `exec-env`, `systemd` Option A `age` or Option B `systemd-creds --with-key=host`) and/or **Docker** (BuildKit `--mount=type=secret`, host-side `tmpfs` `/run/secrets/*`, `restart: "no"` + `systemd` bridge, native loader or `*_FILE` wrapper)
- [ ] Phase 5: Integrate companion GitLeaks rules ([assets/gitleaks.sops.toml.template](assets/gitleaks.sops.toml.template)) via `shared/code-quality-and-devex` + CI backstop (`ci-pr-quality-gates`)
- [ ] Phase 6: Run verification & failure drills (atomic rotation, non-root read check, `docker.sock` absent, `LimitCORE=0`, cold unattended reboot, offline recovery key decrypt, revocation runbook)

---

## 2. Step-by-Step Workflow

### Phase 1: Key Generation, Passphrase Custody & AI Boundaries
- Treat `.gitignore`, `.aiignore`, and agent rules as **soft hints** — keep private keys outside repositories and AI-indexed workspaces (never open `$HOME` in an AI editor).
- Wrap local developer `age` keys with a passphrase (`age --encrypt --passphrase --armor`, extract `-y` public recipient **before** wrapping, test unlock to `/dev/null` **before** deleting raw key, and run `chmod 0600` because `age --output` uses default umask `0664`).
- Lock production VPS Option A keys to **`0400 root:root`** inside `0700 root:root` (`/etc/sops/age/prod.txt`); store ciphertext as `0640 root:<service-group>`. Record only `age1...` public keys in `.sops.yaml`.

### Phase 2: `.sops.yaml`, `.gitattributes`, `.gitignore` & `.dockerignore`
- Copy [assets/.sops.yaml.template](assets/.sops.yaml.template) and fill real `age1...` public recipients (`dev`, `staging`, `prod`, plus **offline recovery** in every rule).
- Merge [assets/gitattributes.sops.template](assets/gitattributes.sops.template) (`eol=lf merge=binary` on `*.enc.*`; `binary` on `*.age`/`*.agekey`/`*.key`/`*.pem`; no `textconv` auto-decrypt).
- Block plaintext `.env`, `.env.*` (allow `!.env.example` and `!secrets/*.enc.env`), `*keys*.txt`, `*.agekey` in `.gitignore`; block `.env*`, `secrets/`, `*.agekey`, `.sops.yaml`, `.git` in `.dockerignore`.

### Phase 3: First-Time Create vs. Subsequent Updates (`*.enc.env` Mandatory)
Always use **`.enc.env`** (never `.env.enc`, which `sops exec-env` mis-parses as JSON in `sops 3.13.3`). **Never redirect `>` onto an existing live ciphertext file** — Bash truncates it to `0` bytes before `sops`/`age` runs; stage to `.new`, verify, then `mv -f`.

```bash
# First-time create (--filename-override required so .sops.yaml matches target path)
cp .env.example secrets/.env.plain
sops encrypt --filename-override secrets/dev.enc.env \
  --input-type dotenv --output-type dotenv \
  secrets/.env.plain > secrets/dev.enc.env.new
SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/dev.txt" sops decrypt secrets/dev.enc.env.new | wc -l
mv -f secrets/dev.enc.env.new secrets/dev.enc.env
rm -f secrets/.env.plain

# Subsequent updates (zero plaintext file on disk)
EDITOR=nano SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/dev.txt" sops edit secrets/dev.enc.env
SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/dev.txt" sops set secrets/dev.enc.env '["PORT"]' '"3200"'
```
*(Older `sops < 3.9` uses `--encrypt` / `--decrypt`; check `sops --version`.)*

### Phase 4: Build-Time & Runtime Delivery
- **Local Dev / Bare-Metal:** Default to **`sops exec-file`** (kernel FIFO pipe, zero child `printenv` / `/proc/<pid>/environ` leak; use `--no-fifo` with `TMPDIR=/dev/shm` only if an SDK needs `seek()`). Use `sops exec-env` only for flat non-file strings. On bare-metal VPS, pick **Option A (`age` + `RuntimeDirectoryMode=0750` or `0700 <svc>:<svc>` + `SECRET_FILE_PATH=`)** or **Option B (`systemd-creds --with-key=host --name=...` + `LoadCredentialEncrypted=`)** plus full `10-hardening.conf` drop-in (`LimitCORE=0`). Full guide: [references/bare-metal-and-systemd-patterns.md](references/bare-metal-and-systemd-patterns.md).
- **Docker Build & Compose v2:** Pass build-time tokens strictly via **BuildKit `--mount=type=secret`** (`sops exec-file --no-fifo` works for **foreground** `docker build` only). At runtime, decrypt on the host into `tmpfs` `/run/secrets/<app>/` (`0400`, owner-matched to container non-root UID), supervise via **`systemd`-to-`dockerd` bridge** ([assets/myapp-compose.service.template](assets/myapp-compose.service.template)) with **`restart: "no"`** ([assets/compose.secrets.template.yaml](assets/compose.secrets.template.yaml)), and read files natively or via [assets/entrypoint-secret-file.sh.template](assets/entrypoint-secret-file.sh.template) (`exec "$@"`). Full guide: [references/docker-compose-and-ci-patterns.md](references/docker-compose-and-ci-patterns.md).

### Phase 5: GitLeaks & CI Backstops
- Reuse `shared/code-quality-and-devex` for Husky/lint-staged/GitLeaks wiring and merge [assets/gitleaks.sops.toml.template](assets/gitleaks.sops.toml.template) (`useDefault = true`, explicit `age-secret-key` rule, scoped `ENC[AES256_GCM,...]` allowlist only). Pair with mandatory CI scans because `.git/hooks/` is never cloned.

### Phase 6: Atomic Rotation, Revocation & App Contracts
Follow [references/rotation-recovery-and-gitleaks.md](references/rotation-recovery-and-gitleaks.md) for the 5-step atomic rotation (`.bak` → `.new` → validate → `chown`/`chmod 0640` → `mv -f` → verify `tokenLen=` + unattended reboot), compromised-key revocation (**rotate upstream values first!**), `git-filter-repo` history purge, append-only encrypted backups, SSR/SPA boundaries, and log redaction.

---

## 3. Progressive Disclosure Pointers
- **Bare-Metal, `exec-file`, Option A/B & `systemd` Hardening:** [references/bare-metal-and-systemd-patterns.md](references/bare-metal-and-systemd-patterns.md)
- **Docker BuildKit, `*_FILE`, `systemd` Bridge & CI/CD:** [references/docker-compose-and-ci-patterns.md](references/docker-compose-and-ci-patterns.md)
- **Atomic Rotation, Revocation, Git Hygiene & Checklists:** [references/rotation-recovery-and-gitleaks.md](references/rotation-recovery-and-gitleaks.md)
- **Assets:** [assets/.sops.yaml.template](assets/.sops.yaml.template) · [assets/gitattributes.sops.template](assets/gitattributes.sops.template) · [assets/compose.secrets.template.yaml](assets/compose.secrets.template.yaml) · [assets/entrypoint-secret-file.sh.template](assets/entrypoint-secret-file.sh.template) · [assets/myapp-compose.service.template](assets/myapp-compose.service.template) · [assets/gitleaks.sops.toml.template](assets/gitleaks.sops.toml.template) · [assets/secrets.README.template.md](assets/secrets.README.template.md) · [assets/secrets.ops-vps-cicd.template.md](assets/secrets.ops-vps-cicd.template.md)
- **Evaluation Suite:** [evals/evals.json](evals/evals.json)

---

## 4. Gotchas
- **Never Wrap `docker run --detach` in `sops exec-file` / `exec-env`:** FIFO blocks Docker bind-mounts; `--no-fifo` races and deletes the temp file while the detached container keeps running; `exec-env` + `--env` leaks into `config.v2.json` and `docker inspect`. (Foreground `docker build --secret` is the lone safe exception.)
- **`restart: unless-stopped` Races `tmpfs` Secrets:** On reboot, `dockerd` starts before `systemd` decrypts `/run/secrets/<app>/`. Set `restart: "no"` and let a `Type=oneshot` + `RemainAfterExit=yes` unit supervise startup (without `PrivateTmp=true`!).
- **`/var/run/docker.sock:ro` Is Host-Root Equivalent:** `:ro` blocks file unlink/rename only, NOT HTTP REST API writes (`POST /containers/create`). Never mount `docker.sock` into app containers.
- **`0700 root:<svc>` Locks Out the Service User:** Group `<svc>` needs execute (`x`) permission to traverse `/run/<svc>/` — use `0750 root:<svc>` or `0700 <svc>:<svc>`.
- **`delete process.env.KEY` Does Not Erase `/proc/<pid>/environ`:** Deleting inside Node.js updates only JS's copy; the kernel's `0400` snapshot persists until process exit. Prefer `sops exec-file` (FIFO) or file delivery over `EnvironmentFile=`.
- **Shell `>` Truncates Existing Files to `0` Bytes First:** Never redirect straight onto a live ciphertext file; write `.new`, verify, lock permissions, and `mv -f`.
- **`age --output` Uses `0664` Umask & Needs Early `-y`:** Extract public recipient before passphrase-wrapping and explicitly run `chmod 0600` after `age --encrypt --passphrase`.
- **Option B `systemd-creds` Traps:** Always pass `--name=` when encrypting from a temp file (prevents filename-mismatch failures), expect host-rebuild lock-in unless `/var/lib/systemd/credential.secret` is backed up, and note unprivileged LXC/Incus containers (`uid=1000000`) may silently leave `CREDENTIALS_DIRECTORY` unset.
- **Standalone Compose `uid`/`gid`/`mode` Ignored:** Set host file ownership + `0400` explicitly and match container `user: "1000:1000"`.
- **`.env.enc` vs `.enc.env` & `--filename-override`:** `.env.enc` breaks `sops exec-env` (`sops 3.13.3`); first-time `sops encrypt secrets/.env.plain` requires `--filename-override secrets/<env>.enc.env`.
- **`sops updatekeys` Is NOT Revocation:** Rotate upstream secret values **before** re-wrapping keys and running `sops rotate --in-place`.
- **Missing `SOPS_AGE_KEY_FILE` Under `sudo` / `systemd`:** `sudo` resets `$HOME`; pass `SOPS_AGE_KEY_FILE` explicitly.
