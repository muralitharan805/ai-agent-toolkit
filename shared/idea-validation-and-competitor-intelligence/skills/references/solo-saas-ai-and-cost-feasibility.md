# Solo-Developer SaaS Feasibility, AI Necessity & Cost Audit

## Overview
Before building a recurring-revenue software product as an independent full-stack developer, evaluate whether the problem actually requires AI, what it will cost to build and run, what a realistic solo MVP looks like, how it acquires paying users, what cheap validation experiment can disprove demand before coding, and the strongest reasons the product could fail.

---

## 1. AI Necessity vs. Traditional Automation (Question 8)

Do not insert an LLM where deterministic engineering is faster, cheaper, more reliable, and easier to maintain.

| Signal / Requirement | Traditional Automation Sufficient? | Genuine AI / LLM Necessity |
| :--- | :--- | :--- |
| Structured rules, tax/invoice math, cron alerts, webhooks, ETL sync | **YES** — deterministic code, SQL, regex, state machines | Adding an LLM introduces non-determinism and latency for zero gain |
| Unstructured text extraction, fuzzy intent classification, domain synthesis across messy inputs | Hybrid — deterministic parsers first, narrow AI step only on ambiguous fallback | Valid only if accuracy failure is tolerable or human-reviewed |
| Thin wrapper around general ChatGPT/Claude prompting | **FAIL** — high commodity risk; users can paste into chat tools for free | Reject unless anchored to private workflow state, proprietary context, or hard integrations |

### Decision Rule
- If $\ge 80\%$ of the workflow can be solved with **traditional automation** (APIs, cron jobs, regex/parsers, templates, webhooks), recommend traditional automation or a **deterministic-first hybrid**.
- Whenever AI is included, specify **fallback behavior**, **latency ceiling**, **hallucination risk**, and **cost per task**.

---

## 2. Solo-Developer Complexity, Cost & Maintenance Audit (Question 9)

Evaluate total lifecycle tax against a single developer's part-time or independent bandwidth:

1. **Development Complexity**:
   - Auth, multi-tenancy, Stripe/billing webhooks, background queues, OAuth app reviews, third-party API sync fragility, or browser extension store approvals.
   - Flag **complexity multipliers** (e.g., HIPAA/SOC2/PCI compliance, brittle scraping targets, real-time bi-directional sync, native desktop code-signing).
2. **Infrastructure & AI Inference Costs**:
   - **Fixed baseline**: Compute, PostgreSQL/storage, Redis/queues, transactional email, domain/DNS, error monitoring.
   - **Variable AI inference**: Estimate worst-case monthly token spend per active customer using observable public model pricing or explicitly mark `UNKNOWN` if workload size is unverified. Never invent conversion or usage numbers.
   - **Margin Guardrail**: Flat-rate pricing (e.g., `$19/mo`) paired with uncapped heavy LLM/video/scraping usage creates negative gross margins from power users. Require usage caps, BYOK, or tiered credits where variable costs are non-trivial.
3. **Ongoing Maintenance Burden**:
   - Upstream API deprecations, DOM selector breaks, support tickets from non-technical users, billing disputes, and uptime expectations.

---

## 3. Realistic Solo-Developer MVP Scope (Question 10)

Define an MVP an independent full-stack developer can ship in **7–14 days** without sacrificing maintainability:

- **In Scope (Must-Have Wedge)**: Exactly **1** primary user persona, **1** recurring painful workflow, minimal auth/billing (or manual invoice/checkout link during validation), and reliable error logging.
- **Explicitly Cut from MVP**: Team RBAC, custom white-labeling, mobile native apps, multi-provider OAuth, complex analytics dashboards, automated onboarding tours, and premature microservices.
- **Non-Software / Concierge Option**: State if a CLI script, Chrome extension, Zapier/n8n recipe, or manual concierge service should precede a hosted web SaaS.

---

## 4. Monetization, Positioning & Customer Acquisition (Question 11)

- **Pricing Anchor**: Ground pricing against the customer's existing cost of the workaround (manual hours saved, replaced SaaS subscriptions, or avoided penalties). Avoid `< $15/mo` B2C tiers that require thousands of users to cover solo support time unless completely self-serve with near-zero support.
- **Positioning Statement**:
  $$\text{For [specific ICP] who struggle with [quantified pain], [Product] delivers [outcome] without [incumbent complaint].}$$
- **Concrete Acquisition Channels**:
  - Name specific, verifiable channels matching where the ICP already hangs out (exact subreddits, GitHub ecosystems, Shopify/WordPress/Cloudflare marketplaces, high-intent bottom-of-funnel search queries, or direct outreach to people publicly complaining about incumbents).
  - Reject generic advice like *"run ads"* or *"launch on Product Hunt"* as primary acquisition strategies.

---

## 5. Low-Cost Pre-Development Validation Experiments (Question 12)

Design **1–2 falsifiable experiments** costing **$\le \$50$** and running in **5–14 days** *before* writing production SaaS code:

| Experiment Type | How to Run It | Objective Pass / Fail Threshold |
| :--- | :--- | :--- |
| **Concierge / Manual Delivery** | Offer to execute the output manually (scripts + spreadsheet) for 5–10 target operators found in complaint threads. | $\ge 3$ operators use the output repeatedly or agree to a paid pilot (`>= $X/mo`). |
| **Paid Pre-Order / Deposit Smoke Test** | Build a 1-page explanation of the outcome + transparent pricing + Stripe payment link / refundable deposit (no backend built). | Explicit buyer intent or deposits from target ICP (e.g., $\ge 3$ paid pre-orders out of 30 qualified prospects). |
| **Direct Complainers Outreach** | Message 15–25 practitioners who posted complaints on Reddit/GitHub/forums with a short Loom prototype or sample output. | $\ge 20\%$ schedule a workflow walkthrough or commit to testing a prototype within 7 days. |

---

## 6. Strongest Reasons This Idea Could Fail & Epistemic Hygiene (Question 13)

Every analysis MUST steelman the strongest case **against** building the product:

1. **Distribution / CAC Wall**: Reaching buyers costs more time or money than solo margins support.
2. **Incumbent Bundling**: Platforms like Google Workspace, Notion, GitHub, Cloudflare, or Shopify absorb the feature natively.
3. **AI Commodity Erosion**: Foundation model releases make standalone prompt/summary tooling obsolete within months.
4. **Buyer vs. User Split**: The person suffering the pain has zero budget authority; the budget holder does not care.
5. **Spreadsheet / Open-Source Sufficiency**: Users already tolerate a free open-source tool or spreadsheet template.
6. **Operational / Legal Fragility**: Fragile scraping, rate limits, platform ToS violations, or regulated compliance overhead.

### Mandatory Epistemic Labeling
Never blend facts with guesses. Categorize findings explicitly across the entire memo:
- **Verified Evidence**: Directly observed in retrieved primary sources with Source URL and publication date (or explicitly noted `Date not published` if absent on page).
- **Reasonable Assumptions**: Clearly labeled inferences derived from pricing benchmarks, stack norms, or analogies (never stated as measured facts).
- **Unknown Information**: Data points that could not be verified publicly (e.g., exact search volumes, private competitor churn, true willingness to pay prior to experiment). Never fabricate market sizes, TAM/SAM/SOM, search volume numbers, or revenue projections.
