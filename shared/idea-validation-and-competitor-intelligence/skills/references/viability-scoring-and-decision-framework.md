# Viability Scoring & Decision Framework

## Overview
This reference defines the 5-Pillar Viability Scorecard (0–100 points), the Fatal Disqualification Checks, and the four-way skeptical verdict gates (`BUILD`, `VALIDATE FURTHER`, `PIVOT`, or `REJECT` / `KILL`).

---

## 1. The 5-Pillar Viability Scorecard

Every proposed product idea is evaluated across 5 weighted dimensions (0–20 points each, 100 points total):

| Pillar | Scoring Criteria (0–20 Points) | High Score (16–20) | Low Score (0–7) |
| :--- | :--- | :--- | :--- |
| **1. Pain Intensity** | How severe, urgent, and frequent is the problem? | Daily/weekly operational bottleneck causing direct financial loss, errors, or rage. | Minor inconvenience, rare chore, or mild aesthetic annoyance. |
| **2. Willingness to Pay** | Do customers have budget and demonstrated spending? | Existing expensive workarounds, active tool spend, or clear compliance/revenue ROI. | Consumer expectation of free tools; refusal to pay recurring fees. |
| **3. Competitive Whitespace** | Is there an unserved niche vs. commercial & open-source alternatives? | Clear underserved segment, hated incumbent pricing/lock-in, or missing workflow integration. | Saturated red ocean with mature free/open-source tools solving $\ge 80\%$ of need. |
| **4. Moat & Defensibility** | Can a solo developer sustain differentiation and manageable maintenance? | Workflow lock-in, deep integration edge, proprietary data/pipeline, and clean traditional/hybrid reliability. | Fragile thin LLM wrapper or single feature an incumbent can ship in one sprint. |
| **5. Distribution Feasibility** | Is there a repeatable, low-CAC channel for an independent developer? | Direct niche community access, ecosystem marketplace, or clear high-intent search wedge. | Broad consumer market requiring heavy paid ad spend or enterprise sales teams. |

---

## 2. Fatal Disqualification Checks (Block `BUILD` Automatically)

Regardless of the total score, if ANY of the following conditions are met, the idea MUST NOT receive a `BUILD` verdict:

1. **The Feature-Not-Product Disqualifier**:
   The core solution is a single lightweight feature that horizontal platforms (Notion, Google Workspace, Slack, GitHub, Shopify) can absorb natively in one sprint.
2. **The Zero-WTP Disqualifier**:
   Target customers are consumers, students, or hobbyists with a documented pattern of abandoning tools at any paywall.
3. **The Non-Software / Open-Source Sufficiency Disqualifier**:
   $\ge 80\%$ of practitioners are already satisfied with a free spreadsheet, standard script, or mature open-source self-hosted alternative.
4. **The Regulatory / Operational Sustainability Blocker**:
   The product incurs heavy legal/compliance liability (HIPAA, PCI, unlicensed financial/medical advice) or unsustainable solo maintenance/inference costs relative to realistic pricing.

---

## 3. Four-Way Skeptical Decision Verdict Gates

```text
Score >= 70 AND Zero Fatal Disqualifiers AND >= 2 L3/L4 Signals ──► BUILD
  ├── Realistic 7-14 Day Solo-Developer MVP Scope
  ├── AI-vs-Traditional Automation Architecture Decision
  └── Pricing, Positioning, Acquisition & Pre-Launch Deposit/Pilot Check

Score 55 to 74 OR Strong Pain with Unproven WTP / Critical Unknowns ──► VALIDATE FURTHER
  ├── Do NOT write production SaaS code yet
  ├── Execute 1-2 Low-Cost Validation Experiments (<= $50, 5-14 days)
  └── Define Objective Pass/Fail Gate to unlock BUILD or trigger REJECT

Score 45 to 69 WITH Flawed ICP, Pricing, or Saturated Wedge ────────► PIVOT
  ├── Diagnose the structural flaw (e.g., B2C -> B2B, AI wrapper -> deterministic workflow)
  ├── Propose narrower vertical wedge or non-SaaS delivery
  └── Re-evaluate revised hypothesis with fresh signal checks

Score < 45 OR Any Fatal Disqualifier OR Unsustainable Solo Ops ─────► REJECT (alias: KILL)
  ├── Steelman the failure modes and engineering hours saved
  └── Archive findings without writing speculative code
```

---

## 4. Solo-Developer MVP Scope Contract

When an idea achieves `BUILD` (or after passing `VALIDATE FURTHER` experiments), constrain the initial build strictly:
- **Scope**: Exactly **1** core workflow end-to-end for **1** specific ICP.
- **Tech & Ops Discipline**: Prefer traditional deterministic automation before AI; cap variable AI inference costs; avoid microservices, custom multi-region orchestration, and enterprise RBAC until revenue justifies complexity.
- **Success Metric**: $\ge 3$ target customers completing the core workflow and committing to recurring payment or a paid pilot.
