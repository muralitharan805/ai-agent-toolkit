---
description: "Mandatory security rules for managing encrypted secrets with sops and age across bare-metal Linux (local dev, VPS, systemd Option A/B) and Docker Compose v2. Apply when configuring .sops.yaml, .gitattributes, age keys, encrypted .env files, BuildKit secrets, Compose mounts, *_FILE wrappers, systemd units, rotation, or GitLeaks."
trigger: model_decision
framework_version: "sops v3.9+ / age v1.2+ / Docker Compose v2 / systemd"
last_verified_date: "2026-12-23"
---

# `sops` + `age` Secrets Management Rules (Bare-Metal & Docker)

## Description
Enforces zero-leak secrets hygiene using **`sops` + `age`** across **bare-metal Linux** (workstations, VPS hosts, `systemd` Option A/B) and **Docker Compose v2**, complementing `shared/code-quality-and-devex` (Husky + GitLeaks) without duplicating linter or commitlint policies.

## Constraints

### 1. Zero Plaintext in Git, Workspaces, or History
- Commit ONLY encrypted files (`*.enc.env`, `*.enc.yaml`, `*.enc.yml`, `*.enc.json`), `.sops.yaml`, and `.gitattributes` (`eol=lf merge=binary` on `*.enc.*`; `binary` on `*.age`/`*.agekey`/`*.key`/`*.pem`; never auto-decrypt `textconv`).
- **Always use `*.enc.env` (never `*.env.enc`)** — `sops exec-env` rejects `--input-type dotenv` and mis-parses `.env.enc` as JSON (`sops 3.13.3`).
- First-time encrypt from `secrets/.env.plain` MUST pass `--filename-override secrets/<env>.enc.env`, write to `.new` (never shell `>` onto an existing live file — truncates to `0` bytes before `sops` runs!), verify decrypt, swap via `mv -f`, and delete `secrets/.env.plain`. Use `sops edit` / `sops set` for subsequent updates.
- Block plaintext `.env*`, `*keys*.txt`, `*.agekey` in `.gitignore`. Keep GitLeaks `useDefault = true`, block `AGE-SECRET-KEY-1[0-9A-Z]+`, and allowlist ONLY `ENC\[AES256_GCM,data:...` inside `^secrets/.*\.enc\.(env|ya?ml|json)$` (never blanket-allowlist `\.env.*`). Pair local hooks with CI scans (`.git/hooks/` is never cloned).
- Treat `.gitignore`/`.aiignore`/agent rules as **soft hints** — keep private `age` keys outside AI-indexed workspaces (never open `$HOME` in an AI editor).

### 2. Strict `age` Key Separation, Passphrase & Custody
- Use **separate `age` keypairs** per environment (`dev`, `staging`, `prod`) plus an **offline recovery public key** in every prod `.sops.yaml` rule.
- Prefer **passphrase-wrapped dev keys** (`age --encrypt --passphrase --armor`): extract `-y` recipient before wrapping, verify unlock to `/dev/null` before deleting raw key, and run `chmod 0600` (`age --output` uses default umask `0664`).
- Lock VPS prod Option A private key to **`0400 root:root`** inside `0700 root:root` (`/etc/sops/age/prod.txt`) and ciphertext to `0640 root:<svc>`. Always pass `SOPS_AGE_KEY_FILE` explicitly (`sudo`/`systemd` reset `$HOME`). Never log or paste private keys.

### 3. Bare-Metal Linux & `systemd` Hygiene (Option A & Option B)
- Local dev: prefer **`sops exec-file`** (kernel FIFO, zero child `printenv` or `/proc/<pid>/environ` leak; use `--no-fifo` with `TMPDIR=/dev/shm` only if `seek()` is required). Use `sops exec-env` only for flat strings — note `delete process.env.KEY` does **NOT** erase `/proc/<pid>/environ`. Avoid inline `env SECRET=val cmd` (`~/.bash_history` leak).
- Production VPS (no-TPM): choose **Option A** (`age` + `ExecStartPre=+` into `tmpfs` `/run/<svc>/` with `RuntimeDirectoryMode=0750 root:<svc>` or `0700 <svc>:<svc>` — NEVER `0700 root:<svc>`, which locks out the service user!) or **Option B** (`systemd-creds --with-key=host --name=...` + `LoadCredentialEncrypted=`, accounting for host rebuild lock-in and unprivileged LXC `uid=1000000` silent unset behavior).
- Prefer `SECRET_FILE_PATH=` / `LoadCredentialEncrypted=` over `EnvironmentFile=`. Apply `LimitCORE=0`, `NoNewPrivileges=true`, `ProtectSystem=strict`, `ProtectHome=true`, `PrivateTmp=true`, `ProtectKernelTunables=true`, `ProtectKernelModules=true`, `ProtectControlGroups=true`, `RestrictSUIDSGID=true`, `RestrictRealtime=true`, `LockPersonality=true`, and minimal `CapabilityBoundingSet=` (3 caps for Option A `ExecStartPre=+`, empty for Option B). Verify swap/hibernation risk and `/tmp` backing with `findmnt --target /tmp`.

### 4. Docker BuildKit, Compose v2 & `systemd` Bridge
- **Build-Time Secrets:** NEVER pass secrets via `Dockerfile ARG`, `ENV`, or `COPY` (`docker history`/layers retain them). Use **BuildKit `RUN --mount=type=secret,id=...`** with foreground `sops exec-file --no-fifo` only. Exclude `.env*`, `secrets/`, `*.agekey`, `.sops.yaml` in `.dockerignore`.
- **Never Wrap `docker run --detach` in `sops exec-file`/`exec-env`:** FIFO blocks bind-mounts; `--no-fifo` races and deletes temp files while detached containers run; `exec-env` + `--env` leaks to `config.v2.json` and `docker inspect`.
- **Runtime Host-Side Decrypt (Default):** Decrypt atomically (`umask 077`, `.tmp` → `chown <uid>:<gid>` → `chmod 0400` → `mv -f`) into host `tmpfs` `/run/secrets/<app>/` and mount via Compose `secrets:`. Never mount master `AGE-SECRET-KEY` inside app containers. Standalone Compose may ignore `uid`/`gid`/`mode`; match container `user:` to the host file owner.
- **Reboot-Safe Supervision:** Set **`restart: "no"`** in Compose when supervised by a `Type=oneshot` + `RemainAfterExit=yes` `systemd` unit (`ExecStopPost=rm -f`); `restart: unless-stopped` races ahead of `tmpfs` decryption on reboot. Never set `PrivateTmp=true` on the `dockerd` bridge unit.
- **Delivery & Hardening:** Prefer native `/run/secrets/*` file loading (or POSIX `*_FILE` wrapper with `exec "$@"` for PID 1 `SIGTERM`), `read_only: true`, `tmpfs: [/tmp:size=16m,noexec,nosuid,nodev]`, `cap_drop: [ALL]`, `no-new-privileges:true`, `pids_limit: 64`. **NEVER mount `/var/run/docker.sock` (even `:ro`)** — `:ro` still permits host-root HTTP API takeover (`POST /containers/create`).

### 5. Atomic Rotation, Revocation, App Contracts & Backups
- **Atomic Rotation:** Backup `.bak` → stage sibling `.new` → validate → `chown`/`chmod 0640` → `mv -f` → restart & verify non-secret metadata (`tokenLen=`, `/health`) + unattended reboot.
- **Revocation:** `sops updatekeys` is NOT revocation. On leak/offboarding: (1) rotate upstream credentials first, (2) replace `age` keypair, (3) update `.sops.yaml`, (4) `sops updatekeys` + `sops rotate --in-place`, (5) roll VPS keys & restart, (6) purge leaked Git history via `git-filter-repo`.
- **App & Backup Hygiene:** Never leak server secrets into browser bundles (SSR/SPA); redact secrets from logs/error trackers; use JWT `kid` dual-key overlaps; encrypt off-site backups (`restic`/`age`) with append-only bucket keys.

## Examples

### 1. Safe Build-Time Secret (Foreground Only) & Runtime Host Decrypt
```bash
# Build-time: BuildKit secret mount (foreground build waits cleanly)
SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/dev.txt" \
  sops exec-file --no-fifo secrets/build-token.enc.env \
  'docker build --secret id=npm_token,src={} -t app:ci .'

# Runtime: atomic host tmpfs decrypt before Compose up (0400, UID-matched)
install -d -m 0700 -o 1000 -g 1000 /run/secrets/my-app
(umask 077 && SOPS_AGE_KEY_FILE=/etc/sops/age/prod.txt \
  sops decrypt --input-type dotenv --output-type dotenv \
  secrets/prod.enc.env > /run/secrets/my-app/app.env.tmp)
chown 1000:1000 /run/secrets/my-app/app.env.tmp && chmod 0400 /run/secrets/my-app/app.env.tmp
mv -f /run/secrets/my-app/app.env.tmp /run/secrets/my-app/app.env
```

### 2. Forbidden Patterns
```dockerfile
ARG AGE_SECRET_KEY        # ❌ Leaked in docker history
COPY .env /app/.env       # ❌ Baked into image layer
```
