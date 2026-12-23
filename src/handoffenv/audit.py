"""Evidence-based configuration handoff for humans and coding agents."""
from __future__ import annotations
from dataclasses import asdict
import json
from pathlib import Path
import re
import subprocess

from .core import documented_keys

PUBLIC_PREFIX = ("NEXT_PUBLIC_", "VITE_")
SENSITIVE = re.compile(r"(?:^|_)(?:SECRET|PASSWORD|PASSWD|TOKEN|PRIVATE_KEY|API_KEY|SERVICE_ROLE|SIGNING_KEY|ACCESS_KEY)(?:_|$)", re.I)
PUBLIC_INTENT = re.compile(r"(?:^|_)(?:PUBLISHABLE|ANON|PUBLIC_KEY)(?:_|$)", re.I)

def tracked_env_files(root: Path):
    """Inspect Git path metadata only. Never open any tracked env file."""
    try:
        top = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"],
                             capture_output=True, check=True, timeout=5)
        if Path(top.stdout.decode().strip()).resolve() != root:
            return [], "not_checked: scan root is not the Git repository root"
        result = subprocess.run(["git", "-C", str(root), "ls-files", "-z"],
                                capture_output=True, check=True, timeout=10)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return [], "not_checked: Git metadata unavailable"
    paths = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        path = raw.decode("utf-8", "replace")
        name = Path(path).name
        parts = name.split(".")
        if (name == ".env" or name.startswith(".env.")) and not any(
            token in {"example", "sample", "template", "dist"} for token in parts[2:]
        ):
            paths.append(path)
    return sorted(set(paths)), "checked"

def audit(root, uses, warnings, *, example_name, ignore, strict):
    """Return versioned findings and a non-destructive plan; no actual values."""
    included = [u for u in uses if not ignore(u.name)]
    locations = {}
    for u in included:
        locations.setdefault(u.name, []).append({"path": u.path, "line": u.line})
    template = root / example_name
    findings = []
    def add(code, severity, action, *, key=None, path=None, where=()):
        findings.append({"code": code, "severity": severity, "key": key, "path": path,
                         "locations": list(where), "action": action})
    keys, duplicates, template_ok = set(), [], True
    try:
        keys, duplicates = documented_keys(template)
        keys = {k for k in keys if not ignore(k)}
        duplicates = [k for k in duplicates if not ignore(k)]
    except (OSError, UnicodeError):
        template_ok = False
        add("TEMPLATE_UNAVAILABLE", "blocker",
            "Create or restore the documented template after reviewing the blank suggestions.",
            path=example_name)
    missing = sorted(set(locations)-keys)
    for key in missing:
        add("UNDOCUMENTED_KEY", "blocker",
            "Review the reference and add a blank declaration to the documented template.",
            key=key, where=locations[key])
    for key in duplicates:
        add("DUPLICATE_DECLARATION", "blocker", "Consolidate duplicate declarations in the template.",
            key=key, path=example_name)
    for key in sorted(keys-set(locations)):
        add("UNOBSERVED_KEY", "review", "Check deployment tooling before removing this declaration.",
            key=key, path=example_name)
    for key in sorted(set(locations)|keys):
        if key.startswith(PUBLIC_PREFIX) and SENSITIVE.search(key) and not PUBLIC_INTENT.search(key):
            add("POTENTIALLY_PUBLIC_SECRET_NAME", "review",
                "Review whether this value is intentionally public. Keep real credentials server-side.",
                key=key, where=locations.get(key, ()), path=example_name if key in keys else None)
    tracked, git_status = tracked_env_files(root)
    for path in tracked:
        add("TRACKED_ENV_FILE", "review",
            "Confirm this tracked file contains no credentials; do not print its contents.",
            path=path)
    for warning in warnings:
        add("INCOMPLETE_SCAN", "review", "Inspect this skipped source manually.", path=warning)
    blockers = sum(x["severity"] == "blocker" for x in findings)
    reviews = sum(x["severity"] == "review" for x in findings)
    status = "blocked" if blockers else "review" if reviews else "no_findings"
    result = {
        "schema_version": 1, "status": status,
        "scope": "Configuration documentation and selected exposure indicators only; not deployment verification or a secret scanner.",
        "counts": {"blockers": blockers, "review": reviews, "referenced_keys": len(locations)},
        "template_available": template_ok, "git_tracking_check": git_status,
        "findings": findings,
        "blank_template_additions": [key+"=" for key in missing],
        "limitations": ["Dynamic references and unsupported syntax may be missed.",
                        "Public-prefix checks are name-based heuristics, not proof of a leak.",
                        "Runtime environment values, deployment configuration and connectivity are not verified."],
    }
    return result, (1 if blockers or (strict and reviews) else 0)

def display(report, fmt):
    if fmt == "json":
        print(json.dumps(report, indent=2, ensure_ascii=True))
        return
    counts = report["counts"]
    md = fmt == "markdown"
    print(("## " if md else "")+f"HandoffEnv audit: {report['status'].upper()}")
    print(f"{counts['blockers']} blockers, {counts['review']} review items; {counts['referenced_keys']} referenced keys.")
    print(report["scope"])
    print()
    for item in report["findings"]:
        # JSON-escaped paths prevent terminal control sequences. Markdown uses
        # indented code for evidence so file names cannot become active links.
        label = item["code"]+(f" — {item['key']}" if item["key"] else "")
        print(f"{'- ' if md else ''}{item['severity'].upper()}: {label}")
        for use in item["locations"]:
            print("    "+json.dumps(use["path"], ensure_ascii=True)+":"+str(use["line"]))
        if item["path"]:
            print("    "+json.dumps(item["path"], ensure_ascii=True))
        print("    "+item["action"])
    if report["blank_template_additions"]:
        print("\nBlank template additions (review before applying):")
        for line in report["blank_template_additions"]:
            print("    "+line)
    print("\nGit index: "+report["git_tracking_check"])
    print("This report does not verify actual credentials or deployment readiness.")
