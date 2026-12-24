# CI PR Quality Gates & Container Verification Reference

## Overview
This reference provides the deep implementation runbook for **`ci-pr-quality-gates`**: mandatory pull request CI gates, multi-runtime deterministic installs, multi-mode Docker Compose v2 validation, offline container runtime smoke tests (`--network none`), Trivy scanning, and immutable image tagging.

> Multi-stage Dockerfile authoring (`USER node`/`appuser`, BuildKit cache mounts, `.dockerignore`) lives in **`dockerfile-builder`**. VPS build-push and SSH deployment live in **`cd-vps-docker-deploy`**.

---

## 1. Two-Job Pull Request Pipeline Architecture

Splitting static/test checks and container checks into parallel jobs gives fast developer feedback while capping runner minutes via explicit `timeout-minutes`:

```
[PR Opened / Updated targeting main]
        │
        ├─► Job 1: quality-gates (timeout-minutes: 15, permissions: contents: read)
        │     ├─ Frozen install         (pnpm --frozen-lockfile / uv --frozen / mvn -B)
        │     ├─ Lint & format check    (ESLint+Prettier / Ruff / Checkstyle)
        │     ├─ Strict type check      (tsc --noEmit / mypy --strict / javac -Werror)
        │     ├─ Unit tests + coverage  (≥ 80% line, ≥ 75% branch)
        │     ├─ Integration tests      (Testcontainers: real Postgres/Redis)
        │     ├─ Dependency audit       (pnpm audit / pip-audit / OWASP check)
        │     └─ Secret scan            (GitLeaks diff scan with --redact)
        │
        └─► Job 2: docker-check (timeout-minutes: 30)
              ├─ cp .env.example .env   (placeholder values only)
              ├─ Compose config --quiet (ALL 3 modes: existing-infra, shared, prod)
              ├─ Docker build           (tagged app:ci-${{ github.sha }})
              ├─ Offline smoke test     (docker run --rm --network none ...)
              └─ Trivy image scan       (--exit-code 1 --severity CRITICAL,HIGH)
        │
        ▼
[All PR Gates Green] ──► Merge to main ──► Hand off to cd-vps-docker-deploy
```

---

## 2. Multi-Runtime Verification Matrix

| Gate | Node.js / TypeScript | Python (`uv`) | Java (Maven / Gradle) |
| :--- | :--- | :--- | :--- |
| **Frozen Install** | `pnpm install --frozen-lockfile` | `uv sync --frozen` | `./mvnw -B -ntp dependency:resolve` |
| **Lint & Format** | `pnpm run lint && pnpm run format:check` | `uv run ruff check . && uv run ruff format --check .` | `./mvnw -B checkstyle:check` |
| **Type Check** | `pnpm run typecheck` | `uv run mypy --strict .` | Compile with `-Werror` |
| **Unit + Coverage** | `pnpm run test:cov` | `uv run pytest --cov --cov-fail-under=80` | `./mvnw -B test` (JaCoCo gate) |
| **Dependency Audit** | `pnpm audit --audit-level high` | `pip-audit` | OWASP Dependency-Check |
| **Offline Smoke** | `docker run --rm --network none -e COREPACK_ENABLE_NETWORK=0 --entrypoint pnpm app:ci-${{ github.sha }} --version` | `docker run --rm --network none --entrypoint python app:ci-${{ github.sha }} -c "import sys; print(sys.version)"` | `docker run --rm --network none --entrypoint java app:ci-${{ github.sha }} -version` |

---

## 3. Multi-Mode Docker Compose Validation

A green dev overlay does not guarantee the production overlay parses cleanly. Validate all 3 modes with `-f docker-compose.yml` **first** (matching `compose-architect`):

```bash
cp .env.example .env

# Mode A: Local dev attaching to existing shared database/redis network
docker compose \
  -f docker-compose.yml \
  -f docker-compose.existing-infra.yml \
  -f docker-compose.override.yml \
  config --quiet

# Mode B: Standalone local dev with bundled backing infrastructure
docker compose \
  -f docker-compose.yml \
  -f docker-compose.shared.yml \
  -f docker-compose.override.yml \
  config --quiet

# Mode C/D: VPS production overlay
docker compose \
  -f docker-compose.yml \
  -f docker-compose.existing-infra.yml \
  -f docker-compose.repo.yml \
  -f docker-compose.prod.yml \
  config --quiet
```

---

## 4. Offline Runtime Smoke Testing (`--network none`)

Running the freshly built image with `--network none` catches subtle runtime failures before deployment:
- Corepack attempting to download `pnpm` from the npm registry at container start (`COREPACK_ENABLE_NETWORK=0` exposes this immediately).
- Missing bundled shared libraries, CA certs, or entrypoint binary permissions under the non-root `USER`.
- Accidental runtime `pip`/`npm` fetches during startup.

---

## 5. Supply-Chain Hygiene & Trivy Scanning

1. **Top-Level Permissions**: Always set `permissions: contents: read` so PR jobs cannot mutate repository state or packages.
2. **Pin Third-Party Actions**: Never reference mutable branches (`@master`, `@main`). Pin actions to verified full 40-character commit SHAs and update them via Dependabot/Renovate.
3. **Trivy Container Scan**:
   ```bash
   # Pin Trivy image by digest (@sha256:...) in production CI
   docker run --rm \
     -v /var/run/docker.sock:/var/run/docker.sock \
     aquasec/trivy:0.58.1 image \
     --exit-code 1 \
     --ignore-unfixed \
     --severity CRITICAL,HIGH \
     --format table \
     app:ci-${{ github.sha }}
   ```

---

## 6. Immutable Image Versioning

1. **Continuous Deployment Tag**: `${{ secrets.REGISTRY_IMAGE }}:${{ github.sha }}` (or `sha-<short>`).
2. **Release Milestone Tag**: Formal semantic version tag (`v2.4.1`) attached alongside the SHA tag.
3. **Immutability Enforcement**: Enable tag immutability on your container registry (GHCR, ECR, Artifact Registry) so existing tags cannot be overwritten.
4. **No Mutable Production Tags**: Never deploy rolling unversioned tags that obscure which Git commit is running on the VPS.
