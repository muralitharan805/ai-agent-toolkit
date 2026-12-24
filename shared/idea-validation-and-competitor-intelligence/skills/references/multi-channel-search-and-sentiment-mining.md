# Multi-Channel Search & Community Sentiment Mining

## Overview
This runbook provides actionable search operators, sentiment extraction protocols, and evidence qualification standards across community platforms (Reddit, Hacker News, G2, Trustpilot, Twitter/X, and GitHub).

---

## 1. Channel-Specific Query Operators

### 1.1 Reddit Pain-Point Mining
Reddit hosts authentic, unmoderated conversations where practitioners complain about broken workflows.

| Goal | Search Operator Pattern |
| :--- | :--- |
| **Workflow Frustration** | `site:reddit.com/r/<subtopic> ("hate" OR "nightmare" OR "waste hours" OR "broken")` |
| **Workarounds & Hacks** | `site:reddit.com/r/<subtopic> ("how do you manage" OR "what do you use to" OR "our workaround")` |
| **Competitor Dissatisfaction** | `site:reddit.com/r/<subtopic> ("alternative to [Competitor]" OR "switching from [Competitor]")` |
| **Willingness to Pay Signal** | `site:reddit.com/r/<subtopic> ("would pay for" OR "gladly pay" OR "shut up and take my money")` |

*Target Subreddit Examples*: `r/SaaS`, `r/smallbusiness`, `r/sysadmin`, `r/devops`, `r/accounting`, `r/webdev`, `r/startups`.

### 1.2 Hacker News (Algolia HN Search)
Hacker News is the premier forum for technical feasibility, architectural critique, and developer adoption.
- **Search URL**: `hn.algolia.com`
- **Query Types**:
  - `Ask HN: How do you handle [problem]`
  - `Show HN: [Competitor]` (Examine community feedback and top-voted critiques)
  - `[Competitor] post-mortem` OR `[Competitor] shutdown`

### 1.3 Review Platform 1-Star & 2-Star Mining (G2, Capterra, Trustpilot)
Avoid reading 5-star sponsored reviews. Focus entirely on 1-star, 2-star, and 3-star reviews of market leaders:
1. **Pricing Exploitation**: Complaints about hidden fees, aggressive renewal lock-ins, or sudden seat minimums.
2. **Feature Neglect**: Features requested repeatedly for years that the incumbent refuses to build.
3. **Bloat & Complexity**: Complaints that the tool has become too heavy, slow, or difficult to train team members on.
4. **Poor Integration**: Complaints that the tool breaks exports or doesn't sync with modern stacks.

---

## 2. Qualifying Customer Evidence on the L1–L5 Hierarchy

Not all internet feedback carries equal weight. Always qualify customer signals:

```
L5: Hard Financial Commitment (Signed LOI, paid pre-orders, active contract switches)
▲
L4: Existing Active Budget & Workaround (Paying for 3 different tools or spending $3k/mo on manual labor)
▲
L3: Concrete Documented Operational Friction (Detailed Reddit/forum thread detailing workflow breakdown & timestamps)
▲
L2: Casual Complaint / Upvote (Reddit comment saying "this sounds cool", Product Hunt upvote)
▲
L1: Unverified Speculation (Friend or colleague saying "I would totally use that")
```

**Validation Rule**: An idea CANNOT be approved for `BUILD` based solely on L1 or L2 evidence. At least two L3 or L4 signals are mandatory.

---

## 3. Detecting Genuine Willingness to Pay (WTP)

Look for these 4 concrete WTP indicators:
1. **The Cost of the Workaround**: Is the user currently paying an assistant, freelancer, or junior engineer to do this manually?
2. **Direct Revenue Impact**: Does fixing this problem help the customer make more money or close deals faster?
3. **Risk / Compliance Penalty**: Does failing to solve this problem risk heavy regulatory fines, data loss, or server downtime?
4. **Tool Consolidation**: Can your solution replace 2 or 3 existing paid subscriptions?
