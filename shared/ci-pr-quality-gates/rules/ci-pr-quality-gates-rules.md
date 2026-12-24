---
trigger: model_decision
description: "Enforces mandatory PR CI quality gates (lint, format, typecheck, unit/coverage, Testcontainers, dependency audit, GitLeaks, multi-mode Docker Compose config validation, offline --network none smoke test, Trivy scan), least-privilege workflow hygiene, frozen lockfiles, and immutable git-SHA image tagging."
framework_version: "GitHub Actions / Docker Compose v2.20+"
last_verified_date: "2026-12-23"
---

# CI Pull Request Quality Gates Standards

## Description
Enforces enterprise pull request continuous integration (CI) quality gates, least-privilege GitHub Actions workflow hygiene, deterministic frozen dependency installations, multi-mode Docker Compose v2 validation, offline container runtime smoke testing (`--network none`), Trivy vulnerability scanning, and immutable image versioning across Node.js, Python, and Java services. Multi-stage Dockerfile authoring (`USER node`/`appuser`, BuildKit cache mounts) is delegated to `dockerfile-builder`; VPS image promotion and SSH rollout are delegated to `cd-vps-docker-deploy`.

## Constraints

### 1. Mandatory Pull Request CI Quality Gate Pipeline
- Every pull request targeting the default branch MUST execute automated gates blocking merge on any failure:
  1. **Deterministic Install**: Frozen lockfile installation (`pnpm install --frozen-lockfile`, `uv sync --frozen`, or Maven/Gradle lockfile verification).
  2. **Lint & Format Check**: Rejects unlinted or unformatted diffs (ESLint/Prettier, Ruff, Checkstyle/SpotBugs).
  3. **Strict Type Check**: `tsc --noEmit`, `mypy --strict`, or strict compiler warnings-as-errors.
  4. **Unit Tests & Coverage**: Enforces ≥ 80% line and ≥ 75% branch coverage thresholds.
  5. **Integration Tests**: Runs real backing services via ephemeral Testcontainers.
  6. **Dependency Vulnerability Audit**: `pnpm audit --audit-level high`, `pip-audit`, or Maven/Gradle vulnerability scan.
  7. **Secret Scan**: GitLeaks diff scan (`--redact`) blocking committed keys, tokens, or plaintext `.env` files.
  8. **Multi-Mode Compose Validation**: Runs `docker compose ... config --quiet` across local existing-infra dev, standalone dev, and VPS prod overlay stacks.
  9. **CI Docker Build & Offline Smoke Test**: Builds the multi-stage image and verifies offline runtime execution via `docker run --rm --network none`.
  10. **Container Vulnerability Scan**: Trivy scan failing with non-zero exit code on `CRITICAL` or `HIGH` unpatched/fixable CVEs.
- Registry pushes and production deployments MUST execute strictly after merge to `main` (never from untrusted PR branches).

### 2. Least-Privilege Workflow & Supply-Chain Hygiene
- Every CI workflow MUST declare top-level `permissions: contents: read`, `workflow_dispatch:`, explicit `timeout-minutes` per job, and `concurrency:` with `cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}`.
- Floating action branch refs (such as `@master` or `@main`) are FORBIDDEN; pin third-party actions to verified full 40-character commit SHAs (automated via Dependabot/Renovate).

### 3. Multi-Mode Compose Validation & Offline Smoke Test
- Before running `config --quiet`, CI MUST copy `.env.example` to `.env` (placeholder values only — never production secrets).
- Every Compose validation invocation MUST list `-f docker-compose.yml` first, matching the `compose-architect` overlay contract.
- Every CI image build MUST run an offline smoke test (`docker run --rm --network none`) verifying the runtime entrypoint/package manager works with zero outbound network access (e.g., `-e COREPACK_ENABLE_NETWORK=0 --entrypoint pnpm` for Node.js).

### 4. Container Hardening Verification (Delegate Authoring to `dockerfile-builder`)
- Authoring multi-stage Dockerfiles and `.dockerignore` files MUST follow `dockerfile-builder`.
- CI audits MUST confirm built Dockerfiles use multi-stage builds, non-root `USER` (UID ≥ 1000), frozen installs, and exclude `.env*`, `.git`, and build artifacts via `.dockerignore`.

### 5. Immutable Image Versioning
- Production image tags MUST use immutable identifiers: full/short Git commit SHA (`${{ github.sha }}`) or formal semantic version (`v1.4.2`).
- Mutable release tags (such as the default unversioned tag, `main`, or `master`) are STRICTLY FORBIDDEN in production deployment manifests.

### 6. Automated Container Vulnerability Scanning (Trivy)
- CI MUST scan every built container image via Trivy with `--exit-code 1`, `--ignore-unfixed`, and `--severity CRITICAL,HIGH`.

## Examples

### 1. Multi-Mode Compose Check & Offline Smoke Test (`ci.yml` Excerpt)
```yaml
name: CI Quality Gates

on:
  pull_request:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: ci-${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  docker-check:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4 # Pin to 40-char commit SHA in production
      - name: Prepare placeholder env
        run: cp .env.example .env

      - name: Validate all 3 Compose modes
        run: |
          docker compose -f docker-compose.yml -f docker-compose.existing-infra.yml -f docker-compose.override.yml config --quiet
          docker compose -f docker-compose.yml -f docker-compose.shared.yml -f docker-compose.override.yml config --quiet
          docker compose -f docker-compose.yml -f docker-compose.existing-infra.yml -f docker-compose.repo.yml -f docker-compose.prod.yml config --quiet

      - name: Build CI image
        run: docker build -t app:ci-${{ github.sha }} .

      - name: Offline runtime smoke test (Node.js example)
        run: |
          docker run --rm --network none \
            -e COREPACK_ENABLE_NETWORK=0 \
            --entrypoint pnpm \
            app:ci-${{ github.sha }} --version

      - name: Scan image with Trivy
        run: |
          docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
            aquasec/trivy:0.58.1 image \
            --exit-code 1 --ignore-unfixed --severity CRITICAL,HIGH \
            app:ci-${{ github.sha }}
```

### 2. Deterministic Install Commands Across Runtimes
```bash
# Node.js
pnpm install --frozen-lockfile && pnpm audit --audit-level high

# Python
uv sync --frozen && uv run ruff check . && uv run mypy --strict .

# Java (Maven Wrapper)
./mvnw -B -ntp verify
```
