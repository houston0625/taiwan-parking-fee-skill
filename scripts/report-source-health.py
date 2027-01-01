#!/usr/bin/env python3
"""Maintain one bot-owned source-health issue. Never include plate or response data."""
import collections
import json
import os
from pathlib import Path
import subprocess
from datetime import datetime, timezone

TITLE = "[Source health] Official parking source anomalies"
MARKER = "<!-- parking-source-health:v1 -->"
ROOT = Path(__file__).resolve().parents[1]

def anomalies(rows, registry):
    expected = {r["id"] for r in registry}
    expected |= {r["id"] + ":api-doc" for r in registry if r.get("api_documentation", "").startswith("https:")}
    if len(rows) != len(expected) or {r["id"] for r in rows} != expected:
        raise ValueError("Incomplete probe output; refusing to clear or update issue")
    valid = {"page_reachable_candidate", "page_reachable_needs_inspection", "non_https",
             "redirect_needs_verification", "http_error_or_access_restriction", "network_or_tls_error", "unverified"}
    for row in rows:
        if row["classification"] not in valid:
            raise ValueError("Unknown classification")
    return [r for r in rows if r["classification"] != "page_reachable_candidate"
            and not (r["id"].endswith(":api-doc") and r["classification"] == "page_reachable_needs_inspection")]

def format_report(rows, bad, run_url):
    counts = collections.Counter(r["classification"] for r in rows)
    summary = "\n".join(f"- {k}: {v}" for k, v in sorted(counts.items()))
    table = "\n".join(f"| {r['id']} | {r.get('http') if isinstance(r.get('http'), int) else '—'} | {r['classification']} |" for r in bad)
    return (f"{MARKER}\n\nChecked (UTC): {datetime.now(timezone.utc).isoformat(timespec='seconds')}\n"
            f"Run: {run_url}\n\n{summary}\n\n| Source ID | HTTP | Status |\n|---|---:|---|\n{table}\n\n"
            "Plate-free public-page probe only. An anomaly may be a transient outage, access restriction or dynamic form. "
            "Never infer unpaid balances, coverage, or an official replacement from HTTP status alone. "
            "Research independent government evidence before proposing a registry PR. No auto-merge.\n")

def gh(*args):
    return subprocess.check_output(["gh", *args], text=True)

def main():
    rows = json.loads(Path(os.environ["REPORT"]).read_text())
    registry = json.loads((ROOT / "references/parking-sources.json").read_text())["sources"]
    bad = anomalies(rows, registry)
    repo = os.environ["GITHUB_REPOSITORY"]
    run_url = f"https://github.com/{repo}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    body = format_report(rows, bad, run_url)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
        f.write(body)
    # Only mutate an issue previously created by this workflow identity.
    pages = json.loads(gh("api", "--paginate", "--slurp", f"repos/{repo}/issues?state=open&per_page=100"))
    matches = [i for page in pages for i in page if "pull_request" not in i and i.get("title") == TITLE
               and MARKER in (i.get("body") or "") and i.get("user", {}).get("login") == "github-actions[bot]"]
    if len(matches) > 1:
        raise ValueError("Multiple bot-owned health issues; manual review required")
    existing = matches[0] if matches else None
    if bad:
        print("::warning::Sources need inspection; see issue and job summary.")
        if existing:
            gh("issue", "edit", str(existing["number"]), "--repo", repo, "--body", body)
        else:
            print(gh("issue", "create", "--repo", repo, "--title", TITLE, "--body", body).strip())
    elif existing:
        gh("issue", "close", str(existing["number"]), "--repo", repo, "--comment",
           f"Public probes no longer flag anomalies: {run_url}. This does not establish fee-query coverage.")

if __name__ == "__main__":
    main()
