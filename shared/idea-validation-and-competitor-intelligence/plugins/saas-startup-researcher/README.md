# SaaS Startup Researcher Plugin

Bundles the **`saas-startup-researcher`** custom Antigravity agent and subagent (`agents/saas-startup-researcher.md`), designed to work with the `idea-validation-and-competitor-intelligence` skill and rules.

## Usage
- **Automatic background delegation**: Ask the main agent to validate any software or SaaS product idea; it delegates via `invoke_subagent` with `TypeName: "saas-startup-researcher"`.
- **Direct session selection**: Open `/agents` in the Antigravity CLI (or run `agy --agent saas-startup-researcher`) to interact directly.

## What It Evaluates (13-Point Skeptical Audit)
1. Real customer problem solved and affected cohort/frequency.
2. Public complaints from Reddit, GitHub, Hacker News, forums, and product reviews.
3. Direct, indirect, status-quo, and **open-source** competitors (features, pricing, limitations, complaints).
4. Underserved customer segments, market gaps, demand, and willingness to pay.
5. **AI necessity vs. traditional automation** assessment.
6. Solo full-stack developer complexity, infrastructure costs, AI inference costs, and ongoing maintenance.
7. Realistic solo-developer MVP, pricing/positioning/acquisition, low-cost validation experiment, and strongest failure modes.
8. Exact 11-section output report ending with `Recommendation: BUILD, VALIDATE FURTHER, PIVOT or REJECT` and retrieved `Source URLs and publication dates`.
