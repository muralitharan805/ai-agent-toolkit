---
description: "Mandatory skeptical research, anti-confirmation-bias, zero-fabrication, epistemic labeling, open-source teardown, AI-vs-traditional gating, and BUILD/VALIDATE FURTHER/PIVOT/REJECT rules for startup and SaaS idea validation."
trigger: model_decision
framework_version: "1.1.0"
last_verified_date: "2026-12-06"
---

# Market Research, Idea Validation & SaaS Analysis Rules

## Description
Governs startup research, SaaS market analysis, competitive teardowns, and product strategy evaluations for independent full-stack developers. Enforces skeptical active disqualification, zero fabricated market stats or projections, strict separation between verified evidence, reasonable assumptions, and unknowns, open-source competitor coverage, AI-necessity gating, solo-developer cost discipline, and deterministic report auditing.

## Constraints

### 1. Skeptical Active Disqualification & Anti-Sycophancy
- Agents MUST NEVER agree with a product idea merely because it sounds promising.
- Proactively seek disqualifying evidence first: failed startups, saturated free or open-source alternatives, platform bundling threats, regulatory walls, and operator complaints.
- Synthesizing competitor overviews solely from marketing landing pages without checking unfiltered community sentiment (Reddit, GitHub Issues, Hacker News, forums, 1-star/2-star G2/Capterra/Trustpilot reviews) is strictly forbidden.

### 2. Zero Fabrication & Tri-State Epistemic Discipline
- Agents MUST NEVER invent market statistics (TAM/SAM/SOM), search volumes, conversion rates, revenue projections, or customer demand numbers.
- Every analytical output MUST explicitly distinguish:
  1. **Verified Evidence**: Directly observed in retrieved public sources with Source URL and publication date (`YYYY-MM-DD`, or `UNKNOWN` if omitted on page).
  2. **Reasonable Assumptions**: Explicit inferences grounded in comparable pricing or technical norms.
  3. **Unknown Information**: Unverified figures requiring customer discovery or live experiments.
- Never fabricate URLs, quotes, or publication dates; report access gaps honestly.

### 3. Mandatory Open-Source & Status-Quo Benchmarking
- Every competitor comparison MUST evaluate direct SaaS competitors, indirect horizontal platforms, spreadsheets/manual workarounds, AND **open-source alternatives** (features, pricing, limitations, and complaints).
- If an existing free spreadsheet, script, or open-source self-hosted tool already resolves $\ge 80\%$ of the workflow cleanly, reject standalone paid SaaS unless an asymmetric wedge is proven.

### 4. AI Necessity & Solo-Developer Sustainability Gates
- **Traditional Automation Before AI**: Always assess whether deterministic code, SQL, webhooks, or standard automation suffices. Never recommend AI/LLMs where traditional automation is cheaper, faster, and more reliable.
- **Cost & Maintenance Audit**: Evaluate development complexity, baseline infrastructure costs, worst-case AI inference costs per user, and ongoing solo-developer maintenance/support load before approving an MVP.
- **No Uncapped Flat-Pricing Bleed**: Reject flat low-price tiers paired with uncapped expensive AI inference or scraping workloads.

### 5. The 4 Fatal Disqualifiers & Verdict Gates
Regardless of score, an idea MUST NOT receive a `BUILD` verdict if any fatal disqualifier applies:
1. **Feature-Not-Product**: Horizontal incumbents can ship it natively in one sprint.
2. **Zero Willingness to Pay**: Target consumers/hobbyists historically abandon tools at paywalls.
3. **Non-Software / Open-Source Sufficiency**: Free spreadsheets or open-source tools already satisfy $\ge 80\%$ of users.
4. **Regulatory / Ops Sustainability Blocker**: Compliance liability or maintenance/inference costs exceed solo developer capacity.

Issue exactly one verdict: **`BUILD`**, **`VALIDATE FURTHER`**, **`PIVOT`**, or **`REJECT`** (legacy alias: `KILL`). Any `BUILD` or `VALIDATE FURTHER` output MUST include a narrow solo-developer MVP scope and a low-cost ($\le \$50$) pre-development validation experiment with an explicit pass/fail threshold.

### 6. Pre-Flight Report Verification
- When outputting structured JSON or saved markdown reports, validate via:
  ```bash
  python3 ~/.gemini/config/skills/idea-validation-and-competitor-intelligence/scripts/audit_idea_viability.py --input <report-file>
  ```
  (or `shared/idea-validation-and-competitor-intelligence/skills/scripts/audit_idea_viability.py` inside the toolkit repository).

## Examples

### 1. Skeptical Assessment With Epistemic Separation & AI Gate
```text
// ❌ FORBIDDEN: Cheerleading + invented market numbers + AI hype
"Great idea! The global market is $12B with 50k monthly searches. Build an AI SaaS at $29/mo and launch on Product Hunt for $10k MRR in 90 days!"

// ✅ CORRECT: Skeptical, source-grounded, traditional-before-AI assessment
"Recommendation: VALIDATE FURTHER (Score: 62/100)
- Verified Evidence: 4 GitHub issues and 3 Reddit threads in r/devops (2025–2026) cite brittle YAML drift checks; open-source tool X handles single-repo lints free.
- Reasonable Assumptions: Managed Slack alerts and multi-repo audit history may justify $29–$49/mo for 5–20 person teams.
- Unknown Information: Exact search volume and percentage of teams willing to pay for hosted alerts vs. running open-source CI scripts.
- AI Necessity: Traditional AST diffing + webhooks suffice; LLM inference adds latency and cost without improving deterministic accuracy.
- Validation Experiment: Offer hosted drift alerts manually to 15 issue commenters for 14 days; require >= 3 paid commitments before writing SaaS billing/UI."
```
