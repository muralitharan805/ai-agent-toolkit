# Key Rotation, Revocation, Recovery, Git Hygiene & Checklists

Operational lifecycle runbook for `sops` + `age` alongside `shared/code-quality-and-devex` GitLeaks gates.

---

## 1. Atomic Ciphertext Rotation & The Shell `>` Truncation Trap

**Never redirect shell `>` straight onto an existing live ciphertext file.** Bash executes redirection *before* starting `sops`/`age`, truncating the live file to `0` bytes even if `sops`/`age` fails on a typo, bad path, or missing key!

### 5-Step Atomic Rotation Checklist
1. **Backup first (preserving owner & mode):**
   ```bash
   sudo cp --preserve=mode,ownership secrets/prod.enc.env secrets/prod.enc.env.bak
   ```
2. **Stage to sibling `.new` file** on the same filesystem (same directory).
3. **Validate decrypt & byte/line count** before swapping (never print raw secret values!).
4. **Lock ownership & permissions before swap:**
   - Bare-metal ciphertext: `sudo chown root:my-app secrets/prod.enc.env.new && sudo chmod 0640 secrets/prod.enc.env.new`
   - Zero loose-permission window (`0644`)!
5. **Atomic POSIX rename + restart + verify + unattended reboot check:**
   ```bash
   sudo mv -f secrets/prod.enc.env.new secrets/prod.enc.env
   sudo systemctl restart my-app.service
   # Verify rotation via non-secret metadata (e.g. tokenLen= / keyCount= / /health)
   curl --silent http://127.0.0.1:<PORT>/health
   ```
   Test a cold unattended reboot after initial setup and major unit changes (`sudo reboot` on staging VPS or `incus restart <vm>`). Delete `.bak` only after verification succeeds.

---

## 2. Routine Key Operations

### A. Adding a Recipient (`sops updatekeys`)
1. Add the new `age1...` **public key** to `.sops.yaml`.
2. Re-wrap the file's data encryption key (DEK):
   ```bash
   SOPS_AGE_KEY_FILE=/path/to/existing-valid-key.txt sops updatekeys secrets/prod.enc.env
   ```
3. Commit updated `.sops.yaml` and `secrets/prod.enc.env`.

### B. Rotating the Internal DEK (`sops rotate --in-place`)
```bash
SOPS_AGE_KEY_FILE=/etc/sops/age/prod.txt sops rotate --in-place secrets/prod.enc.env
```
Generates a fresh AES-256-GCM DEK and re-encrypts values — does **NOT** change underlying passwords/API keys.

---

## 3. Compromised Key / Offboarding Revocation Runbook

> **Critical Reality:** Removing a public key from `.sops.yaml` + running `sops updatekeys` does **NOT** revoke secret values that the old key could already decrypt from past Git commits or cached files.

Execute in this **exact order**:
1. **Rotate Upstream Provider Credentials First:** DB passwords, API keys, JWT signing keys, webhook secrets, OAuth passphrases.
2. **Generate Replacement `age` Keypair:** Create `prod-v2.txt` (replace the offline recovery key too if exposed).
3. **Update `.sops.yaml`:** Remove compromised `age1...` key; add new `age1...` key.
4. **Update Values, Re-Wrap & Rotate DEK:** `sops edit`, then `sops updatekeys`, then `sops rotate --in-place`.
5. **Roll VPS / CI Secret Store:** Write `/etc/sops/age/prod.txt` (`0400 root:root`), re-decrypt `/run/secrets/<app>/app.env`, restart services, verify `/health`, and securely remove the old key.
6. **Purge Leaked Plaintext Git History (if plaintext was ever pushed):** Use `git-filter-repo` (never rely on `git rm` alone), force-push coordinated with the team, and re-run `gitleaks git`.

---

## 4. Offline Recovery Verification Drill
After initial setup and every `.sops.yaml` change:
```bash
SOPS_AGE_KEY_FILE=/secure/temp/recovery-key.txt \
  sops decrypt --input-type dotenv --output-type dotenv secrets/prod.enc.env | wc -l
```
Confirm exit code `0` and expected line count, then remove the temp recovery key from the workstation immediately.

---

## 5. Git Defense-in-Depth: `.gitattributes`, Index Blobs & GitLeaks

Companion to **`shared/code-quality-and-devex`** (Husky / `lint-staged` / `commitlint` / GitLeaks hooks):

1. **`.gitattributes` ([../assets/gitattributes.sops.template](../assets/gitattributes.sops.template)):**
   - Locks `eol=lf` + `merge=binary` on `*.enc.env` / `*.enc.yaml` / `*.enc.yml` / `*.enc.json` (prevents Windows CRLF breaking SOPS MAC checks and Git conflict markers corrupting ciphertext).
   - Marks `*.age`, `*.agekey`, `*.key`, `*.pem` as `binary`. Do **not** enable auto-decrypt `textconv` diff helpers.
2. **GitLeaks ([../assets/gitleaks.sops.toml.template](../assets/gitleaks.sops.toml.template)):**
   - Keep `[extend] useDefault = true` and explicit `age-secret-key` rule (`AGE-SECRET-KEY-1[0-9A-Z]{58}`).
   - Allowlist **only** `ENC\[AES256_GCM,data:[^\]]+\]` tokens inside `^secrets/.*\.enc\.(env|ya?ml|json)$` — never blanket-allowlist `\.env.*`.
   - CLI version note: GitLeaks v8.19+ uses `gitleaks git --staged --redact` (older v8 uses `gitleaks protect --staged --redact`).
3. **Working-Tree vs. Index-Blob Blind Spot:**
   - Any custom staged validator must inspect the **exact staged blob** (`git show :<repo_path>`), not the working tree file, to catch `git add --force env.bak`, disguised names (`env1`), or mixed plaintext inside `*.enc.*`.
4. **Clone-Day Hook Blind Spot:** `.git/hooks/` is never cloned from Git; pair local pre-commit hooks with mandatory CI GitLeaks scanning (**`ci-pr-quality-gates`**).

---

## 6. Upcoming Production Checklists (App Contracts, Backups & Migration)
- **Server vs. Browser Boundary (SSR / SPA):** Never expose backend secrets via client-bundled prefixes (`VITE_*`, `NEXT_PUBLIC_*`, Angular `environment.ts` bundled assets).
- **Zero-Downtime Rotations:** Use JWT `kid` dual-key overlap windows and graceful DB pool reload/dual-user credential swaps before dropping old credentials.
- **Log & Error-Tracker Redaction:** Redact authorization headers, cookies, connection strings, and tokens in structured loggers and Sentry/OTel hooks; verify rotation via length/count (`tokenLen=`), never values.
- **Encrypted Off-Site Backups:** Encrypt backups (`restic` / `age`) using **append-only** object-storage bucket keys so a compromised VPS cannot delete historical backups; rehearse cold restores on a disposable host.
- **Brownfield Plaintext VPS Migration:** Stand up encrypted `secrets/prod.enc.env` + `tmpfs` delivery in parallel, verify `/health` and reboot recovery, remove legacy plaintext `.env` files, and rotate every credential that previously lived in plaintext.
