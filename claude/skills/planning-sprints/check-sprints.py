#!/usr/bin/env python3
"""Report sprint totals and planning violations on a GitHub Projects (v2) board.

A violation is an open issue in a checked sprint that is To Be Refined, has no Size, or whose
Start/Target date is not the sprint's first/last day. Exits 1 when any violation is found.
"""

import argparse
import datetime
import json
import subprocess
import sys
from collections import defaultdict

QUERY = """
query($org: String!, $project: Int!, $endCursor: String) {
  organization(login: $org) { projectV2(number: $project) {
    items(first: 100, after: $endCursor) {
      pageInfo { hasNextPage endCursor }
      nodes {
        sprint: fieldValueByName(name: "%(sprint)s") { ... on ProjectV2ItemFieldIterationValue { title startDate duration } }
        size: fieldValueByName(name: "%(size)s") { ... on ProjectV2ItemFieldNumberValue { number } }
        status: fieldValueByName(name: "%(status)s") { ... on ProjectV2ItemFieldSingleSelectValue { name } }
        content { ... on Issue { number state repository { name }
          issueFieldValues(first: 20) { nodes { ... on IssueFieldDateValue { value field { ... on IssueFieldDate { name } } } } } } }
      }
    }
  } }
}
"""


def fetch_items(args):
    """Return every board item as a dict, following pagination.

    Raises:
        subprocess.CalledProcessError: when the gh call fails.
    """
    query = QUERY % {
        "sprint": args.sprint_field,
        "size": args.size_field,
        "status": args.status_field,
    }
    out = subprocess.run(
        [
            "gh",
            "api",
            "graphql",
            "--paginate",
            "-f",
            f"query={query}",
            "-f",
            f"org={args.org}",
            "-F",
            f"project={args.project}",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    decoder = json.JSONDecoder()
    items, pos = [], 0
    while pos < len(out):
        if out[pos].isspace():
            pos += 1
            continue
        page, pos = decoder.raw_decode(out, pos)
        items += page["data"]["organization"]["projectV2"]["items"]["nodes"]
    return items


def problems_for(item, unrefined, start_field, target_field):
    """Return the list of violations for one sprinted, open issue.

    Start and Target dates are read from the issue's organization issue fields, not the board.
    """
    found = []
    sprint = item["sprint"]
    first = datetime.date.fromisoformat(sprint["startDate"])
    last = first + datetime.timedelta(days=sprint["duration"] - 1)
    if (item.get("status") or {}).get("name") == unrefined:
        found.append(unrefined)
    if not (item.get("size") or {}).get("number"):
        found.append("no Size")
    dates = {
        (v.get("field") or {}).get("name"): v.get("value")
        for v in item["content"]["issueFieldValues"]["nodes"]
        if v
    }
    if dates.get(start_field) != first.isoformat():
        found.append(f"{start_field} not {first}")
    if dates.get(target_field) != last.isoformat():
        found.append(f"{target_field} not {last}")
    return found


def main():
    """Parse arguments, print per-sprint totals and violations, and set the exit code."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--org", required=True)
    p.add_argument("--project", required=True, type=int)
    p.add_argument("--sprint", action="append", required=True, help="sprint title; repeatable")
    p.add_argument("--repo-prefix", default="", help="only issues whose repo name starts with this")
    p.add_argument("--sprint-field", default="Sprint")
    p.add_argument("--size-field", default="Size")
    p.add_argument("--status-field", default="Status")
    p.add_argument("--start-field", default="Start date")
    p.add_argument("--target-field", default="Target date")
    p.add_argument("--unrefined-status", default="To Be Refined")
    args = p.parse_args()

    per_sprint = defaultdict(list)
    for item in fetch_items(args):
        issue = item.get("content") or {}
        sprint = item.get("sprint") or {}
        if (
            issue.get("state") == "OPEN"
            and sprint.get("title") in args.sprint
            and issue["repository"]["name"].startswith(args.repo_prefix)
        ):
            per_sprint[sprint["title"]].append(item)

    violations = 0
    for title in args.sprint:
        items = per_sprint[title]
        points = sum((i.get("size") or {}).get("number") or 0 for i in items)
        statuses = defaultdict(int)
        for i in items:
            statuses[(i.get("status") or {}).get("name", "none")] += 1
        print(
            f"{title}: {len(items)} issues, {points:g} points, "
            + ", ".join(f"{k}={v}" for k, v in sorted(statuses.items()))
        )
        for i in items:
            found = problems_for(i, args.unrefined_status, args.start_field, args.target_field)
            if found:
                violations += 1
                c = i["content"]
                print(f"  {c['repository']['name']}#{c['number']}: {'; '.join(found)}")
    print(f"{violations} issue(s) with violations")
    sys.exit(1 if violations else 0)


if __name__ == "__main__":
    main()
