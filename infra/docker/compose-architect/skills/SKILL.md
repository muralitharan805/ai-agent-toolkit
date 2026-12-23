---
name: compose-architect
description: "Designs multi-environment Docker Compose v2 setups for any Node.js/TypeScript, Python, or Java project using a 6-file modular topology (plus optional stateful-volume overlay), explicit -f Mode A/B/C/D deployment commands, healthcheck sequencing, zero-VPS registry pulls, immutable SHA tagging, safe mode switching, and an ops-ready README. Use when creating or auditing Docker Compose files for new or existing services."
compatibility: "Designed for Docker Engine & Docker Compose v2.20+ (requires !reset tag support) across Node.js/TS, Python, and Java projects."
metadata:
  dependencies: "dockerfile-builder, container-hardener, sops-age"
  framework_version: "Docker Compose v2.20+ / BuildKit"
  last_verified_date: "2026-12-23"
---

# Docker Compose Architect Skill (`compose-architect`)

Scaffolds production-grade, multi-environment **Docker Compose v2** orchestration for **Node.js/TypeScript, Python, or Java** projects — supporting standalone local dev, existing-infrastructure dev, VPS registry-pull production, and standalone production from **one base file plus explicit `-f` overlays**, accompanied by a clear operations `README.md`.

---

## Architecture & Tooling Matrix
- **Modular 6-File + Mode A/B/C/D Guide:** [references/modular-compose-topology-guide.md](references/modular-compose-topology-guide.md)
- **Healthcheck Sequencing Guide:** [references/container-healthcheck-and-ordering-guide.md](references/container-healthcheck-and-ordering-guide.md)
- **Automated CLI Validator:** [scripts/validate_docker_compose.py](scripts/validate_docker_compose.py)
- **Starter Templates (`assets/`):**
  - Base App: [assets/docker-compose.yml](assets/docker-compose.yml)
  - Local Dev Override: [assets/docker-compose.override.yml](assets/docker-compose.override.yml)
  - Production Hardening: [assets/docker-compose.prod.yml](assets/docker-compose.prod.yml)
  - Standalone Backing Infra: [assets/docker-compose.shared.yml](assets/docker-compose.shared.yml)
  - Existing External Infra: [assets/docker-compose.existing-infra.yml](assets/docker-compose.existing-infra.yml)
  - Remote Registry Pull (`!reset`): [assets/docker-compose.repo.yml](assets/docker-compose.repo.yml)
- **Verification Suite:** [evals/evals.json](evals/evals.json)

---

## Execution Workflow

### Phase 1: Stack & Infrastructure Discovery
1. Detect project stack, package manager, runtime port, debug port, health endpoint, and backing dependencies (PostgreSQL / `pgvector`, MySQL, MongoDB, Redis, queues):

| Stack Signal | Dev Command (`override`) | Default App / Debug Port | Runtime Healthcheck Probe (avoid assuming `wget`) |
| :--- | :--- | :--- | :--- |
| `package.json` (Node/TS: NestJS, Express, Strapi) | `pnpm run start:dev` (or framework dev script) | `3000` (Strapi `1337`) / `9229` | `node -e "fetch('http://127.0.0.1:'+(process.env.PORT||3000)+'/health/ready').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"` |
| `pyproject.toml` / `requirements.txt` (Python: FastAPI, Django) | `uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload` | `8000` / `5678` | `python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\",\"8000\")}/health/ready', timeout=3)"` |
| `pom.xml` / `build.gradle` (Java: Spring Boot) | `./gradlew bootRun` or `./mvnw spring-boot:run` | `8080` / `5005` | `wget --no-verbose --tries=1 --spider http://127.0.0.1:${PORT:-8080}/actuator/health \|\| exit 1` (verify binary exists in image) |

2. Remove unused backing services (do not leave idle Redis or DB containers running if the app does not require them — keep optional caches under `profiles: ["cache"]`).
3. Confirm whether the project uses plain `.env` (dev) or **`infra/sops-age`** encrypted secrets (`secrets/*.env.enc` decrypted on host into `/run/secrets/<app>/`) for production.

### Phase 2: Modular 6-File Compose Scaffolding (+ Optional 7th Overlay)
Generate all 6 files with **explicit `-f docker-compose.yml` first** in every command (never rely on implicit auto-merging of `docker-compose.override.yml`):
1. **`docker-compose.yml`** — Common app service (build context, image tag, `env_file`, dynamic loopback port mapping, internal bridge network, healthcheck, local persistent volumes if stateful).
2. **`docker-compose.override.yml`** — Local development ONLY: stack-specific hot-reload command, source bind mount (keep container `node_modules` / `.venv` / Gradle cache isolated), debug port, `NODE_ENV=development` (or Python/Java equivalent).
3. **`docker-compose.shared.yml`** — Standalone backing infra (e.g., PostgreSQL/pgvector, optional Redis profile) with named volumes, healthchecks, **unpublished DB port `5432`** (Compose network only, avoiding host port clashes), and `depends_on: condition: service_healthy` on `app`.
4. **`docker-compose.existing-infra.yml`** — Connects `app` to a pre-existing external Docker network (`${EXTERNAL_DB_NETWORK}`) without creating or restarting DB containers.
5. **`docker-compose.prod.yml`** — Production runtime (`restart: unless-stopped`, explicit CPU/memory limits tuned to the stack, `json-file` log rotation).
6. **`docker-compose.repo.yml`** — Sets `${REGISTRY_IMAGE}` (prefer immutable Git SHA tag or `@sha256:...` digest) and uses `build: !reset null` to disable local builds on registry-pull modes.
7. ***(Optional 7th overlay)* `docker-compose.prod-volumes.yml`** — Required ONLY when the app persists uploads/media/files on an existing external named volume on the VPS; pair with a preflight mount-check before replacing containers.

### Phase 3: Dynamic Ports, Secrets & Healthcheck Sequencing
- Bind ports dynamically and safely to loopback by default:
  `"${BIND_HOST:-127.0.0.1}:${HOST_PORT:-${PORT:-3000}}:${PORT:-3000}"`
- **Zero-Host-Port Option (Containerized Proxy / `cloudflared`):** When Nginx, Caddy, Traefik, or `cloudflared` runs as a container on the same Docker network, override with `ports: !reset []` in `docker-compose.prod.yml` / `docker-compose.existing-infra.yml` so zero host ports are published at all.
- Never bind `0.0.0.0:<PORT>:<PORT>` or bare `<PORT>:<PORT>` on public VPS hosts (Docker `iptables` DNAT rules fire before `UFW` input rules and bypass `UFW`!). Under Cloudflare Proxy DNS (`A` record), keep `app` off `0.0.0.0`, enable `Full (Strict)` SSL (Origin CA cert / Authenticated Origin Pulls), and lock origin `80`/`443` to Cloudflare IP ranges.
- Never hardcode passwords, API keys, or tokens. For encrypted VPS secrets, pair with `infra/sops-age` host-side decryption into `/run/secrets/<app>/` rather than `Dockerfile ARG/ENV`.
- Set `depends_on` with `condition: service_healthy` inside `docker-compose.shared.yml` (never bare `depends_on: [db]`, and never add DB `depends_on` inside base `docker-compose.yml` because `existing-infra` mode has no local DB service).

### Phase 4: Generate Operations `README.md` (Mode A / B / C / D)
Every generated project MUST include a concise `README.md` documenting:
- Compose file responsibility table (base + each overlay, noting **explicit `-f docker-compose.yml` first**).
- Exact **Mode A** (Standalone Dev), **Mode B** (Existing-Infra Dev with `docker network inspect`), **Mode C** (VPS Registry-Pull Prod with `up -d --no-deps --no-build --pull always --wait --wait-timeout 180 <service>`), and **Mode D** (Standalone Prod) commands.
- Safe mode switching rule: stop the current mode using its **exact `-f` file list** and `down` (**NEVER `down -v`** or `volume prune` on persistent data).
- Image build/push commands (preferring immutable Git SHA tags over mutable `:latest`) and required CI/CD secrets table if GitHub Actions is configured.

### Phase 5: Validate Before Finishing
1. Run Compose config validation across every active mode:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.shared.yml -f docker-compose.override.yml config --quiet
   ```
2. Run the bundled topology & security validator:
   ```bash
   python3 infra/docker/compose-architect/skills/scripts/validate_docker_compose.py --path . --strict
   ```
   *(After workspace sync, use `.agents/skills/compose-architect/scripts/validate_docker_compose.py`.)*

---

## Gotchas
- **Implicit `docker-compose.override.yml` Auto-Load Trap:** Running bare `docker compose up` on a VPS silently merges `docker-compose.override.yml` if present, mounting source code and forcing dev mode. Always invoke `-f docker-compose.yml ...` explicitly for every mode.
- **Mutable `:latest` Tag Drift:** Deploying `:latest` succeeds even when CI never pushed the newest commit. Tag and deploy immutable commit SHAs (`:<git-sha>`) or digests (`@sha256:...`).
- **`down -v` Data Loss:** Switching between Standalone (Mode A) and Existing-Infra (Mode B) with `down -v` destroys DB and upload volumes permanently. Always run `down` without `-v` using the previous mode's exact `-f` list.
- **DB `depends_on` in Base `docker-compose.yml`:** Declaring `depends_on: postgres` in the base file breaks Mode B/C (`existing-infra`), where no `postgres` service exists in the Compose project. Keep `depends_on: postgres` exclusively inside `docker-compose.shared.yml`.
- **Missing Healthcheck Binary (`wget` / `curl`):** Minimal Python (`slim`), Java Alpine/distroless, and Node slim images often lack `wget` or `curl`. Match the probe binary to the runtime image (`node -e fetch`, `python -c urllib`, or Actuator).
- **Stateful Volume / Bind-Mount Drift on Replace:** Replacing a production container that has uploads/media without checking whether it currently mounts a named volume vs. host bind mount risks stranding data. Run a read-only mount preflight before `up -d`.
- **Exposing Database Port `5432` to Host:** Publishing DB ports in `docker-compose.shared.yml` causes port collisions across local projects and unnecessary host exposure. Leave DB ports internal to the Compose network unless explicitly needed on `127.0.0.1`.
- **Docker `iptables` Bypasses `UFW` (`0.0.0.0` / Bare `PORT:PORT`):** Publishing `3000:3000` or `0.0.0.0:3000:3000` exposes containers directly on the public VPS IP even when `UFW deny 3000` is active. Bind strictly to `127.0.0.1` (host reverse proxy) or remove host publishing entirely with `ports: !reset []` (containerized reverse proxy / `cloudflared` sharing a Docker network).
- **Hardcoded Secrets & Plaintext `env_file:` on Prod:** Keep `.env` gitignored/dockerignored; for production VPS deployments requiring encryption at rest in Git, combine with `infra/sops-age`.
- **Old Compose v2 `!reset` Error:** Older Compose v2 versions do not recognize `!reset null` in `docker-compose.repo.yml`. Require Compose v2.20+ (or verify with `docker compose version`).
