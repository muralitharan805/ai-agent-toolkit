/**
 * CI PR Quality Gates Bootstrap Asset.
 *
 * Exports hardened GitHub Actions PR workflow YAML and minimal .dockerignore template.
 * Multi-stage Dockerfile authoring is delegated to the `dockerfile-builder` skill.
 */

/**
 * Hardened .dockerignore template excluding secrets, git history, and local build artifacts.
 */
export const dockerignoreTemplate = `
.git
.gitignore
node_modules
dist
build
coverage
.env
.env.*
!.env.example
secrets/*.plain*
*.log
npm-debug.log*
yarn-debug.log*
yarn-error.log*
.husky
`;

/**
 * Two-job GitHub Actions PR Quality Gates workflow YAML template.
 * Mirrors assets/pr-check-workflow-template.yml with least-privilege permissions,
 * multi-mode Compose validation, offline --network none smoke test, and Trivy scan.
 */
export const githubActionsCiWorkflowTemplate = `
name: CI PR Quality Gates

on:
  pull_request:
    branches: [main]
  push:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: ci-\${{ github.workflow }}-\${{ github.ref }}
  cancel-in-progress: \${{ github.ref != 'refs/heads/main' }}

jobs:
  quality-gates:
    name: Static Analysis, Tests & Security
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4 # Pin to verified 40-char commit SHA in production

      - name: Setup pnpm
        uses: pnpm/action-setup@v4 # Pin to verified 40-char commit SHA in production
        with:
          version: 11.1.3

      - name: Setup Node.js 22
        uses: actions/setup-node@v4 # Pin to verified 40-char commit SHA in production
        with:
          node-version: '22'
          cache: pnpm

      - name: Install dependencies (frozen lockfile)
        run: pnpm install --frozen-lockfile

      - name: Lint, format & strict typecheck
        run: |
          pnpm run lint
          pnpm run format:check
          pnpm run typecheck

      - name: Unit tests with coverage
        run: pnpm run test:cov

      - name: Integration tests (Testcontainers)
        run: pnpm run test:integration

      - name: Dependency vulnerability audit
        run: pnpm audit --audit-level high

      - name: Secret scan (GitLeaks)
        uses: gitleaks/gitleaks-action@v2 # Pin to verified 40-char commit SHA in production
        env:
          GITHUB_TOKEN: \${{ secrets.GITHUB_TOKEN }}

  docker-check:
    name: Compose Config, Image Build, Offline Smoke & Trivy
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4 # Pin to verified 40-char commit SHA in production

      - name: Prepare placeholder environment
        run: cp .env.example .env

      - name: Validate all 3 Docker Compose modes
        run: |
          docker compose -f docker-compose.yml -f docker-compose.existing-infra.yml -f docker-compose.override.yml config --quiet
          docker compose -f docker-compose.yml -f docker-compose.shared.yml -f docker-compose.override.yml config --quiet
          docker compose -f docker-compose.yml -f docker-compose.existing-infra.yml -f docker-compose.repo.yml -f docker-compose.prod.yml config --quiet

      - name: Build CI Docker image
        run: docker build -t app:ci-\${{ github.sha }} .

      - name: Offline runtime smoke test (Node.js)
        run: |
          docker run --rm --network none \\
            -e COREPACK_ENABLE_NETWORK=0 \\
            --entrypoint pnpm \\
            app:ci-\${{ github.sha }} --version

      - name: Scan image with Trivy (fail on CRITICAL/HIGH)
        run: |
          docker run --rm \\
            -v /var/run/docker.sock:/var/run/docker.sock \\
            aquasec/trivy:0.58.1 image \\
            --exit-code 1 \\
            --ignore-unfixed \\
            --severity CRITICAL,HIGH \\
            --format table \\
            app:ci-\${{ github.sha }}
`;
