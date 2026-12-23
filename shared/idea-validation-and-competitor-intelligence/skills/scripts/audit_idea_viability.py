#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

"""
audit_idea_viability.py
Deterministic pre-flight auditor for idea validation and solo-SaaS market reports.
Verifies:
1. Mathematical consistency of 5-pillar viability scores (Pain, WTP, Whitespace, Moat, Distribution)
2. Verdict alignment (BUILD, VALIDATE FURTHER, PIVOT, REJECT / KILL)
3. Fatal disqualifier overrides (blocks BUILD if any fatal condition is flagged)
4. Anti-confirmation bias & epistemic checks (competitor weaknesses, open-source scan,
   AI necessity / solo-MVP coverage, Verified vs Assumptions vs Unknowns, and source citations)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List

VALID_VERDICTS = {"BUILD", "VALIDATE FURTHER", "PIVOT", "REJECT", "KILL"}
REQUIRED_DIMENSIONS = (
    "pain_intensity",
    "willingness_to_pay",
    "competitive_whitespace",
    "defensibility",
    "distribution_feasibility",
)


def log_diagnostic(msg: str) -> None:
    """Emit diagnostic progress to stderr."""
    sys.stderr.write(f"[idea-auditor] {msg}\n")
    sys.stderr.flush()


def _validate_scores(scores: Dict[str, Any], issues: List[str]) -> int:
    """Validate 5-pillar score bounds and reported total consistency."""
    calculated_total = 0
    for dim in REQUIRED_DIMENSIONS:
        val = scores.get(dim)
        if val is None or isinstance(val, bool) or not isinstance(val, (int, float)):
            issues.append(f"Missing or invalid score for dimension '{dim}' (must be 0-20).")
        elif val < 0 or val > 20:
            issues.append(f"Score for '{dim}' ({val}) is out of bounds (must be between 0 and 20).")
        else:
            calculated_total += int(val)

    reported_total = scores.get("total_score")
    if reported_total is not None and reported_total != calculated_total:
        issues.append(
            f"Reported total score ({reported_total}) does not match sum of individual dimensions ({calculated_total})."
        )
    return calculated_total


def _validate_verdict_alignment(
    verdict: str,
    calculated_total: int,
    fatal_flags: Dict[str, Any],
    issues: List[str],
    warnings: List[str],
) -> None:
    """Verify verdict syntax, fatal disqualifier overrides, and score-band alignment."""
    if verdict not in VALID_VERDICTS:
        issues.append(
            f"Invalid or missing verdict '{verdict}'. Must be one of: BUILD, VALIDATE FURTHER, PIVOT, REJECT, KILL."
        )
        return

    any_fatal = any(bool(v) for v in fatal_flags.values())
    if any_fatal and verdict == "BUILD":
        triggered = [k for k, v in fatal_flags.items() if v]
        issues.append(
            f"Contradiction: Verdict is 'BUILD' but fatal disqualifiers were triggered: {', '.join(triggered)}."
        )
        return

    if any_fatal and verdict not in {"REJECT", "KILL", "PIVOT", "VALIDATE FURTHER"}:
        warnings.append("Fatal disqualifier flagged; consider REJECT or PIVOT.")
        return

    if not any_fatal:
        if calculated_total >= 75 and verdict not in {"BUILD", "VALIDATE FURTHER"}:
            warnings.append(
                f"Viability score is high ({calculated_total}/100), but verdict is '{verdict}' rather than 'BUILD' or 'VALIDATE FURTHER'."
            )
        elif 55 <= calculated_total < 75 and verdict not in {"VALIDATE FURTHER", "PIVOT", "BUILD"}:
            warnings.append(
                f"Viability score is moderate-high ({calculated_total}/100), expected 'VALIDATE FURTHER' or 'PIVOT' but found '{verdict}'."
            )
        elif 45 <= calculated_total < 55 and verdict not in {"PIVOT", "VALIDATE FURTHER", "REJECT", "KILL"}:
            warnings.append(
                f"Viability score is borderline ({calculated_total}/100), review '{verdict}' justification."
            )
        elif calculated_total < 45 and verdict not in {"REJECT", "KILL"}:
            issues.append(
                f"Viability score is low ({calculated_total}/100). Verdict must be 'REJECT' or 'KILL', not '{verdict}'."
            )


def _validate_epistemic_and_sources(data: Dict[str, Any], issues: List[str], warnings: List[str]) -> None:
    """Check competitor weaknesses, open-source coverage, epistemic separation, and sources."""
    competitors = data.get("competitors", [])
    if not competitors:
        issues.append("Competitor audit missing: At least 1 direct, indirect, open-source, or status-quo competitor must be analyzed.")
    else:
        if not any(bool(c.get("weakness")) for c in competitors):
            warnings.append("Competitors listed lack documented weaknesses or negative review analyses.")
        if not any(str(c.get("type", "")).upper() == "OPEN_SOURCE" for c in competitors):
            warnings.append("No OPEN_SOURCE alternative recorded in competitors list; verify if open-source options exist.")

    epistemic = data.get("epistemic_classification")
    if isinstance(epistemic, dict):
        if "unknown_information" not in epistemic and "unknowns" not in epistemic:
            warnings.append("Epistemic classification omits explicit unknowns list.")
    else:
        warnings.append("Report lacks structured 'epistemic_classification' separating verified evidence, assumptions, and unknowns.")

    sources = data.get("sources")
    if isinstance(sources, list):
        if not sources:
            warnings.append("Sources array is empty; attach retrieved source URLs and publication dates.")
        for idx, src in enumerate(sources, start=1):
            if not isinstance(src, dict) or not src.get("url"):
                issues.append(f"Source entry #{idx} is missing a valid 'url'.")
            elif "publication_date" not in src or not str(src.get("publication_date", "")).strip():
                warnings.append(f"Source entry #{idx} is missing 'publication_date' (use 'UNKNOWN' if unavailable).")


def audit_json_report(data: Dict[str, Any]) -> Dict[str, Any]:
    """Audit a structured JSON idea validation report."""
    issues: List[str] = []
    warnings: List[str] = []

    idea_name = str(data.get("idea_name", "Unnamed Idea"))
    verdict = str(data.get("verdict", "")).strip().upper()
    scores = data.get("scores", {})
    fatal_flags = data.get("fatal_disqualifiers", {})

    calculated_total = _validate_scores(scores if isinstance(scores, dict) else {}, issues)
    _validate_verdict_alignment(
        verdict,
        calculated_total,
        fatal_flags if isinstance(fatal_flags, dict) else {},
        issues,
        warnings,
    )
    _validate_epistemic_and_sources(data, issues, warnings)

    return {
        "idea_name": idea_name,
        "calculated_score": calculated_total,
        "verdict": verdict,
        "passed": len(issues) == 0,
        "issues": issues,
        "warnings": warnings,
    }


def audit_markdown_report(content: str) -> Dict[str, Any]:
    """Perform structural and epistemic checks on a markdown market research report."""
    issues: List[str] = []
    warnings: List[str] = []

    has_competitors = bool(re.search(r"^#{2,3}\s+.*Competitor", content, re.IGNORECASE | re.MULTILINE))
    has_scores_or_mvp = bool(
        re.search(r"^#{2,3}\s+.*(?:Score|MVP|Recommendation)", content, re.IGNORECASE | re.MULTILINE)
    )
    verdict_match = re.search(
        r"(?:Verdict|Recommendation)\s*:\s*\*?\*?\`?(BUILD|VALIDATE FURTHER|PIVOT|REJECT|KILL)\`?\*?\*?",
        content,
        re.IGNORECASE,
    )

    if not has_competitors:
        issues.append("Markdown report missing Competitor comparison section.")
    if not has_scores_or_mvp:
        issues.append("Markdown report missing Viability Scorecard, MVP scope, or Recommendation section.")
    if not verdict_match:
        warnings.append("Markdown report missing explicit 'Recommendation: [BUILD|VALIDATE FURTHER|PIVOT|REJECT]' declaration.")

    if not re.search(r'"[^"]{10,}"', content):
        warnings.append("Report lacks verbatim customer/practitioner quotes from community research.")

    if not re.search(r"Verified Evidence", content, re.IGNORECASE) or not re.search(
        r"Unknown", content, re.IGNORECASE
    ):
        warnings.append("Report should explicitly separate Verified Evidence, Reasonable Assumptions, and Unknown Information.")

    if not re.search(r"https?://", content):
        warnings.append("Report contains no public source URLs.")

    if not re.search(r"open[- ]source", content, re.IGNORECASE):
        warnings.append("Report does not explicitly evaluate open-source alternatives.")

    return {
        "idea_name": "Markdown Document",
        "calculated_score": None,
        "verdict": verdict_match.group(1).upper() if verdict_match else "UNPARSED",
        "passed": len(issues) == 0,
        "issues": issues,
        "warnings": warnings,
    }


def main() -> None:
    """CLI entrypoint for idea validation report auditing."""
    parser = argparse.ArgumentParser(
        description="Audit idea validation reports for scoring consistency, epistemic hygiene, and anti-confirmation bias.",
        epilog="Example: python3 audit_idea_viability.py --input report.json",
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to JSON or Markdown idea validation report",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as errors",
    )

    args = parser.parse_args()

    if not os.path.isfile(args.input):
        log_diagnostic(f"Error: File does not exist: {args.input}")
        sys.exit(1)

    log_diagnostic(f"Auditing idea validation report: {args.input}")

    with open(args.input, "r", encoding="utf-8") as handle:
        raw_text = handle.read()

    if args.input.endswith(".json"):
        try:
            data = json.loads(raw_text)
            if not isinstance(data, dict):
                raise ValueError("JSON root must be an object.")
            report = audit_json_report(data)
        except Exception as err:
            log_diagnostic(f"Failed to parse JSON: {err}")
            sys.exit(1)
    else:
        report = audit_markdown_report(raw_text)

    passed = report["passed"]
    if args.strict and len(report["warnings"]) > 0:
        passed = False
        report["passed"] = False

    print(json.dumps(report, indent=2))
    log_diagnostic(
        f"Completed audit. Status: {'PASS' if passed else 'FAIL'} (Issues: {len(report['issues'])}, Warnings: {len(report['warnings'])})"
    )

    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
