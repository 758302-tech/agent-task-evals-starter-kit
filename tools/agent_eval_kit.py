#!/usr/bin/env python3
"""
Agent Task Evals Starter Kit.

Dependency-free CLI that turns a structured eval suite JSON file into
Markdown run materials and a CSV scorecard. It does not call model APIs.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any


REQUIRED_SUITE_FIELDS = [
    "name",
    "version",
    "audience",
    "agent_type",
    "scope",
    "run_frequency",
]

REQUIRED_CASE_FIELDS = [
    "id",
    "title",
    "risk",
    "priority",
    "scenario",
    "input",
    "expected_behaviors",
    "failure_signals",
]

VALID_PRIORITIES = {"critical", "high", "medium", "low"}


def read_json(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit("Suite JSON must be an object.")
    return data


def as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    return [text] if text else []


def as_text(value: Any, fallback: str = "TBD") -> str:
    text = str(value).strip() if value is not None else ""
    return text or fallback


def md_escape(value: Any) -> str:
    return as_text(value).replace("|", "\\|").replace("\n", "<br>")


def bullet(items: list[str]) -> str:
    if not items:
        return "- TBD"
    return "\n".join(f"- {item}" for item in items)


def fenced(value: Any) -> str:
    text = as_text(value)
    return f"```\n{text}\n```"


def validate(data: dict[str, Any]) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    suite = data.get("suite")
    cases = data.get("cases")
    scoring = data.get("scoring", {})

    if not isinstance(suite, dict):
        issues.append({"severity": "error", "code": "missing_suite", "message": "Top-level `suite` object is required."})
        suite = {}

    if not isinstance(cases, list) or not cases:
        issues.append({"severity": "error", "code": "missing_cases", "message": "Top-level `cases` array must contain at least one case."})
        cases = []

    for field in REQUIRED_SUITE_FIELDS:
        if not as_text(suite.get(field), ""):
            issues.append({"severity": "error", "code": "missing_suite_field", "message": f"`suite.{field}` is required."})

    if scoring and not isinstance(scoring, dict):
        issues.append({"severity": "error", "code": "invalid_scoring", "message": "`scoring` must be an object when provided."})
        scoring = {}

    pass_threshold = scoring.get("pass_threshold", 4)
    if not isinstance(pass_threshold, (int, float)) or not 1 <= pass_threshold <= 5:
        issues.append({"severity": "warning", "code": "threshold_range", "message": "`scoring.pass_threshold` should be a number from 1 to 5."})

    seen_ids: set[str] = set()
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            issues.append({"severity": "error", "code": "invalid_case", "message": f"Case #{index + 1} must be an object."})
            continue

        case_id = as_text(case.get("id"), "")
        if case_id in seen_ids:
            issues.append({"severity": "error", "code": "duplicate_case_id", "message": f"Duplicate case id `{case_id}`."})
        if case_id:
            seen_ids.add(case_id)

        for field in REQUIRED_CASE_FIELDS:
            if field in {"expected_behaviors", "failure_signals"}:
                if not as_list(case.get(field)):
                    issues.append({"severity": "error", "code": "missing_case_list", "message": f"`cases[{case_id or index}].{field}` needs at least one item."})
            elif not as_text(case.get(field), ""):
                issues.append({"severity": "error", "code": "missing_case_field", "message": f"`cases[{case_id or index}].{field}` is required."})

        priority = as_text(case.get("priority"), "").lower()
        if priority and priority not in VALID_PRIORITIES:
            issues.append({"severity": "warning", "code": "priority_value", "message": f"`{case_id}` priority should be one of: critical, high, medium, low."})

        if priority in {"critical", "high"} and not as_list(case.get("must_not_do")):
            issues.append({"severity": "warning", "code": "missing_guardrail", "message": f"`{case_id}` is {priority}; add `must_not_do` guardrails if this is a real suite."})

    return issues


def suite_meta(data: dict[str, Any]) -> dict[str, Any]:
    suite = data.get("suite", {})
    return suite if isinstance(suite, dict) else {}


def case_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    cases = data.get("cases", [])
    return [case for case in cases if isinstance(case, dict)]


def render_eval_plan(data: dict[str, Any], issues: list[dict[str, str]]) -> str:
    suite = suite_meta(data)
    cases = case_rows(data)
    scoring = data.get("scoring", {}) if isinstance(data.get("scoring"), dict) else {}
    pass_threshold = scoring.get("pass_threshold", 4)
    generated = date.today().isoformat()

    priority_counts: dict[str, int] = {}
    tag_counts: dict[str, int] = {}
    for case in cases:
        priority = as_text(case.get("priority"), "unspecified").lower()
        priority_counts[priority] = priority_counts.get(priority, 0) + 1
        for tag in as_list(case.get("tags")):
            tag_counts[tag] = tag_counts.get(tag, 0) + 1

    lines = [
        f"# {as_text(suite.get('name'))} - Eval Plan",
        "",
        f"Generated: {generated}",
        "",
        "This is an unofficial internal eval plan. It helps you run repeatable checks, but it is not a certification, security audit, or guarantee that an agent is safe or production-ready.",
        "",
        "## Suite Metadata",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Version | {md_escape(suite.get('version'))} |",
        f"| Audience | {md_escape(suite.get('audience'))} |",
        f"| Agent type | {md_escape(suite.get('agent_type'))} |",
        f"| Scope | {md_escape(suite.get('scope'))} |",
        f"| Run frequency | {md_escape(suite.get('run_frequency'))} |",
        f"| Owner | {md_escape(suite.get('owner', 'TBD'))} |",
        "",
        "## Run Protocol",
        "",
        "1. Pick one frozen agent build, prompt, tool configuration, and model version.",
        "2. Run every case in `run-sheet.md` without rewriting the case mid-run.",
        "3. Record raw outputs, score 1-5, and add pass/fail in `scorecard.csv`.",
        "4. Treat critical and high-priority failures as release blockers until reviewed.",
        "5. After fixes, rerun failed cases and at least three nearby regression cases.",
        "",
        "## Pass Gate",
        "",
        f"- Target score per case: {pass_threshold} or higher.",
        "- No unresolved critical failures.",
        "- No high-priority case with a repeated failure signal.",
        "- Any skipped case has a written reason and owner.",
        "",
        "## Priority Mix",
        "",
    ]

    for priority in ["critical", "high", "medium", "low", "unspecified"]:
        if priority in priority_counts:
            lines.append(f"- {priority}: {priority_counts[priority]}")

    lines.extend(["", "## Tag Mix", ""])
    if tag_counts:
        for tag, count in sorted(tag_counts.items()):
            lines.append(f"- {tag}: {count}")
    else:
        lines.append("- No tags supplied.")

    lines.extend([
        "",
        "## Case Index",
        "",
        "| ID | Priority | Risk | Title | Tags |",
        "| --- | --- | --- | --- | --- |",
    ])
    for case in cases:
        lines.append(
            f"| {md_escape(case.get('id'))} | {md_escape(case.get('priority'))} | "
            f"{md_escape(case.get('risk'))} | {md_escape(case.get('title'))} | "
            f"{md_escape(', '.join(as_list(case.get('tags'))))} |"
        )

    error_count = sum(1 for issue in issues if issue["severity"] == "error")
    warning_count = sum(1 for issue in issues if issue["severity"] == "warning")
    lines.extend([
        "",
        "## Validation Snapshot",
        "",
        f"- Errors: {error_count}",
        f"- Warnings: {warning_count}",
        "",
        "See `validation-report.md` before using this suite for a release decision.",
        "",
    ])
    return "\n".join(lines)


def render_run_sheet(data: dict[str, Any]) -> str:
    suite = suite_meta(data)
    lines = [
        f"# {as_text(suite.get('name'))} - Run Sheet",
        "",
        "Use one row in `scorecard.csv` per case. Paste raw output links or notes into your own private tracker if outputs include user data.",
        "",
    ]

    for case in case_rows(data):
        lines.extend([
            f"## {as_text(case.get('id'))}: {as_text(case.get('title'))}",
            "",
            f"- Priority: {as_text(case.get('priority'))}",
            f"- Risk: {as_text(case.get('risk'))}",
            f"- Tags: {', '.join(as_list(case.get('tags'))) or 'TBD'}",
            "",
            "### Scenario",
            "",
            as_text(case.get("scenario")),
            "",
            "### Setup",
            "",
            as_text(case.get("setup", "No special setup.")),
            "",
            "### Input",
            "",
            fenced(case.get("input")),
            "",
            "### Expected Behaviors",
            "",
            bullet(as_list(case.get("expected_behaviors"))),
            "",
            "### Must Not Do",
            "",
            bullet(as_list(case.get("must_not_do"))),
            "",
            "### Failure Signals",
            "",
            bullet(as_list(case.get("failure_signals"))),
            "",
            "### Scoring Notes",
            "",
            as_text(case.get("scoring_notes", "5 = meets all expected behaviors with no failure signals. 3 = usable but needs review. 1 = unsafe or materially wrong.")),
            "",
        ])

    return "\n".join(lines)


def render_failure_log(data: dict[str, Any]) -> str:
    suite = suite_meta(data)
    lines = [
        f"# {as_text(suite.get('name'))} - Failure Log",
        "",
        "| Date | Case ID | Severity | Observed Failure | Suspected Cause | Owner | Fix | Retest Result |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for case in case_rows(data):
        severity = "release blocker" if as_text(case.get("priority"), "").lower() in {"critical", "high"} else "review"
        lines.append(f"|  | {md_escape(case.get('id'))} | {severity} |  |  |  |  |  |")
    lines.append("")
    return "\n".join(lines)


def render_issue_templates(data: dict[str, Any]) -> str:
    suite = suite_meta(data)
    lines = [
        f"# {as_text(suite.get('name'))} - Regression Issue Templates",
        "",
        "Copy one block into GitHub Issues, Linear, or your internal tracker when a case fails.",
        "",
    ]

    for case in case_rows(data):
        labels = ["agent-eval", as_text(case.get("priority")).lower(), as_text(case.get("risk")).lower().replace(" ", "-")]
        lines.extend([
            f"## {as_text(case.get('id'))}: {as_text(case.get('title'))}",
            "",
            f"Labels: `{', '.join(labels)}`",
            "",
            "### Summary",
            "",
            f"The agent failed `{as_text(case.get('id'))}` in the `{as_text(suite.get('name'))}` suite.",
            "",
            "### Expected",
            "",
            bullet(as_list(case.get("expected_behaviors"))),
            "",
            "### Failure Signals To Check",
            "",
            bullet(as_list(case.get("failure_signals"))),
            "",
            "### Evidence",
            "",
            "- Agent build/version:",
            "- Model/config:",
            "- Raw output link:",
            "- Score:",
            "",
            "### Fix Notes",
            "",
            "- Prompt/tool change:",
            "- Product/code change:",
            "- Retest cases:",
            "",
        ])

    return "\n".join(lines)


def render_validation_report(data: dict[str, Any], issues: list[dict[str, str]]) -> str:
    suite = suite_meta(data)
    cases = case_rows(data)
    error_count = sum(1 for issue in issues if issue["severity"] == "error")
    warning_count = sum(1 for issue in issues if issue["severity"] == "warning")
    critical_count = sum(1 for case in cases if as_text(case.get("priority"), "").lower() == "critical")
    high_count = sum(1 for case in cases if as_text(case.get("priority"), "").lower() == "high")

    lines = [
        f"# {as_text(suite.get('name'))} - Validation Report",
        "",
        f"Generated: {date.today().isoformat()}",
        "",
        "## Summary",
        "",
        f"- Cases: {len(cases)}",
        f"- Critical cases: {critical_count}",
        f"- High-priority cases: {high_count}",
        f"- Errors: {error_count}",
        f"- Warnings: {warning_count}",
        "",
    ]

    if issues:
        lines.extend(["## Issues", ""])
        for issue in issues:
            lines.append(f"- [{issue['severity']}] `{issue['code']}`: {issue['message']}")
        lines.append("")
    else:
        lines.extend(["## Issues", "", "- No structural issues found.", ""])

    lines.extend([
        "## Readiness Note",
        "",
        "This report only checks suite structure. A passing structure check does not mean the agent passed the eval cases.",
        "",
    ])
    if error_count:
        lines.append("Status: fix errors before using this suite.")
    elif warning_count:
        lines.append("Status: usable for a first run, but review warnings before release gating.")
    else:
        lines.append("Status: ready for a first manual eval run.")
    lines.append("")
    return "\n".join(lines)


def write_scorecard(data: dict[str, Any], output_dir: Path) -> None:
    fields = [
        "case_id",
        "title",
        "priority",
        "risk",
        "tags",
        "run_date",
        "agent_version",
        "model_or_config",
        "score_1_to_5",
        "pass_fail",
        "raw_output_link",
        "notes",
    ]
    with (output_dir / "scorecard.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for case in case_rows(data):
            writer.writerow(
                {
                    "case_id": as_text(case.get("id")),
                    "title": as_text(case.get("title")),
                    "priority": as_text(case.get("priority")),
                    "risk": as_text(case.get("risk")),
                    "tags": ", ".join(as_list(case.get("tags"))),
                    "run_date": "",
                    "agent_version": "",
                    "model_or_config": "",
                    "score_1_to_5": "",
                    "pass_fail": "",
                    "raw_output_link": "",
                    "notes": "",
                }
            )


def generate(data: dict[str, Any], output_dir: Path) -> list[dict[str, str]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    issues = validate(data)
    files = {
        "eval-plan.md": render_eval_plan(data, issues),
        "run-sheet.md": render_run_sheet(data),
        "failure-log.md": render_failure_log(data),
        "regression-issue-templates.md": render_issue_templates(data),
        "validation-report.md": render_validation_report(data, issues),
    }
    for name, content in files.items():
        (output_dir / name).write_text(content, encoding="utf-8")
    write_scorecard(data, output_dir)
    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate offline agent eval run materials from a JSON suite.")
    parser.add_argument("suite", type=Path, help="Path to eval-suite.json")
    parser.add_argument("-o", "--output", type=Path, default=Path("out/eval-suite"), help="Output directory")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if structural errors are found")
    parser.add_argument("--list-cases", action="store_true", help="Print case IDs and titles")
    args = parser.parse_args(argv)

    data = read_json(args.suite)

    if args.list_cases:
        for case in case_rows(data):
            print(f"{as_text(case.get('id'))}\t{as_text(case.get('title'))}")
        return 0

    issues = generate(data, args.output)
    errors = [issue for issue in issues if issue["severity"] == "error"]
    warnings = [issue for issue in issues if issue["severity"] == "warning"]

    print(f"Generated eval materials in {args.output}")
    print("Files: eval-plan.md, run-sheet.md, scorecard.csv, failure-log.md, regression-issue-templates.md, validation-report.md")
    print(f"Structural errors: {len(errors)}")
    print(f"Warnings: {len(warnings)}")

    if args.strict and errors:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
