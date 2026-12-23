# VPS SSH Security & Deployment Key Hygiene

## Overview
Automated continuous deployment from GitHub Actions to a remote VPS requires authenticating over SSH without human intervention while minimizing blast radius across workflow permissions, SSH accounts, registry tokens, and secret files.

---

## 1. Dedicated Deployment Key Generation
Always generate a dedicated Ed25519 SSH key pair specifically for automated CI deploys. Never reuse personal developer keys:

```bash
ssh-keygen -t ed25519 -C "github-actions-deploy-key" -f ~/.ssh/github_actions_deploy -N ""
```

---

## 2. Server-Side Installation & Permission Hardening
1. Append the public key to the dedicated non-root user's `authorized_keys`:
   ```bash
   cat ~/.ssh/github_actions_deploy.pub >> ~/.ssh/authorized_keys
   ```
2. Lock down SSH directory and file permissions:
   ```bash
   chmod 700 ~/.ssh
   chmod 600 ~/.ssh/authorized_keys
   ```
3. Use a dedicated unprivileged account (never `root`):
   ```bash
   sudo useradd -m -s /bin/bash deployer
   sudo usermod -aG docker deployer
   ```
4. Protect tracked files on the VPS so `git pull --ff-only` succeeds cleanly without accidental server-side edits.

---

## 3. GitHub Actions Workflow & Environment Controls
- Set top-level `permissions: contents: read`.
- Set `concurrency:` with `cancel-in-progress: false` so queued merges never interrupt an active rollout.
- Set explicit `timeout-minutes` on both `build-and-push` and `deploy` jobs.
- Place `deploy` inside a GitHub **`production`** Environment (optionally with required reviewers and branch restriction to `main`).
- Pin third-party actions (`appleboy/ssh-action`, `docker/*`, `actions/checkout`) to verified 40-character commit SHAs in production repositories.

---

## 4. GitHub Repository Secrets Mapping
Store credentials exclusively under **GitHub > Settings > Secrets and variables > Actions** (or the `production` environment):

| Secret Name | Category | Description | Example |
| :--- | :--- | :--- | :--- |
| `SERVER_HOST` | SSH | Public IP or DNS hostname of target VPS | `198.51.100.42` |
| `SERVER_USERNAME` | SSH | Dedicated non-root account name | `deployer` |
| `SERVER_SSH_KEY` | SSH | Private Ed25519 deploy key | `-----BEGIN OPENSSH PRIVATE KEY-----...` |
| `SERVER_PORT` | SSH | SSH port (default `22`) | `22` or `2222` |
| `PROJECT_PATH` | SSH | Absolute path where repo is cloned | `/home/deployer/my-app` |
| `REGISTRY_USERNAME` | Registry | Registry user or bot account | `my-org-ci` |
| `REGISTRY_TOKEN` | Registry | Least-privilege push/pull token | `dckr_pat_...` |
| `REGISTRY_IMAGE` | Registry | Image repo name (no tag) | `ghcr.io/my-org/my-app` |

> For encrypted runtime app secrets, prefer host-side `sops-age` decryption from `secrets/prod.enc.env` to `/run/secrets/<app>/runtime.env` (`chmod 600`) so age private keys never need to leave the VPS.
