# Bare-Metal Linux, Local Dev & `systemd` Patterns

Secure `sops` + `age` workflows when running directly on developer workstations or bare-metal Linux VPS hosts without containers.

---

## 1. Key Generation, Passphrase Wrapping & AI Workspace Boundaries

### A. AI Assistant Workspace Boundary (Soft vs. Hard)
- `.gitignore`, `.aiignore`, and agent rules are **soft hints** — the Linux kernel ignores them. Any editor/agent running as your user (`UID 1000`) can still read `~/.config/sops/age/*` or plaintext `.env` files if `$HOME` or `/` is opened as the workspace.
- Keep private `age` keys outside AI-indexed project directories, scope editors strictly to the project root, and run risky security experiments inside a disposable VM/sandbox (`Multipass` / `Incus` with no `$HOME` disk mount).

### B. Developer Key (Prefer Passphrase-Protected)
A raw unencrypted `~/.config/sops/age/dev.txt` creates a *"possession = access"* risk (stolen laptop or same-UID process immediately decrypts secrets):

```bash
install -d -m 0700 "$HOME/.config/sops/age"
age-keygen --output "$HOME/.config/sops/age/dev-raw.txt"

# Extract public recipient BEFORE wrapping (wrapping hides the `# public key:` comment!)
age-keygen -y --output "$HOME/.config/sops/age/dev.pub" "$HOME/.config/sops/age/dev-raw.txt"

# Wrap raw key with an interactive passphrase (scrypt KDF, PEM armored)
age --encrypt --passphrase --armor \
  --output "$HOME/.config/sops/age/dev.txt" "$HOME/.config/sops/age/dev-raw.txt"

# CRITICAL: `age --output` uses default umask (0664), unlike `age-keygen --output` (0600)!
chmod 0600 "$HOME/.config/sops/age/dev.txt"

# Verify unlock to /dev/null BEFORE removing raw key (prevents typo lockout!)
age --decrypt --output /dev/null "$HOME/.config/sops/age/dev.txt"
rm -f "$HOME/.config/sops/age/dev-raw.txt"
```

### C. Production VPS Key — Option A (`age`, Portable Across Any Linux)
Lock the VPS private key to **`0400 root:root`** (prevents accidental overwrite even by `root`) inside a **`0700 root:root`** directory, and store ciphertext as **`0640 root:<service-group>`**:

```bash
sudo install -d -m 0700 -o root -g root /etc/sops/age
# Place prod key securely (never shell history or chat logs), then lock read-only:
sudo chown root:root /etc/sops/age/prod.txt
sudo chmod 0400 /etc/sops/age/prod.txt
```

Generate the **offline recovery keypair** on a trusted workstation, store the private key in an encrypted password manager / offline vault, and commit only its `age1...` public recipient inside `.sops.yaml`.

---

## 2. Local Developer Execution: `exec-file` (FIFO) vs. `exec-env`

| Mode | Kernel FIFO? | Child `printenv` / `/proc/<pid>/environ` Leak? | Disk Touch? | Seek / Re-Read? | Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`sops exec-env`** | N/A | **Yes (`true`)** | No (RAM) | N/A | Flat config strings only |
| **`sops exec-file` (default)** | **Yes (`true`)** | **No (`false`)** | No (kernel pipe) | No (one-shot) | **Default for certs, keys, files** |
| **`sops exec-file --no-fifo`** | No (`false`) | **No (`false`)** | Temp `0600` file (`$TMPDIR` → `/tmp`) | Yes | Exception only; set `TMPDIR=/dev/shm` |

```bash
# Preferred for file/cert secrets: synchronous kernel FIFO pipe (zero envp/disk leak)
SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/dev.txt" \
  sops exec-file secrets/dev-cert.enc.pem 'node scripts/check-cert.js {}'

# Exception when SDK requires seek() or stat.st_size > 0 (prefer RAM-backed TMPDIR)
TMPDIR=/dev/shm SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/dev.txt" \
  sops exec-file --no-fifo secrets/dev-cert.enc.pem 'node scripts/check-cert.js {}'

# Flat strings only (exposes values in /proc/<pid>/environ while process lives)
SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/dev.txt" \
  sops exec-env secrets/dev.enc.env 'pnpm run start:dev'

# Edit multi-key in memory / single-key update (zero plaintext file on disk)
EDITOR=nano SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/dev.txt" sops edit secrets/dev.enc.env
SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/dev.txt" sops set secrets/dev.enc.env '["PORT"]' '"3200"'
```

### `/proc/<pid>/environ` & Shell History Traps
- **`delete process.env.KEY` Myth:** Deleting a key inside Node.js removes it only from Node's JS copy (`process.env`, blocking future child inheritance) — **NOT** from Linux's kernel snapshot at `/proc/<pid>/environ` (`0400`, readable by the same UID and `root` until process exit). Use `sops exec-file` and keep values in local variables when avoiding `/proc/<pid>/environ` exposure.
- **Avoid Inline `env SECRET=val cmd`:** Inline secrets leak into `~/.bash_history` and `ps` (`cmdline`). Always pass file paths (`SOPS_AGE_KEY_FILE=...`).
- **Verify `/tmp` before assuming RAM:** Run `findmnt --target /tmp` and `findmnt --mountpoint /run` on target hosts.

---

## 3. Bare-Metal VPS Unattended Startup: Option A vs. Option B (`systemd`)

| Approach | Key Custody | Works on Budget No-TPM VPS? | Key Trade-Off |
| :--- | :--- | :--- | :--- |
| **Option A (`sops` + `age`)** | `/etc/sops/age/prod.txt` (`0400 root:root`) | **Yes** (any Linux distro) | Portable multi-VPS & Git/SOPS native; `ExecStartPre=+` needs 3 caps |
| **Option B (`systemd-creds --with-key=host`)** | `/var/lib/systemd/credential.secret` (`4112` bytes, `0400 root:root`) | **Yes** (`systemd >= 250`, KVM/bare-metal) | Cleaner `LoadCredentialEncrypted=` handoff, zero caps; **host-bound** (rebuild breaks old `.cred` unless backed up/re-sealed) |

> **Honest No-TPM Boundary:** Neither Option A nor Option B protects against full `root` compromise or raw VPS disk snapshot theft when key and ciphertext share an unencrypted disk.
>
> **Unprivileged LXC / Incus Caveat:** Inside unprivileged containers (`uid=1000000`), `systemd` may silently leave `CREDENTIALS_DIRECTORY` unset for `LoadCredential*=` with zero journal errors. Verify on real KVM/bare-metal VPS, or use Option A + `RuntimeDirectory=` on `/run` (`tmpfs`).

### Option B Sealing Cheatsheet (`--with-key=host`)
```bash
sudo systemd-creds setup
# ALWAYS pass --name= so temp filename is not cryptographically embedded in ciphertext!
sudo systemd-creds encrypt --with-key=host --name=app-api-token /tmp/dummy-cred.txt /etc/secrets/encrypted/app-api-token.cred
sudo chown root:my-app /etc/secrets/encrypted/app-api-token.cred
sudo chmod 0640 /etc/secrets/encrypted/app-api-token.cred
rm -f /tmp/dummy-cred.txt
```
*(In `[Service]`, use `LoadCredentialEncrypted=app-api-token:/etc/secrets/encrypted/app-api-token.cred` and read `$CREDENTIALS_DIRECTORY/app-api-token` directly in app code.)*

### Option A Hardened `systemd` Unit + Drop-In (`10-hardening.conf`)
Prefer passing **`SECRET_FILE_PATH=/run/my-app/app.env`** over `EnvironmentFile=` (because `EnvironmentFile=` places **every** secret into `/proc/<pid>/environ`). Note directory mode: **`0750 root:my-app`** (or `0700 my-app:my-app`) so `User=my-app` has execute (`x`) permission to enter `/run/my-app` — **`0700 root:my-app` locks out the service user!**

```ini
# /etc/systemd/system/my-app.service
[Unit]
Description=My App Service
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=my-app
Group=my-app
RuntimeDirectory=my-app
RuntimeDirectoryMode=0750
Environment=SECRET_FILE_PATH=/run/my-app/app.env
# Privileged `+` prefix lets root decrypt into RAM tmpfs; my-app never sees /etc/sops/age/prod.txt
ExecStartPre=+/bin/sh -eu -c 'umask 077 && SOPS_AGE_KEY_FILE=/etc/sops/age/prod.txt /usr/local/bin/sops decrypt --input-type dotenv --output-type dotenv /opt/my-app/secrets/prod.enc.env > /run/my-app/app.env.tmp && chown root:my-app /run/my-app/app.env.tmp && chmod 0640 /run/my-app/app.env.tmp && mv -f /run/my-app/app.env.tmp /run/my-app/app.env'
ExecStart=/usr/bin/node /opt/my-app/dist/main.js
Restart=on-failure
RestartSec=5
LimitCORE=0

[Install]
WantedBy=multi-user.target
```

Place sandboxing in a reversible drop-in `/etc/systemd/system/my-app.service.d/10-hardening.conf` and verify before/after scores with `systemd-analyze security my-app.service`:

```ini
[Service]
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictSUIDSGID=true
RestrictRealtime=true
LockPersonality=true
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
# Option A ExecStartPre=+ needs these 3 caps; Option B (LoadCredentialEncrypted=) can leave this empty.
CapabilityBoundingSet=CAP_CHOWN CAP_DAC_OVERRIDE CAP_FOWNER
```

---

## 4. Host Memory & Hardening Baselines (Swap, Core Dumps, `ptrace`)
- **Core dumps:** Keep `LimitCORE=0` on secret-handling units (prevents decrypted RAM dumping to disk on crash).
- **`tmpfs` vs. `ramfs` & Swap:** `/run` (`tmpfs`) clears on reboot/stop but *can* swap to disk under memory pressure unless swap/hibernation is disabled or encrypted (consider encrypted swap or `ramfs` on high-assurance hosts).
- **`ptrace_scope`:** Restrict `kernel.yama.ptrace_scope` so unrelated same-UID processes cannot attach and dump secret memory.
- **Keep `.gitignore` blocking:** `.env`, `.env.*`, `!.env.example`, `!secrets/*.enc.env`, `*keys*.txt`, `*.agekey`.
