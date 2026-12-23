# Secrets Developer Playbook (`sops` + `age`)

Copy to **`secrets/README.md`**. Companion ops/CI runbook: **`secrets/OPS_VPS_AND_CICD.md`**.

> **Tested against:** `sops 3.13.3`, `age 1.2+`, Docker Compose v2.
> **Rule #1:** Always name encrypted dotenv files **`*.enc.env`** (NEVER `*.env.enc` — `sops exec-env` rejects `--input-type dotenv` and mis-parses `.env.enc` as JSON).
> **Rule #2:** Never open `$HOME` in an AI editor. `.gitignore` and `.aiignore` are **soft hints** — the Linux kernel ignores them, so an agent running as your UID can still read `~/.config/sops/age/*`.

---

## 1. `age` Keys Generation, Directories & Permissions

| Key | Location | Mode / Owner | Passphrase? | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **Dev private key** | `~/.config/sops/age/<project>-dev.txt` | Dir `0700`, File `0600` (you) | **Yes (recommended)** | Local dev decryption |
| **Staging private key** | `~/.config/sops/age/<project>-staging.txt` | Dir `0700`, File `0600` (you) or VPS `0400 root:root` | Optional | Staging isolation |
| **Prod VPS key (Option A)** | `/etc/sops/age/<project>-prod.txt` | Dir `0700`, File **`0400 root:root`** | **No** (unattended boot) | Production VPS only |
| **Offline recovery key** | Password manager / offline vault (not on VPS!) | Encrypted at rest | **Yes** | Emergency recovery |

### Dev Key (Passphrase-Wrapped — Prevents "Possession = Access")
```bash
install -d -m 0700 "$HOME/.config/sops/age"
age-keygen --output "$HOME/.config/sops/age/<project>-dev-raw.txt"

# Extract public recipient BEFORE wrapping (wrapping encrypts the `# public key:` comment too!)
age-keygen -y --output "$HOME/.config/sops/age/<project>-dev.pub" "$HOME/.config/sops/age/<project>-dev-raw.txt"

# Wrap with passphrase (scrypt KDF, PEM armor)
age --encrypt --passphrase --armor \
  --output "$HOME/.config/sops/age/<project>-dev.txt" \
  "$HOME/.config/sops/age/<project>-dev-raw.txt"

# GOTCHA: `age --output` uses default umask (0664), unlike `age-keygen --output` (0600)!
chmod 0600 "$HOME/.config/sops/age/<project>-dev.txt"

# Verify unlock to /dev/null BEFORE deleting raw key (typo = permanent lockout!)
age --decrypt --output /dev/null "$HOME/.config/sops/age/<project>-dev.txt"
rm -f "$HOME/.config/sops/age/<project>-dev-raw.txt"
```

### Prod VPS Key (Unattended Boot — Never Share With Dev)
```bash
# Run on the VPS as root/sudo — never print or paste AGE-SECRET-KEY-* into chat/logs!
sudo install -d -m 0700 -o root -g root /etc/sops/age
sudo age-keygen --output /etc/sops/age/<project>-prod.txt
sudo chmod 0400 /etc/sops/age/<project>-prod.txt
sudo age-keygen -y /etc/sops/age/<project>-prod.txt   # Prints public `age1...` ONLY (safe for .sops.yaml)
```

**Safe public-key inspection (skips uppercase `AGE-SECRET-KEY-1...`):**
```bash
grep --with-filename --fixed-strings "age1" "$HOME/.config/sops/age/<project>-dev.pub"
```

---

## 2. `.sops.yaml` Important Setup Template (Repo Root)

Rules evaluate **top-to-bottom (first match wins)**, relative to `.sops.yaml`. Always anchor with **`^`**, **`\.`**, and **`$`** so a nested path like `secrets/prod/from-secrets/dev/db.enc.yaml` cannot accidentally match an earlier `dev` rule!

```yaml
# ONLY public `age1...` keys here — NO `<PLACEHOLDER>` syntax, NO spaces after commas!
creation_rules:
  - path_regex: ^secrets/dev\.enc\.env$
    input_type: dotenv
    age: <DEV_PUB_KEY>,<RECOVERY_PUB_KEY>

  - path_regex: ^secrets/staging\.enc\.env$
    input_type: dotenv
    age: <STAGING_PUB_KEY>,<RECOVERY_PUB_KEY>

  - path_regex: ^secrets/prod\.enc\.env$
    input_type: dotenv
    age: <PROD_PUB_KEY>,<RECOVERY_PUB_KEY>

  # YAML configs: encrypt only matching sensitive keys (non-matching keys stay readable in PR diffs).
  # Omit `encrypted_regex` if every leaf value in the YAML file should be encrypted.
  - path_regex: ^secrets/dev/.*\.enc\.ya?ml$
    encrypted_regex: ^(password|pass|secret|token|api_key|private_key|database_url|dsn)$
    age: <DEV_PUB_KEY>,<RECOVERY_PUB_KEY>

  - path_regex: ^secrets/prod/.*\.enc\.ya?ml$
    encrypted_regex: ^(password|pass|secret|token|api_key|private_key|database_url|dsn)$
    age: <PROD_PUB_KEY>,<RECOVERY_PUB_KEY>
```

**Mandatory verification right after editing `.sops.yaml`:**
```bash
# Confirm every encrypted file wraps the exact intended recipients (e.g., prod = prod + recovery only!)
grep --with-filename --fixed-strings "recipient:" secrets/*.enc.env secrets/*/*.enc.yaml 2>/dev/null || true

# Break-it anchor check (dry-run to stdout; must wrap ONLY prod + recovery, NOT dev!)
printf 'password: test\n' | sops encrypt --filename-override secrets/prod/from-secrets/dev/db.enc.yaml \
  --input-type yaml --output-type yaml | grep "recipient:"
```

---

## 3. Initial `.enc.env` & `.enc.yaml` Creation

> **Why `--filename-override` + explicit `--input-type`/`--output-type` are mandatory:**
> - Reading from `stdin` or `secrets/.env.plain` has no matching `.sops.yaml` path — omitting `--filename-override` fails (`exit 8` on `stdin`, or rule-mismatch on staging file).
> - Omitting `--input-type`/`--output-type` on names like `.env.prod` silently wraps the entire file into `{"data":"ENC[...]"}` JSON, erasing key names and breaking PR diffs!
> - **Never redirect `>` onto an existing live ciphertext file** — Bash truncates it to `0` bytes before `sops` starts. Always write to `.new`, verify, then `mv -f`.

### Option A — Zero-Disk `stdin` Create (Recommended; Run From Repo Root!)
```bash
cd /path/to/repo-root   # Required so SOPS finds `.sops.yaml` from cwd

# Initial .enc.env (type KEY=value lines, press Enter, then Ctrl+D to finish!)
sops encrypt \
  --filename-override secrets/dev.enc.env \
  --input-type dotenv \
  --output-type dotenv \
  --output secrets/dev.enc.env

# Initial .enc.yaml (type YAML lines, press Enter, then Ctrl+D to finish!)
mkdir -p secrets/dev
sops encrypt \
  --filename-override secrets/dev/app.enc.yaml \
  --input-type yaml \
  --output-type yaml \
  --output secrets/dev/app.enc.yaml
```

### Option B — From Staging File (Bulk `.env.example` Migration)
```bash
cp .env.example secrets/.env.plain
# Fill real values in secrets/.env.plain, then encrypt to .new:
sops encrypt \
  --filename-override secrets/dev.enc.env \
  --input-type dotenv \
  --output-type dotenv \
  secrets/.env.plain > secrets/dev.enc.env.new

# Verify decrypt works, swap atomically, and delete plaintext IMMEDIATELY
SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/<project>-dev.txt" \
  sops decrypt secrets/dev.enc.env.new | wc -l
mv -f secrets/dev.enc.env.new secrets/dev.enc.env
rm -f secrets/.env.plain
```

---

## 4. Add, Update & Delete `.enc.env` Values

**Never pass real secrets as CLI arguments** (`sops set ... '"real-secret"'` leaks into `~/.bash_history` and `ps`).

```bash
export SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/<project>-dev.txt"

# 1. Preferred (add / edit / delete multiple keys in memory, zero history leak):
EDITOR=nano sops edit secrets/dev.enc.env

# 2. Single secret via stdin (JSON-encoded double-quoted string; avoids `ps` leak):
#    Tip: read silently first so value never enters shell history!
read -rs -p "New DB_PASS: " VAL && echo
printf '%s' "$VAL" | jq -Rs . | sops set --value-stdin secrets/dev.enc.env '["DB_PASS"]'
unset VAL

# 3. Single NON-sensitive value (no editor):
sops set --idempotent secrets/dev.enc.env '["PORT"]' '"3200"'

# 4. Delete a key:
sops unset secrets/dev.enc.env '["DEPRECATED_KEY"]'

# 5. View to stdout only (never redirect back into repo!):
sops decrypt secrets/dev.enc.env
```

---

## 5. Add, Update & Delete `.enc.yaml` Values

```bash
export SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/<project>-dev.txt"

# 1. Preferred multi-key edit (preserves nesting & comments):
EDITOR=nano sops edit secrets/dev/app.enc.yaml

# 2. Update nested secret via stdin (JSON-quoted string, zero `ps` leak):
read -rs -p "New DB password: " VAL && echo
printf '%s' "$VAL" | jq -Rs . | sops set --value-stdin secrets/dev/app.enc.yaml '["database"]["password"]'
unset VAL

# 3. Add nested non-sensitive typed value (number / bool stay unquoted JSON):
sops set --idempotent secrets/dev/app.enc.yaml '["database"]["port"]' '5432'
sops set --idempotent secrets/dev/app.enc.yaml '["features"]["strict"]' 'true'

# 4. Delete nested key:
sops unset secrets/dev/app.enc.yaml '["database"]["legacy_url"]'

# 5. Verify decrypted YAML to stdout:
sops decrypt secrets/dev/app.enc.yaml
```

*(Note: if `encrypted_regex` is set in `.sops.yaml`, new keys that do NOT match the regex stay plaintext in Git — verify `git diff` before committing!)*

---

## 6. Local Bare-Metal Start & Stop (Zero Plaintext `.env` on Disk)

| Mode | Child `printenv` / `/proc/<pid>/environ` Leak? | Disk Touch? | Best For |
| :--- | :--- | :--- | :--- |
| **`sops exec-file`** *(default FIFO)* | **No** | No (kernel pipe) | Certs, keys, secret files (one-shot read) |
| **`sops exec-file --no-fifo`** | **No** | Temp `0600` file (set `TMPDIR=/dev/shm`) | SDKs needing `seek()` / `stat.st_size > 0` |
| **`sops exec-env`** | **Yes** (`delete process.env.KEY` does NOT clear `/proc/<pid>/environ`!) | No (RAM) | Flat dev env vars |

```bash
# START — flat dotenv secrets in memory (Node/Python/Go):
SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/<project>-dev.txt" \
  sops exec-env secrets/dev.enc.env 'pnpm run start:dev'

# START — clean parent env (--pristine strips PATH too, so pass full binary path!):
SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/<project>-dev.txt" \
  sops exec-env --pristine secrets/dev.enc.env '/usr/bin/node dist/main.js'

# START — file/cert secret via FIFO pipe (zero envp leak):
SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/<project>-dev.txt" \
  sops exec-file secrets/dev-cert.enc.pem 'node scripts/server.js {}'

# STOP:
# Press Ctrl+C (sends SIGINT -> app closes -> kernel frees RAM; zero plaintext file left behind).
# Audit check: confirm no stray plaintext `.env` exists in repo!
find . -maxdepth 3 -name ".env*" ! -name ".env.example"
```

---

## 7. Local Docker Compose Start & Stop

> **Critical Rules:**
> - **NEVER** wrap `docker run --detach` in `sops exec-file` (FIFO hangs bind-mount; `--no-fifo` race-deletes the temp file while container keeps running!) or `sops exec-env` + `--env` (leaks into `config.v2.json` and `docker inspect`).
> - **NEVER** mount `/var/run/docker.sock` (even `:ro` gives full HTTP API host-root takeover).

```bash
APP="<project>"
SECRETS_DIR="/run/user/$(id -u)/${APP}"   # Verify tmpfs via: findmnt --target "/run/user/$(id -u)"

# 1. Optional build-time secret (foreground build ONLY — BuildKit tmpfs mount, zero layer leak):
SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/${APP}-dev.txt" \
  sops exec-file --no-fifo secrets/build-token.enc.env \
  'docker build --secret id=npm_token,src={} -t app:local .'

# 2. Decrypt runtime secret atomically into host RAM tmpfs (owner = container non-root UID, mode 0400):
install -d -m 0700 "$SECRETS_DIR"
(umask 077 && SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/${APP}-dev.txt" \
  sops decrypt --input-type dotenv --output-type dotenv \
  secrets/dev.enc.env > "${SECRETS_DIR}/app.env.tmp")
chmod 0400 "${SECRETS_DIR}/app.env.tmp"
mv -f "${SECRETS_DIR}/app.env.tmp" "${SECRETS_DIR}/app.env"

# 3. START (Mode A or B per compose-architect; NEVER commit plaintext .env):
docker compose -f docker-compose.yml -f docker-compose.shared.yml -f docker-compose.override.yml up -d

# 4. Verify secret is NOT leaked in docker inspect:
docker inspect --format '{{json .Config.Env}}' "<container-name>"

# 5. STOP & WIPE RAM SECRET (never add -v unless you intend to delete DB volumes!):
docker compose -f docker-compose.yml -f docker-compose.shared.yml -f docker-compose.override.yml down
rm -f "${SECRETS_DIR}/app.env" "${SECRETS_DIR}/app.env.tmp"
rmdir "$SECRETS_DIR" 2>/dev/null || true
```
