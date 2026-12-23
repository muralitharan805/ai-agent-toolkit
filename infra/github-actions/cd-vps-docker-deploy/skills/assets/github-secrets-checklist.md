# GitHub Repository Deployment Secrets Checklist

Configure these secrets under **Settings > Secrets and variables > Actions > New repository secret** (prefer placing production secrets inside a protected GitHub **`production`** Environment with required reviewers):

## 1. Mandatory VPS SSH Secrets

| Secret Name | Required | Description | Example |
| :--- | :--- | :--- | :--- |
| `SERVER_HOST` | Yes | Target VPS public IP or DNS hostname | `203.0.113.195` |
| `SERVER_USERNAME` | Yes | Non-root deployment user in `docker` group | `deployer` |
| `SERVER_SSH_KEY` | Yes | Dedicated Ed25519 private key (`id_ed25519`) | `-----BEGIN OPENSSH PRIVATE KEY-----...` |
| `SERVER_PORT` | Yes | SSH port (workflow defaults to `22` if unset) | `22` or `2222` |
| `PROJECT_PATH` | Yes | Absolute repo directory path on the VPS | `/home/deployer/my-app` |

## 2. Container Registry (`build-and-push`) Secrets

| Secret Name | Required | Description | Example |
| :--- | :--- | :--- | :--- |
| `REGISTRY_USERNAME` | Yes | Registry username or bot account | `my-org-ci` |
| `REGISTRY_TOKEN` | Yes | Least-privilege PAT / robot token (push + pull scope only) | `dckr_pat_...` / `ghp_...` |
| `REGISTRY_IMAGE` | Yes | Fully qualified image repo name (no tag suffix) | `ghcr.io/my-org/my-app` or `my-org/my-app` |

## 3. Optional `sops-age` Runtime Secrets Hygiene

- **Recommended (host-side key):** Keep the decryption age private key strictly on the VPS at `/home/deployer/.config/sops/age/prod.txt` (`chmod 600`) and decrypt `secrets/prod.enc.env` into a `tmpfs` path (`/run/secrets/<app>/runtime.env`) during deploy. No age private key is needed in GitHub Secrets.
- **Alternative (CI-side decrypt only if strictly required):** Store `SOPS_AGE_KEY` as a scoped `production` environment secret and never echo or persist it in build artifacts or Docker layers.
