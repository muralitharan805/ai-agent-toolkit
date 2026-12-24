# Zero-VPS Compilation Deployment Pattern

## Overview
Compiling Node.js/TypeScript, Python native wheels, or Java/Maven projects directly on low-RAM VPS servers (1–2 GB droplets) frequently exhausts memory, causing swap thrashing, OOM kills, and production downtime.

The **Zero-VPS Compilation Pattern** splits deployment into two jobs:
1. **`build-and-push` (GitHub Actions runner):** Compiles via Buildx with GitHub Actions cache (`type=gha`) and pushes an immutable `:${{ github.sha }}` image tag to the container registry.
2. **`deploy` (Target VPS via SSH):** Pulls that exact immutable digest, validates merged Compose config, verifies stateful mounts if configured, optionally decrypts `sops-age` secrets into `tmpfs`, rolls out only the target service with healthcheck wait, and prunes dangling layers.

---

## 1. CI Build & Push Phase (`build-and-push` Job)

- Uses `docker/setup-buildx-action`, `docker/login-action`, and `docker/build-push-action` (pin full 40-char commit SHAs in production).
- Reuses layer cache via `cache-from: type=gha` and `cache-to: type=gha,mode=max`.
- Pushes strictly immutable tags: `${{ secrets.REGISTRY_IMAGE }}:${{ steps.meta.outputs.image_tag }}` (commit SHA, never a mutable rolling tag).
- `docker-compose.repo.yml` must interpolate:
  ```yaml
  services:
    app:
      image: ${REGISTRY_IMAGE}:${IMAGE_TAG}
  ```

---

## 2. Remote VPS Execution Phase (`deploy` Job)

```bash
set -eu
APP_SERVICE="app"
cd "$PROJECT_DIR"
git pull --ff-only origin main

export IMAGE_TAG="<40-char-commit-sha>"
COMPOSE_CMD="docker compose -f docker-compose.yml -f docker-compose.existing-infra.yml -f docker-compose.repo.yml -f docker-compose.prod.yml"

# Fail fast on broken YAML or missing env interpolation
$COMPOSE_CMD config --quiet

# Zero-VPS rollout: pull immutable image, keep shared DB/Redis untouched, wait for healthcheck
$COMPOSE_CMD up -d --no-deps --no-build --pull always --wait --wait-timeout 180 "$APP_SERVICE"

# Prune dangling layers from prior deployments
docker image prune -f
```

---

## 3. Optional Stateful Mount Preflight

For services storing persistent files (e.g., CMS uploads, user attachments), inspect the running container's mount before recreating it:
- If the live mount is a `volume`, append the stateful volume overlay (`-f docker-compose.prod-volumes.yml`).
- If the live mount is a `bind`, verify both host source directories exist and `realpath -e` matches the proposed Compose config JSON.
- Abort with non-zero exit code if the existing mount type drifts unexpectedly — preventing silent replacement with an empty mount.

---

## 4. Optional `sops-age` Host-Side Decrypt Hook

When managing secrets with **`sops-age`**:
1. Commit only `secrets/prod.enc.env` (never plaintext `.env`).
2. Keep the age private key on the VPS (`chmod 600 ~/.config/sops/age/prod.txt`).
3. Decrypt to `tmpfs` (`/run/secrets/<app>/runtime.env`, mode `600`) immediately before `$COMPOSE_CMD up`.

---

## 5. Server Disk Hygiene

Each deployment replaces image references and leaves previous layers dangling. Appending `docker image prune -f` removes only untagged dangling images (active containers and named volumes remain untouched) and prevents gradual disk exhaustion.
