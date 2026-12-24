# Production VPS, CI/CD & Incident Runbook (`sops` + `age`)

Copy to **`secrets/OPS_VPS_AND_CICD.md`**. Companion daily dev guide: **`secrets/README.md`**.

> **Core Production Rule:** Keep the production `age` private key strictly on the VPS (`/etc/sops/age/prod.txt`, **`0400 root:root`**). Neither developers' laptops nor GitHub Actions runners need to hold it during normal deployments.

---

## 1. VPS Bare-Metal Start, Stop & Restart (`systemd`)

Choose **one** unattended decryption model per host (neither needs a TPM chip; neither protects against full `root` compromise or raw disk snapshot theft on unencrypted VPS disks):

| Model | Key File | Trade-Off |
| :--- | :--- | :--- |
| **Option A (`sops` + `age`)** *(portable default)* | `/etc/sops/age/prod.txt` (`0400 root:root`) | Multi-VPS & Git/SOPS native; `ExecStartPre=+` keeps 3 Linux caps |
| **Option B (`systemd-creds --with-key=host`)** | `/var/lib/systemd/credential.secret` (`4112` B, `0400 root:root`) | `LoadCredentialEncrypted=`, empty `CapabilityBoundingSet=`; **host-bound** (rebuild breaks `.cred` without backup/re-seal) & unprivileged LXC (`uid=1000000`) may silently leave `CREDENTIALS_DIRECTORY` unset |

### Option A — Unit Essentials (Hardened)
- Run app as dedicated unprivileged user (`User=<svc>`); ciphertext owned `0640 root:<svc>`.
- Set `RuntimeDirectory=<svc>` + **`RuntimeDirectoryMode=0750`** (or `0700 <svc>:<svc>` — **NEVER `0700 root:<svc>`**, which locks out the service user!).
- Pass **`Environment=SECRET_FILE_PATH=/run/<svc>/app.env`** (avoid `EnvironmentFile=`, which leaks every secret into `/proc/<pid>/environ`).
- Set **`LimitCORE=0`** and hardening drop-in (`NoNewPrivileges=true`, `ProtectSystem=strict`, `ProtectHome=true`, `PrivateTmp=true`, `ProtectKernelTunables=true`, `ProtectKernelModules=true`, `ProtectControlGroups=true`, `RestrictSUIDSGID=true`, `RestrictRealtime=true`, `LockPersonality=true`, `CapabilityBoundingSet=CAP_CHOWN CAP_DAC_OVERRIDE CAP_FOWNER`).

### Start / Stop / Restart / Audit Commands
```bash
# START / ENABLE ON BOOT:
sudo systemctl daemon-reload
sudo systemctl enable --now <app>.service

# RESTART (re-decrypts RAM tmpfs cleanly from secrets/prod.enc.env):
sudo systemctl restart <app>.service

# VERIFY (never print secret values in logs!):
sudo systemctl status <app>.service --no-pager
sudo journalctl -u <app>.service -n 20 --no-pager
curl --silent http://127.0.0.1:<PORT>/health
sudo systemd-analyze security <app>.service --no-pager
# Confirm zero secrets in /proc/<PID>/environ:
PID="$(systemctl show -p MainPID --value <app>.service)"
sudo tr '\0' '\n' < "/proc/${PID}/environ"

# STOP (systemd auto-wipes /run/<svc>/ from RAM):
sudo systemctl stop <app>.service
```

---

## 2. VPS Docker Compose Start, Stop & Restart (`systemd` Bridge)

Use `assets/myapp-compose.service.template` + `assets/compose.secrets.template.yaml`:
- **`restart: "no"` in Compose** (NOT `restart: unless-stopped`, which races ahead of `systemd` decryption on reboot!).
- **NO `PrivateTmp=true`** on the `systemd` bridge unit (`dockerd` runs outside the unit's private mount namespace).
- `Type=oneshot` + `RemainAfterExit=yes` + `ExecStartPre=` (atomic decrypt to `/run/secrets/<app>/app.env`, `chown <uid>:<gid>`, `chmod 0400`, `mv -f`) + `ExecStopPost=rm -f`.
- Hardening on container: `user: "1000:1000"`, `read_only: true`, `tmpfs: [/tmp:size=16m,noexec,nosuid,nodev]`, `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`, `pids_limit: 64`, **zero `docker.sock` mount**.
- Native file read in app code (or `assets/entrypoint-secret-file.sh.template` with `exec "$@"` for legacy apps).

```bash
# START / ENABLE ON BOOT:
sudo systemctl daemon-reload
sudo systemctl enable --now <app>-compose.service

# ROLLOUT / RESTART (Zero-VPS build; keep DB/Redis untouched; wait for healthcheck):
sudo systemctl restart <app>-compose.service
# Or during CI deploy (after host tmpfs decrypt):
# docker compose -f docker-compose.yml -f docker-compose.existing-infra.yml -f docker-compose.repo.yml -f docker-compose.prod.yml \
#   up -d --no-deps --no-build --pull always --wait --wait-timeout 180 app

# VERIFY (zero secret leak in docker inspect & RAM tmpfs permissions 0400):
sudo ls -la /run/secrets/<app>/
docker inspect --format '{{json .Config.Env}}' "<container-name>"
curl --silent http://127.0.0.1:<PORT>/health

# STOP (runs ExecStop `compose down` + ExecStopPost `rm -f /run/secrets/<app>/app.env`; NEVER pass -v!):
sudo systemctl stop <app>-compose.service
```

---

## 3. CI/CD Start, Stop & Rollback (GitHub Actions)

Pair with **`ci-pr-quality-gates`** (PR) and **`cd-vps-docker-deploy`** (deploy):

- **PR CI Start (automatic on PR to `main`):**
  - Uses **`.env.example` placeholder values only** — zero production secrets in PR runs!
  - Runs lint, format, typecheck, unit/coverage, Testcontainers, dependency audit, **GitLeaks**, **all 3 Compose `config --quiet` checks**, CI Docker build, **offline `--network none` smoke test**, and **Trivy** (`--exit-code 1 --severity CRITICAL,HIGH`).
  - `permissions: contents: read`, explicit `timeout-minutes`, pinned 40-char action SHAs.
- **CD Deploy Start (on merge to `main`, or manual `workflow_dispatch`):**
  - `concurrency: cancel-in-progress: false` (never cancel mid-deploy!).
  - Job 1 (`build-and-push`): Buildx + `type=gha` cache + push immutable `:${{ github.sha }}` tag.
  - Job 2 (`deploy`, GitHub `production` environment): SSH as restricted non-root `deployer` user (dedicated Ed25519 key), `git pull --ff-only`, host-side `sops decrypt` into `/run/secrets/<app>/app.env` (`0400`), `config --quiet`, `up -d --no-deps --no-build --pull always --wait --wait-timeout 180 app`, `docker image prune -f`.
- **Stop / Rollback (Zero Re-Encryption Needed):**
  - Trigger **`workflow_dispatch`** with `deploy_ref=<previous-good-git-sha>` (immutable image tag!).
  - Emergency stop on VPS: `sudo systemctl stop <app>-compose.service` (or `sudo systemctl stop <app>.service`).
- **If CI-Side Decrypt Is Forced (managed PaaS exception only):** Store `SOPS_AGE_KEY` in protected `production` Environment secret, `set +x`, decrypt to `mktemp` with `trap 'rm -f "$TMP"' EXIT`, transfer directly to host `tmpfs` (`0400`), never bake into image layers or logs.

---

## 4. Production Checklist — What Else Is Mandatory Beyond Steps 1–9

1. **Git Defense-in-Depth:** `.gitignore` + `.gitattributes` (`eol=lf merge=binary` on `*.enc.*`, `binary` on keys, no `textconv`) + `.gitleaks.toml` (`useDefault = true`, explicit `AGE-SECRET-KEY-` rule, scoped `ENC[AES256_GCM,...]` allowlist only). Note: `.git/hooks/` is never cloned — enforce GitLeaks in CI too!
2. **Atomic Ciphertext Rotation (Never Shell `>` Overwrite!):**
   `cp --preserve=mode,ownership` `.bak` → encrypt sibling `.new` → verify decrypt line count → `chown`/`chmod 0640` → `mv -f` → restart → verify non-secret `tokenLen=` / `/health` → remove `.bak`.
3. **Cold Unattended Reboot Test:** Reboot staging VPS (or `incus restart <vm>`) with zero SSH login / passphrase and confirm `/health` returns `200` automatically.
4. **Offline Recovery Key Drill:** Once after setup and after every `.sops.yaml` edit, run `SOPS_AGE_KEY_FILE=<temp-recovery-key> sops decrypt secrets/prod.enc.env | wc -l`, confirm exit `0`, and remove the temp key immediately.
5. **Compromised Key / Offboarding Revocation Order:** `sops updatekeys` is **NOT** revocation!
   (1) Rotate upstream provider credentials **first** → (2) generate replacement `age` keypair → (3) update `.sops.yaml` → (4) `sops edit` + `sops updatekeys` + `sops rotate --in-place` → (5) roll VPS `/etc/sops/age/prod.txt` (`0400 root:root`), re-decrypt & restart → (6) purge leaked Git history via `git-filter-repo` if plaintext was ever pushed.
6. **App Contract & Browser Boundary:** Fail-fast schema validation (Zod/Pydantic) at boot; never leak backend secrets into client bundles (`VITE_*`, `NEXT_PUBLIC_*`); redact tokens/headers in logs & error trackers; use JWT `kid` dual-key overlaps & graceful DB pool reloads.
7. **VPS Host Memory, Network & Backups:** Confirm `/tmp` backing (`findmnt --target /tmp`), check swap/hibernation/zram RAM leak risk (`tmpfs` can swap; `ramfs` cannot), restrict `ptrace_scope`, keep Postgres/Redis private (watch Docker `iptables` vs `UFW`!), encrypt off-site backups (`restic`/`age`) with **append-only** bucket keys, and rotate legacy credentials when migrating off a plaintext VPS.
