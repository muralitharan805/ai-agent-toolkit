# Modular 6-File Docker Compose Topology & 4-Mode Operations Guide

A single monolithic `docker-compose.yml` cannot safely serve local hot-reload development, shared external VPS databases, standalone production, and zero-build registry deployments. This guide defines the stack-neutral **6-file modular topology** (plus optional 7th stateful-volume overlay) usable across **Node.js/TypeScript, Python, and Java**.

---

## 1. File Responsibilities

| File | Role | When to Include |
| :--- | :--- | :--- |
| `docker-compose.yml` | **Common app service**: build context, base env file, dynamic loopback port, internal bridge network, healthcheck | **First in EVERY command** |
| `docker-compose.shared.yml` | Dedicated backing infra (Postgres/`pgvector`, optional Redis profile), named volumes, healthchecks, `app` `depends_on: service_healthy` | Standalone modes (A, D) |
| `docker-compose.existing-infra.yml` | Attaches `app` to pre-existing external Docker network (e.g., `pgvector_network`); **creates no DB container** | Existing-infra modes (B, C) |
| `docker-compose.override.yml` | Local dev ONLY: hot-reload command, source bind mount, isolated dep/venv/cache volume, debug port, dev env | Local dev only (explicit `-f`) |
| `docker-compose.prod.yml` | Production runtime: `restart: unless-stopped`, memory/CPU limits, `json-file` log rotation | Production modes (C, D) |
| `docker-compose.repo.yml` | Sets pre-built registry image (`${REGISTRY_IMAGE}`) and `build: !reset null` (Compose v2.20+) | Registry-pull modes (C, optional D) |
| `docker-compose.prod-volumes.yml` *(optional)* | External pre-provisioned named volume(s) for uploads/media/files | VPS prod with persistent app files only |

> **Golden Rule:** Always pass `-f docker-compose.yml` first and list every overlay explicitly. Never run bare `docker compose up` in staging or production.

---

## 2. Stack-Specific `override` & `prod` Matrix

| Parameter | Node.js / TypeScript | Python | Java (Spring Boot) |
| :--- | :--- | :--- | :--- |
| Base image (`Dockerfile`) | `node:22-alpine` (`pnpm`) | `python:3.12-slim` (`uv`/`pip`) | `eclipse-temurin:21-jre-alpine` |
| Dev command (`override`) | `pnpm run start:dev` | `uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload` | `./gradlew bootRun` or `./mvnw spring-boot:run` |
| Source / cache volumes | `.:/app` + `/app/node_modules` | `.:/app` + `/app/.venv` | `.:/app` + Gradle/Maven cache volume |
| Default app / debug port | `3000` (Strapi `1337`) / `9229` | `8000` / `5678` | `8080` / `5005` (`JAVA_TOOL_OPTIONS` JDWP) |
| Env flag (`override` / `prod`) | `NODE_ENV=development` / `production` | `APP_ENV=development` / `production` | `SPRING_PROFILES_ACTIVE=dev` / `prod` |
| Runtime memory limit (`prod`) | `NODE_OPTIONS=--max-old-space-size=512`, container `768M` | Tune to workers (e.g., `512M`–`1024M`) | `-XX:MaxRAMPercentage=75`, container `1024M`+ |
| Healthcheck probe | `node -e "fetch(...)"` | `python -c "import urllib.request..."` | `wget`/`curl` Actuator or bundled probe |

---

## 3. The 4 Standard Deployment Modes

### Mode A — Standalone Local Dev (App + Dedicated DB)
Use when you want a self-contained database container without depending on external infrastructure. DB port `5432` stays internal to `internal_net` (no host port clash).
```bash
docker compose -f docker-compose.yml -f docker-compose.shared.yml -f docker-compose.override.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.shared.yml -f docker-compose.override.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.shared.yml -f docker-compose.override.yml ps
```

### Mode B — Existing-Infra Local Dev (App Only -> External DB Container)
Use when PostgreSQL/`pgvector` already runs in another Compose project on an external network (e.g., `pgvector_network`).
```bash
docker network inspect "${EXTERNAL_DB_NETWORK}"
docker compose -f docker-compose.yml -f docker-compose.existing-infra.yml -f docker-compose.override.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.existing-infra.yml -f docker-compose.override.yml up -d --build
```

**Switching between Mode A and Mode B:** Stop the currently running mode using its **exact `-f` file list** and `down` (**WITHOUT `-v`**) before starting the other mode. Never run `down -v` or `docker volume prune` on environments with data you want to keep.

### Mode C — VPS Production (Existing DB + Registry Pull, Zero VPS Build)
Never run `docker compose up --build` or include `docker-compose.override.yml` on low-RAM VPS servers.
1. Run read-only preflight checks (verify `.env` / host-decrypted `/run/secrets/<app>/` from `infra/sops-age` AND active volume/bind mount if the service stores uploads).
2. Pull the pre-built **immutable SHA/digest image** and wait for health:
```bash
docker compose \
  -f docker-compose.yml \
  -f docker-compose.existing-infra.yml \
  -f docker-compose.repo.yml \
  -f docker-compose.prod.yml \
  up -d --no-deps --no-build --pull always --wait --wait-timeout 180 app
```
*(Append `-f docker-compose.prod-volumes.yml` ONLY when attaching an existing external uploads/media volume.)*

### Mode D — Standalone Production (Dedicated DB, Self-Contained Host)
Build locally on target host (or add `-f docker-compose.repo.yml` with `--no-build --pull always --wait` to pull from registry):
```bash
docker compose -f docker-compose.yml -f docker-compose.shared.yml -f docker-compose.prod.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.shared.yml -f docker-compose.prod.yml up -d --build
```

---

## 4. Network Binding, `UFW` Bypass & Cloudflare Origin Safety
Docker writes `iptables` DNAT rules before `UFW` input rules — so binding `3000:3000` or `0.0.0.0:3000:3000` exposes the port directly on the **public VPS IP even when `UFW` blocks it**.

| Topology | Recommended `ports:` Configuration | Public Server IP Exposure |
| :--- | :--- | :--- |
| Local laptop dev / **host-installed** Nginx, Caddy, or `cloudflared` | `"${BIND_HOST:-127.0.0.1}:${HOST_PORT:-${PORT:-3000}}:${PORT:-3000}"` | **None** (loopback only) |
| **Containerized** Nginx, Caddy, Traefik, or `cloudflared` sharing a Docker network | `ports: !reset []` in production / existing-infra overlay (proxy reaches `http://<service>:<PORT>`) | **None** (zero host ports) |
| Bare `3000:3000` or `0.0.0.0:3000:3000` | **Avoid on VPS** | **EXPOSED (bypasses `UFW`!)** |

**Cloudflare `A` Record vs. True Tunnel:**
- **Cloudflare Proxy DNS (`A` record, Orange Cloud -> VPS IP):** Enforce `Full (Strict)` SSL (Cloudflare Origin CA cert / Authenticated Origin Pulls), restrict VPS `80`/`443` strictly to Cloudflare IP ranges, and keep `app` on `127.0.0.1` or `ports: !reset []`.
- **True Cloudflare Tunnel (`cloudflared`):** Domain still uses your custom subdomain in the browser, backed internally by `<uuid>.cfargotunnel.com`, allowing `80`/`443` to stay completely closed on the VPS.

---

## 5. Immutable Image Tagging & Release Hygiene
- Tag images with unique Git commit SHAs (e.g., `<registry>/<repo>:<git-sha>`) and deploy that exact tag or `@sha256:...` digest.
- Avoid relying solely on mutable `:latest`: a green deploy workflow cannot prove the VPS pulled the exact intended commit if the push step lagged or failed.
- Application images contain **code only** — never database rows, media volumes, or plaintext `.env` secrets.

---

## 6. Required Project `README.md` Sections
Whenever `compose-architect` scaffolds Compose files for a new project, also generate/update `README.md` with:
1. Compose files & responsibilities table (highlighting explicit `-f docker-compose.yml` first).
2. Local setup (`cp .env.example .env` or `sops-age` workflow) + Mode A & Mode B commands.
3. Build & registry push commands (SHA tagging recommendation).
4. Production Mode C (zero-VPS build, preflight check, `--no-deps --no-build --pull always --wait`) & Mode D commands.
5. Operations & safety (`logs`, health inspect, no `down -v`, no implicit `override`, backups).
6. CI/CD required secrets table (`SERVER_HOST`, `SERVER_USERNAME`, `SERVER_SSH_KEY`, `SERVER_PORT`, `PROJECT_PATH`, registry credentials if private).
