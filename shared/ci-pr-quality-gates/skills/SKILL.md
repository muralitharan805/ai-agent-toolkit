---
name: ci-pr-quality-gates
description: "Enforces mandatory pull request CI quality gates across Node.js, Python, and Java services: lint, format, strict typecheck, unit/coverage, Testcontainers, dependency audit, GitLeaks secret scan, multi-mode Docker Compose config validation, offline container runtime smoke test (--network none), Trivy vulnerability scanning, and immutable git-SHA image tagging. Triggered by 'ci:', 'pr-check:', 'ci-gates:', 'trivy:', 'build-pipeline:', or '/ci-pr-quality-gates'."
metadata:
  dependencies: "dockerfile-builder, code-quality-and-devex, compose-architect"
  framework_version: "GitHub Actions / Docker Compose v2.20+"
  last_verified_date: "2026-12-23"
---

# CI Pull Request Quality Gates Skill

## Overview

This skill defines the mandatory **Pull Request CI Quality Gates** for Node.js, Python, and Java repositories using GitHub Actions and Docker Compose v2. Every PR must pass static checks, tests, security scans, multi-mode Compose validation, a CI container build, an offline runtime smoke test (`--network none`), and a Trivy vulnerability scan before merge.

> **Scope Boundary (Avoid Duplication):**
> - **Multi-stage Dockerfile authoring** (`USER node`/`appuser`, BuildKit cache mounts, layer caching, `.dockerignore`) is owned by **`dockerfile-builder`**.
> - **Pre-commit hooks & local linters** (Husky, lint-staged, GitLeaks local hook) are owned by **`code-quality-and-devex`**.
> - **6-file Compose topology** (`docker-compose.yml` + overlays) is owned by **`compose-architect`**.
> - **VPS Build-Push & SSH Rollout** is owned by **`cd-vps-docker-deploy`**.

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                       Mandatory CI Pull Request Pipeline                        │
│                                                                                 │
│  [Job 1: quality-gates] (permissions: contents: read, timeout-minutes: 15)      │
│    1. Frozen install     ──► pnpm --frozen-lockfile / uv --frozen / mvn -B      │
│    2. Static analysis    ──► Lint + Format check + Strict typecheck             │
│    3. Tests & coverage   ──► Unit (≥80% line / ≥75% branch) + Testcontainers    │
│    4. Security & secrets ──► Dependency audit + GitLeaks diff scan              │
│                                                                                 │
│  [Job 2: docker-check]  (timeout-minutes: 30)                                   │
│    5. Compose syntax     ──► config --quiet across ALL 3 Compose modes          │
│    6. CI image build     ──► Build via dockerfile-builder multi-stage target    │
│    7. Offline smoke test ──► docker run --rm --network none <runtime check>     │
│    8. Trivy image scan   ──► --exit-code 1 --severity CRITICAL,HIGH             │
│                                                                                 │
│  [Post-Merge Only (main)] ──► Hand off immutable :${{ github.sha }} to CD       │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## 5-Phase Execution Guide

### Phase 1: Workflow Hygiene & Static Analysis Gates
1. **Least-Privilege Workflow Controls**:
   - Declare top-level `permissions: contents: read`, `workflow_dispatch:`, explicit `timeout-minutes` per job, and `concurrency:` with `cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}`.
   - Pin third-party GitHub Actions to verified full 40-character commit SHAs in production repositories (managed via Dependabot/Renovate).
2. **Deterministic Frozen Installs & Static Gates**:
   - **Node.js**: `pnpm install --frozen-lockfile`, `pnpm run lint`, `pnpm run format:check`, `pnpm run typecheck`.
   - **Python**: `uv sync --frozen`, `ruff check .`, `ruff format --check .`, `mypy --strict .`.
   - **Java**: `./mvnw -B -ntp checkstyle:check spotbugs:check` (or `./gradlew --no-daemon check`).

### Phase 2: Testing Verification & Coverage Thresholds
1. **Unit Tests & Coverage**:
   - Enforce `≥ 80%` line and `≥ 75%` branch coverage (e.g., `pnpm run test:cov`, `pytest --cov --cov-fail-under=80`, `./mvnw -B test`).
2. **Containerized Integration Tests**:
   - Validate real database/cache contracts using ephemeral PostgreSQL/Redis containers via Testcontainers (not mocked SQL clients).

### Phase 3: Dependency Audits & Secret Leak Prevention
1. **Dependency Vulnerability Scanning**:
   - **Node.js**: `pnpm audit --audit-level high`
   - **Python**: `pip-audit` (or `uv export --frozen | pip-audit -r /dev/stdin`)
   - **Java**: OWASP Dependency-Check or Gradle/Maven vulnerability audit plugin.
2. **PR Secret Scanning**:
   - Run GitLeaks across the PR commit range with `--redact` to block leaked keys, tokens, or plaintext `.env` files.

### Phase 4: Multi-Mode Compose Validation & Offline Runtime Smoke Test
1. **Prepare Placeholder Env**:
   - Copy `.env.example` to `.env` inside the runner before running Compose validation (never use real secrets in PR CI).
2. **Validate All 3 Compose Modes (`config --quiet`)**:
   - Always pass `-f docker-compose.yml` **first** to match `compose-architect`:
     ```bash
     # Mode A: Local dev with shared existing infrastructure
     docker compose -f docker-compose.yml -f docker-compose.existing-infra.yml -f docker-compose.override.yml config --quiet
     # Mode B: Standalone local dev with bundled backing services
     docker compose -f docker-compose.yml -f docker-compose.shared.yml -f docker-compose.override.yml config --quiet
     # Mode C/D: VPS production overlay
     docker compose -f docker-compose.yml -f docker-compose.existing-infra.yml -f docker-compose.repo.yml -f docker-compose.prod.yml config --quiet
     ```
3. **CI Docker Build (delegates Dockerfile design to `dockerfile-builder`)**:
   - Build locally in the runner tagged with the commit SHA: `docker build -t app:ci-${{ github.sha }} .`.
4. **Offline Runtime Smoke Test (`--network none`)**:
   - Prove the built image works offline with zero accidental runtime package downloads (e.g., Corepack fetching pnpm or runtime pip/mvn downloads):
     - **Node.js**: `docker run --rm --network none -e COREPACK_ENABLE_NETWORK=0 --entrypoint pnpm app:ci-${{ github.sha }} --version`
     - **Python**: `docker run --rm --network none --entrypoint python app:ci-${{ github.sha }} -c "import sys; print(sys.version)"`
     - **Java**: `docker run --rm --network none --entrypoint java app:ci-${{ github.sha }} -version`

### Phase 5: Trivy Vulnerability Gate & Immutable Promotion
1. **Scan Built Container Image with Trivy**:
   - Block merge on unpatched OS/library CVEs: `--exit-code 1 --ignore-unfixed --severity CRITICAL,HIGH`.
2. **Immutable Versioning & CD Handoff**:
   - Tag release candidates strictly with `${{ github.sha }}` (or SemVer on release tags).
   - Never push mutable tags from pull requests; promote images strictly on merge to `main` via **`cd-vps-docker-deploy`**.

---

## Authoritative References & Assets

- **Deep Architecture Guide**: Read [references/cicd-pipelines-and-docker-builds.md](references/cicd-pipelines-and-docker-builds.md) for pipeline architecture, multi-runtime matrix, Trivy scanning, and immutable tagging.
- **Ready-to-Copy Workflow Template**: Copy [assets/pr-check-workflow-template.yml](assets/pr-check-workflow-template.yml) to `.github/workflows/ci.yml` and replace action placeholders with pinned SHAs.
- **TypeScript Bootstrap Asset**: Inspect [assets/cicd-build-infrastructure-bootstrap.template.ts](assets/cicd-build-infrastructure-bootstrap.template.ts) for programmatic scaffolding templates (delegating Dockerfile design to `dockerfile-builder`).
- **CLI Auditor Tool**: Run `python3 shared/ci-pr-quality-gates/skills/scripts/audit_cicd_infrastructure.py --strict --json .` ([scripts/audit_cicd_infrastructure.py](scripts/audit_cicd_infrastructure.py)) to verify multi-stage Dockerfiles, non-root `USER`, frozen installs, Trivy, Compose validation, offline smoke test, and SHA tags.
- **Evaluation Suite**: Review [evals/evals.json](evals/evals.json) for objective verification test cases.

---

## Gotchas & Pitfalls

| Category | Anti-Pattern (Brittle / Risky) | Production Standard | Architectural Risk |
| :--- | :--- | :--- | :--- |
| **Workflow Permissions** | Default broad `GITHUB_TOKEN` permissions | Top-level **`permissions: contents: read`** | Compromised PR action can push code or mutate releases. |
| **Compose Overlay Order** | Omitting `-f docker-compose.yml` or validating only dev | Validate **all 3 modes** starting with **`-f docker-compose.yml`** | Broken prod overlay YAML slips past green PRs and halts deploy. |
| **Hidden Runtime Downloads** | Assuming built image starts cleanly offline | **`docker run --rm --network none`** smoke test (`COREPACK_ENABLE_NETWORK=0`) | Air-gapped/restricted VPS boot fails fetching Corepack/packages. |
| **Mutable Action/Image Refs** | Using floating branch refs (`@master`) or mutable tags | **Full commit SHA pins** for actions & **`${{ github.sha }}`** for images | Supply-chain tampering and non-reproducible rollbacks. |
| **Missing Job Timeouts** | Relying on GitHub's 6-hour default timeout | Explicit **`timeout-minutes: 15` / `30`** per job | Hung tests/builds burn CI minutes and stall PR queues. |
| **Dependency Install** | Running unflagged `pnpm install` / `pip install` in CI | **`pnpm install --frozen-lockfile`** / **`uv sync --frozen`** | Silent lockfile drift and non-deterministic builds. |
| **Dockerfile Sprawl** | Duplicating custom Dockerfiles in CI skill docs | Delegate authoring to **`dockerfile-builder`** + audit via script | Divergent `USER`, base images, and layer caching standards. |
| **Unscanned Images** | Pushing/merging container without CVE scan | **Trivy** blocking on `CRITICAL,HIGH` (`exit-code: '1'`) | Known RCE vulnerabilities promoted to production VPS. |
