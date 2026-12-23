# Docker Compose v2, BuildKit Secrets, `systemd` Bridge & CI/CD Patterns

Host-side decryption, build-time secret mounts, `*_FILE` delivery, container hardening, and reboot-safe `systemd` supervision for production containers.

---

## 1. Where Does `sops` Injection Happen? (Build vs. Runtime)

| Phase | Pattern | Verdict |
| :--- | :--- | :--- |
| **Docker Build (Foreground)** | `sops exec-file --no-fifo secrets/build.enc.env 'docker build --secret id=npm_token,src={} .'` | **Safe** — foreground build waits; `sops` wipes temp file right after exit |
| **Docker Runtime (Detached)** | Host/CI/`systemd` runs `sops decrypt` → host `tmpfs` `/run/secrets/<app>/app.env` (`0400`) → Compose `secrets:` | **Recommended Default** — master `AGE-SECRET-KEY` never enters container |
| **In-Container Entrypoint Decrypt** | Mount `AGE-SECRET-KEY` inside container and decrypt on startup | **Fallback only** (managed PaaS with no host decrypt); compromised container can decrypt other envs |

### Why You Must NEVER Wrap `docker run --detach` in `sops exec-file` / `exec-env`
- **`sops exec-env` + `docker run --env`:** Leaks decrypted values into host disk `config.v2.json` and `docker inspect` (even after `docker stop`).
- **`sops exec-file` (default FIFO) + `--volume`:** Hangs/fails because Docker cannot bind-mount a FIFO named pipe as a regular file.
- **`sops exec-file --no-fifo` + `docker run --detach`:** Race bug — `docker run --detach` exits immediately, so `sops` deletes the temp file while the container keeps running.

---

## 2. Build-Time Secrets (BuildKit `--mount=type=secret`)

Never use `ARG`, `ENV`, or `COPY` + `RUN rm` for private npm/pip/git credentials (`docker history`, `Config.Env`, and raw OCI layers retain them permanently).

```dockerfile
# syntax=docker/dockerfile:1.7
FROM node:22-alpine AS builder
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
# Mounted as read-only tmpfs strictly for this single RUN instruction; never stored in layers.
# Note: default mount owner is root (0400); pass uid=/gid=/mode= if RUN executes as non-root.
RUN --mount=type=secret,id=npm_token \
    NPM_TOKEN="$(cat /run/secrets/npm_token)" \
    pnpm install --frozen-lockfile
```

*(Never `echo` or copy `/run/secrets/<id>` into `/app/` or build logs — BuildKit protects the mount, not careless stdout/file writes.)*

---

## 3. Production Host-Side Decrypt Flow & `systemd` Bridge

### A. Standalone Atomic Host Decrypt (`tmpfs` `/run/secrets/<app>/`)
```bash
APP_NAME="my-app"
APP_UID=1000
APP_GID=1000

install -d -m 0700 -o "$APP_UID" -g "$APP_GID" "/run/secrets/${APP_NAME}"
(umask 077 && SOPS_AGE_KEY_FILE=/etc/sops/age/prod.txt \
  sops decrypt --input-type dotenv --output-type dotenv \
  "secrets/prod.enc.env" > "/run/secrets/${APP_NAME}/app.env.tmp")
chown "${APP_UID}:${APP_GID}" "/run/secrets/${APP_NAME}/app.env.tmp"
chmod 0400 "/run/secrets/${APP_NAME}/app.env.tmp"
mv -f "/run/secrets/${APP_NAME}/app.env.tmp" "/run/secrets/${APP_NAME}/app.env"
```

*(Standalone Compose v2 outside Swarm may ignore `uid`/`gid`/`mode` under `secrets:` — enforce host ownership and `0400` mode, and match container `user: "1000:1000"` instead of widening permissions to `0444` or switching to `65534` if the host file is owned by `1000`.)*

### B. Reboot-Safe `systemd`-to-`dockerd` Supervision
Use [../assets/myapp-compose.service.template](../assets/myapp-compose.service.template) with [../assets/compose.secrets.template.yaml](../assets/compose.secrets.template.yaml):
- **Set `restart: "no"` in Compose:** `restart: unless-stopped` causes a **reboot race** where `dockerd` restarts containers before `systemd` decrypts `/run/secrets/<app>/app.env`.
- **Use `Type=oneshot` + `RemainAfterExit=yes`:** Lets `systemctl stop` trigger `ExecStop` (`down`) and `ExecStopPost` (`rm -f /run/secrets/<app>/app.env`).
- **Do NOT set `PrivateTmp=true` on the bridge unit:** `dockerd` runs outside the unit's private mount namespace and cannot bind-mount private `tmpfs` paths.

---

## 4. Runtime Delivery: Native File Read vs. Universal `*_FILE` Wrapper

### Option 1 (Strongest for New Apps): Native `/run/secrets/*` Loader (TypeScript / NestJS)
Avoids placing secret values inside PID 1's `/proc/1/environ` entirely:

```typescript
import { readFileSync } from 'node:fs';

/**
 * Loads a secret from an environment variable or its companion `*_FILE` path
 * mounted at `/run/secrets/*`, failing fast if neither resolves.
 *
 * @param envKey - Base environment variable name (e.g. `GEMINI_API_KEY`)
 * @returns Trimmed secret value
 * @throws {Error} When neither the variable nor its file path yields a non-empty value
 */
export function readRequiredSecret(envKey: string): string {
  const filePath = process.env[`${envKey}_FILE`];
  if (filePath && filePath.trim().length > 0) {
    const fileValue = readFileSync(filePath.trim(), 'utf8').trim();
    if (fileValue.length > 0) {
      return fileValue;
    }
  }
  const directValue = process.env[envKey];
  if (directValue && directValue.trim().length > 0) {
    return directValue.trim();
  }
  throw new Error(`Missing required secret: ${envKey} (or ${envKey}_FILE)`);
}
```

When mounting a full dotenv file at `/run/secrets/app_env`, parse once at bootstrap (`dotenv.parse(readFileSync(...))`), validate with **Zod**, and never log parsed values.

### Option 2 (Legacy / 3rd-Party Apps): POSIX `*_FILE` Entrypoint Wrapper
Copy [../assets/entrypoint-secret-file.sh.template](../assets/entrypoint-secret-file.sh.template):
- Enforces mutual exclusion (`DB_PASSWORD` vs `DB_PASSWORD_FILE`), unreadable/empty fail-fast, explicit `SECRET_VARS` allowlist, safe identifier check, `unset *_FILE`, and **`exec "$@"`** so the real app becomes **PID 1** (receives `SIGTERM`/`SIGINT`).
- Keeps `docker inspect` and `docker exec printenv` clean (`DB_PASSWORD_FILE` only). *Residual trade-off:* PID 1 still holds exported values in `/proc/1/environ`.

---

## 5. Container Hardening & The `docker.sock:ro` Myth
Always combine secret delivery with [../assets/compose.secrets.template.yaml](../assets/compose.secrets.template.yaml) controls:
- Non-root `user: "1000:1000"` matching secret file owner
- `read_only: true` + `tmpfs: [/tmp:size=16m,noexec,nosuid,nodev]`
- `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`, `pids_limit: 64`
- **NEVER mount `/var/run/docker.sock` (even `:ro`):** `:ro` only blocks filesystem unlink/rename on the socket node — it does **not** restrict HTTP REST API requests (`POST /containers/create` mounting host `/` gives full **host `root` takeover**). Use `tecnativa/docker-socket-proxy` (strictly `GET`) for metadata consumers, or Rootless Docker / Kaniko / Buildah for CI builds.

---

## 6. `.dockerignore` & CI/CD Integration (`cd-vps-docker-deploy`)
- Exclude `.git`, `.github`, `.env`, `.env.*`, `secrets/`, `*.agekey`, `*keys*.txt`, `.sops.yaml`, `node_modules`, `dist` in `.dockerignore`.
- Keep the prod `age` private key strictly on the VPS at `/etc/sops/age/prod.txt` (`0400 root:root`) — GitHub Actions SSHes in with a restricted deploy identity (cross-reference **`cd-vps-docker-deploy`**), pulls `secrets/prod.enc.env`, triggers host-side decrypt, validates `config --quiet`, and rolls out via `--no-deps --no-build --pull always --wait`.
- If CI-side decrypt is unavoidable, store `SOPS_AGE_KEY` inside a protected GitHub `production` Environment secret, decrypt to an ephemeral `mktemp` file with `trap 'rm -f "$TMP"' EXIT`, `set +x`, and copy straight into host `tmpfs` (`0400`).
