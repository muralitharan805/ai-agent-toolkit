---
name: cd-vps-docker-deploy
description: "Universal procedural skill for continuous deployment to remote VPS servers via GitHub Actions: Buildx image build-and-push with GHA caching and immutable git-SHA tagging, SSH rollout via appleboy/ssh-action using explicit 4-file Docker Compose v2 ordering, config validation, optional stateful mount preflight and sops-age host-side decrypt, health-wait rollouts (--no-deps --no-build --pull always --wait), and dangling image pruning. Triggered by 'cd:', 'vps-deploy:', 'deploy-workflow:', 'github-actions:', or '/cd-vps-docker-deploy'."
metadata:
  dependencies: "compose-architect, sops-age, ci-pr-quality-gates"
  framework_version: "GitHub Actions / Docker Compose v2.20+"
  last_verified_date: "2026-12-23"
---

# Continuous Deployment to VPS via Docker Compose Skill

## Purpose

Establishes a hardened **2-job CD pipeline** (`build-and-push` → `deploy`) for Node.js, Python, and Java services running on remote VPS hosts behind Docker Compose v2. Images are compiled strictly on GitHub Actions runners with Buildx caching and pushed under an immutable `${{ github.sha }}` tag; the VPS only pulls, validates, and rolls out the container with healthcheck verification and disk cleanup.

> **Scope Boundary:**
> - **PR quality gates, Compose syntax checks & Trivy scans** are owned by **`ci-pr-quality-gates`**.
> - **6-file Compose overlay layout & port/network rules** are owned by **`compose-architect`**.
> - **Encrypted runtime secrets (`*.enc.env`)** are owned by **`sops-age`**.

---

## Architecture & Tooling Matrix

- **Zero-VPS Compilation Pattern**: [references/zero-vps-compilation-pattern.md](references/zero-vps-compilation-pattern.md)
- **SSH Security & Deployment Key Hygiene**: [references/vps-ssh-security-and-key-hygiene.md](references/vps-ssh-security-and-key-hygiene.md)
- **Deploy Workflow Template**: [assets/deploy-workflow-template.yml](assets/deploy-workflow-template.yml)
- **GitHub Secrets Checklist**: [assets/github-secrets-checklist.md](assets/github-secrets-checklist.md)
- **Automated CLI Validator**: [scripts/audit_github_actions_workflow.py](scripts/audit_github_actions_workflow.py)
- **Evaluation Suite**: [evals/evals.json](evals/evals.json)

---

## 5-Phase Execution Workflow

### Phase 1: Project, Compose Topology & Branch Detection
1. Confirm the default production branch (`main` or `master`) and ensure `.github/workflows/` exists.
2. Verify all 4 production Compose layers exist per **`compose-architect`**:
   - `docker-compose.yml` (base service definition, **always first**)
   - `docker-compose.existing-infra.yml` (external shared DB/Redis networks)
   - `docker-compose.repo.yml` (interpolates `image: ${REGISTRY_IMAGE}:${IMAGE_TAG}`)
   - `docker-compose.prod.yml` (`restart: unless-stopped`, resource limits, logging, loopback/zero host port)
3. Identify the target service name (e.g., `app`), any stateful mount path (uploads/data), and whether host-side `sops-age` decryption is used.

### Phase 2: Scaffold Two-Job `deploy.yml` with Supply-Chain Controls
1. Copy [assets/deploy-workflow-template.yml](assets/deploy-workflow-template.yml) to `.github/workflows/deploy.yml`.
2. Enforce top-level safety controls:
   - `permissions: contents: read` (least privilege)
   - `concurrency:` with `cancel-in-progress: false` (never abort mid-rollout)
   - `workflow_dispatch:` (enables manual redeploys / SHA rollbacks)
   - Explicit `timeout-minutes` on both jobs (`build-and-push` and `deploy`)
   - Pin third-party actions (`actions/checkout`, `docker/*`, `appleboy/ssh-action`) to verified 40-char commit SHAs in production repositories.
3. Configure **`build-and-push`** job using `docker/setup-buildx-action`, `docker/login-action`, and `docker/build-push-action` with:
   - `cache-from: type=gha` and `cache-to: type=gha,mode=max`
   - Immutable tag `${{ secrets.REGISTRY_IMAGE }}:${{ github.sha }}` (never a mutable default tag in production).

### Phase 3: Remote VPS Rollout (Zero-VPS Compilation)
1. Use `appleboy/ssh-action@v1.0.3` (SHA-pinned in production) authenticated via dedicated Ed25519 key for non-root `deployer` user.
2. Inside the remote script (`set -eu`):
   ```bash
   cd "${{ secrets.PROJECT_PATH }}"
   git pull --ff-only origin "${{ github.ref_name }}"
   export IMAGE_TAG="${{ github.sha }}"

   COMPOSE_CMD="docker compose -f docker-compose.yml -f docker-compose.existing-infra.yml -f docker-compose.repo.yml -f docker-compose.prod.yml"
   $COMPOSE_CMD config --quiet
   $COMPOSE_CMD up -d --no-deps --no-build --pull always --wait --wait-timeout 180 app
   ```
3. Why each flag matters:
   - `-f docker-compose.yml` first guarantees base networks/volumes/healthchecks load cleanly before overrides.
   - `config --quiet` fails fast on broken YAML or missing `.env` vars before touching the running container.
   - `--no-deps` prevents accidentally recreating shared database/Redis containers.
   - `--no-build --pull always` enforces Zero-VPS compilation and forces registry fetch.
   - `--wait --wait-timeout 180` blocks CI until the container `healthcheck` reports healthy.

### Phase 4: Optional Stateful Mount Preflight, `sops-age` Decrypt & Disk Hygiene
1. **Stateful Mount Preflight (for uploads / persistent files)**:
   - Uncomment the preflight block in `deploy-workflow-template.yml` to inspect the running container's mount type (`volume` vs `bind`) and source path before replacing it, aborting on mismatch so existing user data is never silently shadowed by an empty mount.
2. **Optional `sops-age` Host-Side Runtime Secrets**:
   - If the service uses `sops-age`, decrypt `secrets/prod.enc.env` on the VPS into a `tmpfs` path (e.g., `/run/secrets/<app>/runtime.env`, mode `600`) using the host's root/deployer-owned age key file (`SOPS_AGE_KEY_FILE`) before `$COMPOSE_CMD up`. Never bake plaintext `.env` into Docker images.
3. **Server Disk Hygiene**:
   - Always finish with `docker image prune -f` to remove dangling layers from prior deployments without touching active images or volumes.

### Phase 5: Automated CLI Audit & Secrets Setup
1. Run the bundled validator:
   ```bash
   python3 infra/github-actions/cd-vps-docker-deploy/skills/scripts/audit_github_actions_workflow.py --path .github/workflows/deploy.yml --strict
   ```
2. Walk the user through [assets/github-secrets-checklist.md](assets/github-secrets-checklist.md) to configure `SERVER_*`, `PROJECT_PATH`, `REGISTRY_*`, and optional `SOPS_AGE_KEY_FILE` guidance plus GitHub `production` environment protection.

---

## Gotchas & Common Pitfalls

| Faulty / Anti-Pattern | Production Replacement | Why it Matters |
| :--- | :--- | :--- |
| **Server-Side Build on VPS** | Offload compilation to `build-and-push` + `--no-build --pull always` | Multi-stage compilation triggers OOM kills on 1–2 GB VPS instances. |
| **Mutable Image Tags in Prod** | Immutable **`${{ secrets.REGISTRY_IMAGE }}:${{ github.sha }}`** | Mutable tags break deterministic rollbacks and hide running commits. |
| **`cancel-in-progress: true` on Deploy** | **`cancel-in-progress: false`** | Canceling mid-SSH leaves half-updated containers or corrupted migrations. |
| **Incomplete `-f` Compose Order** | Explicit 4-file chain starting with **`-f docker-compose.yml`** and ending with **`-f docker-compose.prod.yml`** | Missing base or prod layer drops healthchecks, resource caps, or port locks. |
| **Omitting `--no-deps` / `--wait`** | **`--no-deps --no-build --pull always --wait --wait-timeout 180 <service>`** | Avoids restarting sibling services and fails CI if healthchecks never turn green. |
| **Silent Mount-Type Drift** | Optional `docker inspect` **volume vs bind preflight** | Recreating a bind-mounted uploads dir as a named volume hides live user files. |
| **Non-FF `git pull` on VPS** | **`git pull --ff-only origin ...`** | Fails loudly if someone hot-edited tracked files on the VPS instead of creating a merge commit. |
| **Missing `docker image prune -f`** | Append **`docker image prune -f`** post-rollout | Dangling layers gradually fill 100% of VPS disk and freeze Docker daemon. |
| **Missing `set -eu` / Root SSH** | **`set -eu`** + dedicated **`deployer`** user + Ed25519 key | Without `set -eu`, failed pulls/configs pass silently; root keys widen breach blast radius. |
| **Secrets Baked into Image** | Host-side **`sops-age` decrypt** to `tmpfs` (`chmod 600`) | Anyone pulling the image layer can extract leaked `.env` secrets. |
